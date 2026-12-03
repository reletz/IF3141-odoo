# IF3141 Sistem Informasi — Template Odoo

Template tugas besar IF3141: Odoo 17 + PostgreSQL 16 lewat Docker. Yang Anda buat adalah **modul (addon)** Odoo. Contoh modul yang benar ada di `custom_addons/starter_cats`.

## Kisah Manis | Fondasi MS5 Potongan A

Add-on `kisah_manis` menyediakan data acuan fiktif untuk Potongan A dan rujukan bagi FR-05/06, FR-08/09, serta FR-10/11. Jalankan dari root repo kelompok setelah checkout branch yang memuat add-on ini.

### Pasang dan jalankan

1. Jalankan Docker Desktop atau Docker Engine. Salin `.env.example` ke `.env` jika belum ada. Pada `.env` lokal, set `ODOO_DB_NAME=km_m5_demo` dan isi kredensial PostgreSQL. Jika volume sudah ada, pertahankan kredensialnya.
2. Untuk demo gabungan, pasang semua add-on tim beserta dependensinya sebelum memuat akun latihan. Lalu jalankan perintah PowerShell berikut. Pada demo Potongan A, skrip memasang Kisah Manis bila diperlukan. Masukkan kata sandi demo minimal 12 karakter saat diminta. Pengulangan menjaga akun, cakupan, dan kata sandi yang sudah tersimpan.

   ```powershell
   .\scripts\setup_km_demo.ps1
   ```

   Untuk memasang data bersama tanpa akun latihan pada database kosong, gunakan `-i`. Untuk database yang sudah memasang Kisah Manis, gunakan `-u`.

   ```powershell
   docker compose up -d db
   docker compose run --rm -T web odoo -d km_m5_native_clean -i kisah_manis --stop-after-init --without-demo=all --no-http
   docker compose run --rm -T web odoo -d km_m5_demo -u kisah_manis --stop-after-init --without-demo=all --no-http
   ```

