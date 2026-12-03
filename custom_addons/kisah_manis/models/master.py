import math

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools.float_utils import float_is_zero, float_round


DIVISIONS = [("bar", "Bar"), ("kitchen", "Kitchen")]


def check_quantity_input(vals):
    # Periksa sebelum Odoo membulatkan Float, agar NaN/Infinity menjadi pesan validasi.
    if "quantity" in vals:
        try:
            valid = math.isfinite(float(vals["quantity"])) and float(vals["quantity"]) > 0
        except (TypeError, ValueError):
            valid = False
        if not valid:
            raise ValidationError("Jumlah harus berupa angka terbatas yang lebih dari nol.")


class NativeMapping(models.AbstractModel):
    _name = "km.native.mapping"
    _description = "Pemetaan Odoo Kisah Manis"
    _km_native_fields = ()

    def _km_mapping_admin(self):
        return self.env.su or self.env.user.has_group("base.group_system")

    @api.model_create_multi
    def create(self, vals_list):
        if self._km_native_fields and not self._km_mapping_admin():
            if any(vals.get(field) for vals in vals_list for field in self._km_native_fields):
                raise AccessError("Pemetaan Odoo hanya dapat diatur Administrator Odoo.")
            vals_list = [dict(vals, **dict.fromkeys(self._km_native_fields, False)) for vals in vals_list]
        return super().create(vals_list)

    def write(self, vals):
        if set(self._km_native_fields) & vals.keys() and not self._km_mapping_admin():
            raise AccessError("Pemetaan Odoo hanya dapat diatur Administrator Odoo.")
        return super().write(vals)


class ScopedMaster(models.AbstractModel):
    _name = "km.scoped"
    _inherit = "km.native.mapping"
    _description = "Cakupan data Kisah Manis"

    branch_id = fields.Many2one("km.branch", string="Gerai", required=True, ondelete="restrict")

    @api.constrains("branch_id")
    def _check_branch(self):
        if not self.env.su and not self.env.user.has_group("kisah_manis.group_system"):
            for record in self:
                if record.branch_id not in self.env.user.km_branch_ids:
                    raise AccessError("Gerai berada di luar cakupan akun Anda.")

    def _check_division(self):
        if not self.env.su and not self.env.user.has_group("kisah_manis.group_system"):
            for record in self:
                if record.division != self.env.user.km_division:
                    raise AccessError("Perubahan acuan hanya diizinkan untuk divisi Anda.")


class Branch(models.Model):
    _name = "km.branch"
    _inherit = "km.native.mapping"
    _description = "Gerai"
    _order = "name"
    _km_native_fields = ("stock_warehouse_id",)

    name = fields.Char(string="Nama Gerai", required=True)
    stock_warehouse_id = fields.Many2one("stock.warehouse", string="Gudang Odoo", ondelete="restrict")
    _sql_constraints = [("km_warehouse_unique", "unique(stock_warehouse_id)", "Gudang Odoo sudah dipakai oleh gerai lain.")]
    location_ids = fields.One2many("km.location", "branch_id", string="Lokasi Persediaan")

    @api.model
    def _seed_native_links(self, links):
        if not self.env.su:
            raise AccessError("Pemetaan data awal hanya dapat dipasang oleh Odoo.")
        for source, field, target in links:
            record = self.env.ref("kisah_manis." + source)
            if not record[field]:
                record[field] = self.env.ref(target)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        if not self.env.su:
            # Gerai baru masuk cakupan pembuatnya, tanpa memberikan peran admin Odoo.
            self.env.user.sudo().write({"km_branch_ids": [fields.Command.link(r.id) for r in records]})
        return records

    def write(self, vals):
        result = super().write(vals)
        if "stock_warehouse_id" in vals:
            self.env.registry.clear_cache()
        return result


