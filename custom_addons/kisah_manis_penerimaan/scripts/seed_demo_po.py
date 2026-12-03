r"""Jalankan HANYA setelah seluruh modul M5 terpasang, melalui Odoo shell.

PowerShell dari root repo:
Get-Content .\custom_addons\kisah_manis_penerimaan\scripts\seed_demo_po.py -Raw |
    docker compose run --rm -T web odoo shell -d km_m5_b_test --no-http

Skrip idempoten: PO dan supplierinfo dibuat maksimal sekali lewat XML ID.
Jangan gunakan pada database produksi atau database kelompok tanpa koordinasi.
"""

from odoo import fields

module = "kisah_manis_penerimaan"
product = env.ref(f"{module}.product_milk_native")
partner = env.ref(f"{module}.partner_dairy_native")
supply = env.ref("kisah_manis.supply_dairy_milk")
warehouse = env.ref("stock.warehouse0")

if not supply.supplierinfo_id:
    supplierinfo = env.ref(f"{module}.supplierinfo_dairy_native", raise_if_not_found=False)
    if not supplierinfo:
        supplierinfo = env["product.supplierinfo"].create({
            "partner_id": partner.id,
            "product_tmpl_id": product.product_tmpl_id.id,
            "product_id": product.id,
            "delay": 2,
            "price": 18000.0,
        })
        env["ir.model.data"].create({
            "module": module,
            "name": "supplierinfo_dairy_native",
            "model": "product.supplierinfo",
            "res_id": supplierinfo.id,
            "noupdate": True,
        })
    supply.supplierinfo_id = supplierinfo.id

order = env.ref(f"{module}.purchase_order_milk_demo", raise_if_not_found=False)
if order and order.exists():
    print(f"PO contoh sudah ada: {order.name} (ID {order.id}); tidak membuat duplikat")
else:
    order = env["purchase.order"].create({
        "partner_id": partner.id,
        "picking_type_id": warehouse.in_type_id.id,
        "origin": "KM M5 Potongan B - Data Contoh Susu",
        "order_line": [(0, 0, {
            "name": product.display_name,
            "product_id": product.id,
            "product_qty": 10.0,
            "product_uom": product.uom_po_id.id,
            "price_unit": 18000.0,
            "date_planned": fields.Datetime.now(),
        })],
    })
    order.button_confirm()
    env["ir.model.data"].create({
        "module": module,
        "name": "purchase_order_milk_demo",
        "model": "purchase.order",
        "res_id": order.id,
        "noupdate": True,
    })
    print(f"PO contoh berhasil dibuat dan dikonfirmasi: {order.name} (ID {order.id})")

env.cr.commit()
