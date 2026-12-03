"""FR-03. Permintaan tidak mengubah persediaan sebelum transaksi Odoo dikonfirmasi."""
import math

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError


class MaterialRequest(models.Model):
    _name = "km.material.request"
    _description = "Permintaan Bahan Baku"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    name = fields.Char(default="Baru", readonly=True, copy=False, required=True)
    branch_id = fields.Many2one("km.branch", required=True, string="Gerai", tracking=True,
                                default=lambda s: s.env.user.km_branch_ids[:1])
    requester_id = fields.Many2one("res.users", string="Pemohon", required=True,
                                  default=lambda s: s.env.user, tracking=True)
    request_type = fields.Selection([("procurement", "Pengadaan"),
                                      ("operational", "Pemenuhan Operasional")],
                                     string="Jenis Permintaan", required=True, default="procurement", tracking=True)
    destination_id = fields.Many2one("km.location", string="Lokasi Tujuan")
    required_at = fields.Datetime(string="Waktu Kebutuhan", required=True, default=fields.Datetime.now)
    note = fields.Text(string="Keterangan")
    line_ids = fields.One2many("km.material.request.line", "request_id", string="Rincian Bahan", copy=True)
    state = fields.Selection([("draft", "Draf"), ("submitted", "Diajukan"),
                              ("cancel", "Dibatalkan")], default="draft", tracking=True, required=True)
    purchase_order_ids = fields.Many2many("purchase.order", "km_request_purchase_rel",
                                          "request_id", "purchase_id", string="Pesanan Pembelian Terkait",
                                          readonly=False)
    picking_ids = fields.Many2many("stock.picking", "km_request_picking_rel",
                                    "request_id", "picking_id", string="Perpindahan Terkait")
    fulfillment_state = fields.Selection([("none", "Belum Dipenuhi"),
                                          ("progress", "Dalam Pemenuhan"),
                                          ("done", "Terpenuhi")],
                                         compute="_compute_fulfillment", compute_sudo=True, string="Status Pemenuhan")

    @api.depends("request_type", "purchase_order_ids.state", "purchase_order_ids.order_line.qty_received",
                 "picking_ids.state", "state")
    def _compute_fulfillment(self):
        for record in self:
            if record.state != "submitted":
                record.fulfillment_state = "none"
                continue
            if record.request_type == "procurement":
                orders = record.purchase_order_ids.filtered(lambda p: p.state != "cancel")
                if not orders:
                    record.fulfillment_state = "none"
                elif all(o.order_line and all(
                        l.qty_received >= l.product_qty - 0.0001 for l in o.order_line) for o in orders):
                    record.fulfillment_state = "done"
                else:
                    record.fulfillment_state = "progress"
            else:
                moves = record.picking_ids.filtered(lambda p: p.state != "cancel")
                record.fulfillment_state = ("done" if moves and all(p.state == "done" for p in moves)
                                            else "progress" if moves else "none")

    def _check_scope(self):
        if self.env.su or self.env.user.has_group("base.group_system"):
            return
        for r in self:
            if r.branch_id not in self.env.user.km_branch_ids:
                raise AccessError(_("Permintaan di luar cakupan gerai pengguna."))
            if r.request_type == "operational" and r.destination_id and r.destination_id.branch_id != r.branch_id:
                raise ValidationError(_("Lokasi tujuan harus berada pada gerai permintaan."))
            if r.request_type == "procurement" and r.destination_id and r.destination_id.branch_id != r.branch_id:
                raise ValidationError(_("Lokasi harus berada dalam gerai permintaan."))

    @api.constrains("request_type", "destination_id", "branch_id")
    def _constrain_location(self):
        for r in self:
            if r.destination_id and r.destination_id.branch_id != r.branch_id:
                raise ValidationError(_("Lokasi tujuan harus berada pada gerai yang sama."))
            if r.request_type == "operational" and r.destination_id and r.destination_id.kind != "operational":
                raise ValidationError(_("Permintaan operasional harus menuju Bar atau Kitchen."))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("name") or vals["name"] == "Baru":
                vals["name"] = self.env["ir.sequence"].next_by_code("km.material.request") or "Baru"
        records = super().create(vals_list)
        records._check_scope()
        return records

    def write(self, vals):
        if any(r.state != "draft" for r in self) and set(vals) & {
            "branch_id", "requester_id", "request_type", "destination_id", "line_ids", "required_at"
        }:
            raise UserError(_("Ubah data permintaan hanya ketika berstatus Draf."))
        result = super().write(vals)
        self._check_scope()
        return result

    def action_submit(self):
        for r in self:
            r._check_scope()
            if r.state != "draft" or not r.line_ids:
                raise UserError(_("Permintaan harus Draf dan memiliki rincian bahan."))
            if r.request_type == "operational" and not r.destination_id:
                raise UserError(_("Lokasi tujuan wajib diisi untuk permintaan operasional."))
            if any(l.ingredient_id.state != "validated" for l in r.line_ids):
                raise UserError(_("Gunakan bahan baku yang sudah tervalidasi."))
            r.state = "submitted"

    def action_cancel(self):
        for r in self:
            if r.state == "cancel":
                continue
            if r.fulfillment_state != "none":
                raise UserError(_("Permintaan yang sudah memiliki pemenuhan tidak dapat dibatalkan."))
            r.state = "cancel"

    def action_reset_draft(self):
        for r in self:
            if r.state != "cancel":
                raise UserError(_("Hanya permintaan dibatalkan yang dapat kembali menjadi Draf."))
            r.state = "draft"


class MaterialRequestLine(models.Model):
    _name = "km.material.request.line"
    _description = "Rincian Permintaan Bahan"

    request_id = fields.Many2one("km.material.request", required=True, ondelete="cascade")
    branch_id = fields.Many2one(related="request_id.branch_id", store=True)
    ingredient_id = fields.Many2one("km.ingredient", string="Bahan Baku", required=True)
    quantity = fields.Float(string="Jumlah Diminta", required=True, digits=(14, 4), default=1)
    uom_id = fields.Many2one(related="ingredient_id.receipt_uom_id", string="Satuan")

    @api.constrains("ingredient_id", "request_id", "quantity")
    def _check_line(self):
        for line in self:
            if not math.isfinite(line.quantity) or line.quantity <= 0:
                raise ValidationError(_("Jumlah bahan harus lebih besar dari nol."))
            if line.ingredient_id.branch_id != line.request_id.branch_id:
                raise ValidationError(_("Bahan baku harus berasal dari gerai yang sama."))

    @api.model_create_multi
    def create(self, vals_list):
        if any(self.env["km.material.request"].browse(v["request_id"]).state != "draft" for v in vals_list):
            raise UserError(_("Rincian hanya boleh diubah dalam status Draf."))
        return super().create(vals_list)

    def write(self, vals):
        if any(r.request_id.state != "draft" for r in self):
            raise UserError(_("Rincian hanya boleh diubah dalam status Draf."))
        return super().write(vals)

    def unlink(self):
        if any(r.request_id.state != "draft" for r in self):
            raise UserError(_("Rincian hanya boleh dihapus dalam status Draf."))
        return super().unlink()
