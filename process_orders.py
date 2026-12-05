"""Order cleaning, VND revenue aggregation, and draft-report reconciliation.

Implements Bài 1 of A05:
- Reads orders sequentially from CSV (header is row 1).
- Keeps only the first occurrence of each ``order_id``.
- Excludes invalid rows with exact priority order:
  ``DUPLICATE`` > ``STATUS`` > ``MISSING_AMOUNT`` > ``NEGATIVE_AMOUNT`` > ``CURRENCY``.
- Preserves zero-amount completed orders (``amount == 0``).
- Converts USD to VND using exact integer arithmetic (``1 USD = 24,500 VND``).
- Exports ``clean.csv``, ``excluded.csv``, and ``summary.json``.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

USD_TO_VND_RATE: int = 24_500
VALID_STATUS: str = "COMPLETED"
SUPPORTED_CURRENCIES: dict[str, int] = {
    "VND": 1,
    "USD": USD_TO_VND_RATE,
}

REASON_DUPLICATE: str = "DUPLICATE"
REASON_STATUS: str = "STATUS"
REASON_MISSING_AMOUNT: str = "MISSING_AMOUNT"
REASON_NEGATIVE_AMOUNT: str = "NEGATIVE_AMOUNT"
REASON_CURRENCY: str = "CURRENCY"

ALLOWED_REASONS: tuple[str, ...] = (
    REASON_DUPLICATE,
    REASON_STATUS,
    REASON_MISSING_AMOUNT,
    REASON_NEGATIVE_AMOUNT,
    REASON_CURRENCY,
)

# Strict signed integer pattern: rejects decimals ("12.5"), letters ("abc"), and padding spaces.
STRICT_INT_PATTERN: re.Pattern[str] = re.compile(r"^-?\d+$")


@dataclass(frozen=True)
class CleanOrder:
    """Represents a validated order with revenue normalized to integer VND."""

    order_id: str
    customer_id: str
    revenue_vnd: int


@dataclass(frozen=True)
class ExcludedOrder:
    """Represents an excluded source row with its 1-based CSV line number and reason."""

    row: int
    order_id: str
    reason: str


@dataclass(frozen=True)
class ProcessingResult:
    """Aggregated result produced by validating and converting source order rows."""

    clean_orders: list[CleanOrder]
    excluded_orders: list[ExcludedOrder]
    valid_orders: int
    revenue_vnd: int
    revenue_by_customer: dict[str, int]


@dataclass(frozen=True)
class ReconciliationReport:
    """Step-by-step reconciliation from raw direct CSV sum to validated VND revenue."""

    raw_row_count: int
    raw_amount_sum: int
    clean_row_count: int
    clean_revenue_vnd: int
    excluded_counts: dict[str, int]
    usd_converted_count: int
    adjustments: dict[str, int]


def parse_strict_int(raw_amount: str, *, row_number: int, order_id: str) -> int:
    """Parse a non-empty amount string as an exact integer.

    Raises:
        ValueError: If ``raw_amount`` is not a strict integer string (e.g., float or text),
            because the specification defines no exclusion reason code for malformed numbers.
    """
    if not STRICT_INT_PATTERN.fullmatch(raw_amount):
        raise ValueError(
            f"Row {row_number} (order_id={order_id!r}): "
            f"invalid non-integer amount {raw_amount!r}"
        )
    return int(raw_amount)


def _classify_row(
    row_number: int,
    row: dict[str, str],
    seen_order_ids: set[str],
) -> CleanOrder | ExcludedOrder:
    """Validate and classify a single CSV row following exact rule priority."""
    order_id = row["order_id"]

    # Priority 1: Duplicate check must happen before registering or checking other fields.
    if order_id in seen_order_ids:
        return ExcludedOrder(row=row_number, order_id=order_id, reason=REASON_DUPLICATE)

    # Mark order_id as seen on first encounter even if this row fails a subsequent check
    # (e.g., row 12 O012 is MISSING_AMOUNT, so row 30 O012 is classified as DUPLICATE).
    seen_order_ids.add(order_id)

    # Priority 2: Only COMPLETED orders qualify for revenue.
    if row["status"] != VALID_STATUS:
        return ExcludedOrder(row=row_number, order_id=order_id, reason=REASON_STATUS)

    # Priority 3: Missing amount must not be imputed.
    raw_amount = row["amount"]
    if raw_amount == "":
        return ExcludedOrder(
            row=row_number,
            order_id=order_id,
            reason=REASON_MISSING_AMOUNT,
        )

    # Priority 4: Strict integer parsing and non-negative check (0 is valid and kept).
    amount = parse_strict_int(raw_amount, row_number=row_number, order_id=order_id)
    if amount < 0:
        return ExcludedOrder(
            row=row_number,
            order_id=order_id,
            reason=REASON_NEGATIVE_AMOUNT,
        )

    # Priority 5: Currency support check (VND and USD only) and exact integer conversion.
    currency = row["currency"]
    exchange_rate = SUPPORTED_CURRENCIES.get(currency)
    if exchange_rate is None:
        return ExcludedOrder(row=row_number, order_id=order_id, reason=REASON_CURRENCY)

    return CleanOrder(
        order_id=order_id,
        customer_id=row["customer_id"],
        revenue_vnd=amount * exchange_rate,
    )


def process_rows(rows: Iterable[tuple[int, dict[str, str]]]) -> ProcessingResult:
    """Process numbered CSV rows into validated orders, exclusions, and customer totals."""
    seen_order_ids: set[str] = set()
    clean_orders: list[CleanOrder] = []
    excluded_orders: list[ExcludedOrder] = []
    customer_totals: dict[str, int] = defaultdict(int)

    for row_number, row in rows:
        classified = _classify_row(row_number, row, seen_order_ids)
        if isinstance(classified, ExcludedOrder):
            excluded_orders.append(classified)
            continue

        clean_orders.append(classified)
        customer_totals[classified.customer_id] += classified.revenue_vnd

    # Sort customer IDs deterministically while including only customers with valid orders.
    sorted_customer_totals = {
        customer_id: customer_totals[customer_id]
        for customer_id in sorted(customer_totals)
    }
    total_revenue_vnd = sum(order.revenue_vnd for order in clean_orders)

    return ProcessingResult(
        clean_orders=clean_orders,
        excluded_orders=excluded_orders,
        valid_orders=len(clean_orders),
        revenue_vnd=total_revenue_vnd,
        revenue_by_customer=sorted_customer_totals,
    )


def load_csv_rows(input_path: Path) -> list[tuple[int, dict[str, str]]]:
    """Load CSV data rows paired with 1-based file line numbers (header is row 1)."""
    with input_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return list(enumerate(reader, start=2))


def write_clean_csv(path: Path, orders: Sequence[CleanOrder]) -> None:
    """Write validated orders to ``clean.csv``."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["order_id", "customer_id", "revenue_vnd"])
        for order in orders:
            writer.writerow([order.order_id, order.customer_id, order.revenue_vnd])


