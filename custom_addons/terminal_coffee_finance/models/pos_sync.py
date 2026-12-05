import hashlib
import json
import logging
import re
from datetime import timedelta
from urllib.parse import urlsplit

import requests

from odoo import Command, _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from ..services.pos_provider import fetch_transactions, normalize_transaction


_logger = logging.getLogger(__name__)


class TerminalCoffeePOSConnector(models.Model):
    _name = "terminal.coffee.pos.connector"
    _description = "Koneksi POS Eksternal"
    _check_company_auto = True

    name = fields.Char(required=True, default="POS Terminal Coffee")
    active = fields.Boolean(default=False, help="Aktifkan setelah pemetaan outlet diperiksa.")
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    source_key = fields.Char(required=True, default="mock-pos", copy=False)
    base_url = fields.Char(required=True, default="http://mock-pos:8080")
    date_from = fields.Date(required=True, string="Awal Periode POS")
    date_to = fields.Date(string="Akhir Periode POS", help="Kosong: sampai kemarin di Asia/Jakarta.")
    last_sync = fields.Datetime(readonly=True)
    last_result = fields.Text(readonly=True)
    transaction_ids = fields.One2many("terminal.coffee.pos.transaction", "connector_id", readonly=True)
    run_ids = fields.One2many("terminal.coffee.pos.sync.run", "connector_id", readonly=True)

    _sql_constraints = [
        ("pos_source_company_unique", "unique(company_id, source_key)", "Sumber POS harus unik per perusahaan."),
    ]

    @api.constrains("base_url", "source_key", "date_from", "date_to")
    def _check_configuration(self):
        for record in self:
            url = urlsplit(record.base_url)
            if (url.scheme not in ("http", "https") or not url.hostname or url.username or url.password
                    or url.query or url.fragment):
                raise ValidationError(_("Gunakan URL HTTP(S) tanpa kredensial, query, atau fragmen."))
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", record.source_key):
                raise ValidationError(_("Kode sumber maksimal 40 karakter (huruf, angka, _ atau -)."))
            if record.date_to and record.date_to < record.date_from:
                raise ValidationError(_("Akhir periode POS tidak boleh sebelum awal periode."))

    def write(self, vals):
        if {"company_id", "source_key", "date_from"} & vals.keys():
            for record in self:
                if record.transaction_ids and any(
                    key in vals and str(vals[key]) != str(record[key].id if key == "company_id" else record[key])
                    for key in ("company_id", "source_key", "date_from")
                ):
                    raise UserError(_("Perusahaan, sumber, dan awal periode terkunci setelah transaksi diterima."))
        return super().write(vals)

    def action_sync(self):
        self.ensure_one()
        if not self.env.user.has_group("terminal_coffee_finance.group_reconciliation_accounting"):
            raise AccessError(_("Sinkronisasi POS hanya dapat dijalankan Accounting."))
        self.check_access_rights("write")
        self.check_access_rule("write")
        if not self.active:
            raise UserError(_("Aktifkan koneksi POS terlebih dahulu."))
        self.with_company(self.company_id)._sync()
        return {"type": "ir.actions.client", "tag": "display_notification", "params": {
            "title": _("Sinkronisasi POS"), "message": self.last_result,
            "sticky": True, "type": "info", "next": {"type": "ir.actions.client", "tag": "reload"},
        }}

    @api.model
    def _cron_sync(self):
        # A real Accounting service user, with normal company ACLs, owns the cron.
        for connector in self.search([]):
            try:
                with self.env.cr.savepoint():
                    connector.with_company(connector.company_id)._sync()
            except Exception:
                _logger.exception("POS connector %s failed; other connectors will continue", connector.id)

    def _fetch_transactions(self, date_to):
        self.ensure_one()
        return fetch_transactions(self.base_url, self.date_from, date_to)

    def _sync(self):
        self.ensure_one()
        # Serialize all connectors for this company; do not race another worker's snapshot.
        self.env.cr.execute("SELECT pg_try_advisory_xact_lock(%s, %s)", (1413697615, self.company_id.id))
        if not self.env.cr.fetchone()[0]:
            raise UserError(_("Sinkronisasi perusahaan ini sedang berjalan. Coba lagi pada jadwal berikutnya."))
        errors, received, duplicates, generated = [], 0, 0, 0
        status = "ok"
        yesterday = fields.Date.context_today(self.with_context(tz="Asia/Jakarta")) - timedelta(days=1)
        date_to = min(self.date_to or yesterday, yesterday)
        try:
            if date_to < self.date_from:
                raise UserError(_("Belum ada hari penjualan yang selesai dalam periode koneksi."))
            cutoff = self.company_id.tc_history_cutoff_date
            if cutoff and self.date_from <= cutoff:
                raise UserError(_("Awal periode POS harus setelah tanggal batas migrasi historis."))
            rows = self._fetch_transactions(date_to)
            Transaction = self.env["terminal.coffee.pos.transaction"]
            for index, row in enumerate(rows, 1):
                try:
                    with self.env.cr.savepoint():
                        values = normalize_transaction(row)
                        date = fields.Date.to_date(values["date"])
                        if not self.date_from <= date <= date_to:
                            raise ValueError("Tanggal transaksi di luar periode yang diminta.")
                        outlet = self.env["terminal.coffee.outlet"].search([
                            ("company_id", "=", self.company_id.id), ("code", "=", values.pop("outlet_code"))], limit=1)
                        if not outlet:
                            raise ValueError("Kode outlet tidak dikenal/aktif pada perusahaan koneksi.")
                        if outlet.currency_id != self.company_id.currency_id or (
                            values["amount"] != self.company_id.currency_id.round(values["amount"])
                        ):
                            raise ValueError("Nominal/mata uang tidak sesuai presisi mata uang perusahaan.")
                        values.update(outlet_id=outlet.id, date=date)
                        existing = Transaction.search([("connector_id", "=", self.id),
                                                       ("external_id", "=", values["external_id"])], limit=1)
                        if existing:
                            if (existing.outlet_id != outlet or existing.date != date
                                    or existing.payment_method != values["payment_method"]
                                    or existing.amount != values["amount"]):
                                raise ValueError("ID transaksi pernah diterima dengan isi berbeda; koreksi sumber perlu ditinjau Accounting.")
                            duplicates += 1
                        else:
                            # Raw audit data is read-only to users. Only this validated pipeline writes it.
                            Transaction.sudo().create(dict(values, connector_id=self.id))
                            received += 1
                except (ValueError, TypeError, UserError) as exc:
                    errors.append("Baris %s: %s" % (index, str(exc)))
            # Retry pending records even if a previous API request stored them without a valid mapping.
            pending = Transaction.search([("connector_id", "=", self.id), ("move_id", "=", False)])
            for outlet_id, date in sorted({(tx.outlet_id.id, tx.date) for tx in pending}):
                try:
                    with self.env.cr.savepoint():
                        self._generate_day(outlet_id, date)
                        generated += 1
                except UserError as exc:
                    errors.append("Outlet %s, %s: %s" % (outlet_id, date, str(exc)))
        except (requests.RequestException, ValueError, UserError) as exc:
            status = "error"
            # Never persist response bodies or possible credentials from HTTP exception strings.
            errors.append(str(exc) if isinstance(exc, UserError) else
                          "Koneksi/format POS gagal (%s). Periksa API, periode, dan pemetaan." % type(exc).__name__)
            _logger.warning("POS connector %s: %s", self.id, type(exc).__name__)
        if errors and status != "error":
            status = "partial"
        summary = _("%s transaksi baru; %s duplikat; %s jurnal dibuat/diperbarui; %s kesalahan.",
                    received, duplicates, generated, len(errors))
        detail = summary + ("\n" + "\n".join(errors[:100]) if errors else "")
        self.env["terminal.coffee.pos.sync.run"].sudo().create({
            "connector_id": self.id, "status": status, "received": received, "duplicates": duplicates,
            "generated": generated, "error_count": len(errors), "detail": detail,
        })
        self.write({"last_sync": fields.Datetime.now(), "last_result": detail})

    def _generate_day(self, outlet_id, date):
        self.ensure_one()
        transactions = self.env["terminal.coffee.pos.transaction"].search([
            ("connector_id", "=", self.id), ("outlet_id", "=", outlet_id), ("date", "=", date)])
        outlet = self.env["terminal.coffee.outlet"].browse(outlet_id)
        reference = "%s/API/%s/%s" % (outlet.code, self.source_key, date)
        Move = self.env["account.move"]
        move = Move.search([("company_id", "=", self.company_id.id), ("tc_pos_reference", "=", reference)], limit=1)
        conflicting = Move.search_count([
            ("company_id", "=", self.company_id.id), ("tc_outlet_id", "=", outlet_id), ("date", "=", date),
            ("tc_pos_reference", "!=", False), ("id", "!=", move.id or 0)])
        if conflicting:
            raise UserError(_("Jurnal POS lain sudah ada pada outlet/tanggal ini. Periksa tumpang tindih sumber."))
        if move and (move.state != "draft" or self.env["terminal.coffee.reconciliation"].search_count([
            ("pos_move_id", "=", move.id)])):
            raise UserError(_("Transaksi terlambat disimpan sebagai tertunda. Jurnal sudah diposting/direkonsiliasi; Accounting perlu meninjau sebelum sinkronisasi ulang."))
        if move and (move.tc_pos_connector_id != self or move.tc_pos_signature != move._tc_pos_signature()):
            raise UserError(_("Jurnal POS telah diubah manual; periksa sumber sebelum memperbarui."))
        cash = sum(tx.amount for tx in transactions if tx.payment_method == "cash")
        non_cash = sum(tx.amount for tx in transactions if tx.payment_method != "cash")
        values = outlet._pos_move_values(date, reference, cash, non_cash)
        if move:
            values["line_ids"] = [Command.clear()] + values["line_ids"]
            move.write(values)
        else:
            move = Move.create(dict(values, tc_pos_connector_id=self.id))
        move.tc_pos_signature = move._tc_pos_signature()
        transactions.sudo().write({"move_id": move.id})


