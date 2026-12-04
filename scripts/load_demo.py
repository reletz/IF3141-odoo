"""Load the Terminal Coffee demo through the Odoo shell."""

import os

from odoo.modules.module import get_manifest
from odoo.tools import convert_file


MODULE = "terminal_coffee_finance"


def load_terminal_coffee_demo(env, password):
    if env.cr.dbname != "odoo_demo":
        raise RuntimeError("Gunakan database odoo_demo untuk memuat data contoh.")
    if len(password) < 8:
        raise RuntimeError("Set TC_DEMO_PASSWORD ke kata sandi demo dengan minimal 8 karakter.")
    module = env["ir.module.module"].search([("name", "=", MODULE), ("state", "=", "installed")], limit=1)
    if not module:
        raise RuntimeError("Pasang Terminal Coffee Operations di odoo_demo terlebih dahulu.")

    company = env.ref("base.main_company")
    if company.chart_template != "id" or company.currency_id.name != "IDR":
        if env["account.move"].search_count([("company_id", "=", company.id)], limit=1):
            raise RuntimeError("Gunakan database demo baru agar daftar akun dan mata uang tidak mengubah jurnal lama.")
        company.country_id = env.ref("base.id")
        env["account.chart.template"].try_loading("id", company, install_demo=False)

    env["terminal.coffee.outlet"]._check_demo_database()
    parameters = env["ir.config_parameter"]
    for path in get_manifest(MODULE)["demo"]:
        marker = f"{MODULE}.demo_loaded.{path}"
        if parameters.get_param(marker):
            continue
        convert_file(env, MODULE, path, {}, mode="init", noupdate=True, kind="demo")
        parameters.set_param(marker, "1")

    identities = env["ir.model.data"].search([
        ("module", "=", MODULE),
        ("model", "=", "res.users"),
        ("name", "=like", "demo_shared_user_%"),
    ])
    users = env["res.users"].browse(identities.mapped("res_id")).exists()
    users.write({"password": password})
    env.cr.commit()
    print("Data demo Terminal Coffee siap. Akun:", ", ".join(sorted(users.mapped("login"))))


if "env" in globals():
    load_terminal_coffee_demo(env, os.environ.get("TC_DEMO_PASSWORD", ""))
