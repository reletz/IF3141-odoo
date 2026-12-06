from odoo import _, api, fields, models, Command
from odoo.exceptions import ValidationError


class TerminalCoffeeOutletAnalytic(models.Model):
    _inherit = "terminal.coffee.outlet"

    pos_journal_id = fields.Many2one("account.journal", string="Jurnal POS", check_company=True,
        domain="[('company_id', '=', company_id), ('type', '=', 'general')]")
    pos_income_account_id = fields.Many2one("account.account", string="Akun Pendapatan POS", check_company=True,
        domain="[('company_id', '=', company_id), ('account_type', '=', 'income')]")
    pos_cash_account_id = fields.Many2one("account.account", string="Akun Kas POS", check_company=True,
        domain="[('company_id', '=', company_id), ('account_type', '=', 'asset_cash')]")
    pos_bank_account_id = fields.Many2one("account.account", string="Akun Nontunai POS", check_company=True,
        domain="[('company_id', '=', company_id), ('account_type', '=', 'asset_cash')]")

    analytic_account_id = fields.Many2one("account.analytic.account", string="Akun Analitik Outlet", check_company=True)


class AccountMove(models.Model):
    _inherit = "account.move"

    tc_outlet_id = fields.Many2one("terminal.coffee.outlet", string="Outlet Terminal Coffee", check_company=True)
    tc_pos_reference = fields.Char(string="Referensi POS Eksternal", copy=False, index=True)

    _sql_constraints = [
        ("tc_pos_company_unique", "unique(company_id, tc_pos_reference)",
         "Referensi penjualan POS ini sudah dicatat pada perusahaan yang sama."),
    ]

    @api.constrains("move_type", "line_ids", "company_id")
    def _check_no_duplicate_pos_invoice(self):
        """Invoice non-POS tidak boleh memakai akun pendapatan POS milik outlet mana pun."""
        invoices = self.filtered(lambda move: move.move_type == "out_invoice")
        if not invoices:
            return
        outlets = self.env["terminal.coffee.outlet"].sudo().search([("company_id", "in", invoices.company_id.ids)])
        for move in invoices:
            pos_accounts = outlets.filtered(lambda o: o.company_id == move.company_id).pos_income_account_id
            if move.line_ids.account_id & pos_accounts:
                raise ValidationError(_("Invoice non-POS tidak boleh memakai akun pendapatan POS. "
                                        "Penjualan POS dicatat lewat integrasi POS."))

    def _post(self, soft=True):
        invoices = self.filtered(lambda move: move.move_type in ("out_invoice", "in_invoice"))
        if invoices.filtered(lambda move: move.move_type == "out_invoice" and not move.tc_outlet_id):
            raise ValidationError(_("Outlet wajib diisi untuk pendapatan non-POS."))
        if invoices.filtered(lambda move: move.move_type == "in_invoice" and not move.tc_outlet_id):
            raise ValidationError(_("Outlet wajib diisi untuk tagihan pemasok."))
        if invoices.filtered(lambda move: move.currency_id.is_zero(move.amount_total)):
            raise ValidationError(_("Nilai harus lebih besar dari nol."))
        return super()._post(soft=soft)


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    tc_outlet_id = fields.Many2one(related="move_id.tc_outlet_id", store=True, index=True)


class ResUsers(models.Model):
    _inherit = "res.users"

    tc_role_ids = fields.Many2many("res.groups", compute="_compute_tc_roles", inverse="_inverse_tc_roles",
        string="Peran Terminal Coffee", groups="base.group_system")
    tc_outlet_ids = fields.Many2many("terminal.coffee.outlet", "res_users_terminal_coffee_outlet_rel",
        "res_users_id", "terminal_coffee_outlet_id", string="Outlet Penugasan", groups="base.group_system")

    @api.depends("groups_id")
    def _compute_tc_roles(self):
        category = self.env.ref("terminal_coffee_finance.module_category_terminal_coffee")
        for user in self:
            user.tc_role_ids = user.groups_id.filtered(lambda group: group.category_id == category)

    def _inverse_tc_roles(self):
        category = self.env.ref("terminal_coffee_finance.module_category_terminal_coffee")
        base_user = self.env.ref("base.group_user")
        for user in self:
            old = user.groups_id.filtered(lambda group: group.category_id == category)
            requested = user.tc_role_ids.filtered(lambda group: group.category_id == category)
            removed = old - requested
            to_remove = removed
            if removed:
                removed_implied = removed.trans_implied_ids
                retained = (user.groups_id - removed - removed_implied) | requested | base_user
                to_remove = removed | (removed_implied - (retained | retained.trans_implied_ids))
            commands = [Command.unlink(group.id) for group in to_remove] + [
                Command.link(group.id) for group in requested - old
            ]
            if commands:
                user.groups_id = commands

    @api.constrains("groups_id", "tc_outlet_ids", "company_ids")
    def _check_tc_access_restrictions(self):
        system_group = self.env.ref("base.group_system", raise_if_not_found=False)
        captain = self.env.ref("terminal_coffee_finance.group_reconciliation_captain", raise_if_not_found=False)
        accounting = self.env.ref("terminal_coffee_finance.group_reconciliation_accounting", raise_if_not_found=False)
        support = self.env.ref("terminal_coffee_finance.group_business_support", raise_if_not_found=False)
        ceo = self.env.ref("terminal_coffee_finance.group_ceo", raise_if_not_found=False)
        closing_roles = self.env["res.groups"].union(*(group for group in (accounting, support, ceo) if group))
        for user in self:
            user_sudo = user.sudo()
            invalid_outlets = user_sudo.tc_outlet_ids.filtered(
                lambda outlet: outlet.company_id not in user_sudo.company_ids
            )
            if invalid_outlets:
                raise ValidationError(_("Outlet penugasan harus termasuk dalam perusahaan yang diizinkan bagi pengguna."))
            user_groups = user_sudo.groups_id
            is_system = bool(system_group and system_group in (user_groups | user_groups.trans_implied_ids))
            if is_system or user_sudo.share:
                continue
            if len(user_groups & closing_roles) > 1:
                raise ValidationError(_(
                    "Pemisahan tugas: pengguna tidak boleh merangkap lebih dari satu peran antara "
                    "Accounting, Kepala Business Support, dan CEO."
                ))
            if captain and accounting and captain in user_groups and accounting in user_groups:
                raise ValidationError(_(
                    "Pemisahan tugas: pengguna tidak boleh merangkap peran Captain dan Accounting."
                ))
