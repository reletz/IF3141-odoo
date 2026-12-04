from odoo import fields, models, Command, _
from odoo.exceptions import UserError


class TerminalCoffeeLedger(models.TransientModel):
    _name = "terminal.coffee.ledger"
    _description = "Buku Besar dari Journal Items Odoo"

    def _compute_display_name(self):
        for rec in self:
            rec.display_name = _("Buku Besar")

    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")
    account_id = fields.Many2one("account.account", string="Akun", required=True,
        domain="[('company_id', '=', company_id)]")
    date_from = fields.Date(string="Dari Tanggal", required=True,
        default=lambda self: fields.Date.context_today(self).replace(day=1))
    date_to = fields.Date(string="Sampai Tanggal", required=True, default=fields.Date.context_today)
    opening_balance = fields.Monetary(string="Saldo Awal", readonly=True)
    closing_balance = fields.Monetary(string="Saldo Akhir", readonly=True)
    line_ids = fields.One2many("terminal.coffee.ledger.line", "wizard_id", string="Mutasi", readonly=True)

    def action_show(self):
        self.ensure_one()
        if self.date_from > self.date_to or self.account_id.company_id != self.company_id:
            raise UserError(_("Periksa periode dan perusahaan akun."))
        domain = [("company_id", "=", self.company_id.id), ("account_id", "=", self.account_id.id),
                  ("parent_state", "=", "posted")]
        Line = self.env["account.move.line"]
        opening = sum(Line.search(domain + [("date", "<", self.date_from)]).mapped("balance"))
        lines = Line.search(domain + [("date", ">=", self.date_from), ("date", "<=", self.date_to)], order="date, id")
        balance, rows = opening, [Command.clear()]
        for line in lines:
            balance += line.balance
            rows.append(Command.create({"move_line_id": line.id, "date": line.date,
                "reference": line.move_id.name, "label": line.name,
                "debit": line.debit, "credit": line.credit, "balance": balance}))
        self.write({"opening_balance": opening, "closing_balance": balance, "line_ids": rows})
        return {"type": "ir.actions.act_window", "res_model": self._name, "res_id": self.id,
            "view_mode": "form", "name": _("Buku Besar"), "target": "current"}


class TerminalCoffeeLedgerLine(models.TransientModel):
    _name = "terminal.coffee.ledger.line"
    _description = "Baris Tampilan Buku Besar"

    wizard_id = fields.Many2one("terminal.coffee.ledger", required=True, ondelete="cascade")
    currency_id = fields.Many2one(related="wizard_id.currency_id")
    move_line_id = fields.Many2one("account.move.line", required=True)
    date = fields.Date(string="Tanggal")
    reference = fields.Char(string="Jurnal")
    label = fields.Char(string="Keterangan")
    debit = fields.Monetary(string="Debit")
    credit = fields.Monetary(string="Kredit")
    balance = fields.Monetary(string="Saldo Berjalan")

    def action_open_source(self):
        self.ensure_one()
        return {"type": "ir.actions.act_window", "res_model": "account.move", "res_id": self.move_line_id.move_id.id,
            "view_mode": "form", "name": _("Journal Entry Odoo"), "target": "current"}
