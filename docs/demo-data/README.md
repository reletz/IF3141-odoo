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

Set `ODOO_DB_NAME=odoo_demo` di `.env` lokal dan jalankan `docker compose up -d` untuk membukanya lewat browser. Semua akun contoh memakai kata sandi yang kamu isi. Akun yang tersedia adalah `captain.du.demo`, `captain.makmur.demo`, `accounting.demo`, `finance.demo`, `cost.demo`, `support.demo`, `ceo.demo`, dan `developer.demo`. Gunakan admin Odoo untuk pengelolaan pengguna.

## Skenario F-02

| Fitur | Cara mencoba | Hasil yang diharapkan |
|---|---|---|
| F-02 Rekonsiliasi | Sebagai Captain DU, buka rekap draf 14 November 2026 dan kirim. Sebagai Accounting, ambil angka dari jurnal POS yang terkited dan tandai kedua sumber telah diperiksa. Minta klarifikasi, tanggapi sebagai Captain DU, lalu isi hasil pemeriksaan dan validasi sebagai Accounting. | Penjualan Rp2.400.000, penerimaan aktual Rp2.375.000, dan selisih −Rp25.000. Rekap terkunci setelah validasi. Captain Makmur tidak dapat membuka rekap DU. |

| F-03 Rekap Kas | Sebagai Captain Makmur, buka menu `Rekap Kas Saya`, buat rekap draf tanggal 14 November 2026 dengan kas 775.000, kirim ke Accounting. Sebagai Accounting, tambah pembayaran nontunai QRIS 1.600.000 beserta referensi pembayaran, lalu validasi. Lakukan uji kasus nominal negatif dan data wajib kosong, pastikan ditolak dengan pesan kesalahan. | Total penerimaan Rp2.375.000 (775.000 + 1.600.000); rekap terkunci setelah validasi; Captain Makmur tidak dapat mengakses rekap outlet lain (isolasi peran FR-13). |

| F-05 Pemasukan Non-POS | Login sebagai `finance.demo` atau `accounting.demo`, buka menu `Pendapatan Non-POS`, buat `Customer Invoice` untuk pendapatan non-POS. Skenario: `Panitia Seminar Kampus` untuk `Terminal Coffee DU`, tanggal 14 November 2026, 50 paket × Rp25.000 (tanpa pajak), akun pendapatan, keterangan, bukti transaksi. Pastikan nilai = kuantitas × harga (50 × 25.000 = 1.250.000). Setelah dikonfirmasi pengguna berwenang, jurnal menunjukkan `debit piutang 1.250.000` dan `kredit pendapatan 1.250.000`; transaksi dapat ditelusuri menurut `outlet, akun, dan periode`; **tidak menggandakan pendapatan POS**. Lakukan uji kasus konfirmasi tanpa pelanggan/data wajib kosong, pastikan ditolak. | Dokumen pendapatan tersimpan dengan nilai Rp1.250.000; setelah dikonfirmasi, jurnal seimbang (debit piutang 1.250.000, kredit pendapatan 1.250.000); transaksi difilter menurut outlet DU dan periode November 2026; pengajuan tanpa pelanggan atau data wajib kosong ditolak dengan pesan kesalahan; penjualan POS tetap dicatat via integrasi, tidak dibuat ulang sebagai invoice non-POS. |

## Menambah demo per fitur

- Tambahkan file seperti `demo/03_transactions.xml` di dalam add-on. Pakai awalan XML ID per fitur, misalnya `demo_f03_`. Rujuk akun bersama dengan XML ID `demo_shared_account_...`, dan pilih outlet atau jurnal berdasarkan kode serta perusahaan seperti pada contoh F-02.
- PIC setup menambahkan file ke daftar `demo` di manifest. `00_shared.xml` selalu di awal. Letakkan file yang membuat record sebelum file lain yang merujuknya.
- Beri referensi POS yang unik, gunakan maksimal satu rekap per outlet dan tanggal, serta periksa dampak jurnal terposting pada angka Buku Besar dan Laporan Bulanan.
- Simpan berkas yang sengaja diunggah saat demo di folder ini. Catat outlet, periode, dan hasil yang diharapkan.
- Pemuat menjalankan tiap file sekali per database. Menjalankannya lagi memuat file baru dan menyetel ulang kata sandi demo. Gunakan database demo baru untuk menguji perubahan isi file yang sudah dimuat.
