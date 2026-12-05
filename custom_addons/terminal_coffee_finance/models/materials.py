from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    tc_outlet_id = fields.Many2one("terminal.coffee.outlet", string="Outlet Terminal Coffee", check_company=True)

    def _prepare_invoice(self):
        values = super()._prepare_invoice()
        values["tc_outlet_id"] = self.tc_outlet_id.id
        return values

    def _prepare_picking(self):
        values = super()._prepare_picking()
        values["tc_outlet_id"] = self.tc_outlet_id.id
        return values


class StockLocation(models.Model):
    _inherit = "stock.location"

    tc_outlet_id = fields.Many2one("terminal.coffee.outlet", string="Outlet Terminal Coffee", check_company=True)


class StockPicking(models.Model):
    _inherit = "stock.picking"

    tc_outlet_id = fields.Many2one("terminal.coffee.outlet", string="Outlet Terminal Coffee", check_company=True)
    tc_material_purpose = fields.Selection([
        ("distribution", "Distribusi Bahan"), ("consumption", "Pemakaian Bahan")
    ], string="Kegiatan Bahan Baku", tracking=True)
    tc_distribution_reference = fields.Char(string="Nomor Invoice Distribusi", tracking=True)
    tc_distribution_bill_id = fields.Many2one("account.move", string="Invoice / Tagihan Distribusi",
        check_company=True, domain="[('company_id', '=', company_id), ('move_type', 'in', ['in_invoice', 'out_invoice'])]")

    @api.onchange("location_id", "location_dest_id", "tc_material_purpose")
    def _onchange_tc_outlet(self):
        for rec in self:
            if rec.tc_material_purpose == "consumption" and rec.location_dest_id.usage not in ("inventory", "production"):
                company = rec.company_id or self.env.company
                base_domain = [("company_id", "=", company.id), ("usage", "in", ("inventory", "production"))]
                destination = self.env["stock.location"].search(
                    base_domain + [("name", "=ilike", "Pemakaian Bahan")], limit=1
                ) or self.env["stock.location"].search(base_domain, limit=1)
                if destination:
                    rec.location_dest_id = destination
            location = rec.location_id if rec.tc_material_purpose == "consumption" else rec.location_dest_id
            if location.tc_outlet_id:
                rec.tc_outlet_id = location.tc_outlet_id

    @api.constrains("tc_material_purpose", "picking_type_id", "location_id", "location_dest_id", "tc_outlet_id", "tc_distribution_bill_id")
    def _check_tc_material_operation(self):
        for rec in self.filtered("tc_material_purpose"):
            if not rec.tc_outlet_id:
                raise ValidationError(_("Pilih outlet untuk distribusi atau pemakaian bahan."))
            if rec.picking_type_code != "internal":
                raise ValidationError(_("Distribusi dan pemakaian bahan menggunakan operasi internal."))
            if rec.tc_distribution_bill_id.tc_outlet_id and rec.tc_distribution_bill_id.tc_outlet_id != rec.tc_outlet_id:
                raise ValidationError(_("Outlet dokumen distribusi harus sesuai dengan outlet operasi."))
            if rec.location_id.usage != "internal":
                raise ValidationError(_("Lokasi asal bahan harus berupa lokasi internal."))
            if rec.tc_material_purpose == "distribution":
                if rec.location_dest_id.usage != "internal":
                    raise ValidationError(_("Distribusi memindahkan bahan ke lokasi internal outlet."))
                if rec.location_id == rec.location_dest_id:
                    raise ValidationError(_("Lokasi tujuan distribusi harus berbeda dari lokasi asal."))
                if rec.location_dest_id.tc_outlet_id and rec.location_dest_id.tc_outlet_id != rec.tc_outlet_id:
                    raise ValidationError(_("Outlet lokasi tujuan distribusi harus sesuai dengan outlet operasi."))
            if rec.tc_material_purpose == "consumption":
                if rec.location_dest_id.usage not in ("inventory", "production"):
                    raise ValidationError(_("Pemakaian bahan harus menuju lokasi pemakaian, bukan lokasi penyimpanan."))
                if rec.location_id.tc_outlet_id and rec.location_id.tc_outlet_id != rec.tc_outlet_id:
                    raise ValidationError(_("Outlet lokasi asal pemakaian harus sesuai dengan outlet operasi."))
