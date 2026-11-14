import base64
import csv
import io
import math
from odoo import api, fields, models, Command, _
from odoo.exceptions import UserError


class TerminalCoffeePOSImport(models.TransientModel):
    _name = "terminal.coffee.pos.import"
    _description = "Pemetaan Rekap POS ke Journal Entry Odoo"

    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    outlet_id = fields.Many2one("terminal.coffee.outlet", string="Outlet", required=True,
        domain="[('company_id', '=', company_id)]")
    file_data = fields.Binary(string="Rekap POS (CSV)", required=True)
    file_name = fields.Char(string="Nama Berkas")
    journal_id = fields.Many2one("account.journal", string="Jurnal Penjualan POS", required=True,
        domain="[('company_id', '=', company_id), ('type', '=', 'general')]")
    sales_account_id = fields.Many2one("account.account", string="Akun Pendapatan", required=True,
        domain="[('company_id', '=', company_id), ('account_type', '=', 'income')]")
    cash_account_id = fields.Many2one("account.account", string="Akun Kas", required=True,
        domain="[('company_id', '=', company_id), ('account_type', '=', 'asset_cash')]")
    bank_account_id = fields.Many2one("account.account", string="Akun Nontunai", required=True,
        domain="[('company_id', '=', company_id), ('account_type', '=', 'asset_cash')]")
    result_note = fields.Text(string="Hasil Pemetaan", readonly=True)

    @api.onchange("outlet_id")
    def _onchange_outlet_mapping(self):
        if self.outlet_id:
            self.journal_id = self.outlet_id.pos_journal_id
            self.sales_account_id = self.outlet_id.pos_income_account_id
            self.cash_account_id = self.outlet_id.pos_cash_account_id
            self.bank_account_id = self.outlet_id.pos_bank_account_id

    def action_import(self):
        self.ensure_one()
        if self.outlet_id.company_id != self.company_id or any(item.company_id != self.company_id
                for item in (self.journal_id, self.sales_account_id, self.cash_account_id, self.bank_account_id)):
            raise UserError(_("Semua pemetaan harus berasal dari perusahaan yang sama."))
        try:
            data = base64.b64decode(self.file_data)
            if len(data) > 2_000_000:
                raise ValueError("Berkas dibatasi 2 MB.")
            reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")))
            if not {"reference", "date", "cash", "non_cash"} <= set(reader.fieldnames or []):
                raise ValueError("Gunakan kolom reference,date,cash,non_cash.")
            rows = list(reader)
            if not rows or len(rows) > 1000:
                raise ValueError("Gunakan 1 sampai 1000 rekap.")
            parsed = []
            for row in rows:
                reference = (row.get("reference") or "").strip()
                date = fields.Date.to_date(row["date"])
                cash, non_cash = float(row["cash"] or 0), float(row["non_cash"] or 0)
                if not reference or not date or not all(math.isfinite(v) and v >= 0 for v in (cash, non_cash)) or cash + non_cash <= 0:
                    raise ValueError("Referensi, tanggal, dan nominal harus valid.")
                parsed.append((reference, date, cash, non_cash))
        except (ValueError, UnicodeError, csv.Error, TypeError) as exc:
            raise UserError(_("Rekap POS belum dapat diproses: %s", str(exc))) from exc
        created, duplicates = self.env["account.move"], 0
        with self.env.cr.savepoint():
            for reference, date, cash, non_cash in parsed:
                key = "%s/%s" % (self.outlet_id.code, reference)
                if self.env["account.move"].search_count([("company_id", "=", self.company_id.id), ("tc_pos_reference", "=", key)]):
                    duplicates += 1
                    continue
                commands = []
                for account, value in [(self.cash_account_id, cash), (self.bank_account_id, non_cash)]:
                    if value:
                        commands.append(Command.create({"account_id": account.id, "name": reference, "debit": value}))
                commands.append(Command.create({"account_id": self.sales_account_id.id,
                    "name": "Penjualan POS " + reference, "credit": cash + non_cash}))
                created |= self.env["account.move"].create({"move_type": "entry", "date": date,
                    "company_id": self.company_id.id, "journal_id": self.journal_id.id,
                    "tc_outlet_id": self.outlet_id.id, "tc_pos_reference": key, "ref": reference, "line_ids": commands})
        self.result_note = _("%s jurnal draf Odoo dibuat; %s rekap duplikat dilewati. Jurnal diperiksa Accounting sebelum posting.", len(created), duplicates)
        action = self.env["ir.actions.actions"]._for_xml_id("account.action_move_journal_line")
        action.update(domain=[("id", "in", created.ids)] if created else [("company_id", "=", self.company_id.id),
            ("tc_outlet_id", "=", self.outlet_id.id), ("tc_pos_reference", "!=", False)], context={"default_move_type": "entry"})
        return action
