import unittest

from app.services.paper_risk import check_buy, check_sell, normalize_blocked_symbols


class PaperRiskTests(unittest.TestCase):
    def setUp(self):
        self.order = {
            "symbol": "AAPL",
            "asset_type": "STOCK",
            "quantity": 1,
            "price": 100,
            "equity": 1000,
            "cash": 1000,
            "starting_cash": 1000,
            "open_symbols": set(),
            "open_positions": 0,
            "max_positions": 5,
            "orders_today": 0,
            "blocked_symbols": set(),
        }

    def verdict(self, **overrides):
        return check_buy(**{**self.order, **overrides})

    def test_passes_a_valid_order_with_individual_passes(self):
        result = self.verdict()
        self.assertEqual(result["status"], "PASS")
        self.assertTrue(all(check["status"] == "PASS" for check in result["checks"]))

    def test_blocks_configured_ticker(self):
        result = self.verdict(symbol="BAD", blocked_symbols={"BAD"})
        self.assertEqual(result["status"], "BLOCK")
        self.assertIn("blocked-symbol", result["reason"])

    def test_blocks_overweight_order(self):
        result = self.verdict(quantity=3)
        self.assertEqual(result["status"], "BLOCK")
        self.assertIn("per-position cap", result["reason"])

    def test_blocks_order_that_breaks_cash_buffer_including_fees(self):
        result = self.verdict(quantity=9.6)
        self.assertEqual(result["status"], "BLOCK")
        self.assertIn("protected 5% buffer", result["reason"])

    def test_blocks_duplicate_and_max_position_count(self):
        self.assertIn("already held", self.verdict(open_symbols={"AAPL"})["reason"])
        self.assertIn("position limit", self.verdict(open_positions=5)["reason"])

    def test_blocks_small_order_and_disallowed_asset(self):
        self.assertIn("minimum", self.verdict(quantity=0.01)["reason"])
        self.assertIn("not allowed", self.verdict(asset_type="OPTION")["reason"])

    def test_daily_cap_only_applies_to_buy_proposals(self):
        self.assertIn("daily limit", self.verdict(orders_today=12)["reason"])

    def test_sell_gate_allows_only_risk_reducing_orders(self):
        self.assertEqual(check_sell(symbol="AAPL", asset_type="STOCK", quantity=1, held_quantity=1, price=100)["status"], "PASS")
        blocked = check_sell(symbol="AAPL", asset_type="STOCK", quantity=2, held_quantity=1, price=100)
        self.assertEqual(blocked["status"], "BLOCK")
        self.assertIn("short selling is disabled", blocked["reason"])

    def test_blocked_symbols_are_normalized_and_validated(self):
        self.assertEqual(normalize_blocked_symbols({" aapl ", "BTC-USD"}), {"AAPL", "BTC-USD"})
        with self.assertRaises(ValueError):
            normalize_blocked_symbols({"INVALID/TICKER"})


if __name__ == "__main__":
    unittest.main()