def write_excluded_csv(path: Path, orders: Sequence[ExcludedOrder]) -> None:
    """Write excluded rows with source row number and reason code to ``excluded.csv``."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["row", "order_id", "reason"])
        for order in orders:
            writer.writerow([order.row, order.order_id, order.reason])


def write_summary_json(path: Path, result: ProcessingResult) -> None:
    """Write summary metrics to ``summary.json``."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "valid_orders": result.valid_orders,
        "revenue_vnd": result.revenue_vnd,
        "revenue_by_customer": result.revenue_by_customer,
    }
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def build_reconciliation(
    rows: Sequence[tuple[int, dict[str, str]]],
    result: ProcessingResult,
) -> ReconciliationReport:
    """Build a reconciliation explaining the exact delta from raw sum to clean VND revenue."""
    excluded_by_row = {item.row: item for item in result.excluded_orders}
    excluded_counts: Counter[str] = Counter()
    adjustments: dict[str, int] = {reason: 0 for reason in ALLOWED_REASONS}
    adjustments["USD_CONVERSION"] = 0

    raw_amount_sum = 0
    usd_converted_count = 0

    for row_number, row in rows:
        raw_amount = row["amount"]
        numeric_amount = (
            parse_strict_int(raw_amount, row_number=row_number, order_id=row["order_id"])
            if raw_amount != ""
            else 0
        )
        raw_amount_sum += numeric_amount

        excluded = excluded_by_row.get(row_number)
        if excluded is not None:
            excluded_counts[excluded.reason] += 1
            # Removing an excluded row from the raw direct sum subtracts its raw amount.
            adjustments[excluded.reason] -= numeric_amount
            continue

        if row["currency"] == "USD":
            usd_converted_count += 1
            adjustments["USD_CONVERSION"] += numeric_amount * (USD_TO_VND_RATE - 1)

    return ReconciliationReport(
        raw_row_count=len(rows),
        raw_amount_sum=raw_amount_sum,
        clean_row_count=result.valid_orders,
        clean_revenue_vnd=result.revenue_vnd,
        excluded_counts={reason: excluded_counts[reason] for reason in ALLOWED_REASONS},
        usd_converted_count=usd_converted_count,
        adjustments=adjustments,
    )


