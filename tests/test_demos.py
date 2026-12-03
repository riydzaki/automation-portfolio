"""Unit tests for the Playwright booking worker and catalog parser demo modules."""

from __future__ import annotations

import asyncio
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from demos.playwright_booking_bot import AccountSession, build_context_options, run_batch
from demos.catalog_parser import extract_products


class PlaywrightBookingWorkerTests(unittest.TestCase):
    def test_context_options_include_proxy_and_existing_state(self) -> None:
        state_file = ROOT / "tests" / "_tmp_state.json"
        state_file.write_text("{}", encoding="utf-8")
        try:
            session = AccountSession(
                account_id="acc-01",
                storage_state_path=state_file,
                proxy_url="http://127.0.0.1:8080",
            )
            opts = build_context_options(session)
            self.assertEqual(opts["proxy"], {"server": "http://127.0.0.1:8080"})
            self.assertEqual(opts["storage_state"], str(state_file))
        finally:
            state_file.unlink(missing_ok=True)

    def test_retry_recovers_on_second_attempt_and_notifies(self) -> None:
        attempts_by_account: dict[str, int] = {}
        alerts: list[str] = []

        async def flaky_action(session: AccountSession) -> str | None:
            count = attempts_by_account.get(session.account_id, 0) + 1
            attempts_by_account[session.account_id] = count
            if session.account_id == "acc-retry" and count == 1:
                raise TimeoutError("Calendar widget timed out")
            if session.account_id == "acc-empty":
                return None
            return "2026-12-03 10:30"

        async def collect_alert(msg: str) -> None:
            alerts.append(msg)

        sessions = [
            AccountSession("acc-retry", Path("missing_1.json"), max_retries=3),
            AccountSession("acc-empty", Path("missing_2.json"), max_retries=2),
        ]
        results = asyncio.run(run_batch(sessions, flaky_action, notify=collect_alert, base_delay_sec=0.01))

        self.assertEqual(len(results), 2)
        self.assertTrue(results[0].booked)
        self.assertEqual(results[0].attempts, 2)
        self.assertEqual(results[0].slot_found, "2026-12-03 10:30")
        self.assertFalse(results[1].booked)
        self.assertIsNone(results[1].error)
        self.assertEqual(alerts, ["[acc-retry] Booked slot: 2026-12-03 10:30"])


class CatalogParserTests(unittest.TestCase):
    def test_extracts_products_from_json_ld_graph(self) -> None:
        html = """
        <script type="application/ld+json">{bad block}</script>
        <script type="application/ld+json">
          {"@graph": [
            {"@type": "Organization", "name": "Demo store"},
            {"@type": ["Product"], "name": "Desk lamp", "sku": "L-01",
             "offers": [{"price": 0, "priceCurrency": "RUB",
                         "availability": "https://schema.org/InStock",
                         "url": "https://example.com/lamp"}]}
          ]}
        </script>
        """
        self.assertEqual(extract_products(html), [{
            "name": "Desk lamp", "sku": "L-01", "price": "0", "currency": "RUB",
            "availability": "https://schema.org/InStock", "url": "https://example.com/lamp",
        }])


if __name__ == "__main__":
    unittest.main()
