from unittest.mock import patch

import requests

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestPOSSync(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.accountant = cls.env["res.users"].create({
            "name": "F01 Accountant", "login": "f01_accountant",
            "groups_id": [Command.set(cls.env.ref("terminal_coffee_finance.group_reconciliation_accounting").ids)],
        })
        cls.developer = cls.env["res.users"].create({
            "name": "F01 Developer", "login": "f01_developer",
            "groups_id": [Command.set(cls.env.ref("terminal_coffee_finance.group_developer").ids)],
        })
        cls.captain = cls.env["res.users"].create({
            "name": "F01 Captain", "login": "f01_captain",
            "groups_id": [Command.set(cls.env.ref("terminal_coffee_finance.group_reconciliation_captain").ids)],
        })
        def account(code, kind):
            return cls.env["account.account"].create({"code": code, "name": code,
                "account_type": kind, "company_id": cls.company.id})
        cls.cash = account("F0101", "asset_cash")
        cls.bank = account("F0102", "asset_cash")
        cls.income = account("F0103", "income")
        cls.journal = cls.env["account.journal"].create({"name": "F01 POS", "code": "F01",
            "type": "general", "company_id": cls.company.id})
        cls.outlets = cls.env["terminal.coffee.outlet"].create([
            {"name": code, "code": code, "currency_id": cls.company.currency_id.id,
             "pos_journal_id": cls.journal.id, "pos_cash_account_id": cls.cash.id,
             "pos_bank_account_id": cls.bank.id, "pos_income_account_id": cls.income.id}
            for code in ("F01DU", "F01MK")])
        cls.connector = cls.env["terminal.coffee.pos.connector"].with_user(cls.accountant).create({
            "name": "F01 test", "source_key": "f01-test", "active": True,
            "base_url": "http://mock-pos:8080", "date_from": "2026-12-01", "date_to": "2026-12-02"})

    def row(self, identifier="SALE-1", amount=2000000, method="cash", outlet="F01DU", date="2026-12-01"):
        return {"transaction_id": identifier, "amount": amount, "payment_method": method,
                "outlet_code": outlet, "date": date}

    def sync(self, rows):
        with patch("odoo.addons.terminal_coffee_finance.models.pos_sync.fetch_transactions", return_value=rows), \
                patch("odoo.addons.terminal_coffee_finance.models.pos_sync.fields.Date.context_today",
                      return_value=fields.Date.to_date("2026-12-05")):
            self.connector.action_sync()

    def transactions(self):
        return self.env["terminal.coffee.pos.transaction"].search([("connector_id", "=", self.connector.id)])

    def last_run(self):
        return self.env["terminal.coffee.pos.sync.run"].search([("connector_id", "=", self.connector.id)], limit=1)

    def test_daily_journal_balanced_and_repeat_is_idempotent(self):
        rows = [self.row(), self.row("SALE-2", 3000000, "qris")]
        self.sync(rows)
        self.sync(rows)
        transactions = self.transactions()
        self.assertEqual(len(transactions), 2)
        move = transactions.move_id
        self.assertEqual(len(move), 1)
        self.assertEqual(move.state, "draft")
        self.assertEqual(move.date, fields.Date.to_date("2026-12-01"))
        self.assertEqual(move.tc_outlet_id, self.outlets[0])
        self.assertEqual(move.journal_id, self.journal)
        self.assertEqual(sum(move.line_ids.mapped("balance")), 0)
        self.assertEqual(move.line_ids.filtered(lambda line: line.account_id == self.cash).debit, 2000000)
        self.assertEqual(move.line_ids.filtered(lambda line: line.account_id == self.bank).debit, 3000000)
        self.assertEqual(move.line_ids.filtered(lambda line: line.account_id == self.income).credit, 5000000)
        self.assertEqual((self.last_run().received, self.last_run().duplicates), (0, 2))
        move.with_user(self.accountant).action_post()
        self.sync(rows)
        self.assertEqual(transactions.move_id, move)
        rec = self.env["terminal.coffee.reconciliation"].with_user(self.accountant).create({
            "outlet_id": self.outlets[0].id, "date": "2026-12-01", "pos_move_id": move.id})
        self.assertTrue(rec._matches_pos_journal())
        self.assertEqual(rec._pos_journal_total(), 5000000)
        ledger = self.env["terminal.coffee.ledger"].with_user(self.accountant).create({
            "account_id": self.cash.id, "date_from": "2026-12-01", "date_to": "2026-12-02"})
        ledger.action_show()
        self.assertEqual(ledger.closing_balance, 2000000)

    def test_outlet_date_mapping_and_methods(self):
        self.sync([self.row(), self.row("MK", 30, "card", "F01MK"),
                   self.row("NEXT", 50, "transfer", date="2026-12-02")])
        self.assertEqual(len(self.transactions().move_id), 3)
        self.assertEqual(set(self.transactions().mapped("payment_method")), {"cash", "card", "transfer"})

    def test_invalid_records_are_reported_without_discarding_valid_sales(self):
        self.sync([self.row(), self.row("UNKNOWN", outlet="UNKNOWN"), self.row("NEGATIVE", -1),
                   self.row("MISSING", None), self.row("BADMETHOD", method="unknown"),
                   self.row("BADDATE", date="2026-02-30"), self.row("OUTSIDE", date="2026-11-30"), {}])
        self.assertEqual(len(self.transactions()), 1)
        self.assertEqual(self.last_run().error_count, 7)
        self.assertEqual(self.last_run().status, "partial")
        self.assertIn("outlet", self.last_run().detail)

    def test_source_identity_cannot_change_existing_sale(self):
        self.sync([self.row()])
        self.sync([self.row(amount=3000000)])
        self.assertEqual(self.transactions().amount, 2000000)
        self.assertEqual(self.last_run().error_count, 1)
        with self.assertRaises(UserError):
            self.connector.source_key = "another-source"

    def test_missing_and_invalid_mapping_retries_pending_sales(self):
        self.outlets[0].pos_income_account_id = False
        self.sync([self.row()])
        self.assertFalse(self.transactions().move_id)
        self.assertEqual(self.last_run().status, "partial")
        self.outlets[0].pos_income_account_id = self.cash
        self.sync([self.row()])
        self.assertFalse(self.transactions().move_id)
        self.outlets[0].pos_income_account_id = self.income
        self.sync([self.row()])
        self.assertTrue(self.transactions().move_id)

    def test_late_transaction_updates_draft_but_never_posted_journal(self):
        self.sync([self.row()])
        move = self.transactions().move_id
        self.sync([self.row(), self.row("LATE-1", 100)])
        self.assertEqual(self.transactions().move_id, move)
        self.assertEqual(sum(move.line_ids.mapped("debit")), 2000100)
        move.action_post()
        self.sync([self.row(), self.row("LATE-1", 100), self.row("LATE-2", 200)])
        pending = self.transactions().filtered(lambda tx: not tx.move_id)
        self.assertEqual(pending.external_id, "LATE-2")
        self.assertEqual(sum(move.line_ids.mapped("debit")), 2000100)
        self.assertEqual(self.last_run().status, "partial")
        move.button_draft()
        with self.assertRaises(UserError):
            move.action_post()
        self.sync([self.row(), self.row("LATE-1", 100), self.row("LATE-2", 200)])
        self.assertEqual(sum(move.line_ids.mapped("debit")), 2000300)
        self.assertEqual(self.transactions().move_id, move)

    def test_manual_journal_collision_is_not_double_counted(self):
        self.env["account.move"].create(self.outlets[0]._pos_move_values(
            "2026-12-01", "F01DU/MANUAL", 100, 0))
        self.sync([self.row()])
        self.assertFalse(self.transactions().move_id)
        self.assertIn("tumpang tindih", self.last_run().detail)

    def test_manual_edits_are_not_silently_overwritten_or_posted(self):
        self.sync([self.row()])
        move = self.transactions().move_id
        move.ref = "Manually edited"
        self.sync([self.row(), self.row("LATE", 100)])
        self.assertFalse(self.transactions().filtered(lambda tx: tx.external_id == "LATE").move_id)
        with self.assertRaises(UserError):
            move.action_post()

    def test_connection_failure_has_persistent_log_and_does_not_change_sales(self):
        self.sync([self.row()])
        with patch("odoo.addons.terminal_coffee_finance.models.pos_sync.fetch_transactions", side_effect=requests.ConnectionError):
            self.connector.action_sync()
        self.assertEqual(self.last_run().status, "error")
        self.assertEqual(len(self.transactions()), 1)

    def test_company_and_role_permissions(self):
        self.sync([self.row()])
        for user in (self.accountant, self.developer):
            with self.assertRaises(AccessError):
                self.transactions().with_user(user).write({"amount": 1})
        with self.assertRaises(AccessError):
            self.connector.with_user(self.developer).action_sync()
        with self.assertRaises(AccessError):
            self.env["terminal.coffee.pos.transaction"].with_user(self.captain).search([])
        other = self.env["res.company"].create({"name": "F01 Other Company"})
        other_connector = self.env["terminal.coffee.pos.connector"].create({
            "name": "Other", "source_key": "other", "company_id": other.id, "date_from": "2026-12-01"})
        self.assertFalse(self.env["terminal.coffee.pos.connector"].with_user(self.accountant).search([
            ("id", "=", other_connector.id)]))

    def test_scheduler_uses_same_pipeline_and_respects_migration_cutoff(self):
        cron = self.env.ref("terminal_coffee_finance.cron_pos_sync")
        self.assertEqual(cron.interval_type, "minutes")
        self.assertEqual(cron.interval_number, 15)
        with patch("odoo.addons.terminal_coffee_finance.models.pos_sync.fetch_transactions", return_value=[self.row()]), \
                patch("odoo.addons.terminal_coffee_finance.models.pos_sync.fields.Date.context_today",
                      return_value=fields.Date.to_date("2026-12-05")):
            self.env["terminal.coffee.pos.connector"].with_user(cron.user_id)._cron_sync()
        self.assertEqual(len(self.transactions()), 1)
        self.company.write({"tc_history_opening_date": "2026-11-01", "tc_history_cutoff_date": "2026-11-30"})
        second = self.connector.copy({"source_key": "overlap", "date_from": "2026-11-01", "active": True})
        with patch("odoo.addons.terminal_coffee_finance.models.pos_sync.fetch_transactions") as fetch:
            second.action_sync()
        fetch.assert_not_called()
        self.assertIn("batas migrasi", second.last_result)
