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
| F-02 Rekonsiliasi | Sebagai Captain DU, buka rekap draf 14 November 2026 dan kirim. Sebagai Accounting, ambil angka dari jurnal POS yang terkait dan tandai kedua sumber telah diperiksa. Minta klarifikasi, tanggapi sebagai Captain DU, lalu isi hasil pemeriksaan dan validasi sebagai Accounting. | Penjualan Rp2.400.000, penerimaan aktual Rp2.375.000, dan selisih −Rp25.000. Rekap terkunci setelah validasi. Captain Makmur tidak dapat membuka rekap DU. |

## Menambah demo per fitur

- Tambahkan file seperti `demo/03_transactions.xml` di dalam add-on. Pakai awalan XML ID per fitur, misalnya `demo_f03_`. Rujuk akun bersama dengan XML ID `demo_shared_account_...`, dan pilih outlet atau jurnal berdasarkan kode serta perusahaan seperti pada contoh F-02.
- PIC setup menambahkan file ke daftar `demo` di manifest. `00_shared.xml` selalu di awal. Letakkan file yang membuat record sebelum file lain yang merujuknya.
- Beri referensi POS yang unik, gunakan maksimal satu rekap per outlet dan tanggal, serta periksa dampak jurnal terposting pada angka Buku Besar dan Laporan Bulanan.
- Simpan berkas yang sengaja diunggah saat demo di folder ini. Catat outlet, periode, dan hasil yang diharapkan.
- Pemuat menjalankan tiap file sekali per database. Menjalankannya lagi memuat file baru dan menyetel ulang kata sandi demo. Gunakan database demo baru untuk menguji perubahan isi file yang sudah dimuat.

## Skenario F-03 dan F-05

### F-03 Rekap kas dan pembayaran nontunai

1. Sebagai `captain.makmur.demo`, buka `Rekap Kas Saya` dan pilih draf outlet Makmur (`MAKMUR`) tanggal 14 November 2026. Periksa kas Rp775.000, lalu klik **Kirim Rekap Kas**.
2. Sebagai `accounting.demo`, buka rekap yang sama di `Papan Rekonsiliasi`. Tambahkan pembayaran nontunai dengan metode QRIS, referensi `DEMO-F03-QRIS-MK`, dan nominal Rp1.600.000. Simpan dan periksa total penerimaan Rp2.375.000.
3. Untuk menguji penolakan kas negatif, buat draf baru pada tanggal lain dan coba simpan kas −Rp100.000. Odoo harus menolak penyimpanan. Uji ini tidak memerlukan rekap negatif di data demo.

### F-05 Pemasukan non-POS

1. Sebagai `finance.demo` atau `accounting.demo`, buka `Pendapatan Non-POS` dan cari invoice draf dengan referensi `DEMO-F05-SEM-001`. Periksa pelanggan Panitia Seminar Kampus, outlet DU, dan tanggal invoice 14 November 2026.
2. Periksa baris Paket Coffee Break. Kuantitas 50 dan harga satuan Rp25.000 tanpa pajak menghasilkan total Rp1.250.000 pada akun `TCF05INC` (Pendapatan Non-POS Demo).
3. Saat mendemokan konfirmasi invoice, periksa jurnal yang terbentuk. Debit piutang dan kredit pendapatan masing-masing Rp1.250.000. Invoice dibiarkan draf saat pemuatan demo, sehingga baru masuk ke pembukuan setelah dikonfirmasi.
4. Untuk menguji penolakan, coba konfirmasi invoice baru tanpa pelanggan. Hapus draf uji setelah memeriksa pesan validasi.