3. Jalankan Odoo dan buka [Login](http://127.0.0.1:8069/web/login?db=km_m5_demo), lalu pilih **Kisah Manis**.

   ```powershell
   docker compose up -d
   ```

   Sesuaikan port di URL dengan `ODOO_PORT` bila berbeda. Untuk demo gabungan, pastikan **Lock Confirmed Orders** mati di **Purchase → Configuration → Settings**, lalu buat pesanan dari antarmuka dengan penomoran otomatis. Jika Purchase dipasang setelah akun demo dibuat, tinjau grup bawaan yang ditambahkan Odoo dari akun template sebelum memakai akun demo untuk pengujian akses.

| Login demo | Peran dan cakupan |
| --- | --- |
| `km_operations` | Operasional Bar Sunda |
| `km_dago` | Operasional Bar Dago |
| `km_head`, `km_kitchen` | Head Bar Sunda dan Head Kitchen Sunda |
| `km_keeper` | Stock Keeper Sunda |
| `km_purchasing` | Purchasing Sunda |
| `km_manager` | Store Manager Sunda dan Dago |
| `km_system` | Pengelola Sistem Sunda dan Dago |
| `km_finance` | Finance Sunda. Hak baca pesanan dan penerimaan sesuai cakupan disediakan Potongan D. |

Pengelola Sistem menetapkan peran dan cakupan. Head Divisi adalah sub-peran **Operasional Bar dan Kitchen** dengan hak khusus untuk memvalidasi bahan di gerai dan divisinya. Skrip dapat menambahkan Finance ke database demo lama yang sudah memuat delapan akun. Kata sandi baru diterapkan pada akun yang baru dimuat.

### Rujukan XML lintas potongan

Gunakan awalan `kisah_manis.` untuk ID lokal pada tabel. `data/shared_master.xml` dan `data/native_links.xml` dimuat saat pemasangan dengan `--without-demo=all`. Tambahkan `kisah_manis` ke `depends` pada manifest add-on yang memakai rujukan ini.

| Gerai (`km.branch`) | Gudang, Bar, Kitchen (`km.location`) | Pemetaan awal Inventory |
| --- | --- | --- |
| `branch_sunda` | `warehouse_sunda`, `bar_sunda`, `kitchen_sunda` | `stock.warehouse0` dan `stock.stock_location_stock` (WH/Stock) |
| `branch_dago` | `warehouse_dago`, `bar_dago`, `kitchen_dago` | Gudang native Dago menunggu penetapan pemilik. |

| Acuan bahan (`km.ingredient`) | Gerai / divisi | Satuan terima → pakai | Pemasok dan pasangan |
| --- | --- | --- | --- |
| Biji Kopi Arabika · `ingredient_coffee` | Sunda / Bar | kg → g | `supplier_kopi` / `supply_kopi` (3 hari) |
| Gula Aren Bubuk · `ingredient_sugar` | Sunda / Bar | kg → g | Draf untuk peninjauan |
| Susu UHT · `ingredient_milk_sunda` | Sunda / Bar | L → mL | `supplier_kopi` / `supply_milk_sunda` (2 hari), `supplier_dairy_farm` / `supply_dairy_milk` |
| Sirup Vanila · `ingredient_vanilla_sunda` | Sunda / Bar | L → mL | `supplier_kopi` / `supply_vanilla_sunda` (3 hari) |
| Tepung Terigu · `ingredient_flour_sunda` | Sunda / Kitchen | kg → g | `supplier_baking_sunda` / `supply_flour_sunda` (2 hari) |
| Mentega Tawar · `ingredient_butter_sunda` | Sunda / Kitchen | kg → g | `supplier_baking_sunda` / `supply_butter_sunda` (3 hari) |
| Biji Kopi Arabika Dago · `ingredient_dago` | Dago / Bar | kg → g | Draf pembanding cakupan |
| Teh Hitam · `ingredient_tea_dago` | Dago / Bar | kg → g | `supplier_beverage_dago` / `supply_tea_dago` (4 hari) |
| Bubuk Kakao · `ingredient_cocoa_dago` | Dago / Kitchen | kg → g | `supplier_kitchen_dago` / `supply_cocoa_dago` (3 hari) |
| Beras Putih · `ingredient_rice_dago` | Dago / Kitchen | kg → g | `supplier_kitchen_dago` / `supply_rice_dago` (2 hari) |

`supplier_*` merujuk ke `km.supplier` dan `supply_*` ke `km.supply.line`. Delapan bahan sudah tervalidasi sebagai bagian dari data awal.

### Serah terima ke B, D, dan E

| Potongan | Yang disediakan | Rujukan dari A |
| --- | --- | --- |
| B | Produk Susu, kontak PT Dairy Farm, relasi pemasok, dan fixture pesanan yang memakai sequence Purchase. Jika nomor otomatis pertama adalah P00001, gunakan pesanan tersebut untuk skenario MS5. | `ingredient_milk_sunda`, `supplier_dairy_farm`, `supply_dairy_milk`, `warehouse_sunda`, `uom_millilitre`. Satuan 1 kemasan = 1 L = 1.000 mL. |
| D | Gula Uji dan pemasoknya sendiri. Beri Finance hak baca PO, penerimaan terkait, dan barisnya berdasarkan gerai. Uji akses di luar gerai serta penolakan mutasi dan konfirmasi, termasuk izin bawaan pengguna internal. | `ingredient_sugar`, `branch_sunda`, `branch_dago`, `stock_warehouse_id`, `km_branch_ids`, dan grup tunggal `kisah_manis.group_finance`. |
| E | Lokasi native Bar dan Kitchen. Hubungkan setiap lokasi internal ke gudang gerai yang sesuai. Pemetaan Gudang Dago menunggu penetapan pemilik oleh tim. | `bar_sunda`, `kitchen_sunda`, `bar_dago`, `kitchen_dago`, serta WH/Stock untuk Gudang Sunda. |

Modul pemakai membuat record native dengan nama yang dapat dibedakan dari acuan, misalnya `Susu UHT (Purchase 1 L)` dan `PT Dairy Farm (Purchase)`. Gunakan grup peran A untuk hak Purchase atau Inventory. Hubungkan data lewat `km.branch.stock_warehouse_id`, `km.location.stock_location_id`, `km.ingredient.product_id`, `km.supplier.partner_id`, dan `km.supply.line.supplierinfo_id`. Jika mengisi relasi melalui XML instalasi, panggil fungsi data `km.branch._seed_native_links` dengan tupel `(ID lokal acuan A, nama field, ID XML native lengkap)` setelah record native tersedia. Fungsi hanya mengisi relasi kosong.

### Stok awal dan upgrade

Pemuat demo menambahkan resep Kopi Hitam Arabika 18 g per porsi (`menu_kopi`, `recipe_kopi`) dan dua draf stok awal (`opening_warehouse`, `opening_bar`). Draf tidak mengubah saldo. **Catat Stok Awal di Inventory** memakai pemetaan yang disediakan modul pemilik. Jika pemetaan belum ada, aplikasi menampilkan petunjuk dan mempertahankan draf. Pencatatan berhasil menghasilkan satu mutasi `stock_move_id`, yang tetap dipakai saat pengiriman ulang.

Upgrade dari `17.0.1.2.0` melepas aturan Finance lama milik A dan mengosongkan relasi yang masih menunjuk tepat ke data native lama buatan A. Pemetaan lain, baris native lama, dan tautan transaksi historis dipertahankan. ID lama seperti `kisah_manis.product_milk_sunda`, `kisah_manis.partner_dairy_farm`, dan `kisah_manis.stock_location_bar_sunda` hanya tersedia pada database yang pernah memuatnya. Untuk mengalihkan kepemilikan, periksa ID, gerai, satuan dan riwayatnya, lalu gunakan record native yang sama dan tautkan ID XML milik modul pemakai ke record tersebut. Untuk data baru, buat record hanya bila belum ada padanan. Pertahankan referensi pada PO, mutasi dan penerimaan yang sudah tercatat.

### Jalankan uji Potongan A

```powershell
docker compose run --rm -T web odoo -d km_m5_native_test -i kisah_manis --test-enable --test-tags /kisah_manis --stop-after-init --without-demo=all --no-http
```

Gunakan database uji terpisah. Untuk menguji upgrade, pasang revisi lama pada database uji lalu jalankan perintah dengan `-u kisah_manis` dari revisi baru. Suite A memeriksa acuan, hak akun turunan, dan stok awal. Uji PO Susu, Gula Uji, hak Finance lintas gerai, lokasi E, dan setting pesanan demo gabungan setelah modul B, D, dan E terpasang.

## Prasyarat

- Docker (Docker Desktop di Windows/Mac) dan Git
- Python 3.11 — opsional, hanya untuk lint/IDE (bukan untuk menjalankan Odoo)

## Quick Start

```bash
cp .env.example .env        # Windows: copy .env.example .env
# ubah POSTGRES_PASSWORD di .env
docker compose up -d
```

Buka http://localhost:8069. Nama database diambil dari `ODOO_DB_NAME`, dengan `km_m5_demo` sebagai contoh konfigurasi tim. Ikuti langkah setup di atas untuk memasang Kisah Manis dan akun latihan.

## Commands

| Keperluan | Perintah |
|---|---|
| Mulai | `docker compose up -d` |
| Lihat log | `docker compose logs -f web` |
| Berhenti (data tetap) | `docker compose down` |
| Berhenti dan **MENGHAPUS data** | `docker compose down -v` |
| Setelah mengubah Python | `docker compose restart web` |
| Install modul | `docker compose run --rm web odoo -d km_m5_demo -i kisah_manis --stop-after-init` |
| Upgrade modul | `docker compose run --rm web odoo -d km_m5_demo -u kisah_manis --stop-after-init` |
| Test modul | `docker compose run --rm web odoo -d odoo_test -i starter_cats --test-enable --test-tags /starter_cats --stop-after-init --without-demo=all` |
| Backup database | `./scripts/export_db.sh` (Windows: `scripts\export_db.cmd`) |
| Restore database | `./scripts/import_db.sh` (Windows: `scripts\import_db.cmd`) |

Catatan:

- Gunakan `docker compose run --rm web odoo ...`, bukan `exec`: hanya `run` melewati entrypoint yang memasang koneksi database dari `.env`.
- Perubahan file XML dan Python dimuat ulang otomatis (`--dev=reload,xml`); perubahan model (field baru) tetap perlu **Upgrade modul**.
- Menjalankan test untuk kedua kalinya pada `odoo_test` yang sama: ganti `-i` dengan `-u`.
- Backup menyimpan dump database dan filestore ke `dump/` (tidak di-commit). Restore **menimpa** database `ODOO_DB_NAME`; jika restore gagal, skrip berhenti dengan kode error dan `web` dibiarkan mati. Dump harus dipulihkan ke nama database yang sama dengan saat di-export, karena filestore Odoo disimpan per nama database.

## Data: XML untuk tim, dump untuk pribadi

- Data awal atau referensi yang dipakai bersama tim (jenis, kategori, konfigurasi) ditulis sebagai **XML** di modul: `data/` (mis. `noupdate="1"`) dan `demo/` untuk data contoh. XML masuk git, bisa di-review, dan hasilnya sama di setiap mesin. Lihat `custom_addons/starter_cats/data/seed_data.xml`.
- **Dump database** (`scripts/export_db`) hanya untuk backup pribadi atau memindahkan state sementara. Dump tidak di-commit dan tidak bisa di-review.

## Struktur folder

| Path | Isi |
|---|---|
| `custom_addons/` | Modul Anda (di-mount ke `/mnt/extras-addons`) |
| `config/odoo.conf` | Konfigurasi Odoo untuk development |
| `config/odoo.prod.conf.example` | Contoh konfigurasi deployment (tidak dipakai compose) |
| `dump/` | Hasil backup (di-ignore git) |
| `scripts/` | Skrip backup/restore (`.sh` dan `.cmd`) |
| `docs/` | Daftar bab guide |
| `DATA.md` | Pemetaan data pribadi untuk sistem Anda |
| `.env.example` | Contoh variabel lingkungan; salin ke `.env` |

## Modul starter: `starter_cats`

Contoh modul (domain kucing) berisi model dengan chatter, state machine dengan guard, constraint, group + ACL + record rule, view `<tree>`/form/search, data awal (`noupdate`), data demo, dan test. Pasang dengan perintah **Install modul** di atas; bila modul belum muncul di **Apps**, pilih **Update Apps List**.

## IDE dan lint

Salin source Odoo agar editor bisa autocomplete (hanya file yang dibutuhkan, ±70 MB; folder di-ignore git):

```bash
mkdir .odoo-src
docker compose run --rm -T --no-deps --entrypoint tar web cf - -C /usr/lib/python3/dist-packages --exclude=static --exclude=i18n --exclude=i18n_extra --exclude='l10n_*' --exclude='*.po' --exclude='*.pot' --exclude=demo --exclude=__pycache__ odoo | tar xf - -C .odoo-src
```

Karena `.vscode/` di-ignore, tambahkan sendiri di settings editor, mis. VS Code:

```json
{ "python.analysis.extraPaths": ["./.odoo-src"] }
```

Lint (opsional, perlu Python 3.11):

```bash
python3.11 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pylint --rcfile=.pylintrc custom_addons/starter_cats
```

## Troubleshooting

- **Port 8069 terpakai**: ubah `ODOO_PORT` di `.env`, lalu `docker compose up -d`.
- **Docker belum menyala**: jalankan Docker Desktop / daemon dulu.
- **`variable is missing a value`**: `.env` belum dibuat atau belum diisi.
- **Skrip `.sh` error `Permission denied` atau `\r`**: jalankan `chmod +x scripts/*.sh`; pastikan file memakai LF (`.gitattributes` sudah mengaturnya, clone ulang bila perlu).
- **Windows**: gunakan skrip `.cmd` dari Command Prompt, atau jalankan `.sh` di WSL.
- **Modul tidak muncul di Apps**: aktifkan Developer Mode, lalu **Apps → Update Apps List**.

## Keamanan: development vs deployment

Konfigurasi di repository ini untuk development lokal: kredensial dari `.env`, database tidak membuka port ke host, dan `admin_passwd` (master password database manager) sengaja tidak diset. Untuk deployment, mulai dari `config/odoo.prod.conf.example` (set `admin_passwd`, `list_db = False`, `proxy_mode`, worker, batas memori) dan jangan memakai `--dev`.
