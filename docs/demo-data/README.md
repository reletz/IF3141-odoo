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
| F-02 Rekonsiliasi | Sebagai `captain.du.demo`, kirim rekap DU 14 November 2026. Sebagai `accounting.demo`, periksa jurnal POS terkait dan pembayaran nontunai, lalu minta klarifikasi. Captain menanggapi. Accounting mencatat hasil pemeriksaan dan memvalidasi. Untuk uji pencatatan rekap (FR-03), Captain Makmur dapat mengirim draf Makmur 14 November berisi kas Rp775.000, lalu Accounting menambahkan QRIS Rp1.600.000 dengan referensi `DEMO-F02-QRIS-MK`. Coba kas negatif pada draf bertanggal lain. | Penjualan DU Rp2.400.000, penerimaan Rp2.375.000, dan selisih −Rp25.000. Rekap DU terkunci setelah validasi dan hanya terlihat bagi Captain yang ditugaskan di DU. Total penerimaan Makmur Rp2.375.000. Kas negatif ditolak. |
| F-03 Pemasukan dan Pengeluaran | Sebagai `finance.demo` atau `accounting.demo`, buka `Pendapatan Non-POS` dan konfirmasi invoice draf `DEMO-F03-SEM-001` untuk Panitia Seminar Kampus, outlet DU, 3 Desember 2026, 50 paket × Rp25.000. Di `Tagihan dan Pengeluaran`, konfirmasi draf `DEMO-F03-RENT-001` untuk Kantor Sewa Makmur, outlet Makmur, 4 Desember 2026, Rp1.500.000. Coba konfirmasi dokumen uji dengan pelanggan, pemasok, atau outlet yang belum diisi. | Jurnal invoice mencatat debit piutang `TCDEMO014` dan kredit pendapatan `TCDEMO010`, masing-masing Rp1.250.000. Jurnal tagihan mencatat debit biaya sewa `TCDEMO011` dan kredit utang `TCDEMO015`, masing-masing Rp1.500.000. Data wajib yang kosong ditolak. Penggunaan periode Desember menjaga angka demo November F-04 dan F-06, termasuk setelah F-03 dikonfirmasi. |
| F-04 HPP dan Omzet | Login sebagai `cost.demo`, periksa Purchase Order 20 kg @ Rp145.000, `Distribusi Bahan` 5 kg ke DU (`DIST-DU-202611-001`), dan `Pemakaian Bahan` 2 kg. Buka `HPP dan Omzet` untuk Terminal Coffee DU periode November 2026 vs Oktober 2026, telusuri dokumen sumber, isi catatan lalu verifikasi hasil, serta cetak PDF atau ekspor daftar Excel/CSV. | PO Rp2.900.000 sebelum pajak serta dokumen distribusi dan pemakaian terhubung ke outlet DU. Omzet November Rp4.000.000, HPP Rp1.000.000 (25%), pembanding Oktober Rp3.000.000 / Rp900.000 (30%), perubahan +Rp1.000.000 / +Rp100.000 / −5 poin %. Rekap terkunci setelah verifikasi dan PDF/Excel dapat diekspor. |
| F-05 Buku Besar | Sebagai `accounting.demo`, buka `Buku Besar`, pilih akun Kas Buku Besar (Demo) `TCDEMO012` dan periode 1–30 November 2026, lalu klik `Tampilkan Mutasi`. Buka salah satu `Jurnal Sumber`, lalu coba periode terbalik atau tambahkan jurnal draf untuk akun yang sama. | Saldo awal Rp2.500.000, debit setoran modal Rp1.250.000 (14 November), kredit penarikan modal Rp750.000 (20 November), saldo berjalan Rp3.750.000 lalu Rp3.000.000, dan saldo akhir Rp3.000.000. Jurnal draf diabaikan dan periode terbalik ditolak. |
| F-06 Laporan Bulanan | Login sebagai `accounting.demo`, buka `Laporan dan Persetujuan`, klik `New`, pilih periode 1–30 November 2026 dan outlet Terminal Coffee Makmur. Cocokkan tab `Laba Rugi` dan `Arus Kas` lewat `Telusuri Journal Items Odoo` (referensi `DEMO-F06-MKM-*`), lalu `Kirim untuk Pemeriksaan`. Sebagai `support.demo`, isi catatan lalu `Minta Revisi`; Accounting mengirim ulang; Support mengisi hasil pemeriksaan dan `Teruskan ke CEO`. Sebagai `ceo.demo`, isi catatan keputusan lalu `Setujui Laporan`. | Laba rugi: pendapatan Rp10.000.000, HPP Rp4.000.000, biaya operasional Rp2.000.000, laba Rp4.000.000. Arus kas: saldo awal Rp2.500.000, penerimaan Rp5.000.000, pengeluaran Rp3.000.000, kenaikan Rp2.000.000, saldo akhir Rp4.500.000; setoran kas ke bank Rp1.000.000 tidak dihitung. Pemeriksa dan penyetuju tercatat, angka laporan disetujui terkunci. Akun `TCDEMO6xx` dan outlet Makmur menjaga angka demo DU F-02/F-04. |
| F-07 Impor Historis | Sebagai Developer, Test lalu Import `f07_opening.csv` dan `f07_transactions.csv` (masing-masing 200 baris data) di Alat Impor. Accounting memeriksa, mencatat Log note, posting, dan membuka Buku Besar Kas Migrasi periode Oktober. Ulangi impor dan coba tiga berkas invalid. | 101 jurnal/400 baris; saldo awal Rp13.965.000, penerimaan Oktober Rp5.445.000, dan saldo akhir Rp19.410.000. Impor ulang tidak mengubah saldo. Dua baris pertama tiap berkas mempertahankan contoh acuan Rp2.500.000. Outlet MIGRATION dan akun terpisah menjaga angka demo DU. |
| F-08 Hak Akses | Login sebagai `admin.accounting.demo`, buka `Konfigurasi → Pengguna` serta `Peran dan Hak Akses`, kelola identitas/peran/outlet dan uji penolakan konflik peran (SoD). Uji isolasi outlet (`captain.makmur.demo` vs DU), `cost.demo` tidak melihat `Laporan dan Persetujuan`, `support.demo`/`ceo.demo` hanya menulis catatan pada tahapnya, `accounting.demo` ditolak akses pengguna/peran serta URL langsung, penghapusan draf vs dokumen terposting/tervalidasi, lalu cabut peran lewat `Peran Terminal Coffee`. | Pengelolaan user dan peran hanya tersedia bagi administrator fungsional (`admin.accounting.demo`), konflik SoD dan akses lintas outlet/peran/tahap ditolak, dokumen terposting/tervalidasi terkunci dari penghapusan langsung, dan pencabutan peran langsung membersihkan grup turunan beserta menunya. |

## Menambah demo per fitur

- Tambahkan file seperti `demo/03_transactions.xml` di dalam add-on. Pakai awalan XML ID per fitur, misalnya `demo_f03_`. Rujuk akun bersama dengan XML ID `demo_shared_account_...`, dan pilih outlet atau jurnal berdasarkan kode serta perusahaan seperti pada contoh F-02.
- PIC setup menambahkan file ke daftar `demo` di manifest. `00_shared.xml` selalu di awal. Letakkan file yang membuat record sebelum file lain yang merujuknya.
- Beri referensi POS yang unik, gunakan maksimal satu rekap per outlet dan tanggal, serta periksa dampak jurnal terposting pada angka Buku Besar dan Laporan Bulanan.
- Simpan berkas yang sengaja diunggah saat demo di folder ini. Catat outlet, periode, dan hasil yang diharapkan.
- Pemuat menjalankan tiap file sekali per database. Menjalankannya lagi memuat file baru dan menyetel ulang kata sandi demo. Gunakan database demo baru untuk menguji perubahan isi file yang sudah dimuat.
