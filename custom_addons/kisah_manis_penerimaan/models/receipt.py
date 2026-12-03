"""FR-07: pemeriksaan penerimaan dan retur dengan mutasi native Odoo."""
import math

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools.float_utils import float_compare


def _positive(qty):
    return math.isfinite(qty) and qty >= 0


class ReceiptInspection(models.Model):
    _name = "km.receipt.inspection"
    _description = "Pemeriksaan Penerimaan Bahan"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    name = fields.Char(string="Nomor Pemeriksaan", default="Baru", readonly=True, copy=False)
    branch_id = fields.Many2one("km.branch", string="Gerai", required=True,
                                default=lambda s: s.env.user.km_branch_ids[:1])
    purchase_id = fields.Many2one("purchase.order", string="Pesanan Pembelian", required=True,
                                  domain="[('state', 'in', ['purchase', 'done'])]")
    picking_id = fields.Many2one("stock.picking", string="Dokumen Penerimaan", required=True,
                                 domain="[('picking_type_id.code', '=', 'incoming')]")
    inspector_id = fields.Many2one("res.users", string="Petugas Pemeriksa", default=lambda s: s.env.user,
                                   required=True)
    inspection_date = fields.Datetime(string="Waktu Pemeriksaan", default=fields.Datetime.now)
    line_ids = fields.One2many("km.receipt.inspection.line", "inspection_id", string="Hasil Pemeriksaan")
    state = fields.Selection([("draft", "Draf"), ("checked", "Diperiksa"),
                              ("validated", "Tervalidasi")], default="draft", required=True, tracking=True)
    note = fields.Text(string="Catatan Tindak Lanjut Pemasok")
    return_ids = fields.One2many("km.material.return", "inspection_id", string="Retur Terkait")

    _sql_constraints = [
        ("unique_receipt", "unique(picking_id)", "Setiap dokumen penerimaan hanya boleh memiliki satu pemeriksaan."),
    ]

    @api.onchange("purchase_id")
    def _onchange_purchase(self):
        self.picking_id = False
        self.line_ids = [(5, 0, 0)]
        if self.purchase_id:
            orders = self.purchase_id.picking_ids.filtered(
                lambda p: p.picking_type_id.code == "incoming" and p.state != "cancel")
            if orders:
                self.picking_id = orders[0]
                self.line_ids = [(0, 0, {"purchase_line_id": m.purchase_line_id.id,
                                          "received_qty": m.product_uom_qty,
                                          "accepted_qty": m.product_uom_qty,
                                          "rejected_qty": 0}) for m in orders[0].move_ids_without_package
                                 if m.purchase_line_id and m.state != "cancel"]
            branch = self.env["km.branch"].search([
                ("stock_warehouse_id", "=", self.purchase_id.picking_type_id.warehouse_id.id)], limit=1)
            if branch:
                self.branch_id = branch

    @api.onchange("picking_id")
    def _onchange_picking(self):
        self.line_ids = [(5, 0, 0)]
        if self.picking_id:
            self.line_ids = [(0, 0, {"purchase_line_id": m.purchase_line_id.id,
                                      "received_qty": m.product_uom_qty,
                                      "accepted_qty": m.product_uom_qty,
                                      "rejected_qty": 0}) for m in self.picking_id.move_ids_without_package
                             if m.purchase_line_id and m.state != "cancel"]

    def _check_scope(self):
        if self.env.su or self.env.user.has_group("base.group_system"):
            return
        for rec in self:
            if rec.branch_id not in self.env.user.km_branch_ids:
                raise AccessError(_("Penerimaan di luar cakupan gerai pengguna."))

    @api.constrains("purchase_id", "picking_id", "branch_id")
    def _check_references(self):
        for rec in self:
            if rec.purchase_id.state not in ("purchase", "done"):
                raise ValidationError(_("Hanya pesanan pembelian terkonfirmasi yang dapat digunakan."))
            if rec.picking_id.picking_type_id.code != "incoming":
                raise ValidationError(_("Dokumen harus berupa penerimaan dari pemasok."))
            if rec.picking_id not in rec.purchase_id.picking_ids:
                raise ValidationError(_("Dokumen penerimaan tidak berasal dari pesanan yang dipilih."))
            wh = rec.purchase_id.picking_type_id.warehouse_id
            if rec.branch_id.stock_warehouse_id and wh != rec.branch_id.stock_warehouse_id:
                raise ValidationError(_("Gerai penerimaan tidak cocok dengan gudang pesanan."))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "Baru") == "Baru":
                vals["name"] = self.env["ir.sequence"].next_by_code("km.receipt.inspection") or "Baru"
        records = super().create(vals_list)
        records._check_scope()
        return records

    def write(self, vals):
        immutable = {"purchase_id", "picking_id", "branch_id", "line_ids", "inspector_id"}
        if any(r.state != "draft" for r in self) and set(vals) & immutable:
            raise UserError(_("Pemeriksaan yang sudah diproses tidak dapat diubah."))
        result = super().write(vals)
        self._check_scope()
        return result

    def action_check(self):
        for rec in self:
            rec._check_scope()
            rec._check_references()
            if rec.state != "draft" or not rec.line_ids:
                raise UserError(_("Pemeriksaan harus Draf dan memiliki rincian."))
            purchase_lines = rec.picking_id.move_ids_without_package.filtered(
                lambda m: m.state != "cancel" and m.purchase_line_id).mapped("purchase_line_id")
            if set(rec.line_ids.mapped("purchase_line_id").ids) != set(purchase_lines.ids):
                raise UserError(_("Rincian pemeriksaan harus sesuai dengan rincian dokumen penerimaan."))
            rec.line_ids._check_quantities()
            rec.state = "checked"

    def action_open_picking(self):
        self.ensure_one()
        return {"type": "ir.actions.act_window", "name": _("Validasi Penerimaan di Inventory"),
                "res_model": "stock.picking", "res_id": self.picking_id.id,
                "view_mode": "form", "target": "current"}

    def action_finalize(self):
        """Dokumen stock.picking harus sudah Done. Tidak membuat stock.move tambahan."""
        for rec in self:
            rec._check_scope()
            if rec.state != "checked":
                raise UserError(_("Selesaikan pemeriksaan sebelum melakukan konfirmasi."))
            # Semua bahan ditolak sebelum masuk stok: Odoo tidak dapat memvalidasi
            # stock.picking dengan kuantitas nol. Selesaikan catatan pemeriksaan
            # tanpa memutasi stok. PO/picking native tetap terbuka untuk tindak lanjut.
            if rec.line_ids and all(float_compare(
                    line.accepted_qty, 0.0,
                    precision_rounding=line.uom_id.rounding or 0.0001) == 0
                    for line in rec.line_ids):
                if rec.picking_id.state == "done" or any(
                        move.state == "done" and move.quantity > 0
                        for move in rec.picking_id.move_ids_without_package):
                    raise ValidationError(_(
                        "Dokumen Inventory sudah mencatat penerimaan. "
                        "Pemeriksaan penolakan seluruhnya tidak boleh membukukan stok."))
                rec.state = "validated"
                continue
            if rec.picking_id.state != "done":
                raise UserError(_("Validasi jumlah yang layak di Inventory terlebih dahulu."))
            for line in rec.line_ids:
                accepted = sum(m.product_uom._compute_quantity(m.quantity, line.purchase_line_id.product_uom)
                               for m in rec.picking_id.move_ids_without_package
                               if m.state == "done" and m.purchase_line_id == line.purchase_line_id)
                rounding = line.purchase_line_id.product_uom.rounding
                if float_compare(accepted, line.accepted_qty, precision_rounding=rounding):
                    raise ValidationError(_(
                        "Jumlah tervalidasi untuk %(product)s adalah %(actual)s, bukan jumlah layak %(planned)s. "
                        "Sesuaikan jumlah di dokumen Inventory; jangan tambahkan stok dua kali.",
                        product=line.product_id.display_name, actual=accepted, planned=line.accepted_qty))
            rec.state = "validated"


