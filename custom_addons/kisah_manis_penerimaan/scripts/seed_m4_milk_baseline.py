"""Seed KHUSUS database uji: stok Susu 20 L, min 30 L, maks 40 L.

Dijalankan SETELAH instalasi modul tetapi SEBELUM membuat PO contoh:
Get-Content .\custom_addons\kisah_manis_penerimaan\scripts\seed_m4_milk_baseline.py -Raw |
    docker compose run --rm -T web odoo shell -d km_m5_b_test --no-http

Aman dijalankan ulang: stok tidak direset bila baseline sudah pernah dicatat.
Jangan dijalankan pada database produksi / demo kelompok tanpa koordinasi.
"""

from odoo.exceptions import UserError
from odoo.tools.float_utils import float_compare

module = "kisah_manis_penerimaan"
product = env.ref(f"{module}.product_milk_native")
location = env.ref("stock.stock_location_stock")  # Gudang Sunda = WH/Stock
vendor = env.ref(f"{module}.supplierinfo_dairy_native")
assert vendor.partner_id == env.ref(f"{module}.partner_dairy_native")

baseline_id = env.ref(f"{module}.baseline_quant_milk", raise_if_not_found=False)
if not baseline_id:
    current = product.with_context(location=location.id).qty_available
    if float_compare(current, 0.0, precision_rounding=product.uom_id.rounding) == 0:
        quant = env["stock.quant"].search([
            ("product_id", "=", product.id),
            ("location_id", "=", location.id),
            ("lot_id", "=", False),
            ("package_id", "=", False),
            ("owner_id", "=", False),
        ], limit=1)
        if not quant:
            quant = env["stock.quant"].create({
                "product_id": product.id, "location_id": location.id,
            })
        quant.with_context(inventory_mode=True).write({"inventory_quantity": 20.0})
        quant.action_apply_inventory()
    elif float_compare(current, 20.0, precision_rounding=product.uom_id.rounding) != 0:
        raise UserError(
            f"Stok Susu di WH/Stock sudah {current:g} L, bukan 0 atau 20 L. "
            "Jangan timpa stok transaksi yang sudah ada; gunakan database uji baru."
        )
    quant = env["stock.quant"].search([
        ("product_id", "=", product.id),
        ("location_id", "=", location.id),
    ], limit=1)
    env["ir.model.data"].create({
        "module": module, "name": "baseline_quant_milk",
        "model": "stock.quant", "res_id": quant.id, "noupdate": True,
    })
    print("Baseline Susu 20 L di WH/Stock dicatat.")
else:
    print("Baseline stok sudah pernah dicatat; tidak mereset stok saat ini.")

rule = env.ref(f"{module}.orderpoint_milk_m4", raise_if_not_found=False)
if not rule:
    rule = env["stock.warehouse.orderpoint"].search([
        ("product_id", "=", product.id),
        ("location_id", "=", location.id),
    ], limit=1)
    if not rule:
        rule = env["stock.warehouse.orderpoint"].create({
            "product_id": product.id,
            "location_id": location.id,
            "product_min_qty": 30.0,
            "product_max_qty": 40.0,
            "trigger": "manual",
        })
    else:
        # Sebagai seed skenario eksplisit, setel aturan yang sudah ada pada produk/lokasi ini.
        rule.write({"product_min_qty": 30.0, "product_max_qty": 40.0, "trigger": "manual"})
    env["ir.model.data"].create({
        "module": module, "name": "orderpoint_milk_m4",
        "model": "stock.warehouse.orderpoint", "res_id": rule.id, "noupdate": True,
    })

print(f"Aturan Susu: minimum {rule.product_min_qty:g} L, maksimum {rule.product_max_qty:g} L")
print(f"Stok saat ini: {product.with_context(location=location.id).qty_available:g} L")
print("Pemasok produk:", vendor.partner_id.display_name)
print("Catatan: 28 L tanpa PO => usulan 12 L; PO aktif mengubah forecast dan usulan.")
env.cr.commit()
