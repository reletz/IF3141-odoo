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

## Skenario

Panduan lengkap konfigurasi, format data, validasi, dan pengujian F-01/F-07 tersedia di [F-01 dan F-07](../f01-f07.md).
Koneksi demo F-01 dimuat nonaktif; jurnal F-01/F-07 baru terbentuk ketika API disinkronkan atau CSV diimpor.

| Fitur | Cara mencoba | Hasil yang diharapkan |
|---|---|---|
| F-01 Integrasi POS | Jalankan `docker compose --profile pos up -d --build`, aktifkan koneksi demo periode 1–2 Desember 2026 dan sinkronkan sebagai Accounting. Ulangi sinkronisasi, lalu periksa/posting jurnal lewat Hasil Integrasi POS. | 14 transaksi dan 3 jurnal draf. DU 1 Desember: kas Rp2 juta, nontunai Rp3 juta, pendapatan Rp5 juta. Pengulangan tidak menambah jurnal. Data Desember tidak mengubah demo November F-02/F-04. |
| F-07 Impor Historis | Sebagai Developer, Test lalu Import `f07_opening.csv` dan `f07_transactions.csv` (masing-masing 200 baris data) di Alat Impor. Accounting memeriksa, mencatat Log note, posting, dan membuka Buku Besar Kas Migrasi periode Oktober. Ulangi impor dan coba tiga berkas invalid. | 101 jurnal/400 baris; saldo awal Rp13.965.000, penerimaan Oktober Rp5.445.000, dan saldo akhir Rp19.410.000. Impor ulang tidak mengubah saldo. Dua baris pertama tiap berkas mempertahankan contoh acuan Rp2.500.000. Outlet MIGRATION dan akun terpisah menjaga angka demo DU. |
| F-02 Rekonsiliasi | Sebagai Captain DU, buka rekap draf 14 November 2026 dan kirim. Sebagai Accounting, ambil angka dari jurnal POS yang terkait dan tandai kedua sumber telah diperiksa. Minta klarifikasi, tanggapi sebagai Captain DU, lalu isi hasil pemeriksaan dan validasi sebagai Accounting. | Penjualan Rp2.400.000, penerimaan aktual Rp2.375.000, dan selisih −Rp25.000. Rekap terkunci setelah validasi. Captain Makmur tidak dapat membuka rekap DU. |
| F-08 Hak Akses | Login sebagai `admin.accounting.demo`, buka `Konfigurasi → Pengguna` serta `Peran dan Hak Akses`, kelola identitas/peran/outlet dan uji penolakan konflik peran (SoD). Uji isolasi outlet (`captain.makmur.demo` vs DU), `cost.demo` tidak melihat `Laporan dan Persetujuan`, `support.demo`/`ceo.demo` hanya menulis catatan pada tahapnya, `accounting.demo` ditolak akses pengguna/peran serta URL langsung, penghapusan draf vs dokumen terposting/tervalidasi, lalu cabut peran lewat `Peran Terminal Coffee`. | Pengelolaan user dan peran hanya tersedia bagi administrator fungsional (`admin.accounting.demo`), konflik SoD dan akses lintas outlet/peran/tahap ditolak, dokumen terposting/tervalidasi terkunci dari penghapusan langsung, dan pencabutan peran langsung membersihkan grup turunan beserta menunya. |
| F-04 HPP dan Omzet | Login sebagai `cost.demo`, periksa Purchase Order 20 kg @ Rp145.000, `Distribusi Bahan` 5 kg ke DU (`DIST-DU-202611-001`), dan `Pemakaian Bahan` 2 kg. Buka `HPP dan Omzet` untuk Terminal Coffee DU periode November 2026 vs Oktober 2026, telusuri dokumen sumber, isi catatan lalu verifikasi hasil, serta cetak PDF atau ekspor daftar Excel/CSV. | PO Rp2.900.000 sebelum pajak serta dokumen distribusi dan pemakaian terhubung ke outlet DU. Omzet November Rp4.000.000, HPP Rp1.000.000 (25%), pembanding Oktober Rp3.000.000 / Rp900.000 (30%), perubahan +Rp1.000.000 / +Rp100.000 / −5 poin %. Rekap terkunci setelah verifikasi dan PDF/Excel dapat diekspor. |
| F-06 Laporan Bulanan | Login sebagai `accounting.demo`, buka `Laporan dan Persetujuan`, klik `New`, pilih periode 1–30 November 2026 dan outlet Terminal Coffee Makmur. Cocokkan tab `Laba Rugi` dan `Arus Kas` lewat `Telusuri Journal Items Odoo` (referensi `DEMO-F06-MKM-*`), lalu `Kirim untuk Pemeriksaan`. Sebagai `support.demo`, isi catatan lalu `Minta Revisi`; Accounting mengirim ulang; Support mengisi hasil pemeriksaan dan `Teruskan ke CEO`. Sebagai `ceo.demo`, isi catatan keputusan lalu `Setujui Laporan`. | Laba rugi: pendapatan Rp10.000.000, HPP Rp4.000.000, biaya operasional Rp2.000.000, laba Rp4.000.000. Arus kas: saldo awal Rp2.500.000, penerimaan Rp5.000.000, pengeluaran Rp3.000.000, kenaikan Rp2.000.000, saldo akhir Rp4.500.000; setoran kas ke bank Rp1.000.000 tidak dihitung. Pemeriksa dan penyetuju tercatat, angka laporan disetujui terkunci. Akun `TCDEMO6xx` dan outlet Makmur menjaga angka demo DU F-02/F-04. |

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