class ReceiptInspectionLine(models.Model):
    _name = "km.receipt.inspection.line"
    _description = "Rincian Pemeriksaan Bahan"

    inspection_id = fields.Many2one("km.receipt.inspection", required=True, ondelete="cascade")
    branch_id = fields.Many2one(related="inspection_id.branch_id", store=True)
    purchase_line_id = fields.Many2one("purchase.order.line", required=True, string="Baris Pesanan")
    product_id = fields.Many2one(related="purchase_line_id.product_id", string="Produk")
    uom_id = fields.Many2one(related="purchase_line_id.product_uom", string="Satuan")
    received_qty = fields.Float(string="Jumlah Datang", digits=(14, 4), required=True)
    accepted_qty = fields.Float(string="Jumlah Layak", digits=(14, 4), required=True)
    rejected_qty = fields.Float(string="Jumlah Tidak Sesuai", digits=(14, 4), required=True)
    discrepancy_note = fields.Text(string="Jenis/Alasan Ketidaksesuaian")

    @api.constrains("received_qty", "accepted_qty", "rejected_qty", "purchase_line_id", "inspection_id")
    def _check_quantities(self):
        for line in self:
            a, b, total = line.accepted_qty, line.rejected_qty, line.received_qty
            if not all(_positive(v) for v in (a, b, total)):
                raise ValidationError(_("Jumlah penerimaan tidak boleh negatif atau bukan angka terbatas."))
            if float_compare(a + b, total, precision_rounding=line.uom_id.rounding or 0.0001):
                raise ValidationError(_("Jumlah layak + tidak sesuai harus sama dengan jumlah datang."))
            if line.purchase_line_id.order_id != line.inspection_id.purchase_id:
                raise ValidationError(_("Rincian pemeriksaan bukan bagian dari pesanan terpilih."))
            if b > 0 and not line.discrepancy_note:
                raise ValidationError(_("Berikan alasan untuk bahan yang tidak sesuai."))

    @api.model_create_multi
    def create(self, vals_list):
        if any(self.env["km.receipt.inspection"].browse(vals["inspection_id"]).state != "draft"
               for vals in vals_list):
            raise UserError(_("Hanya pemeriksaan Draf yang boleh diubah."))
        return super().create(vals_list)

    def write(self, vals):
        if any(r.inspection_id.state != "draft" for r in self):
            raise UserError(_("Rincian pemeriksaan sudah dikunci."))
        return super().write(vals)

    def unlink(self):
        if any(r.inspection_id.state != "draft" for r in self):
            raise UserError(_("Hanya baris pemeriksaan Draf yang boleh dihapus."))
        return super().unlink()


