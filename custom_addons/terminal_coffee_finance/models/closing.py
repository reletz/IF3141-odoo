"""Monthly review workflow over Odoo's actual journal items; no custom ledger engine."""
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import date_utils, format_date

ACCT = "terminal_coffee_finance.group_reconciliation_accounting"
SUPPORT = "terminal_coffee_finance.group_business_support"
CEO = "terminal_coffee_finance.group_ceo"


class TerminalCoffeeClosing(models.Model):
    _name = "terminal.coffee.closing"
    _description = "Pemeriksaan Laporan Bulanan Terminal Coffee"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date_from desc, id desc"

    name = fields.Char(string="Periode Laporan", compute="_compute_name", store=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")
    date_from = fields.Date(string="Dari Tanggal", required=True,
        default=lambda self: date_utils.start_of(fields.Date.context_today(self), "month"))
    date_to = fields.Date(string="Sampai Tanggal", required=True,
        default=lambda self: date_utils.end_of(fields.Date.context_today(self), "month"))
    outlet_id = fields.Many2one("terminal.coffee.outlet", string="Outlet")
    state = fields.Selection([("draft", "Penyusunan"), ("review", "Business Support"),
        ("revision", "Perlu Revisi"), ("ceo", "Keputusan CEO"), ("approved", "Disetujui")],
        string="Tahap", default="draft", readonly=True, tracking=True, group_expand="_expand_states")
    review_note = fields.Text(string="Catatan Business Support", tracking=True)
    decision_note = fields.Text(string="Catatan CEO", tracking=True)
    reviewed_by_id = fields.Many2one("res.users", string="Diperiksa oleh", readonly=True)
    approved_by_id = fields.Many2one("res.users", string="Disetujui oleh", readonly=True)
    approved_snapshot = fields.Json(readonly=True, copy=False)
    revenue = fields.Monetary(string="Pendapatan", compute="_compute_financials")
    cogs = fields.Monetary(string="HPP", compute="_compute_financials")
    expense = fields.Monetary(string="Biaya Operasional", compute="_compute_financials")
    profit = fields.Monetary(string="Laba / Rugi", compute="_compute_financials")
    cogs_ratio = fields.Float(string="HPP / Omzet (%)", digits=(12, 2), compute="_compute_financials")
    opening_cash = fields.Monetary(string="Kas / Bank Awal", compute="_compute_financials")
    cash_in = fields.Monetary(string="Penerimaan Kas / Bank", compute="_compute_financials")
    cash_out = fields.Monetary(string="Pengeluaran Kas / Bank", compute="_compute_financials")
    closing_cash = fields.Monetary(string="Kas / Bank Akhir", compute="_compute_financials")
    cash_change = fields.Monetary(string="Kenaikan / Penurunan Kas", compute="_compute_financials")
    can_prepare = fields.Boolean(compute="_compute_permissions")
    can_review = fields.Boolean(compute="_compute_permissions")
    can_decide = fields.Boolean(compute="_compute_permissions")

    @api.depends("date_from", "date_to", "outlet_id.name")
    def _compute_name(self):
        for rec in self:
            period = format_date(rec.env, rec.date_from, date_format="MMMM yyyy") if rec.date_from else _("Periode Baru")
            rec.name = "%s / %s" % (period, rec.outlet_id.name or _("Seluruh Outlet"))

    @api.model
    def _expand_states(self, states, domain, order):
        return [key for key, label in self._fields["state"].selection]

    @api.constrains("date_from", "date_to", "company_id", "outlet_id")
    def _check_period_company(self):
        for rec in self:
            if rec.date_from > rec.date_to:
                raise ValidationError(_("Tanggal awal harus sebelum tanggal akhir."))
            if rec.outlet_id and rec.outlet_id.company_id != rec.company_id:
                raise ValidationError(_("Outlet harus berada pada perusahaan laporan."))

    @api.depends("date_from", "date_to", "company_id", "outlet_id", "state", "approved_snapshot")
    def _compute_financials(self):
        Line = self.env["account.move.line"]
        for rec in self:
            if rec.state == "approved" and rec.approved_snapshot:
                for field, value in rec.approved_snapshot.items():
                    rec[field] = value
                rec.cash_change = rec.cash_in - rec.cash_out
                continue
            domain = [("company_id", "=", rec.company_id.id), ("parent_state", "=", "posted")]
            if rec.outlet_id:
                domain += [("tc_outlet_id", "=", rec.outlet_id.id)]
            current = Line.search(domain + [("date", ">=", rec.date_from), ("date", "<=", rec.date_to)])
            by_type = lambda kinds: current.filtered(lambda line: line.account_id.account_type in kinds)
            rec.revenue = -sum(by_type(("income", "income_other")).mapped("balance"))
            rec.cogs = sum(by_type(("expense_direct_cost",)).mapped("balance"))
            rec.expense = sum(by_type(("expense", "expense_depreciation")).mapped("balance"))
            rec.profit = rec.revenue - rec.cogs - rec.expense
            rec.cogs_ratio = rec.cogs / rec.revenue * 100 if rec.revenue else 0
            cash = by_type(("asset_cash",))
            older = Line.search(domain + [("date", "<", rec.date_from), ("account_id.account_type", "=", "asset_cash")])
            rec.opening_cash = sum(older.mapped("balance"))
            # Net each entry first: a transfer between cash/bank accounts is not an external cash flow.
            movements = {}
            for line in cash:
                movements[line.move_id.id] = movements.get(line.move_id.id, 0.0) + line.balance
            rec.cash_in = sum(value for value in movements.values() if value > 0)
            rec.cash_out = -sum(value for value in movements.values() if value < 0)
            rec.cash_change = rec.cash_in - rec.cash_out
            rec.closing_cash = rec.opening_cash + rec.cash_in - rec.cash_out

    @api.depends("state")
    @api.depends_context("uid")
    def _compute_permissions(self):
        for rec in self:
            rec.can_prepare = self.env.user.has_group(ACCT) and rec.state in ("draft", "revision")
            rec.can_review = self.env.user.has_group(SUPPORT) and rec.state == "review"
            rec.can_decide = self.env.user.has_group(CEO) and rec.state == "ceo"

    def _transition(self, group, allowed, target, **extra):
        if not self.env.su and not self.env.user.has_group(group):
            raise AccessError(_("Tindakan ini memerlukan peran yang berwenang."))
        self.check_access_rule("write")
        if any(rec.state not in allowed for rec in self):
            raise UserError(_("Tahap laporan belum sesuai untuk tindakan ini."))
        return super().write(dict(extra, state=target))

    def write(self, vals):
        if not self.env.su:
            if {"state", "reviewed_by_id", "approved_by_id", "approved_snapshot"} & set(vals):
                raise AccessError(_("Gunakan tombol proses untuk mengubah tahap laporan."))
            if any(rec.state == "approved" for rec in self):
                raise UserError(_("Keputusan laporan yang disetujui sudah dikunci."))
            if {"name", "date_from", "date_to", "outlet_id", "company_id"} & set(vals):
                if not self.env.user.has_group(ACCT) or any(rec.state not in ("draft", "revision") for rec in self):
                    raise AccessError(_("Periode hanya dapat diubah Accounting saat penyusunan atau revisi."))
            if "review_note" in vals and (
                not self.env.user.has_group(SUPPORT) or any(rec.state != "review" for rec in self)
            ):
                raise AccessError(_("Catatan pemeriksaan hanya dapat diisi Business Support saat tahap pemeriksaan."))
            if "decision_note" in vals and (
                not self.env.user.has_group(CEO) or any(rec.state != "ceo" for rec in self)
            ):
                raise AccessError(_("Catatan keputusan hanya dapat diisi CEO saat tahap keputusan CEO."))
        return super().write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and any(set(vals) & {"state", "approved_snapshot", "approved_by_id", "reviewed_by_id"} for vals in vals_list):
            raise AccessError(_("Laporan baru harus dimulai dari penyusunan."))
        if not self.env.su:
            vals_list = [dict(vals, state="draft", approved_snapshot=False,
                approved_by_id=False, reviewed_by_id=False) for vals in vals_list]
        return super().create(vals_list)

    def unlink(self):
        if not self.env.su and any(rec.state not in ("draft", "revision") for rec in self):
            raise UserError(_("Laporan yang sedang diperiksa atau disetujui tidak dapat dihapus."))
        return super().unlink()

    def action_submit(self):
        return self._transition(ACCT, ("draft", "revision"), "review")

    def action_review(self):
        if any(not (rec.review_note or "").strip() for rec in self):
            raise UserError(_("Isi hasil pemeriksaan sebelum meneruskan ke CEO."))
        return self._transition(SUPPORT, ("review",), "ceo", reviewed_by_id=self.env.user.id)

    def action_revision(self):
        if any(not (rec.review_note or "").strip() for rec in self):
            raise UserError(_("Isi catatan perbaikan."))
        return self._transition(SUPPORT, ("review",), "revision")

    def action_approve(self):
        for rec in self:
            snapshot = {key: rec[key] for key in ("revenue", "cogs", "expense", "profit", "cogs_ratio",
                "opening_cash", "cash_in", "cash_out", "closing_cash")}
            rec._transition(CEO, ("ceo",), "approved", approved_by_id=self.env.user.id, approved_snapshot=snapshot)
        return True

    def action_return(self):
        if any(not (rec.decision_note or "").strip() for rec in self):
            raise UserError(_("Isi alasan pengembalian laporan."))
        return self._transition(CEO, ("ceo",), "revision")

    def action_open_journal_items(self):
        self.ensure_one()
        domain = [("company_id", "=", self.company_id.id), ("parent_state", "=", "posted"),
                  ("date", ">=", self.date_from), ("date", "<=", self.date_to)]
        if self.outlet_id:
            domain.append(("tc_outlet_id", "=", self.outlet_id.id))
        action = self.env["ir.actions.actions"]._for_xml_id("account.action_account_moves_all")
        action.update(domain=domain, context={"group_by": "account_id"})
        return action
