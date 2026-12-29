import tempfile
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest import mock

from app.services import trend_strategy as strategy
from app.services.bot_store import BotStore
from app.services.paper_trading_bot import PaperTradingBot, target_batch_size, us_stock_market_open

BREAKOUT = {"close": 110.0, "priorHigh": 100.0, "priorLow": 90.0, "sma200": 80.0, "atr": 2.0, "momentum": 0.30, "date": "2026-11-02"}
REGIME_ON = {"symbol": "SPY", "on": True, "close": 500.0, "sma200": 450.0}


def make_bot(path: Path):
    bot = PaperTradingBot(BotStore(path))
    bot.launches = 0

    def fake_launch():
        bot.launches += 1

    bot._launch = fake_launch
    return bot


class StrategyTests(unittest.TestCase):
    def test_breakout_needs_every_rule(self):
        self.assertIsNotNone(strategy.entry_reason(BREAKOUT, "regime on"))
        self.assertIsNone(strategy.entry_reason({**BREAKOUT, "close": 99.0}, "regime on"))
        self.assertIsNone(strategy.entry_reason({**BREAKOUT, "sma200": 120.0}, "regime on"))
        self.assertIsNone(strategy.entry_reason({**BREAKOUT, "momentum": -0.1}, "regime on"))

    def test_exit_on_stop_or_trend_break(self):
        self.assertIn("Protective stop", strategy.exit_reason({**BREAKOUT, "close": 95.0}, 110.0, 96.0))
        self.assertIn("Trend ended", strategy.exit_reason({**BREAKOUT, "close": 89.0}, 110.0, 80.0))
        self.assertIsNone(strategy.exit_reason(BREAKOUT, 100.0, 90.0))

    def test_sizing_respects_risk_cap_and_cash(self):
        size = strategy.position_size(equity=1000.0, cash=1000.0, price=10.0, atr=1.0)
        self.assertAlmostEqual(size["quantity"], 1000 * strategy.RISK_PCT / (strategy.STOP_ATR * 1.0))
        self.assertEqual(size["limitedBy"], "risk budget")
        capped = strategy.position_size(equity=1000.0, cash=1000.0, price=100.0, atr=0.1)
        self.assertAlmostEqual(capped["quantity"] * 100.0, 1000 * strategy.MAX_POSITION_PCT)
        poor = strategy.position_size(equity=1000.0, cash=50.0, price=100.0, atr=0.1)
        self.assertLessEqual(poor["quantity"] * 100.0 * (1 + strategy.FEE_RATE), 50.0 + 1e-9)

    def test_analyze_detects_breakout_in_a_rising_series(self):
        bars = [{"date": f"d{i}", "close": 100 + i * 0.5, "high": 100.5 + i * 0.5, "low": 99.5 + i * 0.5} for i in range(260)]
        bars[-1]["close"] += 10
        bars[-1]["high"] += 10
        analysis = strategy.analyze(bars)
        self.assertIsNotNone(analysis)
        self.assertGreater(analysis["close"], analysis["priorHigh"])
        self.assertIsNone(strategy.analyze(bars[:100]))


class MarketHoursTests(unittest.TestCase):
    @staticmethod
    def at(text: str):
        return us_stock_market_open(datetime.fromisoformat(text).replace(tzinfo=timezone.utc))

    def test_regular_session_in_standard_time(self):
        self.assertEqual(self.at("2026-11-03T14:35:00"), (True, "2026-11-03"))
        self.assertFalse(self.at("2026-11-03T14:25:00")[0], "09:25 ET is before the open")
        self.assertFalse(self.at("2026-11-03T21:00:00")[0], "16:00 ET is the close")

    def test_daylight_saving_shifts_the_utc_window(self):
        self.assertTrue(self.at("2026-07-01T13:35:00")[0])
        self.assertFalse(self.at("2026-07-01T13:25:00")[0])
        self.assertFalse(self.at("2026-11-02T13:35:00")[0], "DST ended on Nov 1, so 13:35 UTC is 08:35 ET")
        self.assertTrue(self.at("2026-11-02T14:35:00")[0], "and 14:35 UTC is 09:35 ET")

    def test_weekend_is_closed(self):
        self.assertFalse(self.at("2026-11-07T15:00:00")[0])


class ScanPlanningTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.bot = make_bot(Path(self.dir.name) / "bot.sqlite3")
        self.bot.start(Decimal("1000"), 5, 10, True, True)
        stocks = [(f"S{i:03d}", "STOCK") for i in range(200)]
        self.bot._set_universe([("SPY", "STOCK"), ("BTC-USD", "CRYPTO"), ("ETH-USD", "CRYPTO")] + stocks)
        self.bot._target_batch = self.bot._batch_size = 20

    def at(self, is_open: bool):
        return mock.patch("app.services.paper_trading_bot.us_stock_market_open", return_value=(is_open, "2026-11-02"))

    def test_batch_size_targets_a_one_minute_pass(self):
        self.assertEqual(target_batch_size(522, 10), 87)
        self.assertEqual(target_batch_size(522, 60), 120, "capped so one tick never floods the provider")
        self.assertEqual(target_batch_size(10, 10), 8, "never below the minimum")

    def test_open_positions_are_read_every_tick(self):
        self.bot._positions["S150"] = {"assetType": "STOCK", "quantity": Decimal(1), "entry": Decimal(10), "price": Decimal(10), "stop": Decimal(9), "costBasis": Decimal(10), "entryDate": "2026-11-02", "reason": "x"}
        with self.at(True):
            first = self.bot._next_batch()
            second = self.bot._next_batch()
        self.assertEqual(first[0], "S150")
        self.assertEqual(second[0], "S150")
        self.assertEqual(len(first), len(set(first)), "a held symbol is never read twice in one tick")

    def test_closed_market_skips_stocks_but_keeps_the_benchmark_and_crypto(self):
        with self.at(False):
            batch = self.bot._next_batch()
        self.assertEqual(batch, ["SPY", "BTC-USD", "ETH-USD"])
        self.assertTrue(self.bot._pass_ready(), "skipped stocks must not stall the pass")

    def test_held_stocks_are_not_polled_while_the_market_is_closed(self):
        self.bot._positions["S150"] = {"assetType": "STOCK", "quantity": Decimal(1), "entry": Decimal(10), "price": Decimal(10), "stop": Decimal(9), "costBasis": Decimal(10), "entryDate": "2026-11-02", "reason": "x"}
        with self.at(False):
            self.assertNotIn("S150", self.bot._next_batch())

    def test_failures_halve_the_batch_and_success_restores_it(self):
        failed = [{"symbol": f"S{i}", "analysis": None, "error": "FETCH_FAILED"} for i in range(20)]
        ok = [{"symbol": f"S{i}", "analysis": dict(BREAKOUT), "error": None} for i in range(20)]
        self.bot._adapt_batch(failed)
        self.assertEqual(self.bot._batch_size, 10)
        self.bot._adapt_batch(failed)
        self.assertEqual(self.bot._batch_size, 8, "never below the minimum")
        for _ in range(10):
            self.bot._adapt_batch(ok)
        self.assertEqual(self.bot._batch_size, 20)

    def test_refresh_drops_a_candidate_that_no_longer_qualifies(self):
        self.bot._regime = {"STOCK": dict(REGIME_ON)}
        with self.at(True):
            self.bot._process_result({"symbol": "S001", "analysis": dict(BREAKOUT), "error": None})
            self.assertEqual(self.bot._symbols_to_refresh(), ["SPY", "BTC-USD", "S001"])
            self.bot._process_result({"symbol": "S001", "analysis": {**BREAKOUT, "close": 95.0}, "error": None})
            self.assertNotIn("S001", self.bot._candidates)
            self.bot._cursor = len(self.bot._universe)
            self.bot._finish_pass_if_complete()
        self.assertEqual(self.bot.status()["positions"], [], "a stale breakout must not be bought")

    def test_refresh_is_empty_without_candidates(self):
        self.assertEqual(self.bot._symbols_to_refresh(), [])

    def test_candidate_processing_stops_when_position_limit_is_reached(self):
        self.bot._max_positions = 1
        self.bot._regime = {"STOCK": dict(REGIME_ON)}
        for rank, symbol in enumerate(("S001", "S002", "S003")):
            self.bot._candidates[symbol] = {
                "symbol": symbol,
                "kind": "STOCK",
                "price": Decimal("100"),
                "atr": 1.0,
                "momentum": 1.0 - rank * 0.1,
                "date": "2026-11-02",
                "reason": "verified breakout",
            }
        with self.at(True):
            self.bot._execute_entries()
        self.assertEqual([position["symbol"] for position in self.bot.status()["positions"]], ["S001"])
        buys = [trade for trade in self.bot.list_trades(20) if trade["side"] == "BUY"]
        self.assertEqual(len(buys), 1)
        self.assertIn("Risk gate PASS", buys[0]["reason"])
        self.assertIn("cash_buffer — Post-order cash", buys[0]["reason"])
        skipped = [event for event in self.bot.list_events() if "lower-ranked buy(s) skipped" in event["message"]]
        self.assertEqual(len(skipped), 1)
        self.assertIn("position_count", skipped[0]["message"])

    def test_quiet_passes_do_not_flood_the_log(self):
        before = len(self.bot.list_events())
        with self.at(False):
            for _ in range(5):
                self.bot._next_batch()
                self.bot._finish_pass_if_complete()
        summaries = [e for e in self.bot.list_events() if "Pass" in e["message"] and "complete" in e["message"]]
        self.assertLessEqual(len(summaries), 1)
        self.assertGreaterEqual(len(self.bot.list_events()), before)


class PersistenceTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "bot.sqlite3"
        patcher = mock.patch("app.services.paper_trading_bot.us_stock_market_open", return_value=(True, "2026-11-02"))
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.dir.cleanup()

    def buy(self, bot, symbol="AAA"):
        bot._set_universe([("SPY", "STOCK"), (symbol, "STOCK")])
        bot._regime = {"STOCK": dict(REGIME_ON)}
        bot._process_result({"symbol": symbol, "analysis": dict(BREAKOUT), "error": None})
        bot._cursor = len(bot._universe)
        bot._finish_pass_if_complete()

    def test_trade_reason_account_and_history_survive_a_restart(self):
        bot = make_bot(self.path)
        bot.start(Decimal("1000"), 6, 10, True, True)
        self.buy(bot)

        trades = bot.list_trades(50)
        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0]["side"], "BUY")
        self.assertIn("Breakout", trades[0]["reason"])
        cash_before = bot.status()["cash"]

        restarted = make_bot(self.path)
        restarted.restore()
        status = restarted.status()
        saved = restarted.list_trades(50)
        self.assertEqual(restarted.launches, 1, "a running run must resume after a restart")
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0]["reason"], trades[0]["reason"])
        self.assertEqual([p["symbol"] for p in status["positions"]], ["AAA"])
        self.assertAlmostEqual(status["cash"], cash_before)
        self.assertLess(status["cash"], 1000)

    def test_sell_after_restart_books_pnl_and_keeps_buy_history(self):
        bot = make_bot(self.path)
        bot.start(Decimal("1000"), 6, 10, True, True)
        self.buy(bot)

        restarted = make_bot(self.path)
        restarted.restore()
        restarted._set_universe([("SPY", "STOCK"), ("AAA", "STOCK")])
        restarted._process_result({"symbol": "AAA", "analysis": {**BREAKOUT, "close": 140.0, "priorLow": 150.0}, "error": None})

        status = restarted.status()
        saved = restarted.list_trades(50)
        self.assertEqual([t["side"] for t in saved], ["SELL", "BUY"])
        self.assertIn("Trend ended", saved[0]["reason"])
        self.assertGreater(status["realizedPnl"], 0)
        self.assertEqual(status["positions"], [])
        self.assertEqual(status["stats"]["wins"], 1)

        third = make_bot(self.path)
        third.restore()
        self.assertEqual(len(third.list_trades(50)), 2)
        self.assertAlmostEqual(third.status()["realizedPnl"], status["realizedPnl"])

    def test_stopped_run_is_loaded_but_not_resumed_and_new_run_keeps_history(self):
        bot = make_bot(self.path)
        bot.start(Decimal("1000"), 6, 10, True, True)
        self.buy(bot)
        bot.stop()

        restarted = make_bot(self.path)
        restarted.restore()
        self.assertEqual(restarted.launches, 0)
        self.assertFalse(restarted.status()["running"])
        self.assertEqual(len(restarted.status()["positions"]), 1)

        restarted.start(Decimal("1000"), 6, 10, True, True)
        status = restarted.status()
        self.assertEqual(status["runCount"], 2)
        self.assertEqual(status["cash"], 1000)
        self.assertEqual(len(restarted.list_trades(50)), 1, "the earlier run's trade must stay in the history")

    def test_stock_trades_wait_for_the_open_but_crypto_does_not(self):
        bot = make_bot(self.path)
        bot.start(Decimal("1000"), 5, 10, True, True)
        with mock.patch("app.services.paper_trading_bot.us_stock_market_open", return_value=(False, "2026-11-03")):
            self.buy(bot, "AAA")
            self.assertEqual(bot.status()["positions"], [], "no stock entry on a stale close before the open")

            bot._set_universe([("SPY", "STOCK"), ("BTC-USD", "CRYPTO"), ("XYZ", "CRYPTO")])
            bot._regime = {"CRYPTO": dict(REGIME_ON, symbol="BTC-USD")}
            bot._process_result({"symbol": "XYZ", "analysis": dict(BREAKOUT), "error": None})
            bot._cursor = len(bot._universe)
            bot._finish_pass_if_complete()
            self.assertEqual([p["symbol"] for p in bot.status()["positions"]], ["XYZ"])

    def test_stock_exits_also_wait_for_the_session(self):
        bot = make_bot(self.path)
        bot.start(Decimal("1000"), 5, 10, True, True)
        self.buy(bot)
        crash = {"symbol": "AAA", "analysis": {**BREAKOUT, "close": 60.0, "priorLow": 90.0, "date": "2026-11-03"}, "error": None}
        with mock.patch("app.services.paper_trading_bot.us_stock_market_open", return_value=(False, "2026-11-03")):
            bot._process_result(crash)
        self.assertEqual(len(bot.status()["positions"]), 1, "no stale-price exit while the market is closed")
        with mock.patch("app.services.paper_trading_bot.us_stock_market_open", return_value=(True, "2026-11-03")):
            bot._process_result(crash)
        self.assertEqual(bot.status()["positions"], [])

    def test_blocked_symbols_are_saved_and_enforced_after_restart(self):
        bot = make_bot(self.path)
        bot.start(Decimal("1000"), 5, 10, True, True, blocked_symbols={" aaa "})
        self.assertEqual(bot.status()["riskPolicy"]["blockedSymbols"], ["AAA"])

        restarted = make_bot(self.path)
        restarted.restore()
        self.assertEqual(restarted.status()["riskPolicy"]["blockedSymbols"], ["AAA"])
        self.buy(restarted, "AAA")
        self.assertEqual(restarted.status()["positions"], [])
        self.assertEqual(restarted.list_trades(20), [])
        self.assertTrue(any("BLOCK BUY AAA" in event["message"] for event in restarted.list_events()))

    def test_utc_daily_order_count_persists(self):
        bot = make_bot(self.path)
        bot.start(Decimal("1000"), 5, 10, True, True)
        self.buy(bot)
        today = datetime.now(timezone.utc).date().isoformat()
        self.assertEqual(bot._orders_today(), 1)

        restarted = make_bot(self.path)
        restarted.restore()
        self.assertEqual(restarted._orders_today(), 1)

    def test_events_are_saved(self):
        bot = make_bot(self.path)
        bot.start(Decimal("1000"), 6, 10, True, True)
        restarted = make_bot(self.path)
        restarted.restore()
        messages = [event["message"] for event in restarted.list_events()]
        self.assertTrue(any("Started run" in message for message in messages))
        self.assertTrue(any("Resumed run" in message for message in messages))

    def test_equity_curve_drawdown_and_run_summary_survive_a_restart(self):
        bot = make_bot(self.path)
        bot.start(Decimal("1000"), 5, 10, True, True)
        self.buy(bot)
        bot._positions["AAA"]["price"] = Decimal("50")
        bot._record_equity(force=True)
        bot._positions["AAA"]["price"] = Decimal("110")
        bot._record_equity(force=True)

        series = bot.equity_series()
        self.assertGreaterEqual(len(series), 4)
        self.assertAlmostEqual(series[0]["equity"], 1000.0)
        self.assertLess(bot.status()["maxDrawdownPct"], -0.05)

        restarted = make_bot(self.path)
        restarted.restore()
        self.assertAlmostEqual(restarted.status()["maxDrawdownPct"], bot.status()["maxDrawdownPct"])
        self.assertEqual(len(restarted.equity_series()), len(series))
        run = restarted.list_runs()[0]
        self.assertEqual(run["id"], 1)
        self.assertEqual(run["trades"], 1)
        self.assertEqual(run["openPositions"], 1)

    def test_trade_filters_and_pagination(self):
        bot = make_bot(self.path)
        bot.start(Decimal("1000"), 5, 10, True, True)
        for symbol in ("AAA", "BBB", "CCC"):
            self.buy(bot, symbol)
        bot._process_result({"symbol": "BBB", "analysis": {**BREAKOUT, "close": 140.0, "priorLow": 150.0}, "error": None})

        self.assertEqual(bot.trades_page(25, 0, None, None, None, None)["total"], 4)
        self.assertEqual(bot.trades_page(25, 0, None, "SELL", None, None)["total"], 1)
        self.assertEqual([t["symbol"] for t in bot.trades_page(25, 0, None, None, None, "bb")["items"]], ["BBB", "BBB"])
        self.assertEqual(bot.trades_page(25, 0, None, None, "CRYPTO", None)["total"], 0)
        page = bot.trades_page(2, 2, None, None, None, None)
        self.assertEqual((len(page["items"]), page["total"]), (2, 4))
        self.assertEqual(bot.trades_page(25, 0, None, None, None, "%")["total"], 0, "wildcards must be escaped")


if __name__ == "__main__":
    unittest.main()
