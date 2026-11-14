from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools.float_utils import float_compare


CAPTAIN = "terminal_coffee_finance.group_reconciliation_captain"
ACCOUNTING = "terminal_coffee_finance.group_reconciliation_accounting"


class TerminalCoffeeReconciliation(models.Model):
    _name = "terminal.coffee.reconciliation"
    _description = "Rekonsiliasi Penjualan Harian Terminal Coffee"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date desc, id desc"
    _check_company_auto = True

    name = fields.Char(string="Nomor Rekonsiliasi", required=True, readonly=True,
                       copy=False, default="New", tracking=True)
    date = fields.Date(string="Tanggal Penjualan", required=True,
                       default=fields.Date.context_today, tracking=True)
    outlet_id = fields.Many2one("terminal.coffee.outlet", string="Outlet",
                               required=True, ondelete="restrict", tracking=True)
    company_id = fields.Many2one(related="outlet_id.company_id", store=True, index=True)
    currency_id = fields.Many2one(related="outlet_id.currency_id", store=True)
    state = fields.Selection([
        ("draft", "Draf Rekap"),
        ("submitted", "Menunggu Pemeriksaan"),
        ("clarification", "Perlu Klarifikasi"),
        ("clarified", "Klarifikasi Dikirim"),
        ("validated", "Tervalidasi"),
    ], string="Status", default="draft", required=True, readonly=True,
        copy=False, tracking=True, index=True, group_expand="_expand_states")
    is_sample = fields.Boolean(string="Data Contoh", default=False, readonly=True, copy=False)
    data_source = fields.Selection([
        ("sample", "Data contoh"), ("manual", "Input manual"),
    ], string="Sumber Data", compute="_compute_data_source", store=True)

    pos_sales_amount = fields.Monetary(string="Penjualan POS", tracking=True,
        help="Total penjualan sesuai rekap POS pada tanggal dan outlet ini.")
    pos_reference = fields.Char(string="Referensi Rekap POS", tracking=True)
    pos_move_id = fields.Many2one("account.move", string="Jurnal POS Odoo", check_company=True,
        domain="[('company_id', '=', company_id), ('state', '=', 'posted'), ('tc_pos_reference', '!=', False)]")
    pos_checked = fields.Boolean(string="Rekap POS telah diperiksa", tracking=True)
    cash_amount = fields.Monetary(string="Penerimaan Kas", tracking=True,
        help="Penerimaan kas dari penjualan; tidak termasuk modal awal laci kas.")
    cash_note = fields.Text(string="Catatan Rekap Kas", tracking=True)
    payment_ids = fields.One2many("terminal.coffee.payment", "reconciliation_id",
                                 string="Pembayaran Nontunai", copy=True)
    non_cash_checked = fields.Boolean(
        string="Pembayaran nontunai telah diperiksa", tracking=True,
        help="Tetap konfirmasi pemeriksaan jika tidak ada pembayaran nontunai.")
    non_cash_amount = fields.Monetary(string="Penerimaan Nontunai",
        compute="_compute_amounts", store=True)
    total_received = fields.Monetary(string="Total Penerimaan",
        compute="_compute_amounts", store=True)
    difference_amount = fields.Monetary(string="Selisih",
        compute="_compute_amounts", store=True,
        help="Penerimaan kas + nontunai dikurangi penjualan POS. Nilai negatif berarti kurang.")
    has_difference = fields.Boolean(compute="_compute_amounts", store=True, string="Ada Selisih")

    clarification_request = fields.Text(string="Permintaan Klarifikasi", tracking=True)
    captain_response = fields.Text(string="Tanggapan Captain", tracking=True)
    validation_note = fields.Text(string="Catatan Hasil Pemeriksaan", tracking=True)
    submitted_by_id = fields.Many2one("res.users", string="Rekap Dikirim oleh", readonly=True)
    submitted_at = fields.Datetime(string="Waktu Pengiriman Rekap", readonly=True)
    validated_by_id = fields.Many2one("res.users", string="Divalidasi oleh", readonly=True)
    validated_at = fields.Datetime(string="Waktu Validasi", readonly=True)

    _sql_constraints = [
        ("outlet_date_unique", "unique(outlet_id, date)",
         "Rekonsiliasi untuk outlet dan tanggal tersebut sudah ada."),
        ("reconciliation_non_negative", "CHECK(cash_amount >= 0 AND pos_sales_amount >= 0)",
         "Nominal penerimaan kas dan penjualan POS tidak boleh negatif."),
    ]

    @api.model
    def _expand_states(self, states, domain, order):
        return [key for key, label in self._fields["state"].selection]

    @api.depends("is_sample")
    def _compute_data_source(self):
        for rec in self:
            rec.data_source = "sample" if rec.is_sample else "manual"

    @api.depends("cash_amount", "pos_sales_amount", "payment_ids.amount", "currency_id")
    def _compute_amounts(self):
        for rec in self:
            rec.non_cash_amount = sum(rec.payment_ids.mapped("amount"))
            rec.total_received = rec.cash_amount + rec.non_cash_amount
            rec.difference_amount = rec.total_received - rec.pos_sales_amount
            rec.has_difference = bool(float_compare(
                rec.difference_amount, 0.0,
                precision_rounding=rec.currency_id.rounding or 0.01,
            ))

    def _check_actor(self, group):
        if not self.env.su and not self.env.user.has_group(group):
            raise AccessError(_("Peran Anda tidak berwenang melakukan tindakan ini."))
        self.check_access_rights("write")
        self.check_access_rule("write")

    def _check_edit_values(self, vals, creating=False):
        if self.env.su:
            return
        captain_fields = {"date", "outlet_id", "cash_amount", "cash_note", "captain_response"}
        accounting_fields = {
            "pos_sales_amount", "pos_reference", "pos_checked", "payment_ids",
            "non_cash_checked", "clarification_request", "validation_note", "pos_move_id",
        }
        allowed = set()
        is_captain = self.env.user.has_group(CAPTAIN)
        is_accounting = self.env.user.has_group(ACCOUNTING)
        if is_captain:
            allowed |= captain_fields
        if is_accounting:
            allowed |= accounting_fields | {"date", "outlet_id"}
        # Chatter manages these fields through normal mail access checks.
        allowed |= {"message_follower_ids", "message_partner_ids", "message_main_attachment_id"}
        default_fields = set()
        if creating:
            if vals.get("name") in (False, "New"):
                default_fields.add("name")
            if vals.get("state") == "draft":
                default_fields.add("state")
            if vals.get("is_sample") is False:
                default_fields.add("is_sample")
            if not vals.get("message_ids"):
                default_fields.add("message_ids")
        forbidden = set(vals) - allowed - default_fields
        if forbidden:
            labels = ", ".join(self._fields[key].string for key in sorted(forbidden))
            raise AccessError(_("Anda tidak berwenang mengubah: %s", labels))
        if creating:
            return
        business_fields = captain_fields | accounting_fields
        if not set(vals) & business_fields:
            return
        for rec in self:
            if rec.state == "validated":
                raise UserError(_("Rekonsiliasi tervalidasi sudah dikunci."))
            if {"date", "outlet_id"} & set(vals) and rec.state != "draft":
                raise UserError(_("Tanggal dan outlet hanya dapat diubah saat draf."))
            if {"cash_amount", "cash_note"} & set(vals) and rec.state not in ("draft", "clarification"):
                raise UserError(_("Rekap kas hanya dapat diubah saat draf atau klarifikasi."))
            if "captain_response" in vals and rec.state != "clarification":
                raise UserError(_("Tanggapan hanya dapat diisi saat diperlukan klarifikasi."))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._check_edit_values(vals, creating=True)
            if vals.get("name", "New") == "New":
                vals["name"] = self.env["ir.sequence"].next_by_code(
                    "terminal.coffee.reconciliation", sequence_date=vals.get("date")
                ) or "New"
        return super().create(vals_list)

    def write(self, vals):
        self._check_edit_values(vals)
        return super().write(vals)

    @api.constrains("cash_amount", "pos_sales_amount")
    def _check_non_negative_amounts(self):
        if any(rec.cash_amount < 0 or rec.pos_sales_amount < 0 for rec in self):
            raise ValidationError(_("Penerimaan kas dan penjualan POS tidak boleh negatif."))

    def unlink(self):
        self._check_actor(ACCOUNTING)
        if any(rec.state != "draft" for rec in self):
            raise UserError(_("Hanya rekonsiliasi draf yang dapat dihapus."))
        return super().unlink()

    def _transition(self, target, extra=None):
        # Called only by the role-checked methods below; no client context bypass.
        return super().write(dict(extra or {}, state=target))

    def action_submit_cash(self):
        self._check_actor(CAPTAIN)
        if any(rec.state != "draft" for rec in self):
            raise UserError(_("Hanya rekap draf yang dapat dikirim."))
        return self._transition("submitted", {
            "submitted_by_id": self.env.user.id, "submitted_at": fields.Datetime.now(),
        })

    def action_load_pos(self):
        self._check_actor(ACCOUNTING)
        for rec in self:
            move = rec.pos_move_id
            if not move or move.state != "posted" or move.tc_outlet_id != rec.outlet_id or move.date != rec.date:
                raise UserError(_("Pilih jurnal POS terposting untuk tanggal dan outlet yang sama."))
            income = move.line_ids.filtered(lambda line: line.account_id.account_type == "income")
            rec.write({"pos_sales_amount": -sum(income.mapped("balance")), "pos_reference": move.tc_pos_reference})
        return True

    def action_request_clarification(self):
        self._check_actor(ACCOUNTING)
        for rec in self:
            if rec.state not in ("submitted", "clarified"):
                raise UserError(_("Klarifikasi hanya dapat diminta pada rekap yang sudah dikirim."))
            if not (rec.clarification_request or "").strip():
                raise UserError(_("Isi permintaan klarifikasi sebelum mengirimkannya ke Captain."))
        return self._transition("clarification", {"captain_response": False})

    def action_send_clarification(self):
        self._check_actor(CAPTAIN)
        for rec in self:
            if rec.state != "clarification":
                raise UserError(_("Rekap ini tidak sedang menunggu klarifikasi."))
            if not (rec.captain_response or "").strip():
                raise UserError(_("Isi tanggapan Captain sebelum mengirim klarifikasi."))
        return self._transition("clarified")

    def action_validate(self):
        self._check_actor(ACCOUNTING)
        for rec in self:
            if rec.state not in ("submitted", "clarified"):
                raise UserError(_("Validasi hanya dapat dilakukan setelah rekap atau klarifikasi dikirim."))
            if not rec.pos_checked or not rec.non_cash_checked:
                raise UserError(_("Periksa rekap POS dan pembayaran nontunai sebelum validasi."))
            if rec.has_difference and (
                rec.state != "clarified" or not (rec.captain_response or "").strip()
                or not (rec.validation_note or "").strip()
            ):
                raise UserError(_("Selisih memerlukan klarifikasi Captain dan catatan hasil pemeriksaan."))
        return self._transition("validated", {
            "validated_by_id": self.env.user.id, "validated_at": fields.Datetime.now(),
        })


