from datetime import timedelta

from lxml import etree

from odoo import Command
from odoo.exceptions import AccessError, RedirectWarning, UserError, ValidationError
from odoo.tests.common import Form, TransactionCase, new_test_user, tagged


# tes otomatis meniru skenario uji Milestone 4, dijalankan sebagai Purchasing dan Finance
# post_install: tes jalan setelah semua modul terpasang
@tagged("post_install", "-at_install")
class TestPengadaan(TransactionCase):
    # dua akun tiruan dan data bersama, semuanya dibatalkan lagi setelah tes selesai
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.purchasing = new_test_user(
            cls.env, "kmp_test_purchasing",
            groups="base.group_user,kisah_manis.group_purchasing")
        cls.finance = new_test_user(
            cls.env, "kmp_test_finance",
            groups="base.group_user,kisah_manis.group_finance")
        # cakupan Finance diisi Gerai Sunda
        cls.finance.sudo().write({"km_branch_ids": [
            Command.set(cls.env.ref("kisah_manis.branch_sunda").ids)]})
        cls.gula = cls.env.ref("kisah_manis_pengadaan.product_gula_uji")
        cls.supplier = cls.env.ref("kisah_manis_pengadaan.supplier_gula_uji")
        cls.stock = cls.env.ref("stock.stock_location_stock")

    # helper: Purchasing membuat aturan pemesanan Gula Uji
    def _rule(self, minimum=5, maximum=20):
        return self.env["stock.warehouse.orderpoint"].with_user(self.purchasing).create({
            "product_id": self.gula.id, "location_id": self.stock.id,
            "product_min_qty": minimum, "product_max_qty": maximum, "trigger": "manual"})

    # helper: Purchasing membuat pesanan pembelian Gula Uji
    def _order(self, quantity=10):
        return self.env["purchase.order"].with_user(self.purchasing).create({
            "partner_id": self.supplier.id,
            "order_line": [(0, 0, {"product_id": self.gula.id, "product_qty": quantity,
                                   "price_unit": 15.0})]})

    # helper: isi jumlah diterima sesuai pesanan lalu tekan Validate
    def _receive(self, order):
        picking = order.picking_ids
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        picking.button_validate()
        return picking

    def test_data_uji(self):
        self.assertEqual(self.gula.with_context(location=self.stock.id).qty_available, 3)
        self.assertEqual(self.gula.seller_ids.partner_id, self.supplier)
        self.assertEqual(self.gula.seller_ids.delay, 3)
        self.assertFalse(self.env.ref("kisah_manis_pengadaan.product_tanpa_pemasok").seller_ids)
        self.assertEqual(self.env.company.po_lock, "edit", "Lock Confirmed Orders harus mati (K9)")

    def test_menu_dan_hak_purchasing(self):
        replenish = self.env.ref("stock.menu_reordering_rules_replenish")
        purchase = self.env.ref("purchase.menu_purchase_root")
        menus = self.env["ir.ui.menu"]
        buyer_menus = menus.with_user(self.purchasing)._visible_menu_ids()
        finance_menus = menus.with_user(self.finance)._visible_menu_ids()
        self.assertIn(replenish.id, buyer_menus)
        self.assertIn(purchase.id, buyer_menus)
        self.assertNotIn(replenish.id, finance_menus)
        self.assertIn(purchase.id, finance_menus)
        self.assertFalse(self.purchasing.has_group("stock.group_stock_manager"))
        self.assertFalse(self.finance.has_group("purchase.group_purchase_user"))
        self.assertFalse(self.finance.has_group("stock.group_stock_user"))

    # hak tambahan dari modul ini tidak boleh membuat formulir akun potongan A menolak simpan
    def test_formulir_akun_potongan_a_tetap_menyimpan_purchasing(self):
        user = self.purchasing
        branch = self.env.ref("kisah_manis.branch_sunda")
        user.sudo().write({"km_managed": True})
        self.env["km.account.wizard"].sudo().create({
            "user_id": user.id, "name": user.name, "login": user.login,
            "role": "purchasing", "policy": "Uji integrasi hak akses.",
            "branch_ids": [Command.set(branch.ids)]}).action_save()
        self.assertTrue(user.has_group("purchase.group_purchase_manager"))

    def test_5_1_sampai_5_4_usulan_menjadi_rfq(self):
        # 5.1 isi waktu tunggu lalu buat aturan min 5 maks 20
        self.gula.with_user(self.purchasing).product_tmpl_id.write(
            {"seller_ids": [(1, self.gula.seller_ids.id, {"delay": 3})]})
        self.env["stock.warehouse.orderpoint"].with_user(self.purchasing).action_open_orderpoints()
        rule = self._rule()
        # 5.2 usulan = maks 20 dikurangi stok 3
        self.assertEqual(rule.qty_on_hand, 3)
        self.assertEqual(rule.qty_to_order, 17)

        # 5.3 usulan diubah jadi 10 lalu Order Once menghasilkan RFQ draft
        rule.qty_to_order = 10
        rule.action_replenish()
        order = self.env["purchase.order"].search([("partner_id", "=", self.supplier.id)])
        self.assertEqual(len(order), 1)
        self.assertEqual(order.state, "draft")
        self.assertEqual(order.order_line.product_qty, 10)
        self.assertTrue(order.origin)
        # perkiraan tiba = tanggal pesan ditambah waktu tunggu 3 hari
        self.assertEqual(order.order_line.date_planned.date(),
                         (order.date_order + timedelta(days=3)).date())

        # 5.4 RFQ sudah dihitung di forecast (3 + 10), jadi tidak diusulkan dua kali
        rule.invalidate_recordset()
        self.assertEqual(rule.qty_forecast, 13)
        self.assertEqual(rule.qty_to_order, 0)

    # 5.5 minimum di atas maksimum atau nilai negatif harus ditolak
    def test_5_5_parameter_tidak_valid(self):
        with self.assertRaises(ValidationError):
            self._rule(minimum=30, maximum=20)
        rule = self._rule()
        with self.assertRaises(ValidationError):
            rule.product_min_qty = 30
        with self.assertRaises(ValidationError):
            rule.write({"product_min_qty": -1})

    # 5.6 bahan tanpa pemasok memunculkan peringatan dan tidak membuat pesanan
    def test_5_6_tanpa_pemasok(self):
        rule = self.env.ref("kisah_manis_pengadaan.orderpoint_tanpa_pemasok")
        before = self.env["purchase.order"].search_count([])
        with self.assertRaisesRegex(RedirectWarning, "no matching vendor"):
            rule.with_user(self.purchasing).action_replenish()
        self.assertEqual(self.env["purchase.order"].search_count([]), before)

    # konfirmasi, terima, lalu kunci manual karena Odoo tidak mengunci otomatis
    def test_6_2_sampai_6_4_dan_6_8_terima_lalu_kunci(self):
        order = self._order()
        order.button_confirm()
        self.assertEqual(order.state, "purchase")
        self.assertTrue(order.date_approve)
        self.assertEqual(order.incoming_picking_count, 1)
        picking = self._receive(order)
        self.assertEqual(picking.state, "done")
        self.assertEqual(order.order_line.qty_received, 10)
        self.assertTrue(order.effective_date)
        self.assertEqual(order.state, "purchase", "Tidak terkunci otomatis")
        order.button_done() # tombol Lock, status done tampil sebagai Locked
        self.assertEqual(order.state, "done")

    # 6.6 pesanan bisa dibatalkan sebelum ada penerimaan dan ditolak sesudahnya
    def test_6_6_batal(self):
        order = self._order()
        order.button_confirm()
        order.button_cancel()
        self.assertEqual(order.state, "cancel")
        received = self._order()
        received.button_confirm()
        self._receive(received)
        with self.assertRaises(UserError):
            received.button_cancel()

    # helper: gudang kedua untuk menguji batas gerai
    def _other_warehouse(self):
        return self.env["stock.warehouse"].create({"name": "Gudang Uji Lain", "code": "KMUL"})

    # helper: satu pesanan yang sudah diterima, bisa diarahkan ke gudang lain
    def _confirmed_receipt(self, warehouse=None):
        order = self._order()
        if warehouse:
            order.sudo().picking_type_id = warehouse.in_type_id
        order.button_confirm()
        return order, self._receive(order)

    def test_6_5_finance_menelusuri_dokumen(self):
        order, picking = self._confirmed_receipt()
        as_finance = order.with_user(self.finance)
        # Form memuat semua field tampilan, jadi hak baca yang kurang langsung ketahuan
        Form(as_finance)
        Form(picking.with_user(self.finance))
        action = as_finance.action_view_picking()
        self.assertEqual(action["res_id"], picking.id)
        self.assertIn(order, self.env["purchase.order"].with_user(self.finance).search(
            [("partner_id.name", "ilike", "Gula Uji")]))
        self.assertIn(order, self.env["purchase.order"].with_user(self.finance).search(
            [("name", "=", order.name)]))
        self.assertFalse(self.env["account.move"].with_user(self.finance).search([]))

    def test_6_5_finance_hanya_pada_gerainya(self):
        order, picking = self._confirmed_receipt()
        other_order, other_picking = self._confirmed_receipt(self._other_warehouse())
        orders = self.env["purchase.order"].with_user(self.finance)
        pickings = self.env["stock.picking"].with_user(self.finance)
        self.assertEqual(orders.search([("partner_id", "=", self.supplier.id)]), order)
        self.assertEqual(pickings.search([("partner_id", "=", self.supplier.id)]), picking)
        for record in (other_order, other_order.order_line, other_picking,
                       other_picking.move_ids, other_picking.move_line_ids):
            with self.assertRaises(AccessError):
                record.with_user(self.finance).read(["display_name"])
        # pengguna selain Finance tidak terkena pembatasan ini
        self.assertTrue(other_order.with_user(self.purchasing).read(["name"]))
        # tanpa cakupan gerai tidak ada dokumen yang terlihat
        self.finance.sudo().write({"km_branch_ids": [Command.clear()]})
        self.assertFalse(orders.search([]))
        self.assertFalse(pickings.search([]))

    def test_6_5_finance_tidak_dapat_mengubah(self):
        order, picking = self._confirmed_receipt()
        draft = self._order()
        waiting = self._order()
        waiting.button_confirm()
        receipt = waiting.picking_ids
        as_finance = order.with_user(self.finance)
        move, move_line = picking.move_ids, picking.move_line_ids
        # tiap lambda adalah satu percobaan perubahan yang semuanya harus ditolak
        for operation in (
            lambda: self.env["purchase.order"].with_user(self.finance).create(
                {"partner_id": self.supplier.id}),
            lambda: as_finance.write({"partner_ref": "ubah"}),
            lambda: as_finance.order_line.write({"product_qty": 99}),
            lambda: as_finance.button_confirm(),
            lambda: as_finance.button_cancel(),
            lambda: as_finance.button_done(),
            lambda: draft.with_user(self.finance).button_confirm(),
            lambda: draft.with_user(self.finance).button_approve(),
            lambda: draft.with_user(self.finance).button_cancel(),
            lambda: draft.with_user(self.finance).unlink(),
            lambda: receipt.with_user(self.finance).write({"origin": "ubah"}),
            lambda: receipt.with_user(self.finance).button_validate(),
            lambda: receipt.with_user(self.finance).action_cancel(),
            lambda: receipt.with_user(self.finance).unlink(),
            lambda: move.with_user(self.finance).write({"name": "ubah"}),
            lambda: move_line.with_user(self.finance).write({"quantity": 1}),
            lambda: move_line.with_user(self.finance).unlink(),
        ):
            # AccessError adalah turunan UserError, jadi cukup menangkap UserError
            with self.assertRaises(UserError):
                operation()
        self.assertEqual((order.state, draft.state, receipt.state), ("purchase", "draft", "assigned"))

    def test_tombol_pengubah_tersembunyi_untuk_finance(self):
        # ambil nama tombol di bagian atas formulir sesuai yang dilihat pengguna
        def buttons(user):
            arch = self.env["purchase.order"].with_user(user).get_view(view_type="form")["arch"]
            return {node.get("name") for node in etree.fromstring(arch).xpath("//header/button")}

        changing = {"button_confirm", "button_cancel", "button_done", "button_draft",
                    "action_rfq_send", "action_create_invoice"}
        self.assertTrue(changing <= buttons(self.purchasing))
        self.assertFalse(changing & buttons(self.finance))
