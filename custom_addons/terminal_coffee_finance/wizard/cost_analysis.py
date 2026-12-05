from datetime import datetime, time, timedelta
import pytz
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import date_utils

COST_CONTROL = "terminal_coffee_finance.group_cost_control"
PROTECTED_VERIFICATION_FIELDS = {"state", "verified_by_id", "verified_at"}


class TerminalCoffeeCostAnalysis(models.Model):
    _name = "terminal.coffee.cost.analysis"
    _description = "Perbandingan HPP dan Omzet dari Jurnal Odoo"
    _inherit = ["mail.thread"]
    _order = "date_from desc, id desc"

    @api.depends("outlet_id.name", "date_from", "date_to")
    def _compute_display_name(self):
        for rec in self:
            outlet_name = rec.outlet_id.name or _("Seluruh Outlet")
            if rec.date_from and rec.date_to:
                rec.display_name = _(
                    "HPP dan Omzet - %(outlet)s (%(date_from)s s.d. %(date_to)s)",
                    outlet=outlet_name,
                    date_from=rec.date_from,
                    date_to=rec.date_to,
                )
            else:
                rec.display_name = _("HPP dan Omzet - %(outlet)s", outlet=outlet_name)

    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")
    outlet_id = fields.Many2one("terminal.coffee.outlet", domain="[('company_id', '=', company_id)]")
    date_from = fields.Date(string="Dari Tanggal", required=True,
        default=lambda self: date_utils.start_of(fields.Date.context_today(self), "month"))
    date_to = fields.Date(string="Sampai Tanggal", required=True,
        default=lambda self: date_utils.end_of(fields.Date.context_today(self), "month"))
    compare_from = fields.Date(string="Pembanding Dari", required=True,
        default=lambda self: date_utils.start_of(date_utils.subtract(fields.Date.context_today(self), months=1), "month"))
    compare_to = fields.Date(string="Pembanding Sampai", required=True,
        default=lambda self: date_utils.end_of(date_utils.subtract(fields.Date.context_today(self), months=1), "month"))
    state = fields.Selection([("draft", "Belum Diverifikasi"), ("verified", "Terverifikasi")],
        string="Status Verifikasi", default="draft", required=True, readonly=True, copy=False, tracking=True)
    verification_note = fields.Text(string="Catatan Verifikasi", tracking=True)
    verified_by_id = fields.Many2one("res.users", string="Diverifikasi oleh", readonly=True, copy=False)
    verified_at = fields.Datetime(string="Waktu Verifikasi", readonly=True, copy=False)
    can_verify = fields.Boolean(compute="_compute_can_verify")
    revenue = fields.Monetary(string="Omzet", compute="_compute_amounts")
    cogs = fields.Monetary(string="HPP", compute="_compute_amounts")
    ratio = fields.Float(string="HPP / Omzet (%)", compute="_compute_amounts", digits=(12, 2))
    previous_revenue = fields.Monetary(string="Omzet Pembanding", compute="_compute_amounts")
    previous_cogs = fields.Monetary(string="HPP Pembanding", compute="_compute_amounts")
    previous_ratio = fields.Float(string="Rasio Pembanding (%)", compute="_compute_amounts", digits=(12, 2))
    revenue_change = fields.Monetary(string="Perubahan Omzet", compute="_compute_amounts")
    cogs_change = fields.Monetary(string="Perubahan HPP", compute="_compute_amounts")
    ratio_change = fields.Float(string="Perubahan Rasio (poin %)", compute="_compute_amounts", digits=(12, 2))

    @api.depends_context("uid")
    def _compute_can_verify(self):
        allowed = self.env.user.has_group(COST_CONTROL)
        for rec in self:
            rec.can_verify = allowed

    @api.constrains("date_from", "date_to", "compare_from", "compare_to", "outlet_id", "company_id")
    def _check_periods(self):
        for rec in self:
            if rec.date_from > rec.date_to or rec.compare_from > rec.compare_to:
                raise ValidationError(_("Tanggal awal harus sebelum tanggal akhir."))
            if rec.outlet_id and rec.outlet_id.company_id != rec.company_id:
                raise ValidationError(_("Outlet harus berada pada perusahaan yang dipilih."))

    def _journal_domain(self, start, end):
        domain = [("company_id", "=", self.company_id.id), ("parent_state", "=", "posted"),
            ("date", ">=", start), ("date", "<=", end)]
        if self.outlet_id:
            domain.append(("tc_outlet_id", "=", self.outlet_id.id))
        return domain

    def _period_amounts(self, start, end):
        if not start or not end:
            return 0.0, 0.0, 0.0
        domain = self._journal_domain(start, end) + [("account_id.account_type", "in", ("income", "expense_direct_cost"))]
        lines = self.env["account.move.line"].search(domain)
        revenue = -sum(lines.filtered(lambda line: line.account_id.account_type == "income").mapped("balance"))
        cogs = sum(lines.filtered(lambda line: line.account_id.account_type == "expense_direct_cost").mapped("balance"))
        return revenue, cogs, cogs / revenue * 100 if revenue else 0.0

    @api.depends("company_id", "outlet_id", "date_from", "date_to", "compare_from", "compare_to")
    def _compute_amounts(self):
        for rec in self:
            rec.revenue, rec.cogs, rec.ratio = rec._period_amounts(rec.date_from, rec.date_to)
            rec.previous_revenue, rec.previous_cogs, rec.previous_ratio = rec._period_amounts(rec.compare_from, rec.compare_to)
            rec.revenue_change = rec.revenue - rec.previous_revenue
            rec.cogs_change = rec.cogs - rec.previous_cogs
            rec.ratio_change = rec.ratio - rec.previous_ratio

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            if any(set(vals) & PROTECTED_VERIFICATION_FIELDS for vals in vals_list):
                raise AccessError(_("Status verifikasi hanya dapat ditetapkan melalui tombol verifikasi."))
            if not self.env.user.has_group(COST_CONTROL) and any(vals.get("verification_note") for vals in vals_list):
                raise AccessError(_("Catatan verifikasi hanya dapat diisi oleh Cost Control."))
            vals_list = [dict(vals, state="draft", verified_by_id=False, verified_at=False) for vals in vals_list]
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su:
            if PROTECTED_VERIFICATION_FIELDS & set(vals):
                raise AccessError(_("Gunakan tombol verifikasi untuk mengubah status verifikasi."))
            if any(rec.state == "verified" for rec in self):
                raise UserError(_("Analisis HPP yang sudah diverifikasi sudah dikunci."))
            if "verification_note" in vals and not self.env.user.has_group(COST_CONTROL):
                raise AccessError(_("Catatan verifikasi hanya dapat diisi oleh Cost Control."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_verified(self):
        if not self.env.su and any(rec.state != "draft" for rec in self):
            raise UserError(_("Analisis HPP yang sudah diverifikasi tidak dapat dihapus."))

    def action_verify(self):
        if not self.env.su and not self.env.user.has_group(COST_CONTROL):
            raise AccessError(_("Hanya Cost Control yang dapat memverifikasi hasil analisis HPP."))
        self.check_access_rights("write")
        self.check_access_rule("write")
        if any(rec.state != "draft" for rec in self):
            raise UserError(_("Hanya analisis berstatus belum diverifikasi yang dapat diverifikasi."))
        self.sudo().write({
            "state": "verified",
            "verified_by_id": self.env.user.id,
            "verified_at": fields.Datetime.now(),
        })
        return True

    def action_reset_draft(self):
        if not self.env.su and not self.env.user.has_group(COST_CONTROL):
            raise AccessError(_("Hanya Cost Control yang dapat membuka kembali verifikasi analisis HPP."))
        self.check_access_rights("write")
        self.check_access_rule("write")
        if any(rec.state != "verified" for rec in self):
            raise UserError(_("Hanya analisis terverifikasi yang dapat dibuka kembali."))
        self.sudo().write({
            "state": "draft",
            "verified_by_id": False,
            "verified_at": False,
        })
        return True

    def _source_action(self, xmlid, date_field, extra=None, purpose=None):
        self.ensure_one()
        domain = [("company_id", "=", self.company_id.id)] + (extra or [])
        # Native purchase and stock dates are datetimes: include the complete final day.
        if date_field:
            user_tz = pytz.timezone(self.env.context.get("tz") or self.env.user.tz or "UTC")
            def utc_midnight(day):
                return user_tz.localize(datetime.combine(day, time.min)).astimezone(pytz.UTC).replace(tzinfo=None)
            domain += [(date_field, ">=", utc_midnight(self.date_from)),
                       (date_field, "<", utc_midnight(self.date_to + timedelta(days=1)))]
        if self.outlet_id:
            domain += [("tc_outlet_id", "=", self.outlet_id.id)]
        action = self.env["ir.actions.actions"]._for_xml_id(xmlid)
        context = {"default_tc_outlet_id": self.outlet_id.id}
        if purpose:
            context.update(restricted_picking_type_code="internal", default_picking_type_code="internal",
                default_tc_material_purpose=purpose)
        action.update(domain=domain, context=context)
        return action

    def action_purchases(self):
        return self._source_action("purchase.purchase_rfq", "date_order")

    def action_distribution(self):
        return self._source_action("terminal_coffee_finance.action_material_distribution", "scheduled_date",
            [("tc_material_purpose", "=", "distribution")], purpose="distribution")

    def action_consumption(self):
        return self._source_action("terminal_coffee_finance.action_material_consumption", "scheduled_date",
            [("tc_material_purpose", "=", "consumption")], purpose="consumption")

    def action_journal_items(self):
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("account.action_account_moves_all")
        action.update(domain=self._journal_domain(self.date_from, self.date_to) +
            [("account_id.account_type", "in", ("income", "expense_direct_cost"))], context={"group_by": "account_id"})
        return action