def format_reconciliation(report: ReconciliationReport) -> str:
    """Format a human-readable reconciliation table matching draft vs. clean numbers."""
    reconciled_total = report.raw_amount_sum + sum(report.adjustments.values())
    lines = [
        "=== DOI CHIEU BAO CAO NHAP -> DU LIEU CHUAN ===",
        f"Tong so dong nguon        : {report.raw_row_count}",
        f"Tong cong truc tiep (raw) : {report.raw_amount_sum:,} VND",
        "Dieu chinh theo tung loai:",
        f"  - DUPLICATE ({report.excluded_counts[REASON_DUPLICATE]:2d} dong)       : {report.adjustments[REASON_DUPLICATE]:+,} VND",
        f"  - STATUS ({report.excluded_counts[REASON_STATUS]:2d} dong)          : {report.adjustments[REASON_STATUS]:+,} VND",
        f"  - MISSING_AMOUNT ({report.excluded_counts[REASON_MISSING_AMOUNT]:2d} dong)  : {report.adjustments[REASON_MISSING_AMOUNT]:+,} VND",
        f"  - NEGATIVE_AMOUNT ({report.excluded_counts[REASON_NEGATIVE_AMOUNT]:2d} dong) : {report.adjustments[REASON_NEGATIVE_AMOUNT]:+,} VND",
        f"  - CURRENCY ({report.excluded_counts[REASON_CURRENCY]:2d} dong)        : {report.adjustments[REASON_CURRENCY]:+,} VND",
        f"  - USD -> VND ({report.usd_converted_count:2d} don)      : {report.adjustments['USD_CONVERSION']:+,} VND",
        f"So don hop le             : {report.clean_row_count}",
        f"Tong doanh thu sau sua    : {report.clean_revenue_vnd:,} VND",
        f"Kiem tra cong don doi chieu: {reconciled_total:,} VND (khop={reconciled_total == report.clean_revenue_vnd})",
    ]
    return "\n".join(lines)


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser for Task 1 order processing."""
    parser = argparse.ArgumentParser(
        description="Clean orders.csv, write clean/excluded/summary files, and optionally reconcile.",
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("data/orders.csv"),
        help="Path to input orders CSV (default: data/orders.csv)",
    )
    parser.add_argument(
        "--clean",
        type=Path,
        default=Path("clean.csv"),
        help="Path to output clean CSV (default: clean.csv)",
    )
    parser.add_argument(
        "--excluded",
        type=Path,
        default=Path("excluded.csv"),
        help="Path to output excluded CSV (default: excluded.csv)",
    )
    parser.add_argument(
        "--summary",
        type=Path,
        default=Path("summary.json"),
        help="Path to output summary JSON (default: summary.json)",
    )
    parser.add_argument(
        "--reconcile",
        action="store_true",
        help="Print step-by-step reconciliation against the raw draft sum.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run order cleaning CLI and write output artifacts."""
    args = build_arg_parser().parse_args(argv)
    rows = load_csv_rows(args.input)
    result = process_rows(rows)

    write_clean_csv(args.clean, result.clean_orders)
    write_excluded_csv(args.excluded, result.excluded_orders)
    write_summary_json(args.summary, result)

    print(
        f"Processed {len(rows)} rows -> "
        f"clean={result.valid_orders}, "
        f"excluded={len(result.excluded_orders)}, "
        f"revenue_vnd={result.revenue_vnd}"
    )

    if args.reconcile:
        report = build_reconciliation(rows, result)
        print()
        print(format_reconciliation(report))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
