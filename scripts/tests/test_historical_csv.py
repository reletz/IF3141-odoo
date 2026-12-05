"""Validate the checked-in migration files without requiring an Odoo runtime."""

import csv
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[2]
FILES = ("f07_opening.csv", "f07_transactions.csv")
OPENING_BALANCE = Decimal("13965000")
OCTOBER_REVENUE = Decimal("5445000")


def read_rows(filename):
    with (ROOT / "docs/demo-data" / filename).open(newline="", encoding="utf-8") as source:
        return list(csv.DictReader(source))


class TestHistoricalCSV(unittest.TestCase):
    def test_200_rows_unique_external_ids_and_existing_relations(self):
        demo = ElementTree.parse(ROOT / "custom_addons/terminal_coffee_finance/demo/01_07_integration.xml")
        relations = {"terminal_coffee_finance." + record.attrib["id"] for record in demo.iter("record")}
        identifiers = set()
        for filename in FILES:
            rows = read_rows(filename)
            self.assertEqual(len(rows), 200, filename)
            for row in rows:
                self.assertNotIn(None, row, (filename, row))
                self.assertNotIn(None, row.values(), (filename, row))
                for field in ("id", "line_ids/id"):
                    identifier = row[field]
                    if field == "line_ids/id" or identifier:
                        self.assertTrue(identifier)
                        self.assertNotIn(identifier, identifiers, (filename, identifier))
                        identifiers.add(identifier)
                for field in ("journal_id/id", "tc_outlet_id/id", "line_ids/account_id/id"):
                    if row[field]:
                        self.assertIn(row[field], relations)

    def test_each_journal_is_balanced_and_dates_respect_cutoff(self):
        for filename in FILES:
            journals = []
            for row in read_rows(filename):
                if row["id"]:
                    value_date = date.fromisoformat(row["date"])
                    if filename == "f07_opening.csv":
                        self.assertEqual((value_date, row["tc_history_kind"]), (date(2026, 9, 30), "opening"))
                    else:
                        self.assertTrue(date(2026, 9, 30) < value_date <= date(2026, 10, 31))
                        self.assertEqual(row["tc_history_kind"], "transaction")
                    self.assertEqual(row["move_type"], "entry")
                    journals.append([Decimal(0), Decimal(0), 0])
                else:
                    self.assertTrue(journals, "Continuation row must follow a journal header")
                    self.assertTrue(all(not row[field] for field in (
                        "date", "ref", "move_type", "journal_id/id", "tc_outlet_id/id", "tc_history_kind")))
                debit, credit = Decimal(row["line_ids/debit"]), Decimal(row["line_ids/credit"])
                self.assertTrue(debit.is_finite() and credit.is_finite())
                self.assertTrue((debit > 0 and credit == 0) or (credit > 0 and debit == 0))
                journals[-1][0] += debit
                journals[-1][1] += credit
                journals[-1][2] += 1
            self.assertEqual(len(journals), 1 if filename == "f07_opening.csv" else 100)
            for debit, credit, line_count in journals:
                self.assertEqual(debit, credit)
                self.assertEqual(line_count, 200 if filename == "f07_opening.csv" else 2)

    def test_full_dataset_cash_and_revenue_totals(self):
        cash_id = "terminal_coffee_finance.demo_f07_cash"
        income_id = "terminal_coffee_finance.demo_f07_income"
        balances = []
        for filename in FILES:
            balances.append(sum((Decimal(row["line_ids/debit"]) - Decimal(row["line_ids/credit"])
                                 for row in read_rows(filename) if row["line_ids/account_id/id"] == cash_id), Decimal(0)))
        self.assertEqual(balances, [OPENING_BALANCE, OCTOBER_REVENUE])
        self.assertEqual(sum(balances), Decimal("19410000"))
        self.assertEqual(sum((Decimal(row["line_ids/credit"]) for row in read_rows(FILES[1])
                              if row["line_ids/account_id/id"] == income_id), Decimal(0)), OCTOBER_REVENUE)

    def test_original_fr12_reference_entries_are_preserved(self):
        for filename, move_id, line_ids, amount in (
            (FILES[0], "tc_f07_opening", ["tc_f07_opening_cash", "tc_f07_opening_capital"], Decimal("2400000")),
            (FILES[1], "tc_f07_october", ["tc_f07_october_cash", "tc_f07_october_income"], Decimal("100000")),
        ):
            first, second = read_rows(filename)[:2]
            self.assertEqual(first["id"], move_id)
            self.assertEqual([first["line_ids/id"], second["line_ids/id"]], line_ids)
            self.assertEqual(Decimal(first["line_ids/debit"]), amount)
            self.assertEqual(Decimal(second["line_ids/credit"]), amount)


if __name__ == "__main__":
    unittest.main()
