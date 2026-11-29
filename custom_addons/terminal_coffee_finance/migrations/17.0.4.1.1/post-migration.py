from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Refresh discrepancies computed before the POS source was required."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    recaps = env["terminal.coffee.reconciliation"].search([])
    fields_to_refresh = ["difference_amount", "has_difference"]
    for field_name in fields_to_refresh:
        env.add_to_compute(recaps._fields[field_name], recaps)
    recaps._recompute_recordset(fields_to_refresh)
