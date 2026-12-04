from odoo import fields, models


class TerminalCoffeeOutlet(models.Model):
    _name = "terminal.coffee.outlet"
    _description = "Outlet Terminal Coffee"
    _order = "code, name"
    _check_company_auto = True

    name = fields.Char(string="Nama Outlet", required=True)
    code = fields.Char(string="Kode Outlet", required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company", string="Perusahaan", required=True,
        default=lambda self: self.env.company,
    )
    currency_id = fields.Many2one(
        "res.currency", string="Mata Uang", required=True,
        default=lambda self: self.env.ref("base.IDR"),
    )
    captain_ids = fields.Many2many(
        "res.users", string="Captain yang Bertugas",
        domain="[('share', '=', False)]",
        groups="terminal_coffee_finance.group_reconciliation_accounting",
    )

    _sql_constraints = [
        ("outlet_code_company_unique", "unique(company_id, code)",
         "Kode outlet harus unik dalam perusahaan yang sama."),
    ]
