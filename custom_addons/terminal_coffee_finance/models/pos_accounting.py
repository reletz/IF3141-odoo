from odoo import Command, _, models
from odoo.exceptions import UserError


class TerminalCoffeePOSAccounting(models.Model):
    _inherit = "terminal.coffee.outlet"

    def _pos_move_values(self, date, reference, cash, non_cash, mapping=None):
        """Shared journal builder for automatic transactions and manual daily CSVs."""
        self.ensure_one()
        journal, income, cash_account, bank = mapping or (
            self.pos_journal_id, self.pos_income_account_id,
            self.pos_cash_account_id, self.pos_bank_account_id,
        )
        if not all((journal, income, cash_account, bank)):
            raise UserError(_("Pemetaan jurnal/pendapatan/kas/nontunai outlet %s belum lengkap.", self.code))
        if any(record.company_id != self.company_id for record in (journal, income, cash_account, bank)):
            raise UserError(_("Semua pemetaan POS harus berasal dari perusahaan outlet."))
        if (not journal.active or journal.type != "general" or income.account_type != "income"
                or any(account.account_type != "asset_cash" for account in (cash_account, bank))
                or any(account.deprecated for account in (income, cash_account, bank))):
            raise UserError(_("Jurnal POS harus umum dan aktif; akun pendapatan/kas/nontunai harus bertipe benar dan aktif."))
        if cash_account == bank:
            raise UserError(_("Gunakan akun kas dan nontunai yang berbeda agar penerimaan dapat ditelusuri."))
        if (
            journal.currency_id and journal.currency_id != self.company_id.currency_id
        ) or any(account.currency_id and account.currency_id != self.company_id.currency_id
                 for account in (income, cash_account, bank)):
            raise UserError(_("Integrasi POS memakai mata uang perusahaan; pemetaan mata uang asing belum didukung."))
        currency = self.company_id.currency_id
        cash, non_cash = currency.round(cash), currency.round(non_cash)
        lines = [Command.create({"account_id": account.id, "name": reference, "debit": amount})
                 for account, amount in ((cash_account, cash), (bank, non_cash)) if amount]
        lines.append(Command.create({"account_id": income.id, "name": "Penjualan POS " + reference,
                                     "credit": cash + non_cash}))
        return {"move_type": "entry", "date": date, "company_id": self.company_id.id,
                "journal_id": journal.id, "tc_outlet_id": self.id,
                "tc_pos_reference": reference, "ref": reference, "line_ids": lines}
