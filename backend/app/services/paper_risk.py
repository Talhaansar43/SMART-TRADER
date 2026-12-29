"""Deterministic pre-trade risk gate for the autonomous paper simulator."""

import math
import re
from typing import Any

from app.services.trend_strategy import FEE_RATE, MAX_POSITION_PCT

MAX_ORDER_PCT = 0.20
CASH_BUFFER_PCT = 0.05
MAX_ORDERS_PER_UTC_DAY = 12
MIN_ORDER_USD = 5.0


def normalize_blocked_symbols(symbols: set[str]) -> set[str]:
    normalized = {symbol.strip().upper() for symbol in symbols if isinstance(symbol, str) and symbol.strip()}
    invalid = sorted(symbol for symbol in normalized if not re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{0,11}", symbol))
    if invalid:
        raise ValueError(f"Invalid blocked symbol(s): {', '.join(invalid)}")
    return normalized


def check_buy(
    *,
    symbol: str,
    asset_type: str,
    quantity: float,
    price: float,
    equity: float,
    cash: float,
    starting_cash: float,
    open_symbols: set[str],
    open_positions: int,
    max_positions: int,
    orders_today: int,
    blocked_symbols: set[str],
) -> dict[str, Any]:
    """Return PASS/BLOCK with every check and an explicit reason; orders remain paper-only."""
    notional = quantity * price
    fee = notional * FEE_RATE
    blocks: list[str] = []
    checks: list[dict[str, str]] = []

    def record(name: str, passed: bool, pass_detail: str, block_detail: str) -> None:
        detail = pass_detail if passed else block_detail
        checks.append({"name": name, "status": "PASS" if passed else "BLOCK", "detail": detail})
        if not passed:
            blocks.append(detail)

    valid_numbers = all(math.isfinite(value) for value in (quantity, price, equity, cash, starting_cash))
    record("format", valid_numbers and quantity > 0 and price > 0, "Finite, positive quantity and price.", "Quantity, price and account values must be finite and positive.")
    record("asset", asset_type in {"STOCK", "CRYPTO"}, f"{asset_type} is an allowed asset type.", f"Asset type {asset_type!r} is not allowed; only stocks and crypto are supported.")
    record("blocked_symbol", symbol not in blocked_symbols, f"{symbol} is not blocked.", f"{symbol} is on the blocked-symbol list.")
    record("duplicate", symbol not in open_symbols, f"{symbol} is not already held.", f"{symbol} is already held; duplicate entries are blocked.")
    record("position_count", open_positions < max_positions, f"{open_positions} positions is below the {max_positions}-position limit.", f"The {max_positions}-position limit is already reached.")
    record("minimum_order", notional >= MIN_ORDER_USD, f"Order value {_money(notional)} meets the ${MIN_ORDER_USD:.2f} minimum.", f"Order value {_money(notional)} is below the ${MIN_ORDER_USD:.2f} minimum.")

    max_order_value = equity * MAX_ORDER_PCT
    record(
        "order_size",
        notional <= max_order_value + 1e-8,
        f"Order {_money(notional)} is within the {MAX_ORDER_PCT:.0%} maximum order size.",
        f"Order {_money(notional)} exceeds the {MAX_ORDER_PCT:.0%} maximum order size of {_money(max_order_value)}.",
    )
    max_position_value = equity * MAX_POSITION_PCT
    record(
        "position_size",
        notional <= max_position_value + 1e-8,
        f"Order {_money(notional)} is within the {MAX_POSITION_PCT:.0%} per-position cap.",
        f"Order {_money(notional)} exceeds the {MAX_POSITION_PCT:.0%} per-position cap of {_money(max_position_value)}.",
    )
    cash_floor = starting_cash * CASH_BUFFER_PCT
    record(
        "cash_buffer",
        cash - notional - fee >= cash_floor - 1e-8,
        f"Post-order cash {_money(cash - notional - fee)} preserves the {_CASH_BUFFER_PCT_TEXT} buffer ({_money(cash_floor)}).",
        f"Order would leave {_money(cash - notional - fee)} cash, below the protected {_CASH_BUFFER_PCT_TEXT} buffer ({_money(cash_floor)}).",
    )
    record(
        "daily_order_limit",
        orders_today < MAX_ORDERS_PER_UTC_DAY,
        f"Daily order count {orders_today} is below the {MAX_ORDERS_PER_UTC_DAY}-order limit.",
        f"The {MAX_ORDERS_PER_UTC_DAY}-order daily limit has been reached; no more buys today.",
    )

    passed = not blocks
    blocked_checks = [check["name"] for check in checks if check["status"] == "BLOCK"]
    return {
        "status": "PASS" if passed else "BLOCK",
        "checks": checks,
        "blockedChecks": blocked_checks,
        "reason": "All configured risk checks passed." if passed else " ".join(blocks),
        "notional": notional,
        "fee": fee,
        "cashFloor": cash_floor,
    }


def check_sell(*, symbol: str, asset_type: str, quantity: float, held_quantity: float, price: float) -> dict[str, Any]:
    """Risk-reducing closes bypass buy caps but cannot sell assets the bot does not hold."""
    valid = all(math.isfinite(value) for value in (quantity, held_quantity, price)) and quantity > 0 and price > 0
    checks = [
        {"name": "format", "status": "PASS" if valid else "BLOCK", "detail": "Finite, positive quantity and price." if valid else "Sell quantity and price must be finite and positive."},
        {"name": "asset", "status": "PASS" if asset_type in {"STOCK", "CRYPTO"} else "BLOCK", "detail": f"{asset_type} is an allowed asset type." if asset_type in {"STOCK", "CRYPTO"} else f"Asset type {asset_type!r} is not allowed."},
        {"name": "held_position", "status": "PASS" if valid and quantity <= held_quantity + 1e-8 else "BLOCK", "detail": f"SELL {symbol} reduces a held position without shorting." if valid and quantity <= held_quantity + 1e-8 else f"SELL {symbol} exceeds the held quantity; short selling is disabled."},
    ]
    blocks = [check["detail"] for check in checks if check["status"] == "BLOCK"]
    return {"status": "BLOCK" if blocks else "PASS", "checks": checks, "reason": " ".join(blocks) if blocks else "Risk-reducing close passed."}


def _money(value: float) -> str:
    return f"${value:,.2f}"


_CASH_BUFFER_PCT_TEXT = f"{CASH_BUFFER_PCT:.0%}"