class Location(models.Model):
    _name = "km.location"
    _inherit = "km.scoped"
    _description = "Lokasi Persediaan"
    _order = "branch_id, name"
    _km_native_fields = ("stock_location_id",)

    name = fields.Char(string="Nama Lokasi", required=True)
    kind = fields.Selection([("warehouse", "Gudang"), ("operational", "Area Operasional")],
                            string="Jenis Lokasi", required=True)
    division = fields.Selection(DIVISIONS, string="Divisi")
    stock_location_id = fields.Many2one("stock.location", string="Lokasi Stok Odoo", ondelete="restrict")
    _sql_constraints = [("km_stock_location_unique", "unique(stock_location_id)", "Lokasi stok Odoo sudah dipakai oleh acuan lain.")]

    @api.constrains("stock_location_id", "branch_id")
    def _check_native_location(self):
        for record in self.filtered("stock_location_id"):
            stock = record.stock_location_id
            if stock.usage != "internal" or stock.warehouse_id != record.branch_id.stock_warehouse_id:
                raise ValidationError("Lokasi internal Odoo harus berada di gudang Odoo gerai yang sama.")

    @api.constrains("kind", "division")
    def _check_kind(self):
        for record in self:
            if record.kind == "operational" and not record.division:
                raise ValidationError("Divisi wajib diisi untuk area operasional.")


class Ingredient(models.Model):
    _name = "km.ingredient"
    _inherit = ["km.scoped", "mail.thread"]
    _description = "Acuan Bahan Baku"
    _order = "name"
    _km_native_fields = ("product_id",)

    name = fields.Char(string="Nama Bahan Baku", required=True, tracking=True)
    specification = fields.Text(string="Spesifikasi", required=True, tracking=True)
    division = fields.Selection(DIVISIONS, string="Divisi Penanggung Jawab", required=True)
    receipt_uom_id = fields.Many2one("uom.uom", string="Satuan Penerimaan", required=True, ondelete="restrict")
    usage_uom_id = fields.Many2one("uom.uom", string="Satuan Pemakaian", required=True, ondelete="restrict")
    conversion = fields.Float(string="Faktor Konversi", compute="_compute_conversion", digits=(18, 8))
    conversion_label = fields.Char(string="Konversi", compute="_compute_conversion")
    state = fields.Selection([("draft", "Belum Tervalidasi"), ("validated", "Tervalidasi")],
                             string="Status Validasi", default="draft", required=True, tracking=True)
    validator_id = fields.Many2one("res.users", string="Divalidasi Oleh", readonly=True, tracking=True)
    validated_at = fields.Datetime(string="Waktu Validasi", readonly=True)
    recipe_ids = fields.One2many("km.recipe.line", "ingredient_id", string="Kebutuhan Bahan per Menu")
    product_id = fields.Many2one("product.product", string="Produk Odoo", ondelete="restrict")
    _sql_constraints = [("km_product_per_branch", "unique(product_id, branch_id)", "Produk Odoo sudah dipakai oleh acuan lain di gerai ini.")]

    @api.constrains("product_id", "receipt_uom_id", "usage_uom_id")
    def _check_native_product(self):
        for record in self.filtered("product_id"):
            product = record.product_id
            category = record.receipt_uom_id.category_id
            if product.type != "product" or product.uom_id.category_id != category or product.uom_po_id.category_id != category:
                raise ValidationError("Pilih produk stok Odoo dengan kategori satuan yang sama dengan acuan.")

    @api.depends("receipt_uom_id", "usage_uom_id")
    def _compute_conversion(self):
        for record in self:
            same = (record.receipt_uom_id and record.usage_uom_id
                    and record.receipt_uom_id.category_id == record.usage_uom_id.category_id)
            record.conversion = record.receipt_uom_id._compute_quantity(1, record.usage_uom_id, round=False) if same else 0
            record.conversion_label = (f"1 {record.receipt_uom_id.name} = {record.conversion:g} {record.usage_uom_id.name}"
                                       if same else "Pilih satuan dalam kategori yang sama")

    @api.constrains("receipt_uom_id", "usage_uom_id", "division", "branch_id")
    def _check_reference(self):
        self._check_division()
        for record in self:
            if record.receipt_uom_id.category_id != record.usage_uom_id.category_id:
                raise ValidationError("Satuan penerimaan dan pemakaian harus dalam kategori yang sama.")
        self.recipe_ids._check_recipe()

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            for vals in vals_list:
                if vals.get("state", "draft") != "draft" or vals.get("validator_id") or vals.get("validated_at"):
                    raise AccessError("Acuan baru harus Belum Tervalidasi. Gunakan tindakan validasi Head Divisi.")
        records = super().create(vals_list)
        records._check_division()
        return records

    def write(self, vals):
        if not self.env.su and {"state", "validator_id", "validated_at"} & vals.keys():
            raise AccessError("Status validasi hanya dapat diubah melalui tindakan Head Divisi.")
        self._check_division()
        if {"name", "specification", "division", "branch_id", "receipt_uom_id", "usage_uom_id", "recipe_ids"} & vals.keys():
            vals = dict(vals, state="draft", validator_id=False, validated_at=False)
        result = super().write(vals)
        self._check_division()
        return result

    def _invalidate_reference(self):
        self.check_access_rights("write")
        self.check_access_rule("write")
        self._check_division()
        return super().write({"state": "draft", "validator_id": False, "validated_at": False})

    def action_validate(self):
        if not self.env.su and not self.env.user.has_group("kisah_manis.group_head"):
            raise AccessError("Hanya Head Divisi terkait yang dapat memvalidasi acuan.")
        self.check_access_rights("write")
        self.check_access_rule("write")
        self._check_branch()
        self._check_division()
        if any(record.state != "draft" for record in self):
            raise UserError("Acuan sudah tervalidasi.")
        return super().write({"state": "validated", "validator_id": self.env.uid,
                              "validated_at": fields.Datetime.now()})

    def unlink(self):
        if any(record.state != "draft" for record in self):
            raise UserError("Hanya acuan Belum Tervalidasi yang belum dirujuk yang dapat dihapus.")
        self._check_division()
        return super().unlink()


