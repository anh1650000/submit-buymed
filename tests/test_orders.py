"""Automated unit tests and independent verification checks for Bài 1 (`process_orders.py`).

Run from inside ``submit/``:
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import csv
import json
import re
import unittest
from collections import defaultdict
from pathlib import Path

from process_orders import (
    ALLOWED_REASONS,
    REASON_CURRENCY,
    REASON_DUPLICATE,
    REASON_MISSING_AMOUNT,
    REASON_NEGATIVE_AMOUNT,
    REASON_STATUS,
    build_reconciliation,
    load_csv_rows,
    process_rows,
)

SUBMIT_DIR = Path(__file__).resolve().parent.parent
DATA_ORDERS_PATH = SUBMIT_DIR / "data" / "orders.csv"
DATA_REPORT_PATH = SUBMIT_DIR / "data" / "report.txt"
CLEAN_CSV_PATH = SUBMIT_DIR / "clean.csv"
EXCLUDED_CSV_PATH = SUBMIT_DIR / "excluded.csv"
SUMMARY_JSON_PATH = SUBMIT_DIR / "summary.json"


def _make_row(
    order_id: str,
    customer_id: str = "C01",
    status: str = "COMPLETED",
    amount: str = "100000",
    currency: str = "VND",
) -> dict[str, str]:
    """Create a synthetic CSV row dictionary for unit tests."""
    return {
        "order_id": order_id,
        "customer_id": customer_id,
        "status": status,
        "amount": amount,
        "currency": currency,
    }


class TestOrderRulesUnit(unittest.TestCase):
    """Unit tests verifying each business rule, boundary, and priority ordering."""

    def test_valid_vnd_usd_and_zero_amount_use_exact_int(self) -> None:
        rows = [
            (2, _make_row("O1", "C01", "COMPLETED", "150000", "VND")),
            (3, _make_row("O2", "C02", "COMPLETED", "25", "USD")),
            (4, _make_row("O3", "C01", "COMPLETED", "0", "VND")),
        ]
        result = process_rows(rows)

        self.assertEqual(result.valid_orders, 3)
        self.assertEqual(result.excluded_orders, [])
        self.assertEqual(result.revenue_vnd, 150_000 + 25 * 24_500)
        self.assertIs(type(result.revenue_vnd), int)
        self.assertEqual(result.revenue_by_customer, {"C01": 150_000, "C02": 612_500})
        for order in result.clean_orders:
            self.assertIs(type(order.revenue_vnd), int)

    def test_duplicate_keeps_first_even_when_first_was_excluded(self) -> None:
        rows = [
            (2, _make_row("O1", "C01", "COMPLETED", "", "VND")),
            (3, _make_row("O1", "C01", "COMPLETED", "50000", "VND")),
            (4, _make_row("O2", "C02", "COMPLETED", "100000", "VND")),
            (5, _make_row("O2", "C02", "COMPLETED", "100000", "VND")),
        ]
        result = process_rows(rows)

        self.assertEqual([o.order_id for o in result.clean_orders], ["O2"])
        self.assertEqual(
            [(e.row, e.order_id, e.reason) for e in result.excluded_orders],
            [
                (2, "O1", REASON_MISSING_AMOUNT),
                (3, "O1", REASON_DUPLICATE),
                (5, "O2", REASON_DUPLICATE),
            ],
        )

    def test_each_exclusion_reason_individually(self) -> None:
        rows = [
            (2, _make_row("O_DUP", "C01", "COMPLETED", "100", "VND")),
            (3, _make_row("O_DUP", "C01", "COMPLETED", "100", "VND")),
            (4, _make_row("O_STAT", "C01", "PENDING", "100", "VND")),
            (5, _make_row("O_MISS", "C01", "COMPLETED", "", "VND")),
            (6, _make_row("O_NEG", "C01", "COMPLETED", "-1", "VND")),
            (7, _make_row("O_CURR", "C01", "COMPLETED", "100", "EUR")),
        ]
        result = process_rows(rows)

        self.assertEqual([o.order_id for o in result.clean_orders], ["O_DUP"])
        self.assertEqual(
            [(e.row, e.order_id, e.reason) for e in result.excluded_orders],
            [
                (3, "O_DUP", REASON_DUPLICATE),
                (4, "O_STAT", REASON_STATUS),
                (5, "O_MISS", REASON_MISSING_AMOUNT),
                (6, "O_NEG", REASON_NEGATIVE_AMOUNT),
                (7, "O_CURR", REASON_CURRENCY),
            ],
        )

    def test_exclusion_priority_order_on_multi_violation_rows(self) -> None:
        rows = [
            # First occurrence of O_MULTI_1 is valid so second triggers DUPLICATE over all others.
            (2, _make_row("O_MULTI_1", "C01", "COMPLETED", "100", "VND")),
            (3, _make_row("O_MULTI_1", "C01", "CANCELLED", "-50", "EUR")),
            # STATUS beats MISSING_AMOUNT, NEGATIVE_AMOUNT, and CURRENCY.
            (4, _make_row("O_MULTI_2", "C01", "REFUNDED", "", "EUR")),
            (5, _make_row("O_MULTI_3", "C01", "CANCELLED", "-10", "EUR")),
            # MISSING_AMOUNT beats CURRENCY (and skips int parsing).
            (6, _make_row("O_MULTI_4", "C01", "COMPLETED", "", "EUR")),
            # NEGATIVE_AMOUNT beats CURRENCY.
            (7, _make_row("O_MULTI_5", "C01", "COMPLETED", "-100", "EUR")),
        ]
        result = process_rows(rows)

        self.assertEqual(
            [(e.row, e.order_id, e.reason) for e in result.excluded_orders],
            [
                (3, "O_MULTI_1", REASON_DUPLICATE),
                (4, "O_MULTI_2", REASON_STATUS),
                (5, "O_MULTI_3", REASON_STATUS),
                (6, "O_MULTI_4", REASON_MISSING_AMOUNT),
                (7, "O_MULTI_5", REASON_NEGATIVE_AMOUNT),
            ],
        )

    def test_non_integer_amount_raises_value_error_with_context(self) -> None:
        for bad_amount in ("12.5", "abc"):
            with self.subTest(bad_amount=bad_amount):
                rows = [(9, _make_row("O_BAD", "C01", "COMPLETED", bad_amount, "VND"))]
                with self.assertRaises(ValueError) as ctx:
                    process_rows(rows)
                msg = str(ctx.exception)
                self.assertIn("9", msg)
                self.assertIn("O_BAD", msg)
                self.assertIn(bad_amount, msg)


class TestRealDatasetAndReconciliation(unittest.TestCase):
    """End-to-end checks on generated artifacts and independent reconciliation."""

    @classmethod
    def setUpClass(cls) -> None:
        with DATA_ORDERS_PATH.open("r", encoding="utf-8", newline="") as handle:
            cls.source_rows = list(enumerate(csv.DictReader(handle), start=2))

        with CLEAN_CSV_PATH.open("r", encoding="utf-8", newline="") as handle:
            cls.clean_rows = list(csv.DictReader(handle))

        with EXCLUDED_CSV_PATH.open("r", encoding="utf-8", newline="") as handle:
            cls.excluded_rows = list(csv.DictReader(handle))

        with SUMMARY_JSON_PATH.open("r", encoding="utf-8") as handle:
            cls.summary = json.load(handle)

    def test_partition_invariant_every_source_row_in_exactly_one_set(self) -> None:
        self.assertEqual(len(self.source_rows), 50)
        self.assertEqual(len(self.clean_rows), 20)
        self.assertEqual(len(self.excluded_rows), 30)
        self.assertEqual(
            len(self.clean_rows) + len(self.excluded_rows),
            len(self.source_rows),
        )

        excluded_row_nums = [int(r["row"]) for r in self.excluded_rows]
        self.assertEqual(len(excluded_row_nums), len(set(excluded_row_nums)))

        # First occurrence line numbers for every order_id appearing in clean.csv
        first_row_by_order: dict[str, int] = {}
        for row_num, row in self.source_rows:
            first_row_by_order.setdefault(row["order_id"], row_num)
        clean_row_nums = [first_row_by_order[r["order_id"]] for r in self.clean_rows]

        self.assertEqual(len(clean_row_nums), len(set(clean_row_nums)))
        self.assertTrue(set(clean_row_nums).isdisjoint(excluded_row_nums))
        self.assertEqual(
            set(clean_row_nums) | set(excluded_row_nums),
            {row_num for row_num, _ in self.source_rows},
        )

    def test_cross_file_consistency_clean_and_summary(self) -> None:
        self.assertEqual(self.summary["valid_orders"], len(self.clean_rows))

        clean_revenues = [int(r["revenue_vnd"]) for r in self.clean_rows]
        clean_total = sum(clean_revenues)
        self.assertEqual(self.summary["revenue_vnd"], clean_total)
        self.assertEqual(
            sum(self.summary["revenue_by_customer"].values()),
            self.summary["revenue_vnd"],
        )

        expected_by_customer: dict[str, int] = defaultdict(int)
        for row in self.clean_rows:
            expected_by_customer[row["customer_id"]] += int(row["revenue_vnd"])
        self.assertEqual(self.summary["revenue_by_customer"], dict(expected_by_customer))

        # O030 has amount=0 and must be included in clean.csv
        clean_by_id = {r["order_id"]: int(r["revenue_vnd"]) for r in self.clean_rows}
        self.assertIn("O030", clean_by_id)
        self.assertEqual(clean_by_id["O030"], 0)

    def test_excluded_rows_point_to_exact_source_lines_and_reasons(self) -> None:
        source_by_row = {row_num: row for row_num, row in self.source_rows}
        for item in self.excluded_rows:
            row_num = int(item["row"])
            self.assertIn(row_num, source_by_row)
            self.assertEqual(item["order_id"], source_by_row[row_num]["order_id"])
            self.assertIn(item["reason"], ALLOWED_REASONS)

    def test_independent_recalculation_matches_summary(self) -> None:
        seen_ids: set[str] = set()
        independent_total = 0
        independent_valid = 0

        for _, row in self.source_rows:
            oid = row["order_id"]
            if oid in seen_ids:
                continue
            seen_ids.add(oid)
            if row["status"] != "COMPLETED" or row["amount"] == "":
                continue
            amt = int(row["amount"])
            if amt < 0:
                continue
            if row["currency"] == "VND":
                independent_total += amt
                independent_valid += 1
            elif row["currency"] == "USD":
                independent_total += amt * 24_500
                independent_valid += 1

        self.assertEqual(independent_valid, self.summary["valid_orders"])
        self.assertEqual(independent_total, self.summary["revenue_vnd"])
        self.assertEqual(independent_total, 9_582_500)

    def test_reconciliation_from_draft_report_to_clean_revenue(self) -> None:
        report_text = DATA_REPORT_PATH.read_text(encoding="utf-8")
        match = re.search(r"doanh thu = ([\d,]+) VND", report_text)
        self.assertIsNotNone(match)
        draft_revenue = int(match.group(1).replace(",", ""))

        rows = load_csv_rows(DATA_ORDERS_PATH)
        result = process_rows(rows)
        reconciliation = build_reconciliation(rows, result)

        self.assertEqual(reconciliation.raw_amount_sum, draft_revenue)
        self.assertEqual(reconciliation.raw_amount_sum, 24_470_150)
        self.assertEqual(
            reconciliation.adjustments,
            {
                "DUPLICATE": -1_550_025,
                "STATUS": -13_950_000,
                "MISSING_AMOUNT": 0,
                "NEGATIVE_AMOUNT": 100,
                "CURRENCY": -200,
                "USD_CONVERSION": 612_475,
            },
        )
        self.assertEqual(
            reconciliation.raw_amount_sum + sum(reconciliation.adjustments.values()),
            self.summary["revenue_vnd"],
        )


if __name__ == "__main__":
    unittest.main()