class MaterialReturn(models.Model):
    _name = "km.material.return"
    _description = "Tindak Lanjut Ketidaksesuaian dan Retur"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    name = fields.Char(default="Baru", readonly=True, copy=False)
    inspection_id = fields.Many2one("km.receipt.inspection", required=True, string="Pemeriksaan Asal")
    branch_id = fields.Many2one(related="inspection_id.branch_id", store=True)
    picking_id = fields.Many2one("stock.picking", string="Dokumen Retur Odoo")
    return_type = fields.Selection([("stocked", "Sudah Masuk Stok"),
                                    ("rejected", "Ditolak Sebelum Masuk Stok")],
                                   default="stocked", required=True)
    returned_qty = fields.Float(string="Jumlah Dikembalikan", digits=(14, 4), required=True)
    product_id = fields.Many2one("product.product", string="Bahan", required=True)
    reason = fields.Text(string="Alasan / Keputusan Pemasok", required=True)
    state = fields.Selection([("draft", "Draf"), ("done", "Selesai")], default="draft", tracking=True)

    # PostgreSQL UNIQUE memperlakukan beberapa nilai NULL sebagai berbeda:
    # retur tanpa dokumen Inventory (ditolak sebelum stok) tetap diperbolehkan.
    _sql_constraints = [
        ("unique_native_return_picking", "unique(picking_id)",
         "Satu dokumen Return Odoo hanya boleh digunakan oleh satu catatan retur."),
    ]

    @api.constrains("picking_id")
    def _check_unique_native_return(self):
        for record in self.filtered("picking_id"):
            duplicate = self.search([
                ("id", "!=", record.id),
                ("picking_id", "=", record.picking_id.id),
            ], limit=1)
            if duplicate:
                raise ValidationError(_(
                    "Dokumen Return Odoo sudah ditautkan ke catatan retur %(name)s.",
                    name=duplicate.name))

    @api.model_create_multi
    def create(self, vals_list):
        linked_pickings = [v["picking_id"] for v in vals_list if v.get("picking_id")]
        if linked_pickings and (
                len(linked_pickings) != len(set(linked_pickings)) or self.search_count([
                    ("picking_id", "in", linked_pickings)])):
            raise ValidationError(_("Dokumen Return Odoo sudah digunakan oleh catatan retur lain."))
        for vals in vals_list:
            if vals.get("name", "Baru") == "Baru":
                vals["name"] = self.env["ir.sequence"].next_by_code("km.material.return") or "Baru"
        records = super().create(vals_list)
        records._check_scope()
        return records

    def _check_scope(self):
        if self.env.su or self.env.user.has_group("base.group_system"):
            return
        if any(r.branch_id not in self.env.user.km_branch_ids for r in self):
            raise AccessError(_("Retur di luar cakupan gerai pengguna."))

    @api.constrains("returned_qty", "inspection_id", "product_id", "return_type")
    def _check_return(self):
        for r in self:
            if not math.isfinite(r.returned_qty) or r.returned_qty <= 0:
                raise ValidationError(_("Jumlah retur harus lebih dari nol."))
            if r.inspection_id.state != "validated":
                raise ValidationError(_("Pemeriksaan penerimaan harus tervalidasi terlebih dahulu."))
            if r.product_id not in r.inspection_id.line_ids.mapped("product_id"):
                raise ValidationError(_("Produk retur harus ada pada dokumen pemeriksaan."))
            line = r.inspection_id.line_ids.filtered(lambda l: l.product_id == r.product_id)
            limit = sum(line.mapped("accepted_qty" if r.return_type == "stocked" else "rejected_qty"))
            already = self.search([("id", "!=", r.id), ("inspection_id", "=", r.inspection_id.id),
                                   ("product_id", "=", r.product_id.id), ("return_type", "=", r.return_type),
                                   ("state", "=", "done")])
            if float_compare(r.returned_qty + sum(already.mapped("returned_qty")),
                             limit, precision_rounding=r.product_id.uom_id.rounding) > 0:
                raise ValidationError(_("Jumlah retur melebihi jumlah bahan yang dapat dikembalikan."))

    def write(self, vals):
        if vals.get("picking_id"):
            used = self.search([
                ("picking_id", "=", vals["picking_id"]),
                ("id", "not in", self.ids),
            ], limit=1)
            if used or len(self) > 1:
                raise ValidationError(_("Dokumen Return Odoo sudah digunakan oleh catatan retur lain."))
        if any(r.state == "done" for r in self) and set(vals) & {
            "inspection_id", "picking_id", "return_type", "product_id", "returned_qty", "reason"
        }:
            raise UserError(_("Retur yang selesai tidak dapat diubah."))
        result = super().write(vals)
        self._check_scope()
        return result

    def action_open_return_wizard(self):
        self.ensure_one()
        self._check_scope()
        if self.return_type != "stocked" or self.inspection_id.state != "validated":
            raise UserError(_("Wizard retur stok hanya untuk bahan yang sudah masuk stok."))
        original = self.inspection_id.picking_id
        return {"name": _("Kembalikan ke Pemasok"), "type": "ir.actions.act_window",
                "res_model": "stock.return.picking", "view_mode": "form", "target": "new",
                "context": {"active_model": "stock.picking", "active_id": original.id,
                            "active_ids": original.ids, "default_picking_id": original.id}}

    def action_complete(self):
        """Retur stok harus melalui wizard Odoo, bukan mengubah quant langsung."""
        for r in self:
            r._check_scope()
            r._check_return()
            if r.state != "draft":
                continue
            if r.return_type == "stocked":
                if not r.picking_id or r.picking_id.state != "done":
                    raise UserError(_("Tautkan dokumen Return Odoo berstatus Done dahulu."))
                original_moves = r.inspection_id.picking_id.move_ids_without_package
                returns = r.picking_id.move_ids_without_package.filtered(
                    lambda m: m.origin_returned_move_id in original_moves and
                    m.product_id == r.product_id and m.state == "done")
                qty = sum(m.product_uom._compute_quantity(m.quantity, r.product_id.uom_id) for m in returns)
                if float_compare(qty, r.returned_qty, precision_rounding=r.product_id.uom_id.rounding):
                    raise ValidationError(_("Jumlah pada Return Odoo berbeda dari jumlah retur tercatat."))
            else:
                if r.picking_id:
                    raise UserError(_("Bahan yang ditolak sebelum masuk stok tidak boleh membuat retur stok."))
            r.state = "done"
