from odoo import Command
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestOpeningMapping(TransactionCase):
    def test_initial_stock_uses_owner_mapping_once(self):
        ref = self.env.ref
        branch = ref("kisah_manis.branch_sunda")
        location = ref("kisah_manis.warehouse_sunda")
        ingredient = ref("kisah_manis.ingredient_butter_sunda")
        ingredient.product_id = False
        keeper = self.env["res.users"].create({
            "name": "Stock Keeper Uji Integrasi",
            "login": "km_test_opening_mapping",
            "groups_id": [Command.set([ref("kisah_manis.group_keeper").id])],
            "km_branch_ids": [Command.set(branch.ids)],
        })
        opening = self.env["km.opening"].with_user(keeper).create({
            "ingredient_id": ingredient.id,
            "location_id": location.id,
            "uom_id": ingredient.receipt_uom_id.id,
            "quantity": 5,
        })
        with self.assertRaisesRegex(UserError, "pemilik modul integrasi"):
            opening.action_submit()
        self.assertEqual(opening.state, "draft")

        product = self.env["product.product"].create({
            "name": "Mentega Uji Inventory",
            "detailed_type": "product",
            "uom_id": ingredient.receipt_uom_id.id,
            "uom_po_id": ingredient.receipt_uom_id.id,
        })
        ingredient.product_id = product
        stock = location.stock_location_id
        quants = self.env["stock.quant"]
        self.assertEqual(quants._get_available_quantity(product, stock, strict=True), 0)
        opening.action_submit()
        move = opening.sudo().stock_move_id
        self.assertEqual((opening.state, move.state, move.location_dest_id), ("posted", "done", stock))
        opening.action_submit()
        self.assertEqual(opening.sudo().stock_move_id, move)
        self.assertEqual(quants._get_available_quantity(product, stock, strict=True), 5)
        self.assertEqual(self.env["stock.move"].search([("product_id", "=", product.id)]), move)
