from secrets import token_urlsafe

from psycopg2 import IntegrityError

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import TransactionCase


class TestMasterAccess(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sunda, cls.dago = cls.env["km.branch"].create([{"name": "Test Sunda"}, {"name": "Test Dago"}])
        cls.kg = cls.env.ref("uom.product_uom_kgm")
        cls.gram = cls.env.ref("uom.product_uom_gram")

        def user(role, branch, division="bar"):
            return cls.env["res.users"].create({"name": role + str(branch.ids) + division,
                "login": "km_test_" + role + "_".join(map(str, branch.ids)) + division, "km_managed": True,
                "km_branch_ids": [Command.set(branch.ids)], "km_division": division,
                "groups_id": [Command.set([cls.env.ref("kisah_manis.group_" + role).id])]})

        cls.operator = user("operations", cls.sunda)
        cls.head = user("head", cls.sunda)
        cls.kitchen = user("head", cls.sunda, "kitchen")
        cls.other_head = user("head", cls.dago)
        cls.keeper = user("keeper", cls.sunda)
        cls.manager = user("manager", cls.sunda)
        cls.purchasing = user("purchasing", cls.sunda)
        cls.system = user("system", cls.sunda | cls.dago)
        cls.warehouse = cls.env["km.location"].create({"name": "Gudang", "branch_id": cls.sunda.id, "kind": "warehouse"})
        cls.bar = cls.env["km.location"].create({"name": "Bar", "branch_id": cls.sunda.id,
                                               "kind": "operational", "division": "bar"})
        cls.other_location = cls.env["km.location"].create({"name": "Dago", "branch_id": cls.dago.id, "kind": "warehouse"})
        cls.ingredient = cls.env["km.ingredient"].with_user(cls.operator).create(cls.ingredient_vals())

    @classmethod
    def ingredient_vals(cls, **extra):
        return dict({"name": "Kopi Test", "specification": "Arabika 1 kg", "branch_id": cls.sunda.id,
                     "division": "bar", "receipt_uom_id": cls.kg.id, "usage_uom_id": cls.gram.id}, **extra)

    def opening_vals(self, **extra):
        return dict({"ingredient_id": self.ingredient.id, "location_id": self.warehouse.id,
                     "quantity": 5, "uom_id": self.kg.id}, **extra)

    def test_conversion_and_head_validation(self):
        self.assertEqual(self.ingredient.conversion, 1000)
        self.assertEqual(self.ingredient.state, "draft")
        with self.assertRaises(AccessError):
            self.ingredient.with_user(self.operator).action_validate()
        with self.assertRaises(AccessError):
            self.ingredient.with_user(self.kitchen).action_validate()
        with self.assertRaises(AccessError):
            self.ingredient.with_user(self.other_head).action_validate()
        self.ingredient.with_user(self.head).action_validate()
        self.assertEqual(self.ingredient.validator_id, self.head)
        self.assertTrue(self.ingredient.validated_at)
        self.ingredient.with_user(self.operator).write({"specification": "Revisi spesifikasi"})
        self.assertEqual(self.ingredient.state, "draft")
        self.assertFalse(self.ingredient.validator_id)
        self.assertFalse(self.ingredient.validated_at)

    def test_rpc_cannot_forge_validation_or_scope(self):
        for vals in [{"state": "validated"}, {"validator_id": self.head.id}]:
            with self.assertRaises(AccessError):
                self.ingredient.with_user(self.operator).write(vals)
        with self.assertRaises(AccessError):
            self.env["km.ingredient"].with_user(self.operator).create(self.ingredient_vals(state="validated"))
        with self.assertRaises(AccessError):
            self.operator.with_user(self.operator).write({"km_branch_ids": [Command.link(self.dago.id)]})

    def test_cross_branch_read_write_create_and_extra_group(self):
        other = self.env["km.ingredient"].create(self.ingredient_vals(branch_id=self.dago.id))
        # An extra role must not override the global branch boundary.
        self.operator.groups_id |= self.env.ref("kisah_manis.group_manager")
        with self.assertRaises(AccessError):
            other.with_user(self.operator).read(["name"])
        with self.assertRaises(AccessError):
            other.with_user(self.operator).write({"name": "Forbidden"})
        with self.assertRaises(AccessError), self.cr.savepoint():
            self.env["km.ingredient"].with_user(self.operator).create(self.ingredient_vals(branch_id=self.dago.id))
        with self.assertRaises(AccessError), self.cr.savepoint():
            self.ingredient.with_user(self.operator).write({"branch_id": self.dago.id})

    def test_initial_stock_checks_and_unavailable_service(self):
        unsaved = self.env["km.opening"].with_user(self.keeper).new(self.opening_vals())
        self.assertIn("belum disimpan", unsaved.result)
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env["km.opening"].with_user(self.keeper).create(self.opening_vals())
        self.ingredient.with_user(self.head).action_validate()
        with self.assertRaises(AccessError), self.cr.savepoint():
            self.env["km.opening"].with_user(self.keeper).create(self.opening_vals(location_id=self.other_location.id))
        with self.assertRaises(AccessError), self.cr.savepoint():
            self.env["km.opening"].with_user(self.operator).create(self.opening_vals())
        opening = self.env["km.opening"].with_user(self.keeper).create(self.opening_vals())
        self.assertEqual((opening.location_id, opening.quantity, opening.uom_id),
                         (self.warehouse, 5, self.kg))
        self.assertIn("Saldo belum tercatat", opening.result)
        for _attempt in range(2):
            with self.assertRaisesRegex(UserError, "Saldo belum tercatat"):
                opening.action_submit()
        self.assertEqual(opening.state, "draft")
        self.assertEqual(self.env["km.opening"].search_count([("ingredient_id", "=", self.ingredient.id)]), 1)
        self.env["km.opening"].with_user(self.operator).create(self.opening_vals(location_id=self.bar.id, quantity=250, uom_id=self.gram.id))

    def test_duplicate_opening_does_not_create_second_record(self):
        self.ingredient.with_user(self.head).action_validate()
        self.env["km.opening"].with_user(self.keeper).create(self.opening_vals())
        with self.assertRaises(IntegrityError), self.cr.savepoint():
            self.env["km.opening"].with_user(self.keeper).create(self.opening_vals())
        self.assertEqual(self.env["km.opening"].search_count([("ingredient_id", "=", self.ingredient.id)]), 1)

    def test_invalid_quantity_and_unit(self):
        self.ingredient.with_user(self.head).action_validate()
        for extra in [{"quantity": -1}, {"quantity": 0}, {"quantity": float("inf")},
                      {"uom_id": self.env.ref("uom.product_uom_unit").id}]:
            with self.assertRaises(ValidationError), self.cr.savepoint():
                self.env["km.opening"].with_user(self.keeper).create(self.opening_vals(**extra))

    def test_recipe_changes_require_revalidation_and_no_stock(self):
        menu = self.env["km.menu"].with_user(self.operator).create({"name": "Kopi", "branch_id": self.sunda.id, "division": "bar"})
        self.ingredient.with_user(self.head).action_validate()
        stock_counts = {model: self.env[model].search_count([]) for model in ("stock.quant", "stock.move")}
        line = self.env["km.recipe.line"].with_user(self.operator).create({"menu_id": menu.id, "ingredient_id": self.ingredient.id, "quantity": 18})
        line.invalidate_recordset()
        self.assertEqual(line.quantity, 18)
        self.assertEqual(line.uom_id, self.gram)
        self.assertEqual(self.ingredient.state, "draft")
        self.assertFalse(self.env["km.opening"].search([("ingredient_id", "=", self.ingredient.id)]))
        self.ingredient.with_user(self.head).action_validate()
        line.write({"quantity": 20})
        self.assertEqual(self.ingredient.state, "draft")
        for model, count in stock_counts.items():
            self.assertEqual(self.env[model].search_count([]), count)

    def test_supplier_lead_time_per_ingredient(self):
        supplier = self.env["km.supplier"].with_user(self.purchasing).create({"name": "Pemasok Test", "contact": "contoh@example.invalid", "branch_id": self.sunda.id})
        vals = {"supplier_id": supplier.id, "ingredient_id": self.ingredient.id, "specification": "1 kg tersegel", "lead_days": 3}
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env["km.supply.line"].with_user(self.purchasing).create(vals)
        self.ingredient.with_user(self.head).action_validate()
        supply = self.env["km.supply.line"].with_user(self.purchasing).create(vals)
        self.assertEqual(supply.lead_days, 3)
        supply.write({"lead_days": 4})
        supply.invalidate_recordset()
        self.assertEqual((supply.supplier_id, supply.ingredient_id, supply.lead_days),
                         (supplier, self.ingredient, 4))

    def test_only_draft_unreferenced_ingredient_can_be_deleted(self):
        self.ingredient.with_user(self.head).action_validate()
        with self.assertRaises(UserError):
            self.ingredient.with_user(self.operator).unlink()
        draft = self.env["km.ingredient"].with_user(self.operator).create(self.ingredient_vals(name="Boleh dihapus"))
        draft.unlink()
        self.assertFalse(draft.exists())
        referenced = self.env["km.ingredient"].with_user(self.operator).create(self.ingredient_vals(name="Acuan dirujuk"))
        menu = self.env["km.menu"].with_user(self.operator).create({
            "name": "Resep uji penghapusan", "branch_id": self.sunda.id, "division": "bar"})
        line = self.env["km.recipe.line"].with_user(self.operator).create({
            "menu_id": menu.id, "ingredient_id": referenced.id, "quantity": 18})
        self.assertEqual(referenced.state, "draft")
        with self.assertRaises(IntegrityError), self.cr.savepoint():
            referenced.unlink()
        self.assertTrue(referenced.exists())
        self.assertEqual(line.ingredient_id, referenced)

    def test_manager_creates_branch_with_explicit_scope(self):
        branch = self.env["km.branch"].with_user(self.manager).create({"name": "Gerai Baru"})
        self.assertIn(branch, self.manager.km_branch_ids)
        self.assertEqual(branch.name, "Gerai Baru")

    def test_manager_adds_location_to_existing_branch(self):
        branch = self.sunda.with_user(self.manager)
        branch.write({"location_ids": [Command.create({
            "name": "Bar Uji Sunda", "kind": "operational", "division": "bar"})]})
        branch.invalidate_recordset(["location_ids"])
        location = branch.location_ids.filtered(lambda record: record.name == "Bar Uji Sunda")
        self.assertEqual((location.branch_id, location.kind, location.division),
                         (self.sunda, "operational", "bar"))

    def test_account_wizard_uses_real_users_without_admin(self):
        wizard = self.env["km.account.wizard"].with_user(self.system).create({
            "name": "Akun Baru", "login": "km_test_new", "password": token_urlsafe(24),
            "role": "operations", "division": "bar", "branch_ids": [Command.set(self.sunda.ids)],
            "policy": "   "})
        with self.assertRaisesRegex(ValidationError, "Ketentuan Manajemen"):
            wizard.action_save()
        self.assertFalse(self.env["res.users"].search_count([("login", "=", "km_test_new")]))
        wizard.policy = "Persetujuan Manajemen demo"
        wizard.action_save()
        account = self.env["res.users"].search([("login", "=", "km_test_new")])
        self.assertTrue(account.has_group("kisah_manis.group_operations"))
        self.assertFalse(account.has_group("base.group_system"))
        self.assertEqual(account.km_branch_ids, self.sunda)
        self.assertEqual(account.km_policy, wizard.policy)
        self.assertFalse(wizard.password)
        with self.assertRaises(AccessError):
            self.env.ref("base.user_admin").with_user(self.system).action_km_edit()
        with self.assertRaises(AccessError):
            account.with_user(self.system).write({"groups_id": [Command.link(self.env.ref("base.group_system").id)]})

    def test_account_edit_replaces_role_and_scope(self):
        other = self.env["km.ingredient"].create(self.ingredient_vals(name="Kopi Dago", branch_id=self.dago.id))
        self.assertEqual(self.ingredient.with_user(self.operator).name, "Kopi Test")
        with self.assertRaises(AccessError):
            other.with_user(self.operator).read(["name"])
        account = self.operator.with_user(self.system)
        action = account.action_km_edit()
        wizard = self.env["km.account.wizard"].with_user(self.system).with_context(**action["context"]).create({
            "role": "purchasing", "division": False, "branch_ids": [Command.set(self.dago.ids)],
            "policy": "Rotasi petugas ke Purchasing Dago",
        })
        with self.assertRaisesRegex(AccessError, "grup tambahan"), self.cr.savepoint():
            self.operator.groups_id |= self.env.ref("stock.group_stock_user")
            wizard.action_save()
        wizard.action_save()
        self.assertTrue(self.operator.has_group("kisah_manis.group_purchasing"))
        self.assertFalse(self.operator.has_group("kisah_manis.group_operations"))
        self.assertFalse(self.operator.has_group("base.group_system"))
        self.assertEqual(self.operator.km_branch_ids, self.dago)
        self.assertEqual(self.operator.km_policy, wizard.policy)
        with self.assertRaises(AccessError):
            self.ingredient.with_user(self.operator).read(["name"])
        self.assertEqual(other.with_user(self.operator).read(["name"])[0]["name"], "Kopi Dago")
        supplier = self.env["km.supplier"].with_user(self.operator).create({
            "name": "Pemasok Dago", "contact": "contoh@example.invalid", "branch_id": self.dago.id})
        self.assertEqual(supplier.branch_id, self.dago)

    def test_account_edit_preserves_transitive_role_groups(self):
        stock_user = self.env.ref("stock.group_stock_user")
        integration = self.env["res.groups"].create({
            "name": "Grup Uji Modul Pemakai",
            "implied_ids": [Command.link(stock_user.id)],
        })
        self.env.ref("kisah_manis.group_operations").write({"implied_ids": [Command.link(integration.id)]})
        self.assertIn(integration, self.operator.groups_id)
        self.assertTrue(self.operator.has_group("stock.group_stock_user"))

        context = self.operator.with_user(self.system).action_km_edit()["context"]
        wizard = self.env["km.account.wizard"].with_user(self.system).with_context(**context).create({
            "policy": "Cakupan baru dengan hak Inventory dari modul pemakai",
            "branch_ids": [Command.set(self.dago.ids)],
        })
        wizard.action_save()
        self.assertIn(integration, self.operator.groups_id)
        self.assertTrue(self.operator.has_group("stock.group_stock_user"))
        self.assertEqual(self.operator.km_branch_ids, self.dago)
        with self.assertRaises(AccessError):
            self.ingredient.with_user(self.operator).read(["name"])

        wizard.write({"role": "purchasing", "division": False})
        wizard.action_save()
        self.assertNotIn(integration, self.operator.groups_id)
        self.assertFalse(self.operator.has_group("stock.group_stock_user"))
        self.assertTrue(self.operator.has_group("kisah_manis.group_purchasing"))
        self.assertEqual(self.operator.km_branch_ids, self.dago)

    def test_system_cannot_modify_admin_via_forged_wizard(self):
        wizard = self.env["km.account.wizard"].with_user(self.system).create({
            "user_id": self.env.ref("base.user_admin").id, "name": "No", "login": "no",
            "role": "system", "branch_ids": [Command.set(self.sunda.ids)], "policy": "Demo"})
        with self.assertRaises(AccessError):
            wizard.action_save()
        account = self.env["res.users"].create({"name": "Orang di luar Kisah Manis", "login": "km_test_unmanaged"})
        wizard.user_id = account
        with self.assertRaises(AccessError):
            wizard.action_save()

    def test_operational_acl_revocation_preserves_head_validation(self):
        ingredient = self.ingredient.with_user(self.operator)
        self.assertEqual(ingredient.name, "Kopi Test")
        ingredient.write({"name": "Kopi sebelum pencabutan"})
        acl = self.env.ref("kisah_manis.access_ingredient_operations")
        rows = acl.with_user(self.system).read(["group_id", "model_id", "perm_write"])
        self.assertEqual(rows[0]["model_id"][0], acl.model_id.id)
        action = acl.with_user(self.system).action_km_edit()
        self.assertEqual(action["res_model"], "km.access.wizard")
        with self.assertRaises(AccessError):
            self.env.ref("base.model_res_users").with_user(self.system).read(["name"])
        self.assertTrue(acl.perm_unlink)
        wizard = self.env["km.access.wizard"].with_user(self.system).with_context(**action["context"]).create({
            "perm_write": False, "policy": "   "})
        with self.assertRaisesRegex(ValidationError, "Ketentuan Manajemen"):
            wizard.action_save()
        self.assertTrue(acl.perm_write)
        wizard.policy = "Manajemen membatasi perubahan"
        wizard.action_save()
        self.assertTrue(acl.perm_unlink)
        self.assertEqual(ingredient.read(["name"])[0]["name"], "Kopi sebelum pencabutan")
        with self.assertRaises(AccessError):
            ingredient.write({"name": "Percobaan perubahan"})
        ingredient.invalidate_recordset(["name"])
        self.assertEqual(ingredient.name, "Kopi sebelum pencabutan")
        with self.assertRaises(AccessError):
            wizard.with_user(self.operator).action_save()
        for head in (self.kitchen, self.other_head):
            with self.assertRaises(AccessError):
                self.ingredient.with_user(head).action_validate()
        self.ingredient.with_user(self.head).action_validate()
        self.assertEqual(ingredient.state, "validated")
        self.assertEqual(ingredient.validator_id, self.head)
        self.assertTrue(ingredient.validated_at)

    def test_acl_wizard_rejects_other_modules(self):
        acl = self.env["ir.model.access"].search([("model_id.model", "=", "res.users")], limit=1)
        wizard = self.env["km.access.wizard"].with_user(self.system).create({
            "access_id": acl.id, "perm_read": True, "perm_write": True, "policy": "No"})
        with self.assertRaises(AccessError):
            wizard.action_save()

    def test_configuration_is_used_on_opening_form(self):
        config = self.env.ref("kisah_manis.config_opening")
        with self.assertRaises(AccessError):
            config.with_user(self.operator).write({"value": "No"})
        config.with_user(self.system).write({"value": "Petunjuk baru oleh Pengelola Sistem"})
        self.ingredient.with_user(self.head).action_validate()
        opening = self.env["km.opening"].with_user(self.keeper).create(self.opening_vals())
        self.assertEqual(opening.instruction, config.value)

    def test_views_load_for_each_role(self):
        for user, model, prefix in [
            (self.operator, "km.ingredient", "ingredient"),
            (self.operator, "km.menu", "menu"),
            (self.purchasing, "km.supplier", "supplier"),
            (self.manager, "km.branch", "branch"),
            (self.keeper, "km.opening", "opening"),
            (self.system, "res.users", "users"),
            (self.system, "ir.model.access", "access"),
            (self.system, "km.config", "config"),
        ]:
            views = [(self.env.ref(f"kisah_manis.{prefix}_{kind}").id, kind) for kind in ["tree", "form"]]
            result = self.env[model].with_user(user).get_views(views)
            self.assertIn("form", result["views"])
            if prefix in ("users", "access"):
                action = self.env.ref(f"kisah_manis.action_{prefix}")
                self.assertEqual(action.read(["views"])[0]["views"][0][1], "tree")
