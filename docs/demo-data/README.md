# Data demo Terminal Coffee

Data awal add-on menyiapkan DU, Makmur, dan jurnal TCPOS. Paket demo menambahkan data fiktif khusus database `odoo_demo`.

## Setup dari database baru

Jalankan dari folder repo dengan PowerShell 7 atau Bash setelah `.env` dan Docker siap. Pasang add-on terlebih dahulu agar Odoo dapat menyelesaikan inisialisasi daftar akun. Lalu jalankan pemuat demo untuk mengaktifkan daftar akun Indonesia dan memuat hanya file Terminal Coffee yang ada di manifest, tanpa memuat contoh dari modul bawaan.

```powershell
docker compose up -d --wait db
docker compose run --rm -T --no-deps web odoo -d odoo_demo -i terminal_coffee_finance --without-demo=all --stop-after-init --no-http
$env:TC_DEMO_PASSWORD = Read-Host "Buat kata sandi lokal untuk akun demo (minimal 8 karakter)" -MaskInput
Get-Content -Raw .\scripts\load_demo.py | docker compose run --rm -T --no-deps -e TC_DEMO_PASSWORD web odoo shell -d odoo_demo --no-http
Remove-Item Env:TC_DEMO_PASSWORD
```

Untuk Bash, jalankan dua perintah Docker pertama yang sama. Kemudian gunakan:

```bash
read -rsp 'Kata sandi lokal demo (minimal 8 karakter): ' TC_DEMO_PASSWORD
export TC_DEMO_PASSWORD
docker compose run --rm -T --no-deps -e TC_DEMO_PASSWORD web odoo shell -d odoo_demo --no-http < scripts/load_demo.py
unset TC_DEMO_PASSWORD
```

Set `ODOO_DB_NAME=odoo_demo` di `.env` lokal dan jalankan `docker compose up -d` untuk membukanya lewat browser. Semua akun contoh memakai kata sandi yang kamu isi. Akun yang tersedia adalah `captain.du.demo`, `captain.makmur.demo`, `accounting.demo`, `admin.accounting.demo` (administrator fungsional Accounting untuk pengelolaan pengguna dan hak akses), `finance.demo`, `cost.demo`, `support.demo`, `ceo.demo`, dan `developer.demo`.

## Skenario F-02

| Fitur | Cara mencoba | Hasil yang diharapkan |
|---|---|---|
| F-02 Rekonsiliasi | Sebagai Captain DU, buka rekap draf 14 November 2026 dan kirim. Sebagai Accounting, ambil angka dari jurnal POS yang terkait dan tandai kedua sumber telah diperiksa. Minta klarifikasi, tanggapi sebagai Captain DU, lalu isi hasil pemeriksaan dan validasi sebagai Accounting. | Penjualan Rp2.400.000, penerimaan aktual Rp2.375.000, dan selisih −Rp25.000. Rekap terkunci setelah validasi. Captain Makmur tidak dapat membuka rekap DU. |
| F-08 Hak Akses | Login sebagai `admin.accounting.demo`, buka `Konfigurasi → Pengguna` serta `Peran dan Hak Akses`, kelola identitas/peran/outlet dan uji penolakan konflik peran (SoD). Uji isolasi outlet (`captain.makmur.demo` vs DU), `cost.demo` tidak melihat `Laporan dan Persetujuan`, `support.demo`/`ceo.demo` hanya menulis catatan pada tahapnya, `accounting.demo` ditolak akses pengguna/peran serta URL langsung, penghapusan draf vs dokumen terposting/tervalidasi, lalu cabut peran lewat `Peran Terminal Coffee`. | Pengelolaan user dan peran hanya tersedia bagi administrator fungsional (`admin.accounting.demo`), konflik SoD dan akses lintas outlet/peran/tahap ditolak, dokumen terposting/tervalidasi terkunci dari penghapusan langsung, dan pencabutan peran langsung membersihkan grup turunan beserta menunya. |

## Menambah demo per fitur

- Tambahkan file seperti `demo/03_transactions.xml` di dalam add-on. Pakai awalan XML ID per fitur, misalnya `demo_f03_`. Rujuk akun bersama dengan XML ID `demo_shared_account_...`, dan pilih outlet atau jurnal berdasarkan kode serta perusahaan seperti pada contoh F-02.
- PIC setup menambahkan file ke daftar `demo` di manifest. `00_shared.xml` selalu di awal. Letakkan file yang membuat record sebelum file lain yang merujuknya.
- Beri referensi POS yang unik, gunakan maksimal satu rekap per outlet dan tanggal, serta periksa dampak jurnal terposting pada angka Buku Besar dan Laporan Bulanan.
- Simpan berkas yang sengaja diunggah saat demo di folder ini. Catat outlet, periode, dan hasil yang diharapkan.
- Pemuat menjalankan tiap file sekali per database. Menjalankannya lagi memuat file baru dan menyetel ulang kata sandi demo. Gunakan database demo baru untuk menguji perubahan isi file yang sudah dimuat.