class Menu(models.Model):
    _name = "km.menu"
    _inherit = "km.scoped"
    _description = "Kebutuhan Bahan per Menu"

    name = fields.Char(string="Nama Menu", required=True)
    division = fields.Selection(DIVISIONS, string="Divisi", required=True)
    recipe_ids = fields.One2many("km.recipe.line", "menu_id", string="Jumlah Standar per Porsi")

    @api.constrains("division", "branch_id")
    def _check_menu(self):
        self._check_division()
        self.recipe_ids._check_recipe()

    def write(self, vals):
        self._check_division()
        return super().write(vals)


class RecipeLine(models.Model):
    _name = "km.recipe.line"
    _description = "Kebutuhan Bahan per Porsi"

    menu_id = fields.Many2one("km.menu", string="Menu", required=True, ondelete="restrict")
    ingredient_id = fields.Many2one("km.ingredient", string="Bahan Baku", required=True, ondelete="restrict")
    branch_id = fields.Many2one(related="menu_id.branch_id", store=True)
    quantity = fields.Float(string="Jumlah Standar per Porsi", required=True, digits=(14, 4))
    uom_id = fields.Many2one(related="ingredient_id.usage_uom_id", string="Satuan Pemakaian")

    @api.constrains("menu_id", "ingredient_id", "quantity")
    def _check_recipe(self):
        for record in self:
            record.menu_id._check_branch()
            record.menu_id._check_division()
            record.ingredient_id._check_division()
            if (record.menu_id.branch_id != record.ingredient_id.branch_id
                    or record.menu_id.division != record.ingredient_id.division):
                raise ValidationError("Menu dan bahan harus berasal dari gerai dan divisi yang sama.")
            if not math.isfinite(record.quantity) or record.quantity <= 0:
                raise ValidationError("Jumlah standar per porsi harus lebih dari nol.")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            check_quantity_input(vals)
        records = super().create(vals_list)
        records.ingredient_id._invalidate_reference()
        return records

    def write(self, vals):
        check_quantity_input(vals)
        ingredients = self.ingredient_id
        self._check_recipe()
        result = super().write(vals)
        (ingredients | self.ingredient_id)._invalidate_reference()
        return result

    def unlink(self):
        self._check_recipe()
        if any(i.state != "draft" for i in self.ingredient_id):
            raise UserError("Ubah acuan menjadi Belum Tervalidasi sebelum menghapus rincian kebutuhan.")
        self.ingredient_id._invalidate_reference()
        return super().unlink()


class Supplier(models.Model):
    _name = "km.supplier"
    _inherit = "km.scoped"
    _description = "Pemasok dan Bahan yang Dipasok"
    _km_native_fields = ("partner_id",)

    name = fields.Char(string="Nama Pemasok", required=True)
    contact = fields.Char(string="Kontak Pemasok", required=True)
    supply_ids = fields.One2many("km.supply.line", "supplier_id", string="Bahan yang Dipasok")
    partner_id = fields.Many2one("res.partner", string="Kontak Pemasok Odoo", ondelete="restrict")


