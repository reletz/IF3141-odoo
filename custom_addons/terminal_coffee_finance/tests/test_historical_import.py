import csv
import io
from pathlib import Path

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestHistoricalImport(TransactionCase):
    OPENING_BALANCE = 13965000
    OCTOBER_REVENUE = 5445000
    CLOSING_BALANCE = 19410000

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.write({"tc_history_opening_date": "2026-09-30", "tc_history_cutoff_date": "2026-10-31"})
        cls.developer = cls.env["res.users"].create({"name": "F07 Developer", "login": "f07_developer",
            "groups_id": [Command.set(cls.env.ref("terminal_coffee_finance.group_developer").ids)]})
        cls.accountant = cls.env["res.users"].create({"name": "F07 Accountant", "login": "f07_accountant", "email": "f07-accountant@example.test",
            "groups_id": [Command.set(cls.env.ref("terminal_coffee_finance.group_reconciliation_accounting").ids)]})
        cls.outlet = cls.env["terminal.coffee.outlet"].create({"name": "F07 Migration", "code": "F07MIG",
            "currency_id": cls.company.currency_id.id})
        cls.journal = cls.env["account.journal"].create({"name": "F07 Migration", "code": "F07", "type": "general"})
        cls.accounts = {}
        for key, code, kind in (("cash", "F0701", "asset_cash"), ("capital", "F0702", "equity"), ("income", "F0703", "income")):
            cls.accounts[key] = cls.env["account.account"].create({"name": "F07 " + key,
                "code": code, "account_type": kind, "company_id": cls.company.id})
        cls.relations = dict(cls.accounts, outlet=cls.outlet, journal=cls.journal)
        for key, record in cls.relations.items():
            cls.env["ir.model.data"].create({"module": "__import__", "name": "f07_test_" + key,
                "model": record._name, "res_id": record.id})

    def csv_text(self, filename):
        text = (Path(__file__).resolve().parents[3] / "docs/demo-data" / filename).read_text()
        for key in self.relations:
            text = text.replace("terminal_coffee_finance.demo_f07_" + key, "__import__.f07_test_" + key)
        return text

    def load_csv(self, filename, dryrun=False, text=None):
        text = text or self.csv_text(filename)
        headers = next(csv.reader(io.StringIO(text)))
        importer = self.env["base_import.import"].with_user(self.developer).with_context(tc_history_import=True).create({
            "res_model": "account.move", "file": text.encode(), "file_name": filename, "file_type": "text/csv"})
        return importer.execute_import(headers, headers, {
            "has_headers": True, "separator": ",", "quoting": '"', "encoding": "utf-8",
            "date_format": "%Y-%m-%d", "float_thousand_separator": ",", "float_decimal_separator": ".",
        }, dryrun=dryrun)

    def assert_import_ok(self, result):
        self.assertFalse([message for message in result["messages"] if message["type"] == "error"], result)
        self.assertTrue(result["ids"], result)

    def test_native_csv_import_reimport_post_and_ledger_balance(self):
        opening = self.load_csv("f07_opening.csv")
        self.assert_import_ok(opening)
        history = self.load_csv("f07_transactions.csv")
        self.assert_import_ok(history)
        moves = self.env["account.move"].browse(opening["ids"] + history["ids"])
        self.assertEqual((len(opening["ids"]), len(history["ids"])), (1, 100))
        self.assertEqual(len(moves), 101)
        self.assertTrue(all(move.state == "draft" for move in moves))
        self.assertEqual(len(moves.line_ids), 400)
        self.assertEqual(sum(moves.line_ids.mapped("debit")), self.CLOSING_BALANCE)
        for move in moves:
            self.assertEqual(sum(move.line_ids.mapped("balance")), 0)
        self.assertEqual(len(self.env["account.move"].browse(opening["ids"]).line_ids), 200)
        self.assertEqual(sum(self.env["account.move"].browse(history["ids"]).line_ids.mapped("debit")), self.OCTOBER_REVENUE)
        self.assert_import_ok(self.load_csv("f07_opening.csv"))
        self.assert_import_ok(self.load_csv("f07_transactions.csv"))
        self.assertEqual(len(moves.line_ids), 400)
        for move in moves.with_user(self.accountant):
            move.message_post(body="F07: tanggal, outlet, pemetaan, dan total sesuai sumber CSV.")
            move.action_post()
        self.assert_import_ok(self.load_csv("f07_opening.csv"))
        self.assert_import_ok(self.load_csv("f07_transactions.csv"))
        self.assertEqual(len(moves.line_ids), 400)
        self.assertEqual(self.env["account.move"].search_count([("tc_outlet_id", "=", self.outlet.id)]), 101)
        ledger = self.env["terminal.coffee.ledger"].with_user(self.accountant).create({
            "account_id": self.accounts["cash"].id, "date_from": "2026-10-01", "date_to": "2026-10-31"})
        ledger.action_show()
        self.assertEqual((ledger.opening_balance, ledger.closing_balance),
                         (self.OPENING_BALANCE, self.CLOSING_BALANCE))

    def test_fr12_original_reference_scenario(self):
        moves = self.env["account.move"]
        for filename in ("f07_opening.csv", "f07_transactions.csv"):
            rows = list(csv.reader(io.StringIO(self.csv_text(filename))))[:3]
            buffer = io.StringIO()
            csv.writer(buffer).writerows(rows)
            result = self.load_csv(filename, text=buffer.getvalue())
            self.assert_import_ok(result)
            moves |= self.env["account.move"].browse(result["ids"])
        self.assertEqual((len(moves), len(moves.line_ids)), (2, 4))
        moves.with_user(self.accountant).action_post()
        ledger = self.env["terminal.coffee.ledger"].with_user(self.accountant).create({
            "account_id": self.accounts["cash"].id, "date_from": "2026-10-01", "date_to": "2026-10-31"})
        ledger.action_show()
        self.assertEqual((ledger.opening_balance, ledger.closing_balance), (2400000, 2500000))

    def test_native_test_import_is_a_dry_run(self):
        self.assert_import_ok(self.load_csv("f07_opening.csv", dryrun=True))
        self.assertFalse(self.env["account.move"].search([("tc_outlet_id", "=", self.outlet.id)]))

    def test_invalid_account_cutoff_balance_and_opening_overlap(self):
        for filename in ("f07_invalid_account.csv", "f07_invalid_cutoff.csv", "f07_invalid_unbalanced.csv"):
            with self.subTest(filename=filename):
                result = self.load_csv(filename)
                self.assertTrue([message for message in result["messages"] if message["type"] == "error"], result)
        overlapping = self.csv_text("f07_transactions.csv").replace("2026-10-15", "2026-09-30")
        result = self.load_csv("f07_transactions.csv", text=overlapping)
        self.assertTrue(result["messages"])
        self.assertFalse(self.env["account.move"].search([("tc_outlet_id", "=", self.outlet.id)]))

    def test_external_ids_are_required_for_each_line(self):
        text = self.csv_text("f07_opening.csv").replace("tc_f07_opening_cash", "")
        result = self.load_csv("f07_opening.csv", text=text)
        self.assertTrue(result["messages"])
        self.assertFalse(result["ids"])

    def test_posted_migration_cannot_be_changed_by_reimport(self):
        result = self.load_csv("f07_opening.csv")
        self.assert_import_ok(result)
        move = self.env["account.move"].browse(result["ids"])
        move.with_user(self.accountant).action_post()
        changed = self.csv_text("f07_opening.csv").replace("2400000", "4800000")
        result = self.load_csv("f07_opening.csv", text=changed)
        self.assertTrue(result["messages"])
        self.assertEqual(sum(move.line_ids.mapped("debit")), self.OPENING_BALANCE)

    def test_company_policy_cannot_invalidate_migration(self):
        self.assert_import_ok(self.load_csv("f07_opening.csv"))
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.company.tc_history_opening_date = "2026-09-29"
        move = self.env["account.move"].search([("tc_outlet_id", "=", self.outlet.id)])
        with self.assertRaises(UserError):
            move.tc_history_kind = False
