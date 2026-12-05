"""Checkout calculation v2 (VND) with ``eligible`` discount base.

Implements Bài 3 of A05 by extending v1 rules while preserving v1 behavior when
``eligible == subtotal``:
- Reads a JSON array of order items from a file path or stdin (also accepts ``-``).
- Validates ``subtotal`` and ``shipping`` as exact integers in ``[0, 1_000_000_000]``.
- Validates ``eligible`` as an exact integer in ``[0, subtotal]`` (rejects
  booleans, strings, null, floats/decimals, and values outside ``[0, subtotal]``).
- Does not validate ``id``; preserves ``id`` (or ``None`` if absent) for every item.
- Applies automatic discount of 8% floored (capped at 90,000 VND) based on
  ``eligible > 500,000`` (never applied to shipping).
- Evaluates free shipping (``subtotal >= 1,050,000``) and ``total`` using full
  ``subtotal``: ``total = subtotal - automatic_discount - voucher_discount + shipping``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Sequence

MIN_AMOUNT: int = 0
MAX_AMOUNT: int = 1_000_000_000

DISCOUNT_THRESHOLD: int = 500_000
DISCOUNT_RATE_PERCENT: int = 8
MAX_AUTOMATIC_DISCOUNT: int = 90_000

FREE_SHIPPING_THRESHOLD: int = 1_050_000
VOUCHER_DISCOUNT: int = 0

ERROR_INVALID_INPUT: str = "INVALID_INPUT"


def is_valid_amount(value: Any) -> bool:
    """Return True if ``value`` is a strict integer in ``[0, 1_000_000_000]``.

    Uses ``type(value) is int`` rather than ``isinstance`` so Python ``bool``
    values (a subclass of ``int``) and JSON floats (including ``100.0`` or
    ``1e9``) are rejected as invalid.
    """
    return type(value) is int and MIN_AMOUNT <= value <= MAX_AMOUNT


def is_valid_eligible(value: Any, subtotal: int) -> bool:
    """Return True if ``value`` is a strict integer in ``[0, subtotal]``."""
    return type(value) is int and MIN_AMOUNT <= value <= subtotal


def calculate_automatic_discount(eligible: int) -> int:
    """Compute floored 8% automatic discount (max 90,000) when ``eligible > 500,000``."""
    if eligible <= DISCOUNT_THRESHOLD:
        return 0
    raw_discount = (eligible * DISCOUNT_RATE_PERCENT) // 100
    return min(raw_discount, MAX_AUTOMATIC_DISCOUNT)


def calculate_shipping(subtotal: int, shipping: int) -> int:
    """Return shipping fee after free-shipping check on full pre-discount ``subtotal``."""
    if subtotal >= FREE_SHIPPING_THRESHOLD:
        return 0
    return shipping


def process_order(item: Any) -> dict[str, Any]:
    """Process a single order object into a checkout v2 result or ``INVALID_INPUT`` error."""
    if not isinstance(item, dict):
        return {"id": None, "error": ERROR_INVALID_INPUT}

    # Specification does not mandate id validation; preserve it as-is (or None if missing).
    order_id = item.get("id", None)

    if "subtotal" not in item or "shipping" not in item or "eligible" not in item:
        return {"id": order_id, "error": ERROR_INVALID_INPUT}

    subtotal = item["subtotal"]
    shipping_input = item["shipping"]
    eligible = item["eligible"]

    # Validate subtotal and shipping before checking eligible <= subtotal.
    if not (is_valid_amount(subtotal) and is_valid_amount(shipping_input)):
        return {"id": order_id, "error": ERROR_INVALID_INPUT}
    if not is_valid_eligible(eligible, subtotal):
        return {"id": order_id, "error": ERROR_INVALID_INPUT}

    automatic_discount = calculate_automatic_discount(eligible)
    voucher_discount = VOUCHER_DISCOUNT
    final_shipping = calculate_shipping(subtotal, shipping_input)
    total = subtotal - automatic_discount - voucher_discount + final_shipping

    return {
        "id": order_id,
        "automatic_discount": automatic_discount,
        "voucher_discount": voucher_discount,
        "shipping": final_shipping,
        "total": total,
    }


def process_orders(items: Sequence[Any]) -> list[dict[str, Any]]:
    """Process all order entries in sequence; an invalid item never stops the array."""
    return [process_order(item) for item in items]


def load_input_array(source: str | None) -> list[Any]:
    """Load the top-level JSON array from a file path or ``stdin`` (when None or ``-``).

    Raises:
        FileNotFoundError: If ``source`` path does not exist.
        OSError: If ``source`` cannot be opened/read.
        json.JSONDecodeError: If input is malformed JSON.
        ValueError: If parsed root JSON value is not a list/array.
    """
    if source is None or source == "-":
        data = json.load(sys.stdin)
    else:
        with Path(source).open("r", encoding="utf-8") as handle:
            data = json.load(handle)

    if not isinstance(data, list):
        raise ValueError("Input JSON root must be an array")
    return data


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point reading JSON array from file or stdin and printing JSON to stdout."""
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) > 1:
        print(
            "Error: expected at most one argument (input JSON file path or '-').",
            file=sys.stderr,
        )
        return 1

    source = args[0] if args else None
    try:
        items = load_input_array(source)
    except (FileNotFoundError, OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"Error loading input JSON: {exc}", file=sys.stderr)
        return 1

    results = process_orders(items)
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
