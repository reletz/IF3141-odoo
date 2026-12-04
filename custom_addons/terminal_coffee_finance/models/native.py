from odoo import api, fields, models, Command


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
        for user in self:
            old = user.groups_id.filtered(lambda group: group.category_id == category)
            requested = user.tc_role_ids.filtered(lambda group: group.category_id == category)
            user.groups_id = [Command.unlink(group.id) for group in old - requested] + [
                Command.link(group.id) for group in requested - old]
