from odoo import _, api, models
from odoo.exceptions import ValidationError
from odoo.tools import float_compare


# orderpoint = aturan pemesanan ulang bawaan Odoo yang tampil di menu Replenishment
class StockWarehouseOrderpoint(models.Model):
    _inherit = "stock.warehouse.orderpoint"

    # dijalankan otomatis tiap batas minimum atau maksimum disimpan (UC-05 langkah 4)
    @api.constrains("product_min_qty", "product_max_qty")
    def _check_km_min_max(self):
        for rule in self:
            if rule.product_min_qty < 0 or rule.product_max_qty < 0:
                raise ValidationError(_("Batas minimum dan maksimum tidak boleh negatif."))
            
            # float_compare membandingkan desimal sesuai pembulatan satuan bahan, > 0 artinya min lebih besar
            if float_compare(rule.product_min_qty, rule.product_max_qty, precision_rounding=rule.product_uom.rounding) > 0:
                # ValidationError membatalkan penyimpanan dan menampilkan pesan ke pengguna
                raise ValidationError(_(
                    "Batas minimum (%(minimum)s) tidak boleh melebihi batas maksimum "
                    "(%(maximum)s) untuk bahan %(product)s.",
                    minimum=rule.product_min_qty,
                    maximum=rule.product_max_qty,
                    product=rule.product_id.display_name,
                ))