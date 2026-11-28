from odoo import _, api, models
from odoo.exceptions import UserError


class TerminalCoffeeOutletDemo(models.Model):
    _inherit = "terminal.coffee.outlet"

    @api.model
    def _check_demo_database(self):
        if self.env.cr.dbname != "odoo_demo":
            raise UserError(_("Data contoh Terminal Coffee hanya dimuat pada database odoo_demo."))
        company = self.env.ref("base.main_company")
        if company.chart_template != "id" or company.currency_id.name != "IDR":
            raise UserError(_("Siapkan daftar akun Indonesia dan mata uang IDR sebelum memuat data demo."))
        outlets = self.search([("company_id", "=", company.id), ("code", "in", ("DU", "MAKMUR"))])
        if set(outlets.mapped("code")) != {"DU", "MAKMUR"} or any(
            outlet.pos_journal_id.code != "TCPOS" or outlet.pos_journal_id.type != "general"
            for outlet in outlets
        ):
            raise UserError(_("Data demo memerlukan outlet DU dan Makmur dengan jurnal umum TCPOS."))
        return outlets

    @api.model
    def _set_demo_pos_accounts(self, cash_du, cash_makmur, bank, income):
        outlets = self._check_demo_database()
        cash_by_outlet = {"DU": cash_du, "MAKMUR": cash_makmur}
        for outlet in outlets:
            outlet.write({
                "pos_cash_account_id": cash_by_outlet[outlet.code],
                "pos_bank_account_id": bank,
                "pos_income_account_id": income,
            })
