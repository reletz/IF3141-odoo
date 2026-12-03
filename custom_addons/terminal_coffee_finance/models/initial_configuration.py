import logging

from odoo import api, models
from odoo.tools import convert_file


_logger = logging.getLogger(__name__)


def load_initial_configuration(env):
    convert_file(
        env, "terminal_coffee_finance", "data/initial_configuration.xml", {},
        mode="init", noupdate=True, kind="data",
    )


class TerminalCoffeeInitialConfiguration(models.Model):
    _inherit = "terminal.coffee.outlet"

    @api.model
    def _seed_initial_configuration(self, company_id, definitions, journal_definition, consumption_name):
        company = self.env["res.company"].browse(company_id)
        Outlet = self.with_company(company).with_context(active_test=False)
        company_domain = [("company_id", "=", company.id)]
        outlets = []
        for code, name, stock_name in definitions:
            outlet = Outlet.search(company_domain + [("code", "=ilike", code)], limit=1)
            if not outlet:
                matches = Outlet.search(company_domain + [("name", "=ilike", name)], limit=2)
                if len(matches) > 1:
                    _logger.warning("Terminal Coffee setup: multiple outlets named %s; resolve the mapping manually.", name)
                    continue
                outlet = matches or Outlet.create({
                    "company_id": company.id,
                    "currency_id": self.env.ref("base.IDR").id,
                    "code": code,
                    "name": name,
                })
            if outlet.active:
                outlets.append((outlet, stock_name))

        Outlet._seed_pos_journal(company, journal_definition, [outlet for outlet, _stock_name in outlets])
        Outlet._seed_stock_locations(company, outlets, consumption_name)

    @api.model
    def _seed_pos_journal(self, company, definition, outlets):
        missing = self.browse([outlet.id for outlet in outlets if not outlet.pos_journal_id])
        if not missing:
            return

        code, name = definition
        Journal = self.env["account.journal"].with_company(company).with_context(active_test=False)
        journal = Journal.search([("company_id", "=", company.id), ("code", "=ilike", code)], limit=1)
        if journal and (not journal.active or journal.type != "general"):
            _logger.warning("Terminal Coffee setup: journal %s is inactive or is not a general journal.", code)
            return
        if not journal:
            if not company.chart_template:
                return
            journal = Journal.create({"company_id": company.id, "code": code, "name": name, "type": "general"})
        missing.write({"pos_journal_id": journal.id})

    @api.model
    def _seed_stock_locations(self, company, outlets, consumption_name):
        Location = self.env["stock.location"].with_company(company).with_context(active_test=False)
        company_domain = [("company_id", "=", company.id)]
        consumption = Location.search(company_domain + [
            ("usage", "in", ("inventory", "production")),
            ("name", "=ilike", consumption_name),
        ], limit=1)
        if not consumption:
            Location.create({
                "company_id": company.id,
                "name": consumption_name,
                "usage": "inventory",
                "location_id": self.env.ref("stock.stock_location_locations_virtual").id,
            })

        warehouses = self.env["stock.warehouse"].with_company(company).search(company_domain, limit=2)
        if len(warehouses) != 1:
            _logger.warning("Terminal Coffee setup: select a warehouse and configure outlet stock locations manually.")
            return

        if warehouses.int_type_id and not warehouses.int_type_id.active:
            warehouses.int_type_id.active = True

        parent = warehouses.lot_stock_id
        internal = company_domain + [("usage", "=", "internal")]
        for outlet, name in outlets:
            if Location.search(internal + [("tc_outlet_id", "=", outlet.id), ("active", "=", True)], limit=1):
                continue
            existing = Location.search(internal + [
                ("location_id", "=", parent.id), ("name", "=ilike", name),
            ], limit=1)
            if existing:
                if existing.active and not existing.tc_outlet_id:
                    existing.tc_outlet_id = outlet
                continue
            Location.create({
                "company_id": company.id,
                "location_id": parent.id,
                "name": name,
                "usage": "internal",
                "tc_outlet_id": outlet.id,
            })


class AccountChartTemplate(models.AbstractModel):
    _inherit = "account.chart.template"

    def _post_load_data(self, template_code, company, template_data):
        result = super()._post_load_data(template_code, company, template_data)
        # Initial chart setup may replace earlier journals.
        if (company or self.env.company) == self.env.ref("base.main_company"):
            load_initial_configuration(self.env)
        return result
