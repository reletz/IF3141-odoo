"""Small policy layer over native base_import/account.move, not a second importer."""

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class ResCompanyHistoricalMigration(models.Model):
    _inherit = "res.company"

    tc_history_opening_date = fields.Date(string="Tanggal Saldo Awal Migrasi")
    tc_history_cutoff_date = fields.Date(string="Batas Migrasi Historis")

    @api.constrains("tc_history_opening_date", "tc_history_cutoff_date")
    def _check_tc_history_dates(self):
        for company in self:
            opening, cutoff = company.tc_history_opening_date, company.tc_history_cutoff_date
            if bool(opening) != bool(cutoff) or (opening and opening >= cutoff):
                raise ValidationError(_("Isi tanggal saldo awal dan batas migrasi; batas migrasi harus setelah saldo awal."))
            moves = self.env["account.move"].sudo().search([
                ("company_id", "=", company.id), ("tc_history_kind", "!=", False)])
            moves._check_tc_history_period()
            if cutoff and self.env["terminal.coffee.pos.transaction"].sudo().search_count([
                ("company_id", "=", company.id), ("date", "<=", cutoff)]):
                raise ValidationError(_("Batas migrasi tidak boleh menimpa transaksi POS yang sudah diterima."))


class AccountMoveHistoricalMigration(models.Model):
    _inherit = "account.move"

    tc_history_kind = fields.Selection([
        ("opening", "Saldo Awal"), ("transaction", "Transaksi Historis")],
        string="Jenis Data Migrasi", copy=False, index=True)

    @api.constrains("tc_history_kind", "date", "company_id", "tc_outlet_id", "move_type", "tc_pos_reference")
    def _check_tc_history_period(self):
        for move in self.filtered("tc_history_kind"):
            company = move.company_id
            opening, cutoff = company.tc_history_opening_date, company.tc_history_cutoff_date
            if not opening or not cutoff:
                raise ValidationError(_("Tetapkan tanggal saldo awal dan batas migrasi pada perusahaan terlebih dahulu."))
            if not move.tc_outlet_id or move.move_type != "entry" or move.tc_pos_reference:
                raise ValidationError(_("Migrasi memerlukan jurnal umum, outlet, dan tidak boleh diberi referensi POS operasional."))
            if (move.tc_history_kind == "opening" and move.date != opening) or (
                move.tc_history_kind == "transaction" and not opening < move.date <= cutoff
            ):
                raise ValidationError(_("Tanggal migrasi tidak sesuai: saldo awal tepat pada %s; transaksi setelahnya sampai %s.", opening, cutoff))

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get("tc_history_import") and any(not vals.get("tc_history_kind") for vals in vals_list):
            raise ValidationError(_("Isi kolom tc_history_kind (opening/transaction) untuk impor historis."))
        return super().create(vals_list)

    def write(self, vals):
        if self.env.context.get("import_file"):
            comparable = dict(vals)
            if "date" in comparable:
                comparable["date"] = fields.Date.to_date(comparable["date"])
            for move in self.filtered(lambda item: item.tc_history_kind and item.state == "posted"):
                if any(self._field_will_change(move, comparable, key) for key in (
                    "date", "journal_id", "company_id", "tc_outlet_id", "ref", "tc_history_kind", "state"
                ) if key in vals):
                    raise UserError(_("Impor ulang tidak boleh mengubah jurnal historis terposting. Gunakan prosedur koreksi Accounting."))
        if "tc_history_kind" in vals and any(move.tc_history_kind and vals["tc_history_kind"] != move.tc_history_kind for move in self):
            raise UserError(_("Jenis data migrasi yang sudah ditetapkan tidak dapat diganti/dihapus."))
        return super().write(vals)

    @api.model
    def load(self, fields, data):
        if self.env.context.get("tc_history_import"):
            if not {"id", "tc_history_kind", "line_ids/id"} <= set(fields):
                return {"ids": False, "nextrow": 0, "messages": [{"type": "error", "message": _(
                    "Impor historis memerlukan External ID jurnal (id), jenis migrasi (tc_history_kind), dan External ID tiap baris (line_ids/id).")}]}
            line_id = fields.index("line_ids/id")
            if any(not row[line_id] for row in data):
                return {"ids": False, "nextrow": 0, "messages": [{"type": "error", "message": _("External ID tiap baris jurnal wajib diisi agar impor ulang aman.")}]}
            move_id, kind = fields.index("id"), fields.index("tc_history_kind")
            if not data or not data[0][move_id] or any(row[kind] and not row[move_id] for row in data):
                return {"ids": False, "nextrow": 0, "messages": [{"type": "error", "message": _("External ID setiap jurnal induk wajib diisi.")}]}
        return super().load(fields, data)

    def _post(self, soft=True):
        self._check_tc_history_period()
        return super()._post(soft=soft)


class AccountMoveLineHistoricalMigration(models.Model):
    _inherit = "account.move.line"

    def write(self, vals):
        if self.env.context.get("import_file"):
            for line in self.filtered(lambda item: item.move_id.tc_history_kind and item.parent_state == "posted"):
                if any(self.env["account.move"]._field_will_change(line, vals, key) for key in (
                    "account_id", "debit", "credit", "balance", "amount_currency", "currency_id", "move_id", "name"
                ) if key in vals):
                    raise UserError(_("Impor ulang tidak boleh mengubah baris historis terposting."))
        return super().write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get("import_file"):
            moves = self.env["account.move"].browse([vals["move_id"] for vals in vals_list if vals.get("move_id")])
            if any(move.tc_history_kind and move.state == "posted" for move in moves):
                raise UserError(_("Impor ulang tidak boleh menambah baris pada jurnal historis terposting. Pertahankan External ID setiap baris."))
        return super().create(vals_list)
