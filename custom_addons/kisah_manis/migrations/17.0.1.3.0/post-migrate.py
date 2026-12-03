"""Release Potongan A's native fixtures and Finance access without losing history."""
from odoo import SUPERUSER_ID, api
from odoo.tools import SQL


LEGACY_LINKS = (
    ('bar_sunda', 'stock_location_id', 'kisah_manis.stock_location_bar_sunda'),
    ('kitchen_sunda', 'stock_location_id', 'kisah_manis.stock_location_kitchen_sunda'),
    ('branch_dago', 'stock_warehouse_id', 'kisah_manis.stock_warehouse_dago'),
    ('warehouse_dago', 'stock_location_id', 'kisah_manis.stock_location_dago'),
    ('bar_dago', 'stock_location_id', 'kisah_manis.stock_location_bar_dago'),
    ('kitchen_dago', 'stock_location_id', 'kisah_manis.stock_location_kitchen_dago'),
    ('ingredient_coffee', 'product_id', 'kisah_manis.product_coffee'),
    ('ingredient_sugar', 'product_id', 'kisah_manis.product_sugar'),
    ('ingredient_dago', 'product_id', 'kisah_manis.product_coffee'),
    ('ingredient_milk_sunda', 'product_id', 'kisah_manis.product_milk_sunda'),
    ('ingredient_vanilla_sunda', 'product_id', 'kisah_manis.product_vanilla_sunda'),
    ('ingredient_flour_sunda', 'product_id', 'kisah_manis.product_flour_sunda'),
    ('ingredient_butter_sunda', 'product_id', 'kisah_manis.product_butter_sunda'),
    ('ingredient_tea_dago', 'product_id', 'kisah_manis.product_tea_dago'),
    ('ingredient_cocoa_dago', 'product_id', 'kisah_manis.product_cocoa_dago'),
    ('ingredient_rice_dago', 'product_id', 'kisah_manis.product_rice_dago'),
    ('supplier_kopi', 'partner_id', 'kisah_manis.partner_kopi'),
    ('supplier_baking_sunda', 'partner_id', 'kisah_manis.partner_baking_sunda'),
    ('supplier_beverage_dago', 'partner_id', 'kisah_manis.partner_beverage_dago'),
    ('supplier_kitchen_dago', 'partner_id', 'kisah_manis.partner_kitchen_dago'),
    ('supplier_dairy_farm', 'partner_id', 'kisah_manis.partner_dairy_farm'),
    ('supply_kopi', 'supplierinfo_id', 'kisah_manis.seller_kopi'),
    ('supply_milk_sunda', 'supplierinfo_id', 'kisah_manis.seller_milk_sunda'),
    ('supply_vanilla_sunda', 'supplierinfo_id', 'kisah_manis.seller_vanilla_sunda'),
    ('supply_flour_sunda', 'supplierinfo_id', 'kisah_manis.seller_flour_sunda'),
    ('supply_butter_sunda', 'supplierinfo_id', 'kisah_manis.seller_butter_sunda'),
    ('supply_tea_dago', 'supplierinfo_id', 'kisah_manis.seller_tea_dago'),
    ('supply_cocoa_dago', 'supplierinfo_id', 'kisah_manis.seller_cocoa_dago'),
    ('supply_rice_dago', 'supplierinfo_id', 'kisah_manis.seller_rice_dago'),
    ('supply_dairy_milk', 'supplierinfo_id', 'kisah_manis.seller_dairy_milk'),
)

FINANCE_RECORDS = (
    ("ir.ui.menu", "menu_finance"),
    ("ir.actions.act_window.view", "action_view_finance_"),
    ("ir.actions.act_window", "action_finance_"),
    ("ir.ui.view", "finance_"),
    ("ir.rule", "finance_"),
    ("ir.model.access", "access_finance_"),
)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    xmlids = env["ir.model.data"]
    for model, prefix in FINANCE_RECORDS:
        obsolete = xmlids.search([
            ("module", "=", "kisah_manis"),
            ("model", "=", model),
            ("name", "=like", prefix + "%"),
        ])
        env[model].browse(obsolete.mapped("res_id")).exists().unlink()
        obsolete.exists().unlink()

    for source, field, target in LEGACY_LINKS:
        record = env.ref("kisah_manis." + source, raise_if_not_found=False)
        old_target = env.ref(target, raise_if_not_found=False)
        if not record or not old_target:
            continue
        # Clearing optional references must also work for legacy drafts.
        cr.execute(SQL(
            "UPDATE %s SET %s = NULL WHERE id = %s AND %s = %s",
            SQL.identifier(record._table), SQL.identifier(field), record.id,
            SQL.identifier(field), old_target.id,
        ))
        record.invalidate_recordset([field])
    env.registry.clear_cache()
