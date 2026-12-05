from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestMonthlyReport(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.outlet = cls.env["terminal.coffee.outlet"].create({"name": "Outlet F06", "code": "TCF06"})
        cls.other_outlet = cls.env["terminal.coffee.outlet"].create({"name": "Outlet Lain F06", "code": "TCF06X"})
        cls.journal = cls.env["account.journal"].create({
            "name": "Jurnal Tes F06", "code": "TCF06", "type": "general", "company_id": cls.company.id})

        def account(code, kind):
            return cls.env["account.account"].create({
                "code": code, "name": "Tes F06 " + code, "account_type": kind, "company_id": cls.company.id})

        cls.cash = account("TCF0601", "asset_cash")
        cls.bank = account("TCF0602", "asset_cash")
        cls.receivable = account("TCF0603", "asset_receivable")
        cls.payable = account("TCF0604", "liability_payable")
        cls.capital = account("TCF0605", "equity")
        cls.income = account("TCF0606", "income")
        cls.cogs = account("TCF0607", "expense_direct_cost")
        cls.expense = account("TCF0608", "expense")
        cls.partner = cls.env["res.partner"].create({"name": "Mitra Tes F06"})

        def group(xmlid):
            return [Command.set(cls.env.ref("terminal_coffee_finance." + xmlid).ids)]

        Users = cls.env["res.users"].with_context(no_reset_password=True)
        cls.accountant = Users.create({"name": "Accounting F06", "login": "tc_f06_accounting",
            "groups_id": group("group_reconciliation_accounting")})
        cls.support = Users.create({"name": "Business Support F06", "login": "tc_f06_support",
            "groups_id": group("group_business_support")})
        cls.ceo = Users.create({"name": "CEO F06", "login": "tc_f06_ceo", "groups_id": group("group_ceo")})

        cls.moves = cls.env["account.move"]
        for date, lines in [
            ("2026-10-31", [(cls.cash, 2000000), (cls.bank, 500000), (cls.capital, -2500000)]),
            ("2026-11-10", [(cls.cogs, 4000000), (cls.bank, -2000000), (cls.payable, -2000000)]),
            ("2026-11-15", [(cls.cash, 3000000), (cls.bank, 2000000), (cls.income, -5000000)]),
            ("2026-11-20", [(cls.receivable, 5000000), (cls.income, -5000000)]),
            ("2026-11-25", [(cls.expense, 2000000), (cls.cash, -1000000), (cls.payable, -1000000)]),
            ("2026-11-28", [(cls.bank, 1000000), (cls.cash, -1000000)]),
        ]:
            cls.moves |= cls._entry(date, lines)
        cls.moves.action_post()

    @classmethod
    def _entry(cls, date, lines, outlet=None):
        return cls.env["account.move"].create({
            "move_type": "entry", "date": date, "journal_id": cls.journal.id,
            "tc_outlet_id": (outlet or cls.outlet).id,
            "line_ids": [Command.create({
                "account_id": acc.id, "partner_id": cls.partner.id,
                "debit": amount if amount > 0 else 0, "credit": -amount if amount < 0 else 0,
            }) for acc, amount in lines],
        })

    def _report(self, outlet=None):
        return self.env["terminal.coffee.closing"].with_user(self.accountant).create({
            "date_from": "2026-11-01", "date_to": "2026-11-30", "outlet_id": (outlet or self.outlet).id})

    def test_fr10_profit_and_loss_matches_milestone_scenario(self):
        report = self._report()
        self.assertEqual(report.name.split(" / ")[1], self.outlet.name)
        self.assertEqual((report.revenue, report.cogs, report.expense, report.profit),
                         (10000000, 4000000, 2000000, 4000000))
        self.assertAlmostEqual(report.cogs_ratio, 40.0)

    def test_fr11_cash_flow_excludes_internal_transfer(self):
        report = self._report()
        self.assertEqual(
            (report.opening_cash, report.cash_in, report.cash_out, report.cash_change, report.closing_cash),
            (2500000, 5000000, 3000000, 2000000, 4500000))

    def test_report_ignores_drafts_and_other_outlets(self):
        self._entry("2026-11-12", [(self.cash, 700000), (self.income, -700000)])
        self._entry("2026-11-12", [(self.cash, 900000), (self.income, -900000)], self.other_outlet).action_post()
        report = self._report()
        self.assertEqual((report.revenue, report.cash_in), (10000000, 5000000))
        self.assertEqual(self._report(self.other_outlet).revenue, 900000)

    def test_journal_drilldown_lists_posted_source_lines(self):
        action = self._report().action_open_journal_items()
        lines = self.env["account.move.line"].search(action["domain"])
        self.assertEqual(lines.move_id, self.moves.filtered(lambda move: move.date.month == 11))

    def test_revision_then_approval_records_reviewers_and_freezes_figures(self):
        report = self._report()
        report.action_submit()
        report.with_user(self.support).write({"review_note": "Lampirkan rincian biaya operasional."})
        report.with_user(self.support).action_revision()
        self.assertEqual(report.state, "revision")

        report.with_user(self.accountant).action_submit()
        report.with_user(self.support).write({"review_note": "Rincian sudah sesuai jurnal sumber."})
        report.with_user(self.support).action_review()
        self.assertEqual((report.state, report.reviewed_by_id), ("ceo", self.support))

        report.with_user(self.ceo).write({"decision_note": "Kembalikan: konfirmasi utang perawatan."})
        report.with_user(self.ceo).action_return()
        self.assertEqual(report.state, "revision")

        report.with_user(self.accountant).action_submit()
        report.with_user(self.support).action_review()
        report.with_user(self.ceo).write({"decision_note": "Disetujui."})
        report.with_user(self.ceo).action_approve()
        self.assertEqual((report.state, report.approved_by_id), ("approved", self.ceo))
        self.assertEqual(report.approved_snapshot["profit"], 4000000)
        self.assertEqual(report.approved_snapshot["closing_cash"], 4500000)

        self._entry("2026-11-29", [(self.cash, 300000), (self.income, -300000)]).action_post()
        report.invalidate_recordset()
        self.assertEqual((report.revenue, report.profit, report.cash_in, report.closing_cash),
                         (10000000, 4000000, 5000000, 4500000))
        self.assertEqual(self._report().revenue, 10300000)
        with self.assertRaises(UserError):
            report.with_user(self.accountant).write({"date_to": "2026-11-29"})
