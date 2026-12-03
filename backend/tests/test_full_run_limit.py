import os
import threading
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app
from backend.models import database as db
from backend.models.db_pool import close_pool, get_pool
from backend.services.rate_limit import run_rate_limiter
from backend.services.runner import _fail_run

TEST_DB_URL = os.environ.get("TEST_DATABASE_URL", "postgresql://amanpatel@localhost:5432/groundwork_test")


class FullRunLimitTest(unittest.TestCase):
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
        self._bg_patch = patch("backend.controllers.api_controller.run_in_background")
        self._env_patch.start()
        self._bg_patch.start()
        with get_pool().connection() as conn:
            conn.execute("TRUNCATE TABLE prospects CASCADE")
            conn.commit()
        run_rate_limiter.reset()
        self.client = TestClient(app)

    def tearDown(self) -> None:
        self._bg_patch.stop()
        self._env_patch.stop()
        close_pool()

    def _run_count(self, prospect_id: str) -> int:
        with get_pool().connection() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS c FROM runs WHERE prospect_id = %s",
                (prospect_id,),
            ).fetchone()
        return int(row["c"])

    def test_three_runs_allowed_fourth_rejected_without_row(self) -> None:
        create_res = self.client.post(
            "/api/prospects",
            json={"name": "Ada Lovelace", "company": "Analytical Engines"},
        )
        self.assertEqual(create_res.status_code, 201)
        prospect_id = create_res.json()["prospectId"]

        r2 = self.client.post(f"/api/prospects/{prospect_id}/run")
        self.assertEqual(r2.status_code, 202)

        r3 = self.client.post(f"/api/prospects/{prospect_id}/run")
        self.assertEqual(r3.status_code, 202)
        self.assertEqual(self._run_count(prospect_id), 3)

        detail = self.client.get(f"/api/prospects/{prospect_id}")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["fullRunsUsed"], 3)

        listing = self.client.get("/api/prospects")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.json()["prospects"][0]["fullRunsUsed"], 3)

        r4 = self.client.post(f"/api/prospects/{prospect_id}/run")
        self.assertEqual(r4.status_code, 403)
        self.assertEqual(r4.json()["error"]["code"], "full_run_limit_reached")
        self.assertEqual(self._run_count(prospect_id), 3)

    def test_concurrent_triggers_at_two_runs_allow_only_one(self) -> None:
        create_res = self.client.post(
            "/api/prospects",
            json={"name": "Grace Hopper", "company": "Compiler Corp"},
        )
        self.assertEqual(create_res.status_code, 201)
        prospect_id = create_res.json()["prospectId"]

        r2 = self.client.post(f"/api/prospects/{prospect_id}/run")
        self.assertEqual(r2.status_code, 202)
        self.assertEqual(self._run_count(prospect_id), 2)

        workers = 6
        barrier = threading.Barrier(workers)
        statuses: list[int] = []
        codes: list[str] = []
        results_lock = threading.Lock()

        def worker() -> None:
            client = TestClient(app)
            barrier.wait()
            res = client.post(f"/api/prospects/{prospect_id}/run")
            with results_lock:
                statuses.append(res.status_code)
                if res.status_code != 202:
                    codes.append(res.json()["error"]["code"])

        threads = [threading.Thread(target=worker) for _ in range(workers)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(statuses.count(202), 1, f"Expected 1 success, got {statuses}")
        self.assertEqual(statuses.count(403), workers - 1, f"Expected {workers - 1} rejections, got {statuses}")
        self.assertTrue(all(c == "full_run_limit_reached" for c in codes))
        self.assertEqual(self._run_count(prospect_id), 3)

    def test_failed_run_is_not_refunded(self) -> None:
        prospect_id = db.create_prospect({"name": "Katherine Johnson", "company": "NASA"})

        run1 = db.reserve_full_run(prospect_id)
        db.update_run(run1, {"status": "done", "outcome": "ready_for_review", "finished": True})

        run2 = db.reserve_full_run(prospect_id)
        db.update_run(run2, {"status": "done", "outcome": "ready_for_review", "finished": True})

        run3 = db.reserve_full_run(prospect_id)
        _fail_run(run3, "research", "Simulated Gemini failure", "research_failed")

        failed_run = db.get_run(run3)
        self.assertIsNotNone(failed_run)
        self.assertEqual(failed_run["status"], "failed")

        detail = self.client.get(f"/api/prospects/{prospect_id}")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["fullRunsUsed"], 3)

        r4 = self.client.post(f"/api/prospects/{prospect_id}/run")
        self.assertEqual(r4.status_code, 403)
        self.assertEqual(r4.json()["error"]["code"], "full_run_limit_reached")
        self.assertEqual(self._run_count(prospect_id), 3)


if __name__ == "__main__":
    unittest.main()
