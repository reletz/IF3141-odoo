from odoo import models


class PurchaseOrder(models.Model):
    # _inherit = menambah perilaku pada model bawaan Odoo tanpa mengubah file aslinya
    _inherit = "purchase.order"

    # hak ubah dicek paling awal supaya Finance langsung ditolak saat konfirmasi
    def button_confirm(self):
        self.check_access_rights("write") # hak per model (ir.model.access)
        self.check_access_rule("write") # hak per baris data (record rule)
        return super().button_confirm() # lanjut ke proses bawaan Odoo

    def button_approve(self, force=False):
        self.check_access_rights("write")
        self.check_access_rule("write")
        return super().button_approve(force=force)


class StockPicking(models.Model):
    _inherit = "stock.picking"

    # pengecekan yang sama untuk tombol Validate pada penerimaan barang
    def button_validate(self):
        self.check_access_rights("write")
        self.check_access_rule("write")
        return super().button_validate()