from odoo import api, SUPERUSER_ID


def migrate(cr, version):
    """Refresh derived report titles after replacing the manually entered name."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    reports = env['terminal.coffee.closing'].search([])
    env.add_to_compute(reports._fields['name'], reports)
    reports._recompute_recordset(['name'])
