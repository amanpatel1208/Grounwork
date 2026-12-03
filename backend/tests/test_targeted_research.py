import asyncio
import os
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from backend.main import app
from backend.models import database as db
from backend.models.db_pool import close_pool, get_pool
from backend.services.rate_limit import run_rate_limiter
from backend.services.targeted_research import execute_targeted_research

TEST_DB_URL = os.environ.get("TEST_DATABASE_URL", "postgresql://amanpatel@localhost:5432/groundwork_test")


class TargetedResearchTest(unittest.TestCase):
    def setUp(self) -> None:
        close_pool()
        self._env_patch = patch.dict(
            os.environ,
            {
                "DATABASE_URL": TEST_DB_URL,
                "RUN_RATE_LIMIT_PER_IP_PER_HOUR": "100",
                "RUN_RATE_LIMIT_GLOBAL_PER_DAY": "100",
            },
        )
        self._env_patch.start()
        with get_pool().connection() as conn:
            conn.execute("TRUNCATE TABLE prospects CASCADE")
            conn.commit()
        run_rate_limiter.reset()
        self.client = TestClient(app)

    def tearDown(self) -> None:
        self._env_patch.stop()
        close_pool()

    def _seed_prospect_with_runs(self, run_count: int) -> tuple[str, str]:
        pid = db.create_prospect({"name": "Ada Lovelace", "company": "Analytical Engines", "domain": "engines.example"})
        last_rid = ""
        for _ in range(run_count):
            last_rid = db.reserve_full_run(pid)
            db.update_run(last_rid, {"status": "completed", "outcome": "ready_for_review", "finished": True})
        return pid, last_rid

    def _targeted_count(self, prospect_id: str) -> int:
        with get_pool().connection() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS c FROM targeted_runs WHERE prospect_id = %s",
                (prospect_id,),
            ).fetchone()
        return int(row["c"])

    def test_rejected_before_three_full_runs(self) -> None:
        pid, _ = self._seed_prospect_with_runs(2)
        res = self.client.post(
            f"/api/prospects/{pid}/targeted-research",
            json={"instruction": "Find recent CFO interviews"},
        )
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json()["error"]["code"], "full_runs_not_exhausted")
        self.assertEqual(self._targeted_count(pid), 0)

    def test_validates_instruction_length_and_blank(self) -> None:
        pid, _ = self._seed_prospect_with_runs(3)
        blank = self.client.post(
            f"/api/prospects/{pid}/targeted-research",
            json={"instruction": "   "},
        )
        self.assertEqual(blank.status_code, 400)

        too_long = self.client.post(
            f"/api/prospects/{pid}/targeted-research",
            json={"instruction": "x" * 501},
        )
        self.assertEqual(too_long.status_code, 400)
        self.assertEqual(self._targeted_count(pid), 0)

    def test_three_targeted_runs_succeed_fourth_rejected_without_row(self) -> None:
        pid, _ = self._seed_prospect_with_runs(3)

        with patch("backend.controllers.api_controller.run_targeted_in_background") as mock_bg:
            for i in range(1, 4):
                res = self.client.post(
                    f"/api/prospects/{pid}/targeted-research",
                    json={"instruction": f"Targeted query {i}"},
                )
                self.assertEqual(res.status_code, 202)
                self.assertIn("targetedRunId", res.json())
            self.assertEqual(mock_bg.call_count, 3)

        self.assertEqual(self._targeted_count(pid), 3)

        fourth = self.client.post(
            f"/api/prospects/{pid}/targeted-research",
            json={"instruction": "Targeted query 4"},
        )
        self.assertEqual(fourth.status_code, 403)
        self.assertEqual(fourth.json()["error"]["code"], "targeted_limit_reached")
        self.assertEqual(self._targeted_count(pid), 3)

        detail = self.client.get(f"/api/prospects/{pid}")
        self.assertEqual(detail.status_code, 200)
        body = detail.json()
        self.assertEqual(body["targetedRunsUsed"], 3)
        self.assertEqual(len(body["targetedRuns"]), 3)
        for item in body["targetedRuns"]:
            self.assertSetEqual(set(item.keys()), {"id", "instruction", "status", "createdAt", "completedAt"})

    def test_targeted_findings_carry_targeted_run_id_and_original_have_null(self) -> None:
        pid, latest_rid = self._seed_prospect_with_runs(3)
        db.add_finding(
            latest_rid,
            1,
            {
                "title": "Original funding round",
                "detail": "Raised Series B",
                "sourceUrl": "https://example.com/series-b",
                "sourceTitle": "Example News",
                "publishedAt": "2026-01-10T00:00:00Z",
                "strength": 0.9,
                "sensitivity": "none",
                "claim": "Analytical Engines raised a Series B round.",
                "verified": True,
            },
        )

        with patch("backend.controllers.api_controller.run_targeted_in_background"):
            res = self.client.post(
                f"/api/prospects/{pid}/targeted-research",
                json={"instruction": "Search for ERP migration news"},
            )
            self.assertEqual(res.status_code, 202)
            trid = res.json()["targetedRunId"]

        mocked_gemini = AsyncMock(
            return_value={
                "summary": "Found ERP migration signal.",
                "queries": ["Analytical Engines ERP migration"],
                "conflicts": [],
                "findings": [
                    {
                        "title": "NetSuite ERP rollout",
                        "detail": "Job posting mentions NetSuite migration",
                        "sourceUrl": "https://example.com/jobs/netsuite",
                        "sourceTitle": "Example Careers",
                        "publishedAt": "2026-02-01T00:00:00Z",
                        "strength": 0.85,
                        "sensitivity": "none",
                        "claim": "Analytical Engines is migrating to NetSuite ERP.",
                        "verified": True,
                    }
                ],
                "sources": [],
                "provider": "gemini",
                "model": "gemini-2.5-flash",
                "warning": None,
            }
        )

        with (
            patch("backend.services.targeted_research.is_live", return_value=True),
            patch("backend.services.targeted_research.gemini_targeted_research", mocked_gemini),
        ):
            asyncio.run(execute_targeted_research(trid))

        mocked_gemini.assert_awaited_once()
        detail = self.client.get(f"/api/prospects/{pid}")
        self.assertEqual(detail.status_code, 200)
        body = detail.json()

        self.assertEqual(body["targetedRunsUsed"], 1)
        self.assertEqual(body["targetedRuns"][0]["status"], "completed")
        self.assertIsNotNone(body["targetedRuns"][0]["completedAt"])

        findings = body["findings"]
        self.assertEqual(len(findings), 2)
        self.assertIsNone(findings[0]["targetedRunId"])
        self.assertEqual(findings[1]["targetedRunId"], trid)
        self.assertEqual(findings[1]["title"], "NetSuite ERP rollout")

    def test_targeted_research_blocked_by_rate_limiter(self) -> None:
        pid, _ = self._seed_prospect_with_runs(3)
        run_rate_limiter.reset()

        with (
            patch.dict(
                os.environ,
                {"RUN_RATE_LIMIT_PER_IP_PER_HOUR": "2", "RUN_RATE_LIMIT_GLOBAL_PER_DAY": "10"},
            ),
            patch("backend.controllers.api_controller.run_targeted_in_background"),
        ):
            r1 = self.client.post(
                f"/api/prospects/{pid}/targeted-research",
                json={"instruction": "Query 1"},
            )
            r2 = self.client.post(
                f"/api/prospects/{pid}/targeted-research",
                json={"instruction": "Query 2"},
            )
            r3 = self.client.post(
                f"/api/prospects/{pid}/targeted-research",
                json={"instruction": "Query 3"},
            )

        self.assertEqual(r1.status_code, 202)
        self.assertEqual(r2.status_code, 202)
        self.assertEqual(r3.status_code, 429)
        self.assertEqual(r3.json()["error"]["code"], "rate_limit_exceeded")
        self.assertGreater(int(r3.headers["Retry-After"]), 0)
        self.assertEqual(self._targeted_count(pid), 2)

    def test_targeted_research_succeeds_in_simulated_mode(self) -> None:
        pid, _ = self._seed_prospect_with_runs(3)
        with patch("backend.controllers.api_controller.run_targeted_in_background"):
            res = self.client.post(
                f"/api/prospects/{pid}/targeted-research",
                json={"instruction": "Check recent European expansion"},
            )
            self.assertEqual(res.status_code, 202)
            trid = res.json()["targetedRunId"]

        with patch("backend.services.targeted_research.is_live", return_value=False):
            asyncio.run(execute_targeted_research(trid))

        detail = self.client.get(f"/api/prospects/{pid}")
        self.assertEqual(detail.status_code, 200)
        body = detail.json()
        self.assertEqual(body["targetedRuns"][0]["status"], "completed")
        self.assertIsNotNone(body["targetedRuns"][0]["completedAt"])
        self.assertEqual(len(body["findings"]), 1)
        self.assertEqual(body["findings"][0]["targetedRunId"], trid)


if __name__ == "__main__":
    unittest.main()