class TerminalCoffeePayment(models.Model):
    _name = "terminal.coffee.payment"
    _description = "Pembayaran Nontunai Rekonsiliasi Harian"
    _order = "id"

    reconciliation_id = fields.Many2one("terminal.coffee.reconciliation",
        string="Rekonsiliasi", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="reconciliation_id.company_id", store=True)
    currency_id = fields.Many2one(related="reconciliation_id.currency_id")
    method = fields.Selection([
        ("qris", "QRIS"), ("card", "Kartu Debit / Kredit"),
        ("transfer", "Transfer Bank"), ("other", "Nontunai Lainnya"),
    ], string="Metode Pembayaran", required=True, default="qris")
    reference = fields.Char(string="Referensi / Bukti")
    amount = fields.Monetary(string="Nominal", required=True)

    _sql_constraints = [
        ("payment_amount_non_negative", "CHECK(amount >= 0)",
         "Nominal pembayaran nontunai tidak boleh negatif."),
    ]

    @api.constrains("amount")
    def _check_non_negative_amount(self):
        if any(payment.amount < 0 for payment in self):
            raise ValidationError(_("Nominal pembayaran nontunai tidak boleh negatif."))

    def _check_parents(self, parents):
        if not self.env.su and not self.env.user.has_group(ACCOUNTING):
            raise AccessError(_("Pembayaran nontunai hanya dapat dikelola Accounting."))
        parents.check_access_rights("write")
        parents.check_access_rule("write")
        if any(rec.state == "validated" for rec in parents):
            raise UserError(_("Pembayaran pada rekonsiliasi tervalidasi sudah dikunci."))

    @api.model_create_multi
    def create(self, vals_list):
        self._check_parents(self.env["terminal.coffee.reconciliation"].browse(
            [vals["reconciliation_id"] for vals in vals_list if vals.get("reconciliation_id")]
        ))
        return super().create(vals_list)

    def write(self, vals):
        parents = self.reconciliation_id
        if vals.get("reconciliation_id"):
            parents |= self.env["terminal.coffee.reconciliation"].browse(vals["reconciliation_id"])
        self._check_parents(parents)
        return super().write(vals)

    def unlink(self):
        self._check_parents(self.reconciliation_id)
        return super().unlink()

