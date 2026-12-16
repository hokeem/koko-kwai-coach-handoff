import unittest
from unittest.mock import patch

import app


class CreatorAnalyticsSummaryTests(unittest.TestCase):
    def test_compact_summary_includes_dashboard_user_and_script_counts(self) -> None:
        account = {
            "account_id": "account-a",
            "phone": "5500000000000",
            "kwai_id": "creator_a",
            "display_name": "Creator A",
            "source": "email",
            "registration_status": "registered",
        }
        test_account = {"account_id": "666", "phone": "666", "source": "test"}
        events = [
            {"event": "site_open", "account_id": "account-a", "created_at": app.now_iso()},
            {"event": "script_open", "account_id": "account-a", "script_id": "a" * 32, "created_at": app.now_iso()},
            {"event": "detail_open", "account_id": "account-a", "script_id": "a" * 32, "created_at": app.now_iso()},
            {"event": "script_open", "account_id": "666", "script_id": "b" * 32, "created_at": app.now_iso()},
        ]

        with (
            patch.object(app, "load_accounts", return_value=[account, test_account]),
            patch.object(app, "load_analytics_events", return_value=events),
            patch.object(app, "read_json_file", return_value=[]),
        ):
            payload = app.creator_analytics_summary_payload(days=30)

        self.assertEqual(payload["summary"]["script_opens"], 2)
        self.assertEqual(len(payload["users"]), 1)
        user = payload["users"][0]
        self.assertEqual(user["source"], "email")
        self.assertEqual(user["platform_open_count"], 1)
        self.assertEqual(user["script_share_open_count"], 2)
        self.assertTrue(user["has_activity"])
        self.assertEqual(user["script_views"], [{
            "script_id": "a" * 32,
            "title": "",
            "views": 2,
            "duration_ms": 0,
        }])


if __name__ == "__main__":
    unittest.main()
