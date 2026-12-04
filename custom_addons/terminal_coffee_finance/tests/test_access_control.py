import base64
from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import Form, TransactionCase


@tagged("post_install", "-at_install")
class TestAccessControl(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.outlet_du = cls.env["terminal.coffee.outlet"].create({
            "name": "Terminal Coffee DU Test",
            "code": "ACDU",
        })
        cls.outlet_makmur = cls.env["terminal.coffee.outlet"].create({
            "name": "Terminal Coffee Makmur Test",
            "code": "ACMKM",
        })

        def make_account(code, kind, reconcile=False):
            return cls.env["account.account"].create({
                "code": code,
                "name": "AC Test " + code,
                "account_type": kind,
                "reconcile": reconcile,
                "company_id": cls.company.id,
            })

        cls.cash_account = make_account("AC01", "asset_cash")
        cls.bank_account = make_account("AC02", "asset_cash")
        cls.income_account = make_account("AC03", "income")
        cls.expense_account = make_account("AC04", "expense")
        cls.cogs_account = make_account("AC05", "expense_direct_cost")
        cls.receivable_account = make_account("AC06", "asset_receivable", reconcile=True)
        cls.payable_account = make_account("AC07", "liability_payable", reconcile=True)

        cls.general_journal = cls.env["account.journal"].create({
            "name": "AC General Journal",
            "code": "ACGEN",
            "type": "general",
            "company_id": cls.company.id,
        })
        cls.sale_journal = cls.env["account.journal"].create({
            "name": "AC Sale Journal",
            "code": "ACSAL",
            "type": "sale",
            "default_account_id": cls.income_account.id,
            "company_id": cls.company.id,
        })
        cls.purchase_journal = cls.env["account.journal"].create({
            "name": "AC Purchase Journal",
            "code": "ACPUR",
            "type": "purchase",
            "default_account_id": cls.expense_account.id,
            "company_id": cls.company.id,
        })
        cls.partner = cls.env["res.partner"].create({
            "name": "Mitra Uji RBAC",
            "property_account_receivable_id": cls.receivable_account.id,
            "property_account_payable_id": cls.payable_account.id,
        })
        cls.product = cls.env["product.product"].create({
            "name": "Biji Kopi Uji RBAC",
            "type": "consu",
            "purchase_ok": True,
        })

        def make_user(name, login, group_xmlids, outlets=None):
            groups = cls.env["res.groups"]
            for xmlid in group_xmlids:
                groups |= cls.env.ref(xmlid)
            vals = {
                "name": name,
                "login": login,
                "company_id": cls.company.id,
                "company_ids": [Command.set([cls.company.id])],
                "groups_id": [Command.set(groups.ids)],
            }
            if outlets:
                vals["tc_outlet_ids"] = [Command.set(outlets.ids)]
            return cls.env["res.users"].with_context(no_reset_password=True).create(vals)

        cls.functional_admin = make_user(
            "Admin Fungsional AC",
            "ac_functional_admin",
            [
                "terminal_coffee_finance.group_reconciliation_accounting",
                "base.group_system",
                "base.group_partner_manager",
            ],
        )
        cls.accountant = make_user(
            "Accounting AC",
            "ac_accountant",
            ["terminal_coffee_finance.group_reconciliation_accounting"],
        )
        cls.captain_du = make_user(
            "Captain DU AC",
            "ac_captain_du",
            ["terminal_coffee_finance.group_reconciliation_captain"],
            outlets=cls.outlet_du,
        )
        cls.captain_makmur = make_user(
            "Captain Makmur AC",
            "ac_captain_makmur",
            ["terminal_coffee_finance.group_reconciliation_captain"],
            outlets=cls.outlet_makmur,
        )
        cls.finance = make_user(
            "Finance AC",
            "ac_finance",
            ["terminal_coffee_finance.group_finance"],
        )
        cls.cost_control = make_user(
            "Cost Control AC",
            "ac_cost_control",
            ["terminal_coffee_finance.group_cost_control"],
        )
        cls.support = make_user(
            "Business Support AC",
            "ac_support",
            ["terminal_coffee_finance.group_business_support"],
        )
        cls.ceo = make_user(
            "CEO AC",
            "ac_ceo",
            ["terminal_coffee_finance.group_ceo"],
        )
        cls.developer = make_user(
            "System Developer AC",
            "ac_developer",
            ["terminal_coffee_finance.group_developer"],
        )

    def _visible_menus(self, user):
        return self.env["ir.ui.menu"].with_user(user)._visible_menu_ids()

    def test_01_functional_admin_manages_users_roles_and_outlets(self):
        captain_group = self.env.ref("terminal_coffee_finance.group_reconciliation_captain")
        ResUsers = self.env["res.users"].with_user(self.functional_admin).with_context(no_reset_password=True)
        managed = ResUsers.create({
            "name": "Captain Baru AC",
            "login": "ac_managed_captain",
            "tc_role_ids": [Command.set([captain_group.id])],
            "tc_outlet_ids": [Command.set([self.outlet_du.id])],
        })
        self.assertEqual(managed.tc_role_ids, captain_group)
        self.assertTrue(managed.has_group("terminal_coffee_finance.group_reconciliation_captain"))
        self.assertEqual(managed.tc_outlet_ids, self.outlet_du)
        self.assertIn(managed, self.outlet_du.captain_ids)

        managed.write({
            "name": "Captain Pindah Makmur AC",
            "tc_outlet_ids": [Command.set([self.outlet_makmur.id])],
        })
        self.assertEqual(managed.name, "Captain Pindah Makmur AC")
        self.assertNotIn(managed, self.outlet_du.captain_ids)
        self.assertIn(managed, self.outlet_makmur.captain_ids)

        with Form(managed.with_user(self.functional_admin), view="base.view_users_form") as form:
            form.name = "Captain Form Updated AC"
            form.tc_outlet_ids.remove(id=self.outlet_makmur.id)
            form.tc_outlet_ids.add(self.outlet_du)
        self.assertEqual(managed.name, "Captain Form Updated AC")
        self.assertEqual(managed.tc_outlet_ids, self.outlet_du)

        visible = self._visible_menus(self.functional_admin)
        self.assertIn(self.env.ref("terminal_coffee_finance.menu_users_native").id, visible)
        self.assertIn(self.env.ref("terminal_coffee_finance.menu_business_roles").id, visible)

    def test_02_access_restriction_validation_and_sod(self):
        captain = self.env.ref("terminal_coffee_finance.group_reconciliation_captain")
        accounting = self.env.ref("terminal_coffee_finance.group_reconciliation_accounting")
        support = self.env.ref("terminal_coffee_finance.group_business_support")
        ceo = self.env.ref("terminal_coffee_finance.group_ceo")
        finance = self.env.ref("terminal_coffee_finance.group_finance")
        system = self.env.ref("base.group_system")
        ResUsers = self.env["res.users"].with_user(self.functional_admin).with_context(no_reset_password=True)

        for index, conflict in enumerate((
            accounting | ceo,
            accounting | support,
            support | ceo,
            captain | accounting,
        )):
            with self.assertRaises(ValidationError), self.cr.savepoint():
                ResUsers.create({
                    "name": f"Conflict Group {index}",
                    "login": f"ac_conflict_group_{index}",
                    "groups_id": [Command.set(conflict.ids)],
                })
            with self.assertRaises(ValidationError), self.cr.savepoint():
                ResUsers.create({
                    "name": f"Conflict Role {index}",
                    "login": f"ac_conflict_role_{index}",
                    "tc_role_ids": [Command.set(conflict.ids)],
                })

        other_company = self.env["res.company"].create({"name": "Perusahaan Lain AC"})
        other_outlet = self.env["terminal.coffee.outlet"].create({
            "name": "Outlet Perusahaan Lain",
            "code": "ACOTH",
            "company_id": other_company.id,
        })
        with self.assertRaises(ValidationError), self.cr.savepoint():
            ResUsers.create({
                "name": "Cross Company Captain",
                "login": "ac_cross_company_captain",
                "tc_role_ids": [Command.set([captain.id])],
                "tc_outlet_ids": [Command.set([other_outlet.id])],
            })

        multi_user = ResUsers.create({
            "name": "Multi Company User",
            "login": "ac_multi_company_user",
            "company_ids": [Command.set([self.company.id, other_company.id])],
            "tc_role_ids": [Command.set([captain.id])],
            "tc_outlet_ids": [Command.set([other_outlet.id])],
        })
        with self.assertRaises(ValidationError), self.cr.savepoint():
            multi_user.write({"company_ids": [Command.set([self.company.id])]})

        temp_finance = ResUsers.create({
            "name": "Temp Finance Support",
            "login": "ac_temp_finance_support",
            "tc_role_ids": [Command.set((support | finance).ids)],
        })
        self.assertEqual(temp_finance.tc_role_ids, support | finance)

        sys_multi_role = ResUsers.create({
            "name": "System Multi Role",
            "login": "ac_system_multi_role",
            "groups_id": [Command.set((system | accounting | ceo).ids)],
        })
        self.assertTrue(sys_multi_role.has_group("base.group_system"))

        captain_no_outlet = ResUsers.create({
            "name": "Captain Without Outlet",
            "login": "ac_captain_no_outlet",
            "tc_role_ids": [Command.set([captain.id])],
        })
        self.assertFalse(captain_no_outlet.tc_outlet_ids)

    def test_03_captain_outlet_isolation(self):
        Rec = self.env["terminal.coffee.reconciliation"]
        rec_du = Rec.with_user(self.captain_du).create({
            "date": "2026-11-10",
            "outlet_id": self.outlet_du.id,
            "cash_amount": 100000,
        })
        rec_makmur = Rec.with_user(self.captain_makmur).create({
            "date": "2026-11-10",
            "outlet_id": self.outlet_makmur.id,
            "cash_amount": 200000,
        })
        rec_du.with_user(self.captain_du).write({"cash_amount": 120000})
        self.assertEqual(self.outlet_du.with_user(self.captain_du).read(["name"])[0]["name"], self.outlet_du.name)

        with self.assertRaises(AccessError):
            self.outlet_makmur.with_user(self.captain_du).read(["name"])
        with self.assertRaises(AccessError):
            rec_makmur.with_user(self.captain_du).read(["cash_amount"])
        with self.assertRaises(AccessError):
            Rec.with_user(self.captain_du).create({
                "date": "2026-11-11",
                "outlet_id": self.outlet_makmur.id,
                "cash_amount": 50000,
            })

        self.assertEqual(rec_makmur.with_user(self.captain_makmur).read(["cash_amount"])[0]["cash_amount"], 200000)
        with self.assertRaises(AccessError):
            rec_du.with_user(self.captain_makmur).read(["cash_amount"])
        with self.assertRaises(AccessError):
            Rec.with_user(self.captain_makmur).create({
                "date": "2026-11-11",
                "outlet_id": self.outlet_du.id,
                "cash_amount": 50000,
            })

        with self.assertRaises(AccessError):
            rec_du.with_user(self.captain_du).unlink()
        with self.assertRaises(AccessError):
            self.env["terminal.coffee.payment"].with_user(self.captain_du).search([])
        with self.assertRaises(AccessError):
            self.env["terminal.coffee.closing"].with_user(self.captain_du).search([])
        with self.assertRaises(AccessError):
            self.env["terminal.coffee.cost.analysis"].with_user(self.captain_du).search([])
        with self.assertRaises(AccessError):
            self.env["terminal.coffee.ledger"].with_user(self.captain_du).search([])
        with self.assertRaises(AccessError):
            self.env["terminal.coffee.pos.import"].with_user(self.captain_du).search([])

    def test_04_finance_access_matrix(self):
        Move = self.env["account.move"].with_user(self.finance)
        out_inv = Move.create({
            "move_type": "out_invoice",
            "partner_id": self.partner.id,
            "journal_id": self.sale_journal.id,
            "invoice_date": "2026-11-05",
            "tc_outlet_id": self.outlet_du.id,
            "invoice_line_ids": [Command.create({
                "name": "Catering Non-POS",
                "account_id": self.income_account.id,
                "price_unit": 500000,
                "tax_ids": [Command.clear()],
            })],
        })
        out_inv.write({"ref": "INV-FIN-01"})
        self.assertEqual(out_inv.read(["ref"])[0]["ref"], "INV-FIN-01")
        out_inv.unlink()

        in_inv = Move.create({
            "move_type": "in_invoice",
            "partner_id": self.partner.id,
            "journal_id": self.purchase_journal.id,
            "invoice_date": "2026-11-05",
            "tc_outlet_id": self.outlet_du.id,
            "invoice_line_ids": [Command.create({
                "name": "Biaya Listrik",
                "account_id": self.expense_account.id,
                "price_unit": 300000,
                "tax_ids": [Command.clear()],
            })],
        })
        in_inv.write({"ref": "BILL-FIN-01"})
        self.assertEqual(in_inv.read(["ref"])[0]["ref"], "BILL-FIN-01")
        in_inv.unlink()

        self.assertEqual(self.outlet_du.with_user(self.finance).read(["code"])[0]["code"], "ACDU")
        with self.assertRaises(AccessError):
            self.env["terminal.coffee.reconciliation"].with_user(self.finance).search([])
        with self.assertRaises(AccessError):
            self.env["terminal.coffee.closing"].with_user(self.finance).search([])
        with self.assertRaises(AccessError):
            self.env["terminal.coffee.cost.analysis"].with_user(self.finance).search([])
        with self.assertRaises(AccessError):
            self.env["terminal.coffee.ledger"].with_user(self.finance).search([])
        with self.assertRaises(AccessError):
            self.env["res.users"].with_user(self.finance).create({"name": "Denied", "login": "denied_fin"})
        with self.assertRaises(AccessError):
            self.accountant.with_user(self.finance).write({"name": "Tampered"})

    def test_05_cost_control_access_matrix(self):
        po = self.env["purchase.order"].with_user(self.cost_control).create({
            "partner_id": self.partner.id,
            "tc_outlet_id": self.outlet_du.id,
            "order_line": [Command.create({
                "product_id": self.product.id,
                "product_qty": 3,
                "price_unit": 50000,
            })],
        })
        po.with_user(self.cost_control).write({"partner_ref": "PO-CC-01"})
        self.assertEqual(po.read(["partner_ref"])[0]["partner_ref"], "PO-CC-01")

        picking_type = self.env["stock.picking.type"].with_context(active_test=False).search([
            ("company_id", "=", self.company.id), ("code", "=", "internal"),
        ], limit=1)
        warehouse = self.env["stock.warehouse"].search([("company_id", "=", self.company.id)], limit=1)
        loc_central = warehouse.lot_stock_id
        loc_du = self.env["stock.location"].create({
            "name": "Stok DU Test AC",
            "usage": "internal",
            "location_id": loc_central.id,
            "tc_outlet_id": self.outlet_du.id,
            "company_id": self.company.id,
        })
        loc_consumption = self.env["stock.location"].create({
            "name": "Pemakaian AC",
            "usage": "inventory",
            "company_id": self.company.id,
        })

        Picking = self.env["stock.picking"].with_user(self.cost_control)
        dist = Picking.create({
            "picking_type_id": picking_type.id,
            "location_id": loc_central.id,
            "location_dest_id": loc_du.id,
            "tc_outlet_id": self.outlet_du.id,
            "tc_material_purpose": "distribution",
            "tc_distribution_reference": "DIST-AC-01",
        })
        dist.write({"origin": "REQ-DIST-01"})
        cons = Picking.create({
            "picking_type_id": picking_type.id,
            "location_id": loc_du.id,
            "location_dest_id": loc_consumption.id,
            "tc_outlet_id": self.outlet_du.id,
            "tc_material_purpose": "consumption",
        })
        cons.write({"origin": "USE-01"})

        analysis = self.env["terminal.coffee.cost.analysis"].with_user(self.cost_control).create({
            "outlet_id": self.outlet_du.id,
            "date_from": "2026-11-01",
            "date_to": "2026-11-30",
            "compare_from": "2026-10-01",
            "compare_to": "2026-10-31",
        })
        self.assertEqual(analysis.outlet_id, self.outlet_du)

        draft_move = self.env["account.move"].with_user(self.accountant).create({
            "move_type": "entry",
            "date": "2026-11-05",
            "journal_id": self.general_journal.id,
            "tc_outlet_id": self.outlet_du.id,
            "line_ids": [
                Command.create({"account_id": self.cash_account.id, "debit": 100000}),
                Command.create({"account_id": self.income_account.id, "credit": 100000}),
            ],
        })
        self.assertEqual(draft_move.with_user(self.cost_control).read(["state"])[0]["state"], "draft")
        with self.assertRaises(AccessError):
            self.env["account.move"].with_user(self.cost_control).create({
                "move_type": "entry",
                "date": "2026-11-06",
                "journal_id": self.general_journal.id,
            })
        with self.assertRaises(AccessError):
            draft_move.with_user(self.cost_control).write({"ref": "Tampered"})

        closing = self.env["terminal.coffee.closing"].with_user(self.accountant).create({
            "date_from": "2026-11-01",
            "date_to": "2026-11-30",
            "outlet_id": self.outlet_du.id,
        })
        with self.assertRaises(AccessError):
            self.env["terminal.coffee.closing"].with_user(self.cost_control).search([])
        with self.assertRaises(AccessError):
            closing.with_user(self.cost_control).read(["name"])

    def test_06_business_support_and_ceo_stage_guards(self):
        Closing = self.env["terminal.coffee.closing"]
        with self.assertRaises(AccessError):
            Closing.with_user(self.support).create({
                "date_from": "2026-11-01", "date_to": "2026-11-30", "outlet_id": self.outlet_du.id,
            })
        with self.assertRaises(AccessError):
            Closing.with_user(self.ceo).create({
                "date_from": "2026-11-01", "date_to": "2026-11-30", "outlet_id": self.outlet_du.id,
            })

        closing = Closing.with_user(self.accountant).create({
            "date_from": "2026-11-01", "date_to": "2026-11-30", "outlet_id": self.outlet_du.id,
        })
        with self.assertRaises(AccessError):
            closing.with_user(self.support).unlink()
        with self.assertRaises(AccessError):
            closing.with_user(self.ceo).unlink()

        # Draft stage: review_note and decision_note blocked; transitions blocked.
        with self.assertRaises(AccessError):
            closing.with_user(self.support).write({"review_note": "Terlalu cepat"})
        with self.assertRaises(AccessError):
            closing.with_user(self.ceo).write({"decision_note": "Terlalu cepat"})
        with self.assertRaises(UserError):
            closing.with_user(self.support).action_review()
        with self.assertRaises(UserError):
            closing.with_user(self.ceo).action_approve()
        with self.assertRaises(AccessError):
            closing.with_user(self.support).action_approve()
        with self.assertRaises(AccessError):
            closing.with_user(self.ceo).action_submit()

        # Submit -> review stage.
        closing.with_user(self.accountant).action_submit()
        with self.assertRaises(AccessError):
            closing.with_user(self.ceo).write({"decision_note": "Belum tahap CEO"})
        with self.assertRaises(AccessError):
            closing.with_user(self.ceo).write({"review_note": "Bukan Support"})
        with self.assertRaises(AccessError):
            closing.with_user(self.support).write({"decision_note": "Bukan CEO"})
        with self.assertRaises(AccessError):
            closing.with_user(self.support).action_approve()
        with self.assertRaises(UserError):
            closing.with_user(self.ceo).action_approve()

        closing.with_user(self.support).write({"review_note": "Minta koreksi akun"})
        closing.with_user(self.support).action_revision()
        self.assertEqual(closing.state, "revision")

        # Revision stage: Support and CEO note writes blocked.
        with self.assertRaises(AccessError):
            closing.with_user(self.support).write({"review_note": "Sudah revisi"})
        with self.assertRaises(AccessError):
            closing.with_user(self.ceo).write({"decision_note": "Sudah revisi"})

        # Resubmit -> review -> ceo stage.
        closing.with_user(self.accountant).action_submit()
        closing.with_user(self.support).write({"review_note": "Pemeriksaan sesuai"})
        closing.with_user(self.support).action_review()
        self.assertEqual(closing.state, "ceo")

        # CEO stage: Support note and actions blocked; CEO can return or approve.
        with self.assertRaises(AccessError):
            closing.with_user(self.support).write({"review_note": "Ubah setelah diteruskan"})
        with self.assertRaises(UserError):
            closing.with_user(self.support).action_review()
        with self.assertRaises(UserError):
            closing.with_user(self.support).action_revision()

        closing.with_user(self.ceo).write({"decision_note": "Perlu lampiran tambahan"})
        closing.with_user(self.ceo).action_return()
        self.assertEqual(closing.state, "revision")

        closing.with_user(self.accountant).action_submit()
        closing.with_user(self.support).write({"review_note": "Lampiran lengkap"})
        closing.with_user(self.support).action_review()
        closing.with_user(self.ceo).write({"decision_note": "Disetujui final"})
        closing.with_user(self.ceo).action_approve()
        self.assertEqual(closing.state, "approved")

        # Approved stage: locked for all note edits.
        with self.assertRaises(UserError):
            closing.with_user(self.support).write({"review_note": "Terkunci"})
        with self.assertRaises(UserError):
            closing.with_user(self.ceo).write({"decision_note": "Terkunci"})

    def test_07_system_developer_access_matrix(self):
        csv_data = base64.b64encode(b"reference,date,cash,non_cash\nDEV-01,2026-11-02,100000,200000")
        wizard = self.env["terminal.coffee.pos.import"].with_user(self.developer).create({
            "outlet_id": self.outlet_du.id,
            "journal_id": self.general_journal.id,
            "sales_account_id": self.income_account.id,
            "cash_account_id": self.cash_account.id,
            "bank_account_id": self.bank_account.id,
            "file_data": csv_data,
        })
        wizard.action_import()
        imported = self.env["account.move"].search([("tc_pos_reference", "=", "ACDU/DEV-01")])
        self.assertEqual(len(imported), 1)

        draft_entry = self.env["account.move"].with_user(self.developer).create({
            "move_type": "entry",
            "date": "2026-11-03",
            "journal_id": self.general_journal.id,
            "tc_outlet_id": self.outlet_du.id,
            "line_ids": [
                Command.create({"account_id": self.cash_account.id, "debit": 50000}),
                Command.create({"account_id": self.income_account.id, "credit": 50000}),
            ],
        })
        draft_entry.with_user(self.developer).write({"ref": "HIST-01"})
        self.assertEqual(draft_entry.read(["ref"])[0]["ref"], "HIST-01")

        with self.assertRaises(AccessError):
            self.env["terminal.coffee.closing"].with_user(self.developer).search([])
        with self.assertRaises(AccessError):
            self.env["terminal.coffee.reconciliation"].with_user(self.developer).search([])
        with self.assertRaises(AccessError):
            self.env["terminal.coffee.cost.analysis"].with_user(self.developer).search([])
        with self.assertRaises(AccessError):
            self.env["terminal.coffee.ledger"].with_user(self.developer).search([])
        with self.assertRaises(AccessError):
            self.env["res.users"].with_user(self.developer).create({"name": "Denied", "login": "denied_dev"})

    def test_08_non_admin_denied_user_role_and_action_access(self):
        captain_group = self.env.ref("terminal_coffee_finance.group_reconciliation_captain")
        for non_admin in (
            self.accountant, self.finance, self.cost_control,
            self.support, self.ceo, self.captain_du, self.developer,
        ):
            with self.assertRaises(AccessError):
                self.env["res.users"].with_user(non_admin).create({
                    "name": "Unauthorized User", "login": f"unauth_{non_admin.login}",
                })
            other_user = self.captain_makmur if non_admin == self.captain_du else self.captain_du
            with self.assertRaises(AccessError):
                other_user.with_user(non_admin).write({"name": "Tampered"})
            with self.assertRaises(AccessError):
                non_admin.with_user(non_admin).write({"tc_role_ids": [Command.clear()]})
            with self.assertRaises(AccessError):
                captain_group.with_user(non_admin).write({"name": "Tampered Role"})

        with self.assertRaises(AccessError):
            self.accountant.with_user(self.accountant).write({"tc_role_ids": [Command.clear()]})
        with self.assertRaises(AccessError):
            self.accountant.with_user(self.accountant).write({"tc_outlet_ids": [Command.set([self.outlet_du.id])]})

        action = self.env.ref("terminal_coffee_finance.action_business_roles")
        self.assertEqual(action.groups_id, self.env.ref("base.group_system"))

        accountant_menus = self._visible_menus(self.accountant)
        admin_menus = self._visible_menus(self.functional_admin)
        for menu_xmlid in ("terminal_coffee_finance.menu_users_native", "terminal_coffee_finance.menu_business_roles"):
            menu_id = self.env.ref(menu_xmlid).id
            self.assertNotIn(menu_id, accountant_menus)
            self.assertIn(menu_id, admin_menus)

    def test_09_deletion_rules_draft_vs_finalized(self):
        # Drafts can be deleted by authorized roles.
        draft_move = self.env["account.move"].with_user(self.accountant).create({
            "move_type": "entry",
            "date": "2026-11-08",
            "journal_id": self.general_journal.id,
            "tc_outlet_id": self.outlet_du.id,
            "line_ids": [
                Command.create({"account_id": self.cash_account.id, "debit": 100000}),
                Command.create({"account_id": self.income_account.id, "credit": 100000}),
            ],
        })
        draft_move.unlink()
        self.assertFalse(draft_move.exists())

        draft_rec = self.env["terminal.coffee.reconciliation"].with_user(self.captain_du).create({
            "date": "2026-11-08", "outlet_id": self.outlet_du.id, "cash_amount": 100000,
        })
        with self.assertRaises(AccessError):
            draft_rec.with_user(self.captain_du).unlink()
        draft_rec.with_user(self.accountant).unlink()
        self.assertFalse(draft_rec.exists())

        draft_closing = self.env["terminal.coffee.closing"].with_user(self.accountant).create({
            "date_from": "2026-11-01", "date_to": "2026-11-30", "outlet_id": self.outlet_du.id,
        })
        draft_closing.unlink()
        self.assertFalse(draft_closing.exists())

        draft_analysis = self.env["terminal.coffee.cost.analysis"].with_user(self.cost_control).create({
            "outlet_id": self.outlet_du.id,
            "date_from": "2026-11-01", "date_to": "2026-11-30",
            "compare_from": "2026-10-01", "compare_to": "2026-10-31",
        })
        draft_analysis.unlink()
        self.assertFalse(draft_analysis.exists())

        # Finalized records cannot be deleted directly.
        posted_move = self.env["account.move"].with_user(self.accountant).create({
            "move_type": "entry",
            "date": "2026-11-09",
            "journal_id": self.general_journal.id,
            "tc_outlet_id": self.outlet_du.id,
            "line_ids": [
                Command.create({"account_id": self.cash_account.id, "debit": 250000}),
                Command.create({"account_id": self.income_account.id, "credit": 250000}),
            ],
        })
        posted_move.action_post()
        with self.assertRaises(UserError):
            posted_move.with_user(self.accountant).unlink()

        validated_rec = self.env["terminal.coffee.reconciliation"].with_user(self.captain_du).create({
            "date": "2026-11-09", "outlet_id": self.outlet_du.id, "cash_amount": 250000,
        })
        validated_rec.action_submit_cash()
        validated_rec.with_user(self.accountant).write({
            "pos_reference": "AC/POS/009", "pos_sales_amount": 250000,
            "pos_checked": True, "non_cash_checked": True,
        })
        validated_rec.with_user(self.accountant).action_validate()
        with self.assertRaises(UserError):
            validated_rec.with_user(self.accountant).unlink()

        approved_closing = self.env["terminal.coffee.closing"].with_user(self.accountant).create({
            "date_from": "2026-11-01", "date_to": "2026-11-30", "outlet_id": self.outlet_du.id,
        })
        approved_closing.action_submit()
        approved_closing.with_user(self.support).write({"review_note": "OK"})
        approved_closing.with_user(self.support).action_review()
        approved_closing.with_user(self.ceo).action_approve()
        with self.assertRaises(UserError):
            approved_closing.with_user(self.accountant).unlink()

        if hasattr(self.env["terminal.coffee.cost.analysis"], "action_verify"):
            verified_analysis = self.env["terminal.coffee.cost.analysis"].with_user(self.cost_control).create({
                "outlet_id": self.outlet_du.id,
                "date_from": "2026-11-01", "date_to": "2026-11-30",
                "compare_from": "2026-10-01", "compare_to": "2026-10-31",
            })
            verified_analysis.action_verify()
            with self.assertRaises(UserError):
                verified_analysis.with_user(self.cost_control).unlink()

    def test_10_role_revocation_cleans_implied_groups_and_access(self):
        ResUsers = self.env["res.users"].with_user(self.functional_admin).with_context(no_reset_password=True)
        cost_group = self.env.ref("terminal_coffee_finance.group_cost_control")
        captain_group = self.env.ref("terminal_coffee_finance.group_reconciliation_captain")
        accounting_group = self.env.ref("terminal_coffee_finance.group_reconciliation_accounting")
        finance_group = self.env.ref("terminal_coffee_finance.group_finance")
        base_user = self.env.ref("base.group_user")
        partner_manager = self.env.ref("base.group_partner_manager")

        # 1) Role switch: Cost Control -> Captain.
        user = ResUsers.create({
            "name": "Switch Role User",
            "login": "ac_switch_role_user",
            "groups_id": [Command.set([base_user.id])],
            "tc_role_ids": [Command.set([cost_group.id])],
        })
        cc_implied = (
            "purchase.group_purchase_user",
            "stock.group_stock_user",
            "account.group_account_readonly",
            "analytic.group_analytic_accounting",
            "stock.group_stock_multi_locations",
        )
        for xmlid in cc_implied:
            self.assertTrue(user.has_group(xmlid), xmlid)
        menus_before = self._visible_menus(user)
        self.assertIn(self.env.ref("terminal_coffee_finance.menu_purchase_native").id, menus_before)
        self.assertIn(self.env.ref("terminal_coffee_finance.menu_cost_analysis").id, menus_before)
        po = self.env["purchase.order"].with_user(user).create({"partner_id": self.partner.id})
        self.assertTrue(po.exists())
        analysis = self.env["terminal.coffee.cost.analysis"].with_user(user).create({
            "outlet_id": self.outlet_du.id,
            "date_from": "2026-11-01", "date_to": "2026-11-30",
            "compare_from": "2026-10-01", "compare_to": "2026-10-31",
        })
        self.assertTrue(analysis.exists())

        user.write({
            "tc_role_ids": [Command.set([captain_group.id])],
            "tc_outlet_ids": [Command.set([self.outlet_du.id])],
        })
        self.assertFalse(user.has_group("terminal_coffee_finance.group_cost_control"))
        for xmlid in cc_implied:
            self.assertFalse(user.has_group(xmlid), xmlid)
        self.assertIn(base_user, user.groups_id)
        self.assertIn(captain_group, user.groups_id)

        menus_after = self._visible_menus(user)
        self.assertNotIn(self.env.ref("terminal_coffee_finance.menu_purchase_native").id, menus_after)
        self.assertNotIn(self.env.ref("terminal_coffee_finance.menu_cost_analysis").id, menus_after)
        self.assertIn(self.env.ref("terminal_coffee_finance.menu_captain").id, menus_after)
        with self.assertRaises(AccessError):
            self.env["purchase.order"].with_user(user).create({"partner_id": self.partner.id})
        with self.assertRaises(AccessError):
            self.env["terminal.coffee.cost.analysis"].with_user(user).search([])
        rec = self.env["terminal.coffee.reconciliation"].with_user(user).create({
            "date": "2026-11-12", "outlet_id": self.outlet_du.id, "cash_amount": 80000,
        })
        self.assertTrue(rec.exists())

        # 2) Full revocation: Accounting -> cleared (unrelated base groups remain intact).
        acct_user = ResUsers.create({
            "name": "Revoked Accountant",
            "login": "ac_revoked_accountant",
            "groups_id": [Command.set([base_user.id, partner_manager.id])],
            "tc_role_ids": [Command.set([accounting_group.id])],
        })
        acct_implied = (
            "account.group_account_manager",
            "account.group_account_user",
            "account.group_account_invoice",
            "account.group_account_readonly",
            "analytic.group_analytic_accounting",
        )
        for xmlid in acct_implied:
            self.assertTrue(acct_user.has_group(xmlid), xmlid)
        acct_user.write({"tc_role_ids": [Command.clear()]})
        self.assertFalse(acct_user.has_group("terminal_coffee_finance.group_reconciliation_accounting"))
        for xmlid in acct_implied:
            self.assertFalse(acct_user.has_group(xmlid), xmlid)
        self.assertIn(base_user, acct_user.groups_id)
        self.assertIn(partner_manager, acct_user.groups_id)
        acct_menus = self._visible_menus(acct_user)
        self.assertNotIn(self.env.ref("terminal_coffee_finance.menu_reconciliation").id, acct_menus)
        self.assertNotIn(self.env.ref("terminal_coffee_finance.menu_ledger").id, acct_menus)
        self.assertNotIn(self.env.ref("terminal_coffee_finance.menu_closing").id, acct_menus)
        with self.assertRaises(AccessError):
            self.env["terminal.coffee.reconciliation"].with_user(acct_user).search([])
        with self.assertRaises(AccessError):
            self.env["terminal.coffee.closing"].with_user(acct_user).search([])

        # 3) Partial revocation with overlapping implied groups: Accounting + Finance -> Finance.
        hybrid = ResUsers.create({
            "name": "Hybrid Accounting Finance",
            "login": "ac_hybrid_acct_fin",
            "groups_id": [Command.set([base_user.id])],
            "tc_role_ids": [Command.set([accounting_group.id, finance_group.id])],
        })
        hybrid.write({"tc_role_ids": [Command.set([finance_group.id])]})
        self.assertFalse(hybrid.has_group("terminal_coffee_finance.group_reconciliation_accounting"))
        for xmlid in (
            "account.group_account_manager",
            "account.group_account_user",
            "account.group_account_readonly",
            "analytic.group_analytic_accounting",
        ):
            self.assertFalse(hybrid.has_group(xmlid), xmlid)
        for xmlid in (
            "terminal_coffee_finance.group_finance",
            "account.group_account_invoice",
            "base.group_user",
        ):
            self.assertTrue(hybrid.has_group(xmlid), xmlid)

        inv = self.env["account.move"].with_user(hybrid).create({
            "move_type": "out_invoice",
            "partner_id": self.partner.id,
            "journal_id": self.sale_journal.id,
            "invoice_date": "2026-11-12",
            "invoice_line_ids": [Command.create({
                "name": "Pendapatan Hybrid Finance",
                "account_id": self.income_account.id,
                "price_unit": 150000,
                "tax_ids": [Command.clear()],
            })],
        })
        self.assertTrue(inv.exists())
        with self.assertRaises(AccessError):
            self.env["terminal.coffee.reconciliation"].with_user(hybrid).search([])
        with self.assertRaises(AccessError):
            self.env["terminal.coffee.closing"].with_user(hybrid).search([])
