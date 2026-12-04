from lxml import etree
from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import Form, TransactionCase


@tagged("post_install", "-at_install")
class TestCostAnalysis(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.du = cls.env["terminal.coffee.outlet"].create({
            "name": "Terminal Coffee DU Test",
            "code": "TESTF04DU",
            "company_id": cls.company.id,
        })
        cls.makmur = cls.env["terminal.coffee.outlet"].create({
            "name": "Terminal Coffee Makmur Test",
            "code": "TESTF04MK",
            "company_id": cls.company.id,
        })

        def make_account(code, account_type, reconcile=False):
            return cls.env["account.account"].create({
                "code": code,
                "name": "TC F04 " + code,
                "account_type": account_type,
                "company_id": cls.company.id,
                "reconcile": reconcile,
            })

        cls.cash_account = make_account("TCF04CSH", "asset_cash")
        cls.income_account = make_account("TCF04INC", "income")
        cls.cogs_account = make_account("TCF04COG", "expense_direct_cost")
        cls.payable_account = make_account("TCF04PAY", "liability_payable", reconcile=True)

        cls.journal = cls.env["account.journal"].create({
            "name": "TC F04 General",
            "code": "TF04G",
            "type": "general",
            "company_id": cls.company.id,
        })
        cls.purchase_journal = cls.env["account.journal"].search([
            ("company_id", "=", cls.company.id),
            ("type", "=", "purchase"),
        ], limit=1) or cls.env["account.journal"].create({
            "name": "TC F04 Purchase",
            "code": "TF04P",
            "type": "purchase",
            "company_id": cls.company.id,
        })

        cls.cost_control = cls.env["res.users"].create({
            "name": "TC F04 Cost Control",
            "login": "tc_f04_cost_control",
            "groups_id": [Command.set(cls.env.ref("terminal_coffee_finance.group_cost_control").ids)],
        })
        cls.accountant = cls.env["res.users"].create({
            "name": "TC F04 Accounting",
            "login": "tc_f04_accountant",
            "groups_id": [Command.set(cls.env.ref("terminal_coffee_finance.group_reconciliation_accounting").ids)],
        })
        cls.vendor = cls.env["res.partner"].create({
            "name": "Roastery Uji F04",
            "supplier_rank": 1,
            "property_account_payable_id": cls.payable_account.id,
        })
        uom_kg = cls.env.ref("uom.product_uom_kgm")
        cls.coffee_product = cls.env["product.product"].create({
            "name": "Biji Kopi Arabika Uji F04",
            "detailed_type": "product",
            "uom_id": uom_kg.id,
            "uom_po_id": uom_kg.id,
            "standard_price": 145000,
            "list_price": 145000,
            "purchase_ok": True,
            "sale_ok": False,
            "taxes_id": [Command.clear()],
            "supplier_taxes_id": [Command.clear()],
            "property_account_expense_id": cls.cogs_account.id,
        })

        cls.warehouse = cls.env["stock.warehouse"].search([("company_id", "=", cls.company.id)], limit=1)
        cls.stock_root = cls.warehouse.lot_stock_id
        cls.internal_type = cls.warehouse.int_type_id
        cls.loc_du = cls.env["stock.location"].create({
            "name": "Stok DU Uji F04",
            "usage": "internal",
            "location_id": cls.stock_root.id,
            "company_id": cls.company.id,
            "tc_outlet_id": cls.du.id,
        })
        cls.loc_makmur = cls.env["stock.location"].create({
            "name": "Stok Makmur Uji F04",
            "usage": "internal",
            "location_id": cls.stock_root.id,
            "company_id": cls.company.id,
            "tc_outlet_id": cls.makmur.id,
        })
        cls.loc_consumption = cls.env["stock.location"].search([
            ("company_id", "=", cls.company.id),
            ("usage", "in", ("inventory", "production")),
            ("name", "=ilike", "Pemakaian Bahan"),
        ], limit=1) or cls.env["stock.location"].create({
            "name": "Pemakaian Bahan",
            "usage": "inventory",
            "location_id": cls.env.ref("stock.stock_location_locations_virtual").id,
            "company_id": cls.company.id,
        })

    def _create_journal_entry(self, date, revenue, cogs, outlet=None, posted=True):
        lines = []
        if revenue:
            lines += [
                Command.create({"account_id": self.cash_account.id, "debit": revenue}),
                Command.create({"account_id": self.income_account.id, "credit": revenue}),
            ]
        if cogs:
            lines += [
                Command.create({"account_id": self.cogs_account.id, "debit": cogs}),
                Command.create({"account_id": self.cash_account.id, "credit": cogs}),
            ]
        move = self.env["account.move"].create({
            "move_type": "entry",
            "date": date,
            "journal_id": self.journal.id,
            "tc_outlet_id": (outlet or self.du).id,
            "line_ids": lines,
        })
        if posted:
            move.action_post()
        return move

    def _validate_picking(self, picking):
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        picking.button_validate()

    def test_internal_picking_type_active_and_seeded(self):
        self.assertTrue(self.internal_type.active)
        self.internal_type.active = False
        self.env["terminal.coffee.outlet"]._seed_stock_locations(
            self.company, [(self.du, self.loc_du.name)], "Pemakaian Bahan"
        )
        self.assertTrue(self.internal_type.active)

    def test_material_list_views_expose_outlet_and_reference(self):
        po_arch = self.env["purchase.order"].with_user(self.cost_control).get_view(
            self.env.ref("purchase.purchase_order_kpis_tree").id, "tree"
        )["arch"]
        po_fields = {node.get("name") for node in etree.fromstring(po_arch).iter("field")}
        self.assertIn("tc_outlet_id", po_fields)

        pick_arch = self.env["stock.picking"].with_user(self.cost_control).get_view(
            self.env.ref("stock.vpicktree").id, "tree"
        )["arch"]
        pick_fields = {node.get("name") for node in etree.fromstring(pick_arch).iter("field")}
        self.assertIn("tc_outlet_id", pick_fields)
        self.assertIn("tc_distribution_reference", pick_fields)

    def test_purchase_distribution_consumption_and_validations(self):
        po = self.env["purchase.order"].with_user(self.cost_control).create({
            "partner_id": self.vendor.id,
            "tc_outlet_id": self.du.id,
            "date_order": "2026-11-05 03:00:00",
            "order_line": [Command.create({
                "product_id": self.coffee_product.id,
                "product_qty": 20.0,
                "price_unit": 145000.0,
            })],
        })
        self.assertEqual(po.amount_untaxed, 2900000.0)
        po.button_confirm()
        self.assertEqual(len(po.picking_ids), 1)
        receipt = po.picking_ids
        self.assertEqual(receipt.tc_outlet_id, self.du)
        self._validate_picking(receipt)
        self.assertEqual(receipt.state, "done")

        prep_bill = po._prepare_invoice()
        self.assertEqual(prep_bill["tc_outlet_id"], self.du.id)
        bill_vals = dict(prep_bill, journal_id=self.purchase_journal.id, invoice_date="2026-11-05", invoice_line_ids=[
            Command.create({
                "product_id": self.coffee_product.id,
                "quantity": 20.0,
                "price_unit": 145000.0,
                "account_id": self.cogs_account.id,
            }),
        ])
        bill = self.env["account.move"].with_user(self.accountant).create(bill_vals)
        self.assertEqual(bill.tc_outlet_id, self.du)
        bill.action_post()

        makmur_bill = self.env["account.move"].with_user(self.accountant).create({
            "move_type": "in_invoice",
            "partner_id": self.vendor.id,
            "journal_id": self.purchase_journal.id,
            "invoice_date": "2026-11-05",
            "tc_outlet_id": self.makmur.id,
            "invoice_line_ids": [Command.create({
                "product_id": self.coffee_product.id,
                "quantity": 1.0,
                "price_unit": 145000.0,
                "account_id": self.cogs_account.id,
            })],
        })

        # Distribution requires outlet, different source/dest, and matching outlet locations/bills.
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env["stock.picking"].with_user(self.cost_control).create({
                "picking_type_id": self.internal_type.id,
                "location_id": self.stock_root.id,
                "location_dest_id": self.loc_du.id,
                "tc_material_purpose": "distribution",
            })
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env["stock.picking"].with_user(self.cost_control).create({
                "picking_type_id": self.internal_type.id,
                "location_id": self.loc_du.id,
                "location_dest_id": self.loc_du.id,
                "tc_outlet_id": self.du.id,
                "tc_material_purpose": "distribution",
            })
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env["stock.picking"].with_user(self.cost_control).create({
                "picking_type_id": self.internal_type.id,
                "location_id": self.stock_root.id,
                "location_dest_id": self.loc_makmur.id,
                "tc_outlet_id": self.du.id,
                "tc_material_purpose": "distribution",
            })
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env["stock.picking"].with_user(self.cost_control).create({
                "picking_type_id": self.internal_type.id,
                "location_id": self.stock_root.id,
                "location_dest_id": self.loc_du.id,
                "tc_outlet_id": self.du.id,
                "tc_material_purpose": "distribution",
                "tc_distribution_bill_id": makmur_bill.id,
            })

        dist = self.env["stock.picking"].with_user(self.cost_control).create({
            "picking_type_id": self.internal_type.id,
            "location_id": self.stock_root.id,
            "location_dest_id": self.loc_du.id,
            "tc_outlet_id": self.du.id,
            "tc_material_purpose": "distribution",
            "tc_distribution_reference": "DIST-DU-001",
            "tc_distribution_bill_id": bill.id,
            "scheduled_date": "2026-11-06 03:00:00",
            "move_ids": [Command.create({
                "name": "Distribusi Biji Kopi DU",
                "product_id": self.coffee_product.id,
                "product_uom_qty": 5.0,
                "product_uom": self.coffee_product.uom_id.id,
                "location_id": self.stock_root.id,
                "location_dest_id": self.loc_du.id,
            })],
        })
        dist.action_confirm()
        self._validate_picking(dist)
        self.assertEqual(dist.state, "done")
        self.assertEqual(dist.tc_distribution_reference, "DIST-DU-001")

        # Consumption onchange auto-routes to Pemakaian Bahan and auto-fills outlet from source location.
        cons_ctx = {
            "restricted_picking_type_code": "internal",
            "default_picking_type_code": "internal",
            "default_tc_material_purpose": "consumption",
        }
        with Form(self.env["stock.picking"].with_user(self.cost_control).with_context(**cons_ctx)) as form:
            form.picking_type_id = self.internal_type
            form.location_id = self.loc_du
            self.assertEqual(form.location_dest_id.usage, "inventory")
            self.assertEqual(form.tc_outlet_id, self.du)

        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env["stock.picking"].with_user(self.cost_control).create({
                "picking_type_id": self.internal_type.id,
                "location_id": self.loc_makmur.id,
                "location_dest_id": self.loc_consumption.id,
                "tc_outlet_id": self.du.id,
                "tc_material_purpose": "consumption",
            })
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env["stock.picking"].with_user(self.cost_control).create({
                "picking_type_id": self.internal_type.id,
                "location_id": self.loc_du.id,
                "location_dest_id": self.loc_makmur.id,
                "tc_outlet_id": self.du.id,
                "tc_material_purpose": "consumption",
            })

        cons = self.env["stock.picking"].with_user(self.cost_control).create({
            "picking_type_id": self.internal_type.id,
            "location_id": self.loc_du.id,
            "location_dest_id": self.loc_consumption.id,
            "tc_outlet_id": self.du.id,
            "tc_material_purpose": "consumption",
            "scheduled_date": "2026-11-10 03:00:00",
            "move_ids": [Command.create({
                "name": "Pemakaian Biji Kopi DU",
                "product_id": self.coffee_product.id,
                "product_uom_qty": 2.0,
                "product_uom": self.coffee_product.uom_id.id,
                "location_id": self.loc_du.id,
                "location_dest_id": self.loc_consumption.id,
            })],
        })
        cons.action_confirm()
        self._validate_picking(cons)
        self.assertEqual(cons.state, "done")

        other_po = self.env["purchase.order"].with_user(self.cost_control).create({
            "partner_id": self.vendor.id,
            "tc_outlet_id": self.makmur.id,
            "date_order": "2026-11-05 03:00:00",
        })
        analysis = self.env["terminal.coffee.cost.analysis"].with_user(self.cost_control).create({
            "outlet_id": self.du.id,
            "date_from": "2026-11-01",
            "date_to": "2026-11-30",
            "compare_from": "2026-10-01",
            "compare_to": "2026-10-31",
        })
        found_po = self.env["purchase.order"].with_user(self.cost_control).search(
            analysis.with_user(self.cost_control).action_purchases()["domain"]
        )
        self.assertIn(po, found_po)
        self.assertNotIn(other_po, found_po)

        found_dist = self.env["stock.picking"].with_user(self.cost_control).search(
            analysis.with_user(self.cost_control).action_distribution()["domain"]
        )
        self.assertIn(dist, found_dist)
        self.assertNotIn(cons, found_dist)

        found_cons = self.env["stock.picking"].with_user(self.cost_control).search(
            analysis.with_user(self.cost_control).action_consumption()["domain"]
        )
        self.assertIn(cons, found_cons)
        self.assertNotIn(dist, found_cons)

    def test_cost_analysis_calculation_recompute_zero_revenue_and_guards(self):
        self._create_journal_entry("2026-10-15", 3000000.0, 900000.0, outlet=self.du, posted=True)
        self._create_journal_entry("2026-11-15", 4000000.0, 1000000.0, outlet=self.du, posted=True)
        # Other outlet and draft entries must be excluded.
        self._create_journal_entry("2026-11-15", 5000000.0, 2000000.0, outlet=self.makmur, posted=True)
        self._create_journal_entry("2026-11-15", 9000000.0, 4000000.0, outlet=self.du, posted=False)

        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env["terminal.coffee.cost.analysis"].with_user(self.cost_control).create({
                "outlet_id": self.du.id,
                "date_from": "2026-11-30",
                "date_to": "2026-11-01",
                "compare_from": "2026-10-01",
                "compare_to": "2026-10-31",
            })
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env["terminal.coffee.cost.analysis"].with_user(self.cost_control).create({
                "outlet_id": self.du.id,
                "date_from": "2026-11-01",
                "date_to": "2026-11-30",
                "compare_from": "2026-10-31",
                "compare_to": "2026-10-01",
            })

        # Forged state via context or direct payload must be blocked or forced to draft.
        with self.assertRaises(AccessError):
            self.env["terminal.coffee.cost.analysis"].with_user(self.cost_control).create({
                "outlet_id": self.du.id,
                "date_from": "2026-11-01",
                "date_to": "2026-11-30",
                "compare_from": "2026-10-01",
                "compare_to": "2026-10-31",
                "state": "verified",
            })
        with self.assertRaises(AccessError):
            self.env["terminal.coffee.cost.analysis"].with_user(self.accountant).create({
                "outlet_id": self.du.id,
                "date_from": "2026-11-01",
                "date_to": "2026-11-30",
                "compare_from": "2026-10-01",
                "compare_to": "2026-10-31",
                "verification_note": "Tidak berwenang",
            })

        analysis = self.env["terminal.coffee.cost.analysis"].with_user(self.cost_control).with_context(
            default_state="verified"
        ).create({
            "outlet_id": self.du.id,
            "date_from": "2026-11-01",
            "date_to": "2026-11-30",
            "compare_from": "2026-10-01",
            "compare_to": "2026-10-31",
        })
        self.assertEqual(analysis.state, "draft")
        self.assertEqual(
            analysis.display_name,
            f"HPP dan Omzet - {self.du.name} (2026-11-01 s.d. 2026-11-30)",
        )
        self.assertAlmostEqual(analysis.revenue, 4000000.0)
        self.assertAlmostEqual(analysis.cogs, 1000000.0)
        self.assertAlmostEqual(analysis.ratio, 25.0)
        self.assertAlmostEqual(analysis.previous_revenue, 3000000.0)
        self.assertAlmostEqual(analysis.previous_cogs, 900000.0)
        self.assertAlmostEqual(analysis.previous_ratio, 30.0)
        self.assertAlmostEqual(analysis.revenue_change, 1000000.0)
        self.assertAlmostEqual(analysis.cogs_change, 100000.0)
        self.assertAlmostEqual(analysis.ratio_change, -5.0)

        journal_lines = self.env["account.move.line"].search(analysis.action_journal_items()["domain"])
        self.assertEqual(set(journal_lines.mapped("tc_outlet_id").ids), {self.du.id})
        self.assertEqual(set(journal_lines.mapped("parent_state")), {"posted"})

        # Posting a corrective entry updates computed figures automatically.
        self._create_journal_entry("2026-11-20", 1000000.0, 250000.0, outlet=self.du, posted=True)
        analysis.invalidate_recordset()
        self.assertAlmostEqual(analysis.revenue, 5000000.0)
        self.assertAlmostEqual(analysis.cogs, 1250000.0)
        self.assertAlmostEqual(analysis.ratio, 25.0)

        # Period without revenue must stay safe from division by zero.
        zero_rev = self.env["terminal.coffee.cost.analysis"].with_user(self.accountant).create({
            "outlet_id": self.du.id,
            "date_from": "2026-09-01",
            "date_to": "2026-09-30",
            "compare_from": "2026-08-01",
            "compare_to": "2026-08-31",
        })
        self.assertEqual(zero_rev.revenue, 0.0)
        self.assertEqual(zero_rev.ratio, 0.0)

        # Accounting can read/analyze in draft, but cannot write verification fields, verify, or unlink.
        with self.assertRaises(AccessError):
            analysis.with_user(self.accountant).write({"verification_note": "Dicoba Accounting"})
        with self.assertRaises(AccessError):
            analysis.with_user(self.accountant).action_verify()
        with self.assertRaises(AccessError):
            analysis.with_user(self.accountant).unlink()

        # Cost Control verifies, locking edits and deletion until reopened.
        analysis.with_user(self.cost_control).write({"verification_note": "Rasio sesuai target."})
        with self.assertRaises(AccessError):
            analysis.with_user(self.cost_control).write({"state": "verified"})
        analysis.with_user(self.cost_control).action_verify()
        self.assertEqual(analysis.state, "verified")
        self.assertEqual(analysis.verified_by_id, self.cost_control)
        self.assertTrue(analysis.verified_at)

        with self.assertRaises(UserError):
            analysis.with_user(self.cost_control).action_verify()
        with self.assertRaises(UserError):
            analysis.with_user(self.cost_control).write({"verification_note": "Diubah saat terkunci"})
        with self.assertRaises(UserError):
            analysis.with_user(self.accountant).write({"date_to": "2026-11-28"})
        with self.assertRaises(UserError):
            analysis.with_user(self.cost_control).unlink()

        # Render QWeb HTML & PDF report.
        report_action = self.env["ir.actions.report"].with_user(self.cost_control)
        html_content, html_format = report_action._render_qweb_html(
            "terminal_coffee_finance.action_report_cost_analysis", analysis.ids
        )
        self.assertEqual(html_format, "html")
        self.assertIn(b"Laporan Perbandingan HPP dan Omzet", html_content)
        pdf_content, report_format = report_action.with_context(force_report_rendering=True)._render_qweb_pdf(
            "terminal_coffee_finance.action_report_cost_analysis", analysis.ids
        )
        self.assertEqual(report_format, "pdf")
        self.assertTrue(pdf_content.startswith(b"%PDF"))

        # Reopen to draft and verify reset guards + draft deletion.
        with self.assertRaises(AccessError):
            analysis.with_user(self.accountant).action_reset_draft()
        analysis.with_user(self.cost_control).action_reset_draft()
        self.assertEqual(analysis.state, "draft")
        self.assertFalse(analysis.verified_by_id)
        self.assertFalse(analysis.verified_at)
        with self.assertRaises(UserError):
            analysis.with_user(self.cost_control).action_reset_draft()

        analysis.with_user(self.cost_control).write({"date_to": "2026-11-29"})
        analysis.with_user(self.cost_control).unlink()
        self.assertFalse(analysis.exists())