class SupplyLine(models.Model):
    _name = "km.supply.line"
    _inherit = "km.native.mapping"
    _description = "Bahan Pemasok"
    _km_native_fields = ("supplierinfo_id",)

    supplier_id = fields.Many2one("km.supplier", string="Pemasok", required=True, ondelete="restrict")
    ingredient_id = fields.Many2one("km.ingredient", string="Bahan Tervalidasi", required=True, ondelete="restrict")
    branch_id = fields.Many2one(related="supplier_id.branch_id", store=True)
    specification = fields.Text(string="Spesifikasi Disepakati", required=True)
    lead_days = fields.Integer(string="Waktu Tunggu (hari)", required=True, default=1)
    supplierinfo_id = fields.Many2one("product.supplierinfo", string="Harga dan Waktu Tunggu Odoo", ondelete="restrict")

    _sql_constraints = [("supplier_ingredient_unique", "unique(supplier_id, ingredient_id)",
                         "Pasangan pemasok dan bahan sudah terdaftar.")]

    @api.constrains("supplier_id", "ingredient_id", "lead_days", "supplierinfo_id")
    def _check_supply(self):
        for record in self:
            record.supplier_id._check_branch()
            if record.ingredient_id.state != "validated":
                raise ValidationError("Pemasok hanya dapat dikaitkan dengan bahan tervalidasi.")
            if record.supplier_id.branch_id != record.ingredient_id.branch_id:
                raise ValidationError("Pemasok dan bahan harus berada pada gerai yang sama.")
            if record.lead_days < 0:
                raise ValidationError("Waktu tunggu tidak boleh negatif.")
            vendor = record.supplierinfo_id.sudo()
            if vendor and (vendor.partner_id != record.supplier_id.partner_id
                           or vendor.product_id != record.ingredient_id.product_id):
                raise ValidationError("Rincian pemasok Odoo harus menunjuk pada pasangan pemasok dan produk yang sama.")


