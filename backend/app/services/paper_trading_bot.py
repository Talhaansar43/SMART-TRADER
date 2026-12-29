"""Persistent paper-trading bot running the trend-breakout strategy over S&P 500 stocks and major crypto."""

import asyncio
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import datetime, timedelta, timezone
from datetime import time as dt_time
from decimal import ROUND_DOWN, Decimal
from typing import Any

from app.services import trend_strategy as strategy
from app.services.bot_store import BotStore
from app.services.market_service import get_stock_history
from app.services.paper_risk import (
    CASH_BUFFER_PCT,
    MAX_ORDERS_PER_UTC_DAY,
    MAX_ORDER_PCT,
    MAX_POSITION_PCT,
    MIN_ORDER_USD,
    check_buy,
    check_sell,
    normalize_blocked_symbols,
)
from app.services.universe import REGIME_SYMBOLS, build_universe, load_sp500_symbols

logger = logging.getLogger(__name__)

MIN_BATCH = 8
MAX_BATCH = 120
TARGET_PASS_SECONDS = 60
MAX_WORKERS = 12
REFRESH_CANDIDATES = 15
PASS_LOG_EVERY_SECONDS = 300
FAILURE_BACKOFF_RATIO = 0.25
HISTORY_DAYS = 420
MAX_EVENTS = 200
EQUITY_INTERVAL_SECONDS = 60
MAX_STALE_DAYS = 7
FEE_RATE = Decimal(str(strategy.FEE_RATE))
UNIT = Decimal("0.000001")
VERIFIED_SOURCES = {"finnhub", "yahoo_finance"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def us_stock_market_open(now_utc: datetime) -> tuple[bool, str]:
    """Whether the regular US session is open at `now_utc`, plus the current Eastern date (holidays are caught by the bar-date check)."""
    def nth_sunday(month: int, nth: int) -> datetime:
        first = datetime(now_utc.year, month, 1)
        return first + timedelta(days=(6 - first.weekday()) % 7 + 7 * (nth - 1))

    dst_start = nth_sunday(3, 2).replace(hour=7, tzinfo=timezone.utc)
    dst_end = nth_sunday(11, 1).replace(hour=6, tzinfo=timezone.utc)
    eastern = now_utc + timedelta(hours=-4 if dst_start <= now_utc < dst_end else -5)
    is_open = eastern.weekday() < 5 and dt_time(9, 30) <= eastern.time() < dt_time(16, 0)
    return is_open, eastern.strftime("%Y-%m-%d")


def _money(value: Decimal) -> str:
    return f"${value:,.2f}" if abs(value) >= 1 else f"${value:,.6f}"


def target_batch_size(total: int, interval_seconds: int) -> int:
    """Symbols per tick so that one full pass takes about TARGET_PASS_SECONDS."""
    ticks = max(1, TARGET_PASS_SECONDS // max(1, interval_seconds))
    return min(MAX_BATCH, max(MIN_BATCH, -(-total // ticks)))


def _scan_symbol(symbol: str) -> dict[str, Any]:
    try:
        history = get_stock_history(symbol, days=HISTORY_DAYS, allow_mock=False, use_finnhub=False)
        bars = history.get("data")
        if history.get("mock") is not False or history.get("source") not in VERIFIED_SOURCES or not isinstance(bars, list):
            return {"symbol": symbol, "analysis": None, "error": "SOURCE_NOT_VERIFIED"}
        analysis = strategy.analyze(bars)
        if analysis is None:
            return {"symbol": symbol, "analysis": None, "error": "INSUFFICIENT_OR_INVALID_HISTORY"}
        age = (datetime.now(timezone.utc).date() - datetime.strptime(analysis["date"], "%Y-%m-%d").date()).days
        if age > MAX_STALE_DAYS:
            return {"symbol": symbol, "analysis": None, "error": "STALE_DATA"}
        return {"symbol": symbol, "analysis": analysis, "error": None}
    except Exception:
        logger.debug("Paper bot scan failed for %s", symbol, exc_info=True)
        return {"symbol": symbol, "analysis": None, "error": "FETCH_FAILED"}


class PaperTradingBot:
    def __init__(self, store: BotStore | None = None) -> None:
        self._store_obj = store
        self._running = False
        self._task: asyncio.Task[None] | None = None
        self._stop_event: asyncio.Event | None = None
        self._run_id: int | None = None
        self._started_at: str | None = None
        self._saved_universe_size = 0
        self._pool: ThreadPoolExecutor | None = None
        self._reset_run_state()

    @property
    def _store(self) -> BotStore:
        if self._store_obj is None:
            self._store_obj = BotStore()
        return self._store_obj

    def _reset_run_state(self) -> None:
        self._config: dict[str, Any] = {}
        self._blocked_symbols: set[str] = set()
        self._daily_order_date: str | None = None
        self._daily_order_count = 0
        self._interval_seconds = 10
        self._max_positions = 0
        self._starting_cash = Decimal("0")
        self._cash = Decimal("0")
        self._realized_pnl = Decimal("0")
        self._blocked_symbols: set[str] = set()
        self._daily_order_date: str | None = None
        self._daily_order_count = 0
        self._positions: dict[str, dict[str, Any]] = {}
        self._universe: list[tuple[str, str]] = []
        self._states: dict[str, dict[str, Any]] = {}
        self._regime: dict[str, dict[str, Any]] = {}
        self._candidates: dict[str, dict[str, Any]] = {}
        self._acted: dict[str, str] = {}
        self._cursor = 0
        self._pass = 1
        self._pass_buys = 0
        self._pass_sells = 0
        self._current_batch: list[str] = []
        self._kinds: dict[str, str] = {}
        self._batch_size = MIN_BATCH
        self._target_batch = MIN_BATCH
        self._pass_started = 0.0
        self._last_pass_seconds: float | None = None
        self._last_summary = 0.0
        self._last_error: str | None = None
        self._checks = 0
        self._checking = False
        self._last_checked_at: str | None = None
        self._next_check_at: str | None = None
        self._last_equity_mark = 0.0
        self._peak_equity = 0.0
        self._max_drawdown = 0.0

    # ---- persistence -------------------------------------------------------------------------

    def _state_dict(self) -> dict[str, Any]:
        return {
            "cash": str(self._cash),
            "realizedPnl": str(self._realized_pnl),
            "cursor": self._cursor,
            "pass": self._pass,
            "checks": self._checks,
            "universeSize": len(self._universe),
            "regime": self._regime,
            "acted": self._acted,
            "positions": {
                symbol: {
                    "assetType": position["assetType"],
                    "quantity": str(position["quantity"]),
                    "entry": str(position["entry"]),
                    "price": str(position["price"]),
                    "stop": str(position["stop"]),
                    "costBasis": str(position["costBasis"]),
                    "entryDate": position["entryDate"],
                    "reason": position["reason"],
                }
                for symbol, position in self._positions.items()
            },
        }

    def _load_state(self, state: dict[str, Any]) -> None:
        self._cash = Decimal(str(state.get("cash", self._starting_cash)))
        self._realized_pnl = Decimal(str(state.get("realizedPnl", "0")))
        self._cursor = int(state.get("cursor", 0))
        self._pass = int(state.get("pass", 1))
        self._checks = int(state.get("checks", 0))
        self._saved_universe_size = int(state.get("universeSize", 0))
        self._regime = state.get("regime", {})
        self._acted = state.get("acted", {})
        self._positions = {
            symbol: {
                "assetType": position["assetType"],
                "quantity": Decimal(str(position["quantity"])),
                "entry": Decimal(str(position["entry"])),
                "price": Decimal(str(position["price"])),
                "stop": Decimal(str(position["stop"])),
                "costBasis": Decimal(str(position["costBasis"])),
                "entryDate": position["entryDate"],
                "reason": position["reason"],
            }
            for symbol, position in state.get("positions", {}).items()
        }

    def _save_state(self, status: str | None = None) -> None:
        if self._run_id is None:
            return
        try:
            self._store.save_state(self._run_id, self._state_dict(), _now(), status)
        except Exception:
            logger.exception("Could not save the paper bot state")
            self._last_error = "The bot state could not be saved to disk; check the backend log"

    def _log(self, level: str, message: str) -> None:
        if self._run_id is None:
            return
        try:
            self._store.add_event(self._run_id, _now(), level, message)
        except Exception:
            logger.exception("Could not save a paper bot event")

    def _commit_trade(self, trade: dict[str, Any]) -> None:
        try:
            self._store.record_trade(self._run_id, trade, self._state_dict(), _now())
            today = datetime.now(timezone.utc).date().isoformat()
            if self._daily_order_date == today:
                self._daily_order_count += 1
        except Exception:
            logger.exception("Could not save a paper bot trade")
            self._last_error = "A trade could not be saved to disk; check the backend log"
        self._record_equity(force=True)

    def _orders_today(self) -> int:
        today = datetime.now(timezone.utc).date().isoformat()
        if self._daily_order_date != today:
            self._daily_order_date = today
            self._daily_order_count = self._store.trade_count_on_utc_day(self._run_id, today) if self._run_id else 0
        return self._daily_order_count

    def _record_equity(self, force: bool = False) -> None:
        """Save an equity snapshot for the chart and drawdown; throttled unless forced."""
        if self._run_id is None:
            return
        mark = time.monotonic()
        if not force and mark - self._last_equity_mark < EQUITY_INTERVAL_SECONDS:
            return
        self._last_equity_mark = mark
        equity = float(self._equity())
        self._peak_equity = max(self._peak_equity, equity)
        if self._peak_equity > 0:
            self._max_drawdown = min(self._max_drawdown, equity / self._peak_equity - 1)
        try:
            self._store.add_equity(self._run_id, _now(), equity, float(self._cash))
        except Exception:
            logger.exception("Could not save an equity snapshot")

    # ---- lifecycle ---------------------------------------------------------------------------

    def start(
        self,
        starting_cash: Decimal,
        max_positions: int,
        interval_seconds: int,
        include_stocks: bool,
        include_crypto: bool,
        blocked_symbols: set[str] | None = None,
    ) -> None:
        if self._running:
            raise RuntimeError("The paper trading bot is already running")
        if not (include_stocks or include_crypto):
            raise ValueError("Select at least one market to scan")

        self._reset_run_state()
        self._blocked_symbols = normalize_blocked_symbols(blocked_symbols or set())
        self._config = {
            "includeStocks": include_stocks,
            "includeCrypto": include_crypto,
            "maxPositions": max_positions,
            "intervalSeconds": interval_seconds,
            "startingCash": str(starting_cash),
            "blockedSymbols": sorted(self._blocked_symbols),
        }
        self._interval_seconds = interval_seconds
        self._max_positions = max_positions
        self._starting_cash = starting_cash
        self._cash = starting_cash
        self._saved_universe_size = 0
        self._started_at = _now()
        self._run_id = self._store.create_run(self._config, self._state_dict(), self._started_at)
        self._running = True
        self._record_equity(force=True)
        self._log(
            "info",
            f"Started run #{self._run_id} with {_money(starting_cash)} of paper cash, up to {max_positions} positions, "
            f"one batch every {interval_seconds} s. Strategy: {strategy.STRATEGY_NAME}.",
        )
        self._launch()

    def stop(self) -> None:
        if self._running:
            self._running = False
            self._next_check_at = None
            self._log("info", "Stopped. Open simulated positions are kept and saved.")
            self._record_equity(force=True)
            self._save_state(status="stopped")
        if self._stop_event:
            self._stop_event.set()

    def restore(self) -> None:
        """Load the saved account at app start and resume the run if it was still running."""
        try:
            run = self._store.latest_run()
        except Exception:
            logger.exception("Could not read the saved paper bot history")
            return
        if run is None:
            return

        self._reset_run_state()
        self._run_id = run["id"]
        self._started_at = run["startedAt"]
        self._config = run["config"]
        self._interval_seconds = int(self._config.get("intervalSeconds", 10))
        self._max_positions = int(self._config.get("maxPositions", 6))
        self._starting_cash = Decimal(str(self._config.get("startingCash", "0")))
        self._blocked_symbols = normalize_blocked_symbols(set(self._config.get("blockedSymbols", [])))
        self._load_state(run["state"])
        try:
            self._peak_equity, self._max_drawdown = self._store.equity_extremes(self._run_id)
        except Exception:
            logger.exception("Could not read the saved equity history")
        if run["status"] == "running":
            self._running = True
            self._log(
                "info",
                f"Resumed run #{self._run_id} after an application restart: restored {_money(self._cash)} cash, "
                f"{len(self._positions)} open position(s) and the full trade history.",
            )
            self._launch()

    def list_trades(self, limit: int, run_id: int | None = None) -> list[dict[str, Any]]:
        return self._store.list_trades(limit, run_id)

    def trades_page(
        self, limit: int, offset: int, run_id: int | None, side: str | None, asset_type: str | None, symbol: str | None
    ) -> dict[str, Any]:
        return {
            "items": self._store.list_trades(limit, run_id, side, asset_type, symbol, offset),
            "total": self._store.count_trades(run_id, side, asset_type, symbol),
        }

    def list_events(self, limit: int = MAX_EVENTS) -> list[dict[str, str]]:
        return self._store.list_events(self._run_id, limit) if self._run_id is not None else []

    def equity_series(self, run_id: int | None = None) -> list[dict[str, Any]]:
        target = run_id if run_id is not None else self._run_id
        return self._store.equity_series(target) if target is not None else []

    def list_runs(self) -> list[dict[str, Any]]:
        return self._store.list_runs()

    async def shutdown(self) -> None:
        """Stop the loop without marking the run stopped, so the next start resumes it."""
        task = self._task
        if task and not task.done():
            task.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await task
        self._save_state()

    def _launch(self) -> None:
        self._stop_event = asyncio.Event()
        self._task = asyncio.create_task(
            self._run(bool(self._config.get("includeStocks", True)), bool(self._config.get("includeCrypto", True)))
        )

    # ---- status ------------------------------------------------------------------------------

    def _equity(self) -> Decimal:
        return self._cash + sum((p["quantity"] * p["price"] for p in self._positions.values()), Decimal("0"))

    def status(self) -> dict[str, Any]:
        market_value = sum((p["quantity"] * p["price"] for p in self._positions.values()), Decimal("0"))
        equity = self._cash + market_value
        today = datetime.now(timezone.utc).date()
        positions = []
        unrealized = Decimal("0")
        for symbol, position in sorted(self._positions.items()):
            value = position["quantity"] * position["price"]
            pnl = value - position["costBasis"]
            unrealized += pnl
            try:
                days_held = (today - datetime.strptime(position["entryDate"], "%Y-%m-%d").date()).days
            except ValueError:
                days_held = None
            positions.append({
                "symbol": symbol,
                "assetType": position["assetType"],
                "quantity": float(position["quantity"]),
                "averageEntryPrice": float(position["entry"]),
                "lastPrice": float(position["price"]),
                "stopPrice": float(position["stop"]),
                "marketValue": float(value),
                "unrealizedPnl": float(pnl),
                "unrealizedPct": float(pnl / position["costBasis"]) if position["costBasis"] else None,
                "allocationPct": float(value / equity) if equity > 0 else None,
                "stopDistancePct": float((position["price"] - position["stop"]) / position["price"]) if position["price"] > 0 else None,
                "daysHeld": days_held,
                "entryDate": position["entryDate"],
                "reason": position["reason"],
            })

        stats: dict[str, Any] = {}
        run_count = 0
        read_error = None
        try:
            run_count = self._store.run_count()
            if self._run_id is not None:
                stats = self._store.closed_trade_stats(self._run_id)
        except Exception:
            logger.exception("Could not read the saved paper bot history")
            read_error = "The saved trade history could not be read from disk; check the backend log"

        readable = [state for state in self._states.values() if state["status"] == "OK"]
        return {
            "running": self._running,
            "mode": "PAPER",
            "stockMarketOpen": us_stock_market_open(datetime.now(timezone.utc))[0],
            "runId": self._run_id,
            "runCount": run_count,
            "persistence": {"path": str(self._store.path), "saved": True},
            "strategyInfo": {"name": strategy.STRATEGY_NAME, "rules": strategy.STRATEGY_RULES},
            "riskPolicy": {
                "maxOrderPct": MAX_ORDER_PCT,
                "maxPositionPct": MAX_POSITION_PCT,
                "cashBufferPct": CASH_BUFFER_PCT,
                "maxOrdersPerDay": MAX_ORDERS_PER_UTC_DAY,
                "minOrderUsd": MIN_ORDER_USD,
                "blockedSymbols": sorted(self._blocked_symbols),
            },
            "checking": self._checking,
            "checks": self._checks,
            "startedAt": self._started_at,
            "lastCheckedAt": self._last_checked_at,
            "nextCheckAt": self._next_check_at,
            "intervalSeconds": self._interval_seconds,
            "maxPositions": self._max_positions,
            "startingCash": float(self._starting_cash),
            "cash": float(self._cash),
            "equity": float(equity),
            "returnPct": float(equity / self._starting_cash - 1) if self._starting_cash > 0 else None,
            "realizedPnl": float(self._realized_pnl),
            "unrealizedPnl": float(unrealized),
            "exposurePct": float(market_value / equity) if equity > 0 else None,
            "peakEquity": self._peak_equity,
            "maxDrawdownPct": self._max_drawdown,
            "stats": stats,
            "regime": self._regime,
            "universe": {
                "total": len(self._universe),
                "stocks": sum(1 for _, kind in self._universe if kind == "STOCK"),
                "crypto": sum(1 for _, kind in self._universe if kind == "CRYPTO"),
                "pass": self._pass,
                "scannedThisPass": min(self._cursor, len(self._universe)),
                "batchSize": self._batch_size,
                "lastPassSeconds": self._last_pass_seconds,
                "currentBatch": self._current_batch,
                "uptrend": sum(1 for state in readable if state["trend"] == "UPTREND"),
                "downtrend": sum(1 for state in readable if state["trend"] == "DOWNTREND"),
                "unavailable": sum(1 for state in self._states.values() if state["status"] != "OK"),
            },
            "positions": positions,
            "lastError": read_error or self._last_error,
        }

    # ---- scan loop ---------------------------------------------------------------------------

    async def _run(self, include_stocks: bool, include_crypto: bool) -> None:
        stop_event = self._stop_event
        run_id = self._run_id
        if stop_event is None:
            return

        def active() -> bool:
            # A newer start() replaces the stop event and run id, which retires this loop.
            return self._running and self._stop_event is stop_event and self._run_id == run_id

        if not await self._prepare_universe(include_stocks, include_crypto, active):
            return

        while active():
            self._checking = True
            self._next_check_at = None
            try:
                batch = self._next_batch()
                results = await asyncio.to_thread(self._scan_batch, batch)
                if not active():
                    break
                for result in results:
                    self._process_result(result)
                self._adapt_batch(results)
                if self._pass_ready():
                    refresh = self._symbols_to_refresh()
                    if refresh:
                        fresh = await asyncio.to_thread(self._scan_batch, refresh)
                        if not active():
                            break
                        for result in fresh:
                            self._process_result(result)
                self._finish_pass_if_complete()
                self._save_state()
                self._record_equity()
            except Exception:
                logger.exception("Paper trading scan failed")
                self._last_error = "A scan could not be completed; no order was placed for that batch"
                self._log("warn", self._last_error)
            finally:
                if active():
                    self._checking = False
                    self._checks += 1
                    self._last_checked_at = _now()

            if not active():
                break
            self._next_check_at = (datetime.now(timezone.utc) + timedelta(seconds=self._interval_seconds)).isoformat()
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=self._interval_seconds)
            except asyncio.TimeoutError:
                continue
            break

    async def _prepare_universe(self, include_stocks: bool, include_crypto: bool, active: Any) -> bool:
        stocks: list[str] = []
        if include_stocks:
            self._log("info", "Loading the S&P 500 constituent list...")
            try:
                stocks = await asyncio.to_thread(load_sp500_symbols)
            except Exception:
                logger.exception("Could not load the S&P 500 constituent list")
                self._log("warn", "Could not load the S&P 500 list; continuing without stocks.")
        if not active():
            return False

        universe = build_universe(stocks, include_stocks and bool(stocks), include_crypto)
        if not universe:
            self._last_error = "No symbols to scan; the bot stopped"
            self._log("warn", self._last_error)
            self.stop()
            return False

        self._set_universe(universe)
        if self._saved_universe_size != len(universe) or self._cursor >= len(universe):
            self._cursor = 0
        self._target_batch = self._batch_size = target_batch_size(len(universe), self._interval_seconds)
        ticks = -(-len(universe) // self._batch_size)
        self._log(
            "info",
            f"Universe ready: {sum(1 for _, kind in universe if kind == 'STOCK')} stocks and "
            f"{sum(1 for _, kind in universe if kind == 'CRYPTO')} crypto pairs. Each tick reads up to {self._batch_size} "
            f"symbols plus every open position, so a full pass takes about {ticks * self._interval_seconds}s.",
        )
        return True

    def _set_universe(self, universe: list[tuple[str, str]]) -> None:
        self._universe = universe
        self._kinds = dict(universe)

    def _next_batch(self) -> list[str]:
        self._finish_pass_if_complete()
        if self._cursor == 0:
            self._pass_started = time.monotonic()
        market_open = us_stock_market_open(datetime.now(timezone.utc))[0]
        benchmark = REGIME_SYMBOLS["STOCK"]
        rotation: list[str] = []
        while self._cursor < len(self._universe) and len(rotation) < self._batch_size:
            symbol, kind = self._universe[self._cursor]
            self._cursor += 1
            # Stock orders cannot fill while the US market is closed, so only the market-filter benchmark is read then.
            if kind == "STOCK" and not market_open and symbol != benchmark:
                continue
            rotation.append(symbol)
        # Open positions are re-read on every tick so a stop is never more than one tick late.
        watched = [symbol for symbol, position in self._positions.items() if position["assetType"] != "STOCK" or market_open]
        seen = set(watched)
        batch = watched + [symbol for symbol in rotation if symbol not in seen]
        self._current_batch = batch
        return batch

    def _scan_batch(self, batch: list[str]) -> list[dict[str, Any]]:
        if not batch:
            return []
        if self._pool is None:
            self._pool = ThreadPoolExecutor(max_workers=MAX_WORKERS, thread_name_prefix="paper-bot-scan")
        return list(self._pool.map(_scan_symbol, batch))

    def _adapt_batch(self, results: list[dict[str, Any]]) -> None:
        """Halve the batch when many reads fail (likely rate limiting) and grow it back once reads succeed."""
        if len(results) < MIN_BATCH:
            return
        failed = sum(1 for result in results if result["error"] in ("FETCH_FAILED", "SOURCE_NOT_VERIFIED"))
        if failed / len(results) >= FAILURE_BACKOFF_RATIO:
            smaller = max(MIN_BATCH, self._batch_size // 2)
            if smaller < self._batch_size:
                self._batch_size = smaller
                self._log("warn", f"{failed} of {len(results)} market reads failed, so the provider may be rate limiting. Reading {smaller} symbols per tick until it recovers.")
        elif self._batch_size < self._target_batch:
            self._batch_size = min(self._target_batch, self._batch_size + max(1, self._target_batch // 10))

    def _pass_ready(self) -> bool:
        return bool(self._universe) and self._cursor >= len(self._universe)

    def _symbols_to_refresh(self) -> list[str]:
        """The best candidates and the market-filter benchmarks, re-read just before buying so no entry uses an old price."""
        ranked = sorted(self._candidates.values(), key=lambda item: item["momentum"], reverse=True)[:REFRESH_CANDIDATES]
        if not ranked:
            return []
        benchmarks = [symbol for symbol in REGIME_SYMBOLS.values() if symbol in self._kinds]
        return list(dict.fromkeys(benchmarks + [item["symbol"] for item in ranked]))

    def _asset_type(self, symbol: str) -> str:
        return self._kinds.get(symbol, "STOCK")

    def _finish_pass_if_complete(self) -> None:
        if not self._pass_ready():
            return
        self._execute_entries()
        self._last_pass_seconds = time.monotonic() - self._pass_started if self._pass_started else None
        if self._pass_buys or self._pass_sells or time.monotonic() - self._last_summary >= PASS_LOG_EVERY_SECONDS:
            self._last_summary = time.monotonic()
            readable = [state for state in self._states.values() if state["status"] == "OK"]
            equity = self._equity()
            change = equity / self._starting_cash - 1 if self._starting_cash > 0 else Decimal("0")
            took = f" in {self._last_pass_seconds:.0f}s" if self._last_pass_seconds is not None else ""
            self._log(
                "info",
                f"Pass {self._pass} complete{took}: {len(readable)} symbols read, {len(self._states) - len(readable)} unavailable, "
                f"{self._pass_buys} bought, {self._pass_sells} sold, {len(self._positions)} open; "
                f"equity {_money(equity)} ({change:+.1%} vs start).",
            )
        self._pass += 1
        self._cursor = 0
        self._pass_buys = 0
        self._pass_sells = 0
        self._candidates = {}
        self._save_state()
        self._record_equity()

    # ---- strategy ----------------------------------------------------------------------------

    def _process_result(self, result: dict[str, Any]) -> None:
        symbol = result["symbol"]
        analysis = result["analysis"]
        if analysis is None:
            self._states[symbol] = {"status": "UNAVAILABLE", "reason": result["error"]}
            return

        price = Decimal(str(analysis["close"]))
        self._states[symbol] = {"status": "OK", "trend": "UPTREND" if strategy.regime_is_on(analysis) else "DOWNTREND"}
        kind = self._asset_type(symbol)
        if symbol == REGIME_SYMBOLS.get(kind):
            self._update_regime(kind, symbol, analysis)

        position = self._positions.get(symbol)
        if position is not None:
            position["price"] = price
            if not self._can_trade(kind, analysis["date"]):
                return
            reason = strategy.exit_reason(analysis, float(position["entry"]), float(position["stop"]))
            if reason:
                self._close_position(symbol, position, price, analysis["date"], reason)
            return

        if self._acted.get(symbol) == analysis["date"] or not self._can_trade(kind, analysis["date"]):
            self._candidates.pop(symbol, None)
            return
        regime = self._regime.get(kind)
        if not regime or not regime["on"]:
            self._candidates.pop(symbol, None)
            return
        label = f"market filter on ({regime['symbol']} ${regime['close']:,.2f} is above its 200-day average ${regime['sma200']:,.2f})"
        reason = strategy.entry_reason(analysis, label)
        if reason:
            self._candidates[symbol] = {
                "symbol": symbol,
                "kind": kind,
                "price": price,
                "atr": analysis["atr"],
                "momentum": analysis["momentum"],
                "date": analysis["date"],
                "reason": reason,
            }
        else:
            self._candidates.pop(symbol, None)

    def _can_trade(self, kind: str, bar_date: str) -> bool:
        """Crypto trades around the clock; stocks only fill while today's session is open, never at a stale close."""
        if kind != "STOCK":
            return True
        is_open, eastern_date = us_stock_market_open(datetime.now(timezone.utc))
        return is_open and bar_date == eastern_date

    def _update_regime(self, kind: str, symbol: str, analysis: dict[str, Any]) -> None:
        on = strategy.regime_is_on(analysis)
        previous = self._regime.get(kind)
        self._regime[kind] = {"symbol": symbol, "on": on, "close": analysis["close"], "sma200": analysis["sma200"]}
        if previous is not None and previous["on"] != on:
            self._log(
                "info",
                f"Market filter for {kind.lower()} turned {'ON' if on else 'OFF'}: {symbol} ${analysis['close']:,.2f} vs "
                f"200-day average ${analysis['sma200']:,.2f}. New {kind.lower()} entries are {'allowed' if on else 'paused'}.",
            )

    def _execute_entries(self) -> None:
        ranked = sorted(self._candidates.values(), key=lambda item: item["momentum"], reverse=True)
        if not ranked:
            return
        self._log(
            "info",
            "Breakout candidates this pass, strongest 6-month momentum first: "
            + ", ".join(f"{item['symbol']} {item['momentum']:+.0%}" for item in ranked[:8])
            + (f" and {len(ranked) - 8} more" if len(ranked) > 8 else "")
            + ".",
        )
        for rank, candidate in enumerate(ranked, 1):
            if not self._can_trade(candidate["kind"], candidate["date"]):
                self._log("info", f"{candidate['symbol']} skipped: the US market closed before the pass finished. Stock entries resume at the next open.")
                continue
            regime = self._regime.get(candidate["kind"])
            if regime and regime["on"]:
                decision = self._open_position(candidate, rank, len(ranked))
                terminal_limits = {"daily_order_limit", "position_count", "cash_buffer"}
                if decision and terminal_limits.intersection(decision["blockedChecks"]):
                    remaining = len(ranked) - rank
                    if remaining:
                        limits = ", ".join(sorted(terminal_limits.intersection(decision["blockedChecks"])))
                        self._log("info", f"{remaining} lower-ranked buy(s) skipped after risk gate blocked on {limits}.")
                    break

    def _open_position(self, candidate: dict[str, Any], rank: int, total: int) -> dict[str, Any] | None:
        symbol = candidate["symbol"]
        price: Decimal = candidate["price"]
        equity = self._equity()
        cash_floor = self._starting_cash * Decimal(str(CASH_BUFFER_PCT))
        spendable_cash = max(self._cash - cash_floor, Decimal("0"))
        size = strategy.position_size(float(equity), float(spendable_cash), float(price), candidate["atr"])
        quantity = Decimal(str(size["quantity"])).quantize(UNIT, rounding=ROUND_DOWN)
        gross = quantity * price
        decision = check_buy(
            symbol=symbol,
            asset_type=candidate["kind"],
            quantity=float(quantity),
            price=float(price),
            equity=float(equity),
            cash=float(self._cash),
            starting_cash=float(self._starting_cash),
            open_symbols=set(self._positions),
            open_positions=len(self._positions),
            max_positions=self._max_positions,
            orders_today=self._orders_today(),
            blocked_symbols=self._blocked_symbols,
        )
        if decision["status"] != "PASS":
            decision["blockedChecks"] = [check["name"] for check in decision["checks"] if check["status"] == "BLOCK"]
            self._log("warn", f"BLOCK BUY {symbol}: {decision['reason']}")
            return decision
        fee = gross * FEE_RATE
        cost = gross + fee
        stop = Decimal(str(strategy.initial_stop(float(price), candidate["atr"]))).quantize(UNIT)
        reason = (
            f"BUY {symbol}: {candidate['reason']} Ranked #{rank} of {total} breakout candidates this pass. "
            f"Risk budget {strategy.RISK_PCT:.1%} of equity ({_money(Decimal(str(size['riskDollars'])))}) with the stop at "
            f"{_money(stop)} ({strategy.STOP_ATR:g} ATR below entry); size limited by {size['limitedBy']}: "
            f"{quantity} units = {_money(gross)} ({gross / equity:.0%} of equity) plus {_money(fee)} fee. "
            "Risk gate PASS: "
            + "; ".join(f"{check['name']} — {check['detail']}" for check in decision["checks"])
            + "."
        )
        self._cash -= cost
        self._positions[symbol] = {
            "assetType": candidate["kind"],
            "quantity": quantity,
            "entry": price,
            "price": price,
            "stop": stop,
            "costBasis": cost,
            "entryDate": candidate["date"],
            "reason": reason,
        }
        self._pass_buys += 1
        self._commit_trade(self._trade_record(symbol, candidate["kind"], "BUY", quantity, price, fee, None, reason, candidate["date"]))
        self._log("trade", reason)
        return decision

    def _close_position(self, symbol: str, position: dict[str, Any], price: Decimal, date: str, why: str) -> None:
        quantity = position["quantity"]
        decision = check_sell(symbol=symbol, asset_type=position["assetType"], quantity=float(quantity), held_quantity=float(position["quantity"]), price=float(price))
        if decision["status"] != "PASS":
            self._log("warn", f"BLOCK SELL {symbol}: {decision['reason']}")
            return
        gross = quantity * price
        fee = gross * FEE_RATE
        proceeds = gross - fee
        realized = proceeds - position["costBasis"]
        reason = (
            f"SELL {symbol}: {why} Sold {quantity} at {_money(price)} (bought at {_money(position['entry'])} on "
            f"{position['entryDate']}); result {_money(realized)} ({realized / position['costBasis']:+.1%}) after {_money(fee)} fee. "
            "Risk gate PASS: risk-reducing close, quantity no greater than the held position; short selling is disabled."
        )
        self._cash += proceeds
        self._realized_pnl += realized
        del self._positions[symbol]
        self._acted[symbol] = date
        self._pass_sells += 1
        self._commit_trade(self._trade_record(symbol, position["assetType"], "SELL", quantity, price, fee, realized, reason, date))
        self._log("trade", reason)

    @staticmethod
    def _trade_record(
        symbol: str,
        asset_type: str,
        side: str,
        quantity: Decimal,
        price: Decimal,
        fee: Decimal,
        realized: Decimal | None,
        reason: str,
        signal_date: str,
    ) -> dict[str, Any]:
        return {
            "symbol": symbol,
            "assetType": asset_type,
            "side": side,
            "quantity": float(quantity),
            "price": float(price),
            "total": float(quantity * price),
            "fee": float(fee),
            "realizedPnl": float(realized) if realized is not None else None,
            "reason": reason,
            "signalDate": signal_date,
            "createdAt": _now(),
        }


paper_trading_bot = PaperTradingBot()