class TerminalCoffeePOSTransaction(models.Model):
    _name = "terminal.coffee.pos.transaction"
    _description = "Transaksi Sumber POS"
    _rec_name = "external_id"
    _order = "date desc, id desc"
    _check_company_auto = True

    connector_id = fields.Many2one("terminal.coffee.pos.connector", required=True, ondelete="restrict", check_company=True)
    company_id = fields.Many2one(related="connector_id.company_id", store=True, index=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    external_id = fields.Char(required=True, index=True)
    date = fields.Date(required=True, index=True)
    outlet_id = fields.Many2one("terminal.coffee.outlet", required=True, check_company=True, ondelete="restrict")
    amount = fields.Monetary(required=True)
    payment_method = fields.Selection([(key, label) for key, label in (
        ("cash", "Tunai"), ("non_cash", "Nontunai"), ("qris", "QRIS"), ("card", "Kartu"), ("transfer", "Transfer"))], required=True)
    move_id = fields.Many2one("account.move", check_company=True, ondelete="restrict", string="Jurnal Harian")

    _sql_constraints = [
        ("pos_transaction_unique", "unique(connector_id, external_id)", "Transaksi POS ini sudah diterima."),
        ("pos_transaction_positive", "CHECK(amount > 0)", "Nominal transaksi POS harus positif."),
    ]


class TerminalCoffeePOSSyncRun(models.Model):
    _name = "terminal.coffee.pos.sync.run"
    _description = "Riwayat Sinkronisasi POS"
    _order = "id desc"

    connector_id = fields.Many2one("terminal.coffee.pos.connector", required=True, ondelete="restrict")
    company_id = fields.Many2one(related="connector_id.company_id", store=True, index=True)
    status = fields.Selection([("ok", "Berhasil"), ("partial", "Sebagian/Tertunda"), ("error", "Gagal")], required=True)
    received = fields.Integer(string="Transaksi Baru")
    duplicates = fields.Integer(string="Duplikat")
    generated = fields.Integer(string="Jurnal Dibuat/Diperbarui")
    error_count = fields.Integer(string="Kesalahan")
    detail = fields.Text()


class AccountMovePOSSource(models.Model):
    _inherit = "account.move"

    tc_pos_connector_id = fields.Many2one("terminal.coffee.pos.connector", copy=False, readonly=True,
                                        check_company=True, ondelete="restrict")
    tc_pos_signature = fields.Char(copy=False, readonly=True)
    tc_pos_transaction_ids = fields.One2many("terminal.coffee.pos.transaction", "move_id", readonly=True)

    def _tc_pos_signature(self):
        self.ensure_one()
        values = [str(self.date), self.journal_id.id, self.tc_outlet_id.id, self.tc_pos_reference, self.ref,
                  sorted((line.account_id.id, line.debit, line.credit) for line in self.line_ids)]
        return hashlib.sha256(json.dumps(values).encode()).hexdigest()

    def _post(self, soft=True):
        for move in self.filtered("tc_pos_connector_id"):
            if move.tc_pos_signature != move._tc_pos_signature() or self.env["terminal.coffee.pos.transaction"].sudo().search_count([
                ("connector_id", "=", move.tc_pos_connector_id.id), ("outlet_id", "=", move.tc_outlet_id.id),
                ("date", "=", move.date), ("move_id", "=", False),
            ]):
                raise UserError(_("Jurnal POS berbeda dari sumber atau masih memiliki transaksi tertunda. Periksa lalu sinkronkan ulang sebelum posting."))
        return super()._post(soft=soft)
