import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app
from backend.models.db_pool import close_pool, get_pool
from backend.services.rate_limit import InMemoryRunRateLimiter, run_rate_limiter

TEST_DB_URL = os.environ.get("TEST_DATABASE_URL", "postgresql://amanpatel@localhost:5432/groundwork_test")


class RateLimitTest(unittest.TestCase):
    def setUp(self) -> None:
        close_pool()
        self._env_patch = patch.dict(
            os.environ,
            {
                "DATABASE_URL": TEST_DB_URL,
                "RUN_RATE_LIMIT_PER_IP_PER_HOUR": "2",
                "RUN_RATE_LIMIT_GLOBAL_PER_DAY": "5",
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

    def test_per_ip_and_global_daily_caps_with_window_reset(self) -> None:
        lim = InMemoryRunRateLimiter()
        with patch.dict(
            os.environ,
            {"RUN_RATE_LIMIT_PER_IP_PER_HOUR": "2", "RUN_RATE_LIMIT_GLOBAL_PER_DAY": "3"},
        ):
            self.assertEqual(lim.check_and_record("1.2.3.4", now=1000.0), (True, None, 0))
            self.assertEqual(lim.check_and_record("1.2.3.4", now=1010.0), (True, None, 0))
            ok, code, retry = lim.check_and_record("1.2.3.4", now=1020.0)
            self.assertFalse(ok)
            self.assertEqual(code, "rate_limit_exceeded")
            self.assertEqual(retry, 3580)

            self.assertEqual(lim.check_and_record("5.6.7.8", now=1030.0), (True, None, 0))
            ok, code, retry = lim.check_and_record("9.9.9.9", now=1040.0)
            self.assertFalse(ok)
            self.assertEqual(code, "daily_limit_reached")
            self.assertEqual(retry, 86360)

            ok, code, _ = lim.check_and_record("1.2.3.4", now=4601.0)
            self.assertFalse(ok)
            self.assertEqual(code, "daily_limit_reached")

            self.assertEqual(lim.check_and_record("1.2.3.4", now=1000.0 + 86401.0), (True, None, 0))

    def test_api_routes_enforce_limit_and_skip_reads(self) -> None:
        r1 = self.client.post("/api/prospects", json={"name": "A", "company": "B"})
        self.assertEqual(r1.status_code, 201)
        pid = r1.json()["prospectId"]

        r2 = self.client.post(f"/api/prospects/{pid}/run")
        self.assertEqual(r2.status_code, 202)

        r3 = self.client.post(f"/api/prospects/{pid}/run")
        self.assertEqual(r3.status_code, 429)
        self.assertEqual(r3.json()["error"]["code"], "rate_limit_exceeded")
        self.assertGreater(int(r3.headers["Retry-After"]), 0)

        self.assertEqual(self.client.get("/api/health").status_code, 200)
        self.assertEqual(self.client.get("/api/prospects").status_code, 200)


if __name__ == "__main__":
    unittest.main()
