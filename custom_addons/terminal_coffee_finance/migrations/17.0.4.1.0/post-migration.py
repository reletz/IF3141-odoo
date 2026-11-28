from odoo import SUPERUSER_ID, api
from odoo.addons.terminal_coffee_finance.models.initial_configuration import load_initial_configuration


def migrate(cr, version):
    # Install the new defaults once on upgrade; normal updates leave them alone.
    load_initial_configuration(api.Environment(cr, SUPERUSER_ID, {}))
