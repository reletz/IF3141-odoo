"""Load synthetic fixtures in Odoo shell. Set demo_password in the shell input."""
from odoo.tools.convert import convert_file


if not env.cr.dbname.startswith(("km_m4_", "km_m5_")):
    raise RuntimeError("Gunakan database demo terpisah dengan nama km_m4_* atau km_m5_*.")
if env["ir.module.module"].search_count([("name", "=", "kisah_manis"), ("state", "=", "installed")]) != 1:
    raise RuntimeError("Pasang modul kisah_manis terlebih dahulu.")

accounts = env["res.users"]
fixtures = (
    ("demo/demo.xml", ("operations", "head", "keeper", "purchasing", "manager", "system", "dago", "kitchen")),
    ("demo/finance.xml", ("finance",)),
)
for filename, roles in fixtures:
    if env.ref("kisah_manis.user_" + roles[0], raise_if_not_found=False):
        continue
    password = globals().get("demo_password", "")
    if len(password) < 12 or not password.strip():
        raise RuntimeError("Tentukan kata sandi demo lokal dengan minimal 12 karakter.")
    convert_file(env, "kisah_manis", filename, {}, mode="init", noupdate=True, kind="demo")
    for role in roles:
        accounts |= env.ref("kisah_manis.user_" + role)
if not accounts:
    print("Data demo sudah ada. Perubahan pengguna tidak ditimpa.")
else:
    accounts.write({"password": password})
    env.cr.commit()
    print("Data demo Kisah Manis termuat pada", env.cr.dbname)
