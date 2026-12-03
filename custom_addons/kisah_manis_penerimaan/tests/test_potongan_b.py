"""Uji model milik Potongan B; database uji Odoo 17 terisolasi."""
from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase
from odoo.tests import tagged


@tagged("post_install", "-at_install")
class TestPotonganB(TransactionCase):
    def setUp(self):
        super().setUp()
        self.branch = self.env.ref("kisah_manis.branch_sunda")
        self.ingredient = self.env.ref("kisah_manis.ingredient_milk_sunda")
        self.product = self.env.ref("kisah_manis_penerimaan.product_milk_native")
        # PO dibuat khusus di transaksi pengujian, tanpa bergantung pada hook/seed demo.
        partner = self.env.ref("kisah_manis_penerimaan.partner_dairy_native")
        warehouse = self.env.ref("stock.warehouse0")
        self.po = self.env["purchase.order"].create({
            "partner_id": partner.id,
            "picking_type_id": warehouse.in_type_id.id,
            "origin": "Pengujian otomatis Potongan B",
            "order_line": [(0, 0, {
                "name": self.product.display_name,
                "product_id": self.product.id,
                "product_qty": 10.0,
                "product_uom": self.product.uom_po_id.id,
                "price_unit": 18000.0,
                "date_planned": fields.Datetime.now(),
            })],
        })
        self.po.button_confirm()
        self.location = self.env.ref("kisah_manis.bar_sunda")

    def test_request_does_not_change_stock(self):
        before = self.product.qty_available
        request = self.env["km.material.request"].create({
            "branch_id": self.branch.id,
            "request_type": "operational",
            "destination_id": self.location.id,
            "line_ids": [(0, 0, {"ingredient_id": self.ingredient.id, "quantity": 5.0})],
        })
        request.action_submit()
        self.assertEqual(request.state, "submitted")
        self.assertEqual(self.product.qty_available, before)
        self.assertEqual(request.fulfillment_state, "none")
        with self.assertRaises(UserError):
            request.action_cancel() if request.fulfillment_state != "none" else request.write({"branch_id": False})

    def test_invalid_quantity(self):
        with self.assertRaises(ValidationError):
            self.env["km.material.request"].create({
                "branch_id": self.branch.id,
                "line_ids": [(0, 0, {"ingredient_id": self.ingredient.id, "quantity": -1.0})],
            })

    def test_inspection_requires_native_receipt_done(self):
        picking = self.po.picking_ids.filtered(lambda p: p.picking_type_id.code == "incoming")[:1]
        self.assertTrue(picking)
        line = self.po.order_line[:1]
        inspection = self.env["km.receipt.inspection"].create({
            "branch_id": self.branch.id,
            "purchase_id": self.po.id,
            "picking_id": picking.id,
            "line_ids": [(0, 0, {"purchase_line_id": line.id,
                                  "received_qty": 10, "accepted_qty": 10, "rejected_qty": 0})],
        })
        inspection.action_check()
        self.assertEqual(inspection.state, "checked")
        with self.assertRaises(UserError):
            inspection.action_finalize()

    def test_reject_invalid_inspection_quantities(self):
        picking = self.po.picking_ids.filtered(lambda p: p.picking_type_id.code == "incoming")[:1]
        with self.assertRaises(ValidationError):
            self.env["km.receipt.inspection"].create({
                "branch_id": self.branch.id,
                "purchase_id": self.po.id,
                "picking_id": picking.id,
                "line_ids": [(0, 0, {"purchase_line_id": self.po.order_line[:1].id,
                                      "received_qty": 10, "accepted_qty": 7,
                                      "rejected_qty": 2, "discrepancy_note": "Kemasan bocor"})],
            })

    def test_locked_purchase_order_without_receipt_is_not_fulfilled(self):
        """PO state done/locked tidak berarti barang sudah diterima."""
        request = self.env["km.material.request"].create({
            "branch_id": self.branch.id,
            "request_type": "procurement",
            "line_ids": [(0, 0, {"ingredient_id": self.ingredient.id, "quantity": 10})],
            "purchase_order_ids": [(4, self.po.id)],
        })
        request.action_submit()
        self.assertTrue(request._fields["fulfillment_state"].compute_sudo)
        self.assertEqual(self.po.order_line[:1].qty_received, 0)
        self.po.write({"state": "done"})  # simulasi Lock Confirmed Orders
        self.assertEqual(request.fulfillment_state, "progress")

    def test_operations_can_read_procurement_fulfillment(self):
        """Operasional boleh membaca status, tanpa hak baca Purchase Order."""
        operations = self.env["res.users"].create({
            "name": "Operasional Test B",
            "login": "operations_test_b_unique@example.invalid",
            "groups_id": [(6, 0, [
                self.env.ref("base.group_user").id,
                self.env.ref("kisah_manis.group_operations").id,
            ])],
            "km_branch_ids": [(4, self.branch.id)],
        })
        request = self.env["km.material.request"].create({
            "branch_id": self.branch.id,
            "request_type": "procurement",
            "line_ids": [(0, 0, {"ingredient_id": self.ingredient.id, "quantity": 10})],
            "purchase_order_ids": [(4, self.po.id)],
        })
        request.action_submit()
        self.assertEqual(
            request.with_user(operations).read(["fulfillment_state"])[0]["fulfillment_state"],
            "progress",
        )

    def test_reject_all_without_validating_zero_receipt(self):
        """Bahan 100% ditolak: pemeriksaan/retur dapat selesai, stok tidak berubah."""
        picking = self.po.picking_ids.filtered(lambda p: p.picking_type_id.code == "incoming")[:1]
        stock_before = self.product.qty_available
        inspection = self.env["km.receipt.inspection"].create({
            "branch_id": self.branch.id,
            "purchase_id": self.po.id,
            "picking_id": picking.id,
            "line_ids": [(0, 0, {
                "purchase_line_id": self.po.order_line[:1].id,
                "received_qty": 10, "accepted_qty": 0, "rejected_qty": 10,
                "discrepancy_note": "Seluruh kemasan rusak",
            })],
        })
        inspection.action_check()
        inspection.action_finalize()  # tidak memanggil stock.picking.button_validate()
        self.assertEqual(inspection.state, "validated")
        self.assertNotEqual(picking.state, "done")
        ret = self.env["km.material.return"].create({
            "inspection_id": inspection.id,
            "return_type": "rejected",
            "product_id": self.product.id,
            "returned_qty": 10,
            "reason": "Ditolak sebelum masuk gudang",
        })
        ret.action_complete()
        self.assertEqual(ret.state, "done")
        self.assertEqual(self.product.qty_available, stock_before)

    def test_reuse_native_return_document_is_rejected(self):
        """Validasi unik berlaku mulai dari catatan Draf, bukan hanya Selesai."""
        picking = self.po.picking_ids.filtered(lambda p: p.picking_type_id.code == "incoming")[:1]
        # Isolasi uji constraint duplikasi: state pemeriksaan dibuat tervalidasi
        # sebagai fixture, tanpa memproses picking fisik pada test ini.
        inspection = self.env["km.receipt.inspection"].create({
            "branch_id": self.branch.id,
            "purchase_id": self.po.id,
            "picking_id": picking.id,
            "line_ids": [(0, 0, {
                "purchase_line_id": self.po.order_line[:1].id,
                "received_qty": 10, "accepted_qty": 10, "rejected_qty": 0,
            })],
        })
        # Buat rincian saat Draf; baru ubah status untuk fixture uji UNIQUE.
        inspection.write({"state": "validated"})
        vals = {
            "inspection_id": inspection.id,
            "return_type": "stocked",
            "product_id": self.product.id,
            "returned_qty": 2,
            "reason": "Pemeriksaan ulang",
            "picking_id": picking.id,  # placeholder dokumen untuk menguji UNIQUE
        }
        self.env["km.material.return"].create(vals)
        with self.assertRaises(ValidationError):
            with self.env.cr.savepoint():
                self.env["km.material.return"].create(vals)

    def test_vendor_link_exists_without_demo_po_seed(self):
        """Relasi pemasok Susu dibuat dari XML saat install, bukan dari seed PO."""
        supplier = self.env.ref("kisah_manis.supply_dairy_milk")
        supplierinfo = self.env.ref("kisah_manis_penerimaan.supplierinfo_dairy_native")
        self.assertEqual(supplier.supplierinfo_id, supplierinfo)
        self.assertEqual(supplierinfo.product_id, self.product)

    def test_keeper_can_remove_draft_inspection_line_only(self):
        """Stock Keeper boleh hapus rincian Draf, tetapi tidak setelah diperiksa."""
        keeper = self.env["res.users"].create({
            "name": "Stock Keeper Test B",
            "login": "keeper_test_b_unique@example.invalid",
            "groups_id": [(6, 0, [
                self.env.ref("base.group_user").id,
                self.env.ref("kisah_manis.group_keeper").id,
            ])],
            "km_branch_ids": [(4, self.branch.id)],
        })
        picking = self.po.picking_ids.filtered(lambda p: p.picking_type_id.code == "incoming")[:1]
        inspection = self.env["km.receipt.inspection"].create({
            "branch_id": self.branch.id,
            "purchase_id": self.po.id,
            "picking_id": picking.id,
            "line_ids": [(0, 0, {
                "purchase_line_id": self.po.order_line[:1].id,
                "received_qty": 10, "accepted_qty": 10, "rejected_qty": 0,
            })],
        })
        inspection.line_ids.with_user(keeper).unlink()
        self.assertFalse(inspection.line_ids)
        inspection.write({"line_ids": [(0, 0, {
            "purchase_line_id": self.po.order_line[:1].id,
            "received_qty": 10, "accepted_qty": 10, "rejected_qty": 0,
        })]})
        inspection.action_check()
        with self.assertRaises(UserError):
            inspection.line_ids.with_user(keeper).unlink()
