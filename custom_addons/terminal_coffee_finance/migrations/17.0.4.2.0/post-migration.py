from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Activate warehouse internal picking types for material transfers."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    for warehouse in env["stock.warehouse"].search([]):
        if warehouse.int_type_id and not warehouse.int_type_id.active:
            warehouse.int_type_id.active = True
