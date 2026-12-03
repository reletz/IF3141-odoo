from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .master import DIVISIONS


ROLES = [("operations", "Operasional Bar dan Kitchen"), ("head", "Head Divisi"),
         ("keeper", "Stock Keeper"), ("purchasing", "Purchasing"),
         ("manager", "Manajemen (Store Manager)"), ("finance", "Finance"), ("system", "Pengelola Sistem")]
MASTER_MODELS = ["km.branch", "km.location", "km.ingredient", "km.menu", "km.recipe.line",
                 "km.supplier", "km.supply.line", "km.opening"]


def require_system(env):
    if not env.su and not env.user.has_group("kisah_manis.group_system"):
        raise AccessError("Hanya Pengelola Sistem yang berwenang mengubah pengaturan ini.")


class Users(models.Model):
    _inherit = "res.users"

    km_managed = fields.Boolean(string="Akun Kisah Manis", readonly=True, copy=False)
    km_branch_ids = fields.Many2many("km.branch", string="Cakupan Gerai", copy=False)
    km_division = fields.Selection(DIVISIONS, string="Divisi Kisah Manis")
    km_policy = fields.Text(string="Ketentuan Manajemen", readonly=True)

    @api.model
    def _get_invalidation_fields(self):
        return super()._get_invalidation_fields() | {"km_branch_ids", "km_division"}

    def write(self, vals):
        if not self.env.su and {"km_managed", "km_branch_ids", "km_division", "km_policy"} & vals.keys():
            if not self.env.user.has_group("base.group_system"):
                raise AccessError("Cakupan gerai hanya diubah melalui Formulir Akun Pengguna.")
        return super().write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and any({"km_managed", "km_branch_ids", "km_division", "km_policy"} & v.keys() for v in vals_list):
            if not self.env.user.has_group("base.group_system"):
                raise AccessError("Gunakan Formulir Akun Pengguna untuk menetapkan cakupan gerai.")
        return super().create(vals_list)

    def action_km_edit(self):
        require_system(self.env)
        self.ensure_one()
        if not self.km_managed or self.has_group("base.group_system"):
            raise AccessError("Hanya akun proyek tanpa peran administrator Odoo yang dapat dikelola.")
        role = next((key for key, _label in reversed(ROLES)
                     if self.has_group("kisah_manis.group_" + key)), "operations")
        values = {
            "user_id": self.id, "name": self.name, "login": self.login,
            "role": role, "division": self.km_division, "active_user": self.active,
            "policy": self.km_policy,
            "branch_ids": [fields.Command.set(self.km_branch_ids.ids)],
        }
        return {"type": "ir.actions.act_window", "name": "Formulir Akun Pengguna",
                "res_model": "km.account.wizard", "view_mode": "form", "target": "new",
                "context": {"default_" + key: value for key, value in values.items()}}


class AccountWizard(models.TransientModel):
    _name = "km.account.wizard"
    _description = "Formulir Akun Pengguna"

    user_id = fields.Many2one("res.users", string="Akun Odoo", readonly=True)
    name = fields.Char(string="Nama Pengguna", required=True)
    login = fields.Char(string="Identitas Login", required=True)
    role = fields.Selection(ROLES, string="Peran", required=True)
    division = fields.Selection(DIVISIONS, string="Divisi")
    branch_ids = fields.Many2many("km.branch", string="Cakupan Gerai", required=True)
    active_user = fields.Boolean(string="Akun Aktif", default=True)
    password = fields.Char(string="Kata Sandi Baru", help="Wajib untuk akun baru. Kosongkan untuk mempertahankan kata sandi akun lama.")
    policy = fields.Text(string="Ketentuan Manajemen", required=True)

    def action_save(self):
        require_system(self.env)
        self.ensure_one()
        if not (self.policy or "").strip():
            raise ValidationError("Ketentuan Manajemen wajib diisi.")
        if not self.branch_ids:
            raise ValidationError("Pilih minimal satu gerai.")
        if self.role in ("operations", "head") and not self.division:
            raise ValidationError("Divisi wajib untuk Operasional dan Head Divisi.")
        if not self.user_id and not self.password:
            raise ValidationError("Kata sandi wajib diisi untuk akun baru.")
        groups = [self.env.ref("base.group_user").id, self.env.ref("kisah_manis.group_" + self.role).id]
        vals = {"name": self.name, "login": self.login, "km_managed": True,
                "km_division": self.division, "km_branch_ids": [fields.Command.set(self.branch_ids.ids)],
                "groups_id": [fields.Command.set(groups)], "active": self.active_user, "km_policy": self.policy}
        if self.password:
            vals["password"] = self.password
        if self.user_id:
            # Verifikasi target sebelum sudo. Tidak ada jalur mengubah admin atau grup Odoo lain.
            user = self.user_id.sudo()
            if not user.km_managed or user.has_group("base.group_system"):
                raise AccessError("Akun di luar modul Kisah Manis tidak dapat diubah.")
            internal_group = self.env.ref("base.group_user")
            allowed = internal_group | internal_group.trans_implied_ids | self.env.ref("base.group_partner_manager")
            allowed |= self.env.ref("kisah_manis.group_member")
            for key, _label in ROLES:
                group = self.env.ref("kisah_manis.group_" + key)
                allowed |= group | group.trans_implied_ids
            if user.groups_id - allowed:
                raise AccessError("Akun memiliki grup tambahan. Tinjau lewat administrator Odoo agar hak anggota lain tidak tertimpa.")
            user.write(vals)
        else:
            self.env["res.users"].sudo().with_context(no_reset_password=True).create(vals)
        self.password = False
        return {"type": "ir.actions.client", "tag": "display_notification", "params": {
            "title": "Akun tersimpan", "message": "Peran dan cakupan gerai telah diterapkan pada akun Odoo.",
            "type": "success", "next": {"type": "ir.actions.act_window_close"}}}


