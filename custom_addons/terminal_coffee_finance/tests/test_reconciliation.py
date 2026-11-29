from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import Form, TransactionCase


@tagged("post_install", "-at_install")
class TestDailyReconciliation(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Rec = cls.env["terminal.coffee.reconciliation"]
        cls.Payment = cls.env["terminal.coffee.payment"]
        cls.captain = cls.env["res.users"].create({
            "name": "Captain Test UC02", "login": "uc02_captain_test",
            "groups_id": [Command.set([cls.env.ref(
                "terminal_coffee_finance.group_reconciliation_captain").id])],
        })
        cls.accountant = cls.env["res.users"].create({
            "name": "Accounting Test UC02", "login": "uc02_accounting_test",
            "groups_id": [Command.set([cls.env.ref(
                "terminal_coffee_finance.group_reconciliation_accounting").id])],
        })
        cls.outlet = cls.env["terminal.coffee.outlet"].create({
            "name": "Outlet Pengujian", "code": "TEST-UC02",
            "captain_ids": [Command.set(cls.captain.ids)],
        })
        cls.rec = cls.Rec.with_user(cls.captain).create({
            "date": "2026-10-01", "outlet_id": cls.outlet.id, "cash_amount": 150000,
        })
        cls.rec.with_user(cls.accountant).write({
            "pos_sales_amount": 500000, "pos_reference": "TEST/POS/001",
            "pos_checked": True, "non_cash_checked": True,
        })
        cls.payment = cls.Payment.with_user(cls.accountant).create({
            "reconciliation_id": cls.rec.id, "method": "qris", "amount": 350000,
        })

    def test_totals_available_to_captain_without_payment_line_access(self):
        captain_rec = self.rec.with_user(self.captain)
        self.assertEqual(captain_rec.non_cash_amount, 350000)
        self.assertEqual(captain_rec.total_received, 500000)
        self.assertEqual(captain_rec.difference_amount, 0)
        with self.assertRaises(AccessError):
            self.payment.with_user(self.captain).read(["amount"])

    def test_submit_validate_and_lock(self):
        self.rec.with_user(self.captain).action_submit_cash()
        self.rec.with_user(self.accountant).action_validate()
        self.assertEqual(self.rec.state, "validated")
        self.assertEqual(self.rec.validated_by_id, self.accountant)
        with self.assertRaises(UserError):
            self.rec.with_user(self.accountant).write({"pos_sales_amount": 510000})
        with self.assertRaises(UserError):
            self.payment.with_user(self.accountant).write({"amount": 360000})
        with self.assertRaises(UserError):
            self.payment.with_user(self.accountant).unlink()
        with self.assertRaises(UserError):
            self.Payment.with_user(self.accountant).create({
                "reconciliation_id": self.rec.id, "method": "card", "amount": 1000,
            })

    def test_difference_requires_captain_clarification_and_accounting_note(self):
        self.rec.with_user(self.captain).cash_amount = 140000
        self.rec.with_user(self.captain).action_submit_cash()
        with self.assertRaises(UserError):
            self.rec.with_user(self.accountant).action_validate()
        self.rec.with_user(self.accountant).clarification_request = "Periksa kekurangan Rp10.000."
        self.rec.with_user(self.accountant).action_request_clarification()
        with self.assertRaises(UserError):
            self.rec.with_user(self.captain).action_send_clarification()
        self.rec.with_user(self.captain).captain_response = "Kas sudah dihitung ulang, terdapat kekurangan Rp10.000."
        self.rec.with_user(self.captain).action_send_clarification()
        with self.assertRaises(UserError):
            self.rec.with_user(self.accountant).action_validate()
        self.rec.with_user(self.accountant).validation_note = "Kekurangan dicatat dan ditindaklanjuti sesuai pemeriksaan."
        self.rec.with_user(self.accountant).action_validate()
        self.assertEqual(self.rec.state, "validated")
        self.assertEqual(self.rec.difference_amount, -10000)

    def test_roles_cannot_change_each_others_amounts_or_forge_status(self):
        with self.assertRaises(AccessError):
            self.rec.with_user(self.captain).write({"pos_sales_amount": 1})
        with self.assertRaises(AccessError):
            self.rec.with_user(self.accountant).write({"cash_amount": 1})
        with self.assertRaises(AccessError):
            self.rec.with_user(self.captain).write({"state": "validated"})
        with self.assertRaises(AccessError):
            self.rec.with_user(self.captain).action_validate()
        with self.assertRaises(AccessError):
            self.rec.with_user(self.accountant).action_submit_cash()
        with self.assertRaises(AccessError):
            self.Rec.with_user(self.captain).create({
                "outlet_id": self.outlet.id, "date": "2026-10-02", "state": "validated",
            })

    def test_captain_cannot_access_unassigned_outlet(self):
        other = self.env["terminal.coffee.outlet"].create({
            "name": "Outlet Lain", "code": "TEST-OTHER",
        })
        other_rec = self.Rec.create({"date": "2026-10-02", "outlet_id": other.id})
        with self.assertRaises(AccessError):
            other_rec.with_user(self.captain).read(["cash_amount"])

    def test_zero_receipts_require_a_pos_reference_and_both_source_checks(self):
        rec = self.Rec.with_user(self.captain).create({
            "outlet_id": self.outlet.id, "date": "2026-10-03", "cash_amount": 0,
        })
        rec.action_submit_cash()
        rec = rec.with_user(self.accountant)
        rec.write({"pos_checked": True, "non_cash_checked": True, "pos_reference": "   "})
        with self.assertRaisesRegex(UserError, "isi referensi"):
            rec.action_validate()
        rec.write({"pos_reference": "TEST/POS/NIHIL", "non_cash_checked": False})
        with self.assertRaisesRegex(UserError, "kedua kotak pemeriksaan"):
            rec.action_validate()
        rec.non_cash_checked = True
        rec.action_validate()
        self.assertEqual(rec.state, "validated")

    def test_difference_waits_for_a_pos_source(self):
        rec = self.rec.with_user(self.accountant)
        rec.write({"pos_reference": False, "pos_sales_amount": 0})
        self.assertEqual(rec.pos_source_status, "missing")
        self.assertEqual(rec.total_received, 500000)
        self.assertEqual(rec.difference_amount, 0)
        self.assertFalse(rec.has_difference)
        rec.pos_reference = "TEST/POS/NIHIL"
        self.assertEqual(rec.pos_source_status, "ready")
        self.assertEqual(rec.difference_amount, 500000)
        self.assertTrue(rec.has_difference)

    def test_pos_journal_must_match_and_totals_must_be_loaded(self):
        cash = self.env["account.account"].create({
            "name": "Kas Uji Rekonsiliasi", "code": "UC02CASH", "account_type": "asset_cash",
        })
        income = self.env["account.account"].create({
            "name": "Pendapatan Uji Rekonsiliasi", "code": "UC02SALE", "account_type": "income",
        })
        journal = self.env["account.journal"].create({
            "name": "POS Uji Rekonsiliasi", "code": "UC02", "type": "general",
        })
        move = self.env["account.move"].create({
            "journal_id": journal.id, "date": self.rec.date, "tc_outlet_id": self.outlet.id,
            "tc_pos_reference": "TEST/POSTED/001",
            "line_ids": [
                Command.create({"name": "Kas POS", "account_id": cash.id, "debit": 500000}),
                Command.create({"name": "Penjualan POS", "account_id": income.id, "credit": 500000}),
            ],
        })
        rec = self.rec.with_user(self.accountant)
        with self.assertRaisesRegex(ValidationError, "jurnal POS terposting"), self.cr.savepoint():
            rec.pos_move_id = move
        move.action_post()
        wrong_date = self.Rec.with_user(self.captain).create({
            "outlet_id": self.outlet.id, "date": "2026-10-06",
        })
        with self.assertRaisesRegex(ValidationError, "tanggal yang sama"), self.cr.savepoint():
            wrong_date.with_user(self.accountant).pos_move_id = move
        other_outlet = self.env["terminal.coffee.outlet"].create({"name": "Outlet Lain", "code": "UC02-OTHER"})
        wrong_outlet = self.Rec.with_user(self.accountant).create({
            "outlet_id": other_outlet.id, "date": rec.date,
        })
        with self.assertRaisesRegex(ValidationError, "outlet dan tanggal"), self.cr.savepoint():
            wrong_outlet.pos_move_id = move
        self.rec.with_user(self.captain).action_submit_cash()
        view = "terminal_coffee_finance.reconciliation_view_form"
        with Form(rec, view=view) as form:
            form.pos_move_id = move
            self.assertEqual(form.pos_reference, "TEST/POSTED/001")
            self.assertEqual(form.pos_sales_amount, 500000)
            self.assertFalse(form.pos_checked)
        self.assertEqual(rec.pos_source_status, "ready")
        with Form(rec, view=view) as form:
            form.pos_move_id = self.env["account.move"]
            self.assertFalse(form.pos_reference)
            self.assertEqual(form.pos_sales_amount, 0)
        self.assertEqual(rec.pos_source_status, "missing")
        rec.pos_checked = True
        rec.pos_move_id = move
        self.assertEqual(rec.pos_source_status, "pending")
        with self.assertRaisesRegex(UserError, "Ambil Total"):
            rec.action_validate()
        rec.action_load_pos()
        self.assertEqual(rec.pos_source_status, "ready")
        rec.pos_sales_amount = 1
        self.assertEqual(rec.pos_source_status, "pending")
        rec.action_load_pos()
        move.button_draft()
        self.assertEqual(rec.pos_source_status, "mismatch")
        with self.assertRaisesRegex(UserError, "jurnal POS terposting"):
            rec.action_validate()
        move.action_post()
        rec.action_validate()
        self.assertEqual(rec.state, "validated")

    def test_cannot_move_payment_into_validated_reconciliation(self):
        other = self.Rec.with_user(self.captain).create({
            "outlet_id": self.outlet.id, "date": "2026-10-04",
        })
        other.with_user(self.captain).action_submit_cash()
        other.with_user(self.accountant).write({
            "pos_reference": "TEST/POS/NIHIL-2", "pos_checked": True, "non_cash_checked": True,
        })
        other.with_user(self.accountant).action_validate()
        with self.assertRaises(UserError):
            self.payment.with_user(self.accountant).write({"reconciliation_id": other.id})

    def test_captain_form_creates_recap(self):
        with Form(self.Rec.with_user(self.captain),
                  view="terminal_coffee_finance.captain_view_form") as form:
            form.outlet_id = self.outlet
            form.date = "2026-10-05"
            form.cash_amount = 125000
            form.cash_note = "Rekap melalui form Captain."
        self.assertTrue(form.record.name.startswith("TC/REK/"))
        self.assertEqual(form.record.state, "draft")
        self.assertEqual(form.record.cash_amount, 125000)
