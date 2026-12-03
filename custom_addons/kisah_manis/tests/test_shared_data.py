from odoo.tests.common import TransactionCase


class TestSharedData(TransactionCase):
    def test_team_xml_ids_resolve_and_match_branch_and_unit(self):
        def ref(name):
            return self.env.ref(f"kisah_manis.{name}")

        for suffix in ("sunda", "dago"):
            branch = ref(f"branch_{suffix}")
            for location, kind, division in (
                ("warehouse", "warehouse", False),
                ("bar", "operational", "bar"),
                ("kitchen", "operational", "kitchen"),
            ):
                record = ref(f"{location}_{suffix}")
                self.assertEqual((record.branch_id, record.kind, record.division),
                                 (branch, kind, division))

        self.assertEqual(ref("ingredient_sugar").state, "draft")
        self.assertEqual(ref("ingredient_dago").state, "draft")
        for suffix in ("kopi", "milk_sunda", "vanilla_sunda", "flour_sunda", "butter_sunda",
                       "tea_dago", "cocoa_dago", "rice_dago"):
            supply = ref(f"supply_{suffix}")
            material = supply.ingredient_id
            self.assertEqual(material.branch_id, supply.supplier_id.branch_id)
            self.assertEqual(material.state, "validated")
            self.assertEqual(material.conversion, 1000)
        self.assertEqual(ref("supply_kopi").ingredient_id, ref("ingredient_coffee"))
        self.assertEqual(ref("supply_kopi").supplier_id, ref("supplier_kopi"))
        self.assertEqual(ref("ingredient_milk_sunda").usage_uom_id, ref("uom_millilitre"))