class Access(models.Model):
    _inherit = "ir.model.access"

    km_policy = fields.Text(string="Ketentuan Manajemen")

    def _km_check_target(self):
        self.ensure_one()
        xmlid = self.sudo().get_external_id().get(self.id, "")
        if not xmlid.startswith("kisah_manis.access_") or self.sudo().model_id.model not in MASTER_MODELS:
            raise AccessError("Pengaturan ini hanya mencakup ACL data master Kisah Manis.")

    def action_km_edit(self):
        require_system(self.env)
        self._km_check_target()
        values = {"access_id": self.id,
            "perm_read": self.perm_read, "perm_create": self.perm_create,
            "perm_write": self.perm_write, "perm_unlink": self.perm_unlink,
            "policy": self.km_policy}
        return {"type": "ir.actions.act_window", "name": "Ubah Izin Data Master",
                "res_model": "km.access.wizard", "view_mode": "form", "target": "new",
                "context": {"default_" + key: value for key, value in values.items()}}


class AccessWizard(models.TransientModel):
    _name = "km.access.wizard"
    _description = "Pengaturan Hak Akses"

    access_id = fields.Many2one("ir.model.access", string="Aturan ACL", required=True, readonly=True)
    perm_read = fields.Boolean(string="Baca")
    perm_create = fields.Boolean(string="Buat")
    perm_write = fields.Boolean(string="Ubah")
    perm_unlink = fields.Boolean(string="Hapus")
    policy = fields.Text(string="Ketentuan Manajemen", required=True)

    def action_save(self):
        require_system(self.env)
        self.ensure_one()
        if not (self.policy or "").strip():
            raise ValidationError("Ketentuan Manajemen wajib diisi.")
        self.access_id._km_check_target()
        if self.perm_unlink and self.access_id.sudo().model_id.model not in ("km.ingredient", "km.recipe.line", "km.opening"):
            raise ValidationError("Penghapusan hanya tersedia untuk acuan/rincian belum tervalidasi dan draf stok awal.")
        self.access_id.sudo().write({"perm_read": self.perm_read, "perm_create": self.perm_create,
                                    "perm_write": self.perm_write, "perm_unlink": self.perm_unlink,
                                    "km_policy": self.policy})
        return {"type": "ir.actions.client", "tag": "display_notification", "params": {
            "title": "Izin tersimpan", "message": "ACL diterapkan. Hak efektif adalah gabungan seluruh grup, dibatasi cakupan dan validasi server.",
            "type": "success", "next": {"type": "ir.actions.act_window_close"}}}


class Configuration(models.Model):
    _name = "km.config"
    _description = "Konfigurasi Sistem"

    name = fields.Char(string="Nama Pengaturan", required=True)
    key = fields.Selection([("opening_instruction", "Petunjuk stok awal")], string="Kunci Pengaturan", required=True)
    value = fields.Text(string="Nilai Berlaku", required=True)
    _sql_constraints = [("key_unique", "unique(key)", "Kunci pengaturan sudah ada.")]