class Opening(models.Model):
    _name = "km.opening"
    _inherit = "km.scoped"
    _description = "Pencatatan Stok Awal per Lokasi"
    _rec_name = "ingredient_id"

    ingredient_id = fields.Many2one("km.ingredient", string="Bahan Tervalidasi", required=True, ondelete="restrict")
    location_id = fields.Many2one("km.location", string="Lokasi Persediaan", required=True, ondelete="restrict")
    branch_id = fields.Many2one(related="location_id.branch_id", store=True, precompute=True)
    quantity = fields.Float(string="Jumlah Stok Awal Aktual", required=True, digits=(14, 4))
    uom_id = fields.Many2one("uom.uom", string="Satuan", required=True, ondelete="restrict")
    state = fields.Selection([("draft", "Draf, saldo belum tercatat"), ("posted", "Sudah Dicatat")],
                             default="draft", required=True,
                             string="Status Pencatatan", readonly=True)
    stock_move_id = fields.Many2one("stock.move", string="Mutasi Stok Pembuka", readonly=True, copy=False, ondelete="restrict")
    result = fields.Text(string="Hasil Pencatatan", compute="_compute_result")
    instruction = fields.Text(string="Petunjuk Berlaku", compute="_compute_result")

    _sql_constraints = [("opening_unique", "unique(ingredient_id, location_id)",
                         "Draf stok awal untuk bahan dan lokasi ini sudah ada. Buka draf yang sama.")]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            check_quantity_input(vals)
            if vals.get("state", "draft") != "draft" or vals.get("stock_move_id"):
                raise AccessError("Stok awal harus dibuat sebagai draf.")
        self = self.with_context(default_state="draft", default_stock_move_id=False)
        return super().create(vals_list)

    def write(self, vals):
        self.check_access_rights("write")
        self.check_access_rule("write")
        if {"state", "stock_move_id"} & vals.keys():
            raise AccessError("Status stok awal hanya dapat diubah melalui tindakan pencatatan.")
        if any(record.state == "posted" for record in self):
            raise UserError("Stok awal yang sudah dicatat tidak dapat diubah.")
        check_quantity_input(vals)
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_posted(self):
        if any(record.state == "posted" for record in self):
            raise UserError("Stok awal yang sudah dicatat tidak dapat dihapus.")

    @api.depends("state")
    def _compute_result(self):
        instruction = self.env.ref("kisah_manis.config_opening").value
        for record in self:
            if record.state == "posted":
                record.result = "Stok awal tercatat pada Inventory Odoo."
            else:
                record.result = ("Draf tersimpan. Saldo belum tercatat sebelum draf dikirim."
                                 if record.id else "Draf belum disimpan. Saldo belum tercatat.")
            record.instruction = instruction

    @api.constrains("ingredient_id", "location_id", "quantity", "uom_id")
    def _check_opening(self):
        self._check_branch()
        for record in self:
            location = record.location_id
            if not self.env.su:
                group = "group_keeper" if location.kind == "warehouse" else "group_operations"
                if not self.env.user.has_group("kisah_manis." + group):
                    raise AccessError("Peran Anda tidak berwenang mencatat stok awal pada jenis lokasi ini.")
                if location.kind == "operational" and location.division != self.env.user.km_division:
                    raise AccessError("Area operasional berada di luar divisi Anda.")
            if record.ingredient_id.state != "validated":
                raise ValidationError("Stok awal hanya menerima bahan Tervalidasi.")
            if record.ingredient_id.branch_id != location.branch_id:
                raise ValidationError("Gerai bahan dan lokasi harus sama.")
            if location.kind == "operational" and record.ingredient_id.division != location.division:
                raise ValidationError("Divisi bahan harus sesuai dengan area operasional.")
            if not math.isfinite(record.quantity) or record.quantity <= 0:
                raise ValidationError("Jumlah stok awal aktual harus lebih dari nol.")
            if record.uom_id.category_id != record.ingredient_id.usage_uom_id.category_id:
                raise ValidationError("Kategori satuan stok awal harus sesuai dengan satuan bahan.")

    def action_submit(self):
        self.ensure_one()
        self.check_access_rights("write")
        self.check_access_rule("write")
        self.env.cr.execute("SELECT id FROM km_opening WHERE id = %s FOR UPDATE", [self.id])
        self.invalidate_recordset()
        self.check_access_rule("write")
        if self.state == "posted":
            return True
        self._check_opening()
        product = self.ingredient_id.product_id
        location = self.location_id.stock_location_id
        if not product or not location:
            raise UserError("Saldo belum tercatat. Minta pemilik modul integrasi memetakan bahan dan lokasi ini ke Inventory Odoo.")
        self.location_id._check_native_location()
        self.ingredient_id._check_native_product()
        if location.company_id not in self.env.companies or product.company_id not in (self.env["res.company"], location.company_id):
            raise AccessError("Produk dan lokasi stok harus berada di perusahaan yang diizinkan.")
        if product.tracking != "none":
            raise UserError("Gunakan penyesuaian Inventory dengan lot atau nomor seri untuk produk terlacak.")
        quantity = self.uom_id._compute_quantity(self.quantity, product.uom_id, round=False)
        rounded = float_round(quantity, precision_rounding=product.uom_id.rounding)
        if rounded <= 0 or not float_is_zero(quantity - rounded, precision_digits=8):
            raise ValidationError("Jumlah stok awal tidak sesuai dengan pembulatan satuan barang di Inventory.")

        inventory = self.env["stock.quant"].sudo().with_company(location.company_id)
        if inventory.search_count([("product_id", "=", product.id), ("location_id", "=", location.id),
                                   "|", ("quantity", "!=", 0), ("reserved_quantity", "!=", 0)], limit=1):
            raise UserError("Lokasi ini sudah memiliki saldo atau reservasi produk. Gunakan penyesuaian Inventory.")
        quant = inventory.with_context(inventory_name=f"Stok Awal Kisah Manis #{self.id}").new({
            "product_id": product.id, "location_id": location.id,
        })
        loss = product.with_company(location.company_id).property_stock_inventory
        if not loss:
            raise UserError("Lokasi penyesuaian Inventory belum disetel untuk produk ini.")
        values = quant._get_inventory_move_values(quantity, loss, location)
        move = self.env["stock.move"].sudo().with_company(location.company_id).create(values)
        move._action_done()
        if move.state != "done":
            raise UserError("Inventory belum menyelesaikan mutasi stok pembuka.")
        return super().write({"state": "posted", "stock_move_id": move.id})
