# Terminal Coffee Operations

Add-on Odoo 17 Community untuk sistem informasi keuangan Terminal Coffee (IF3141 K01 G01). Sistem ini memakai Invoicing, Purchase, Inventory, Import Records, dan Users bawaan Odoo. Add-on menambahkan rekonsiliasi harian, pemetaan outlet, analisis HPP, buku besar, dan alur persetujuan laporan bulanan.

## Menjalankan sistem

Jalankan perintah dari folder utama repo di cabang `feat/develop`. Siapkan Docker dan salin `.env.example` ke `.env` jika belum ada. Isi `POSTGRES_PASSWORD` dan gunakan `ODOO_DB_NAME=odoo_app` untuk database kerja.

```sh
docker compose up -d --wait db
docker compose run --rm -T --no-deps web odoo -d odoo_app -i terminal_coffee_finance --without-demo=all --stop-after-init --no-http
docker compose up -d
```

Buka Odoo di `http://localhost:8069` atau di port yang ditetapkan dalam `ODOO_PORT`. Perintah `-i` dipakai untuk pemasangan pertama. Setelah menarik perubahan model, tampilan, atau aturan akses, gunakan **Apps → Terminal Coffee Operations → Upgrade**, atau ganti `-i` dengan `-u` pada perintah pemasangan.

Untuk langsung mencoba fitur dengan akun per peran dan data contoh, ikuti [panduan setup `odoo_demo`](../../docs/demo-data/README.md). Gunakan `odoo_test` untuk tes otomatis.

## Konfigurasi awal perusahaan

Pemasangan add-on menyiapkan outlet **DU** dan **Makmur**, jurnal umum **Penjualan POS (TCPOS)** untuk outlet yang belum memiliki jurnal, serta lokasi awal stok dan pemakaian bahan. Lengkapi pengaturan berikut sebelum memasukkan transaksi operasional.

1. Gunakan perusahaan utama Odoo untuk Terminal Coffee. Tetapkan Indonesia dan IDR, lalu pilih daftar akun bersama Accounting.
2. Di **Terminal Coffee → Konfigurasi → Outlet dan Pemetaan POS**, periksa jurnal serta tetapkan akun pendapatan POS, kas, dan nontunai pada tiap outlet. Kolom impor POS memakai akun pendapatan bertipe `income` dan akun kas/nontunai bertipe `asset_cash`. Analisis HPP membaca akun biaya langsung bertipe `expense_direct_cost` dari jurnal terposting.
3. Di Inventory, periksa **Stok DU**, **Stok Makmur**, dan **Pemakaian Bahan**. Jika ada beberapa gudang, pilih lokasi stok sesuai gudang masing-masing outlet.
4. Buat akun staf, berikan peran Terminal Coffee, dan tetapkan outlet setiap Captain. Untuk mengelola akun pengguna, Accounting yang ditunjuk sebagai administrator fungsional juga memerlukan hak administrasi Users/Groups.

## Alur kerja pemilik fitur

1. **Buat cabang kerja dari `feat/develop`.** Uji dulu fitur yang sudah tersedia di Odoo dengan akun sesuai perannya. Jalankan alur dari input sampai hasil, lalu bandingkan data tersimpan, angka, status, dan aksesnya dengan kebutuhan fitur.
2. **Kalau sudah sesuai, gunakan implementasi yang ada.** Catat skenario yang dicoba, hasilnya, dan akun peran yang dipakai. Siapkan tangkapan layar untuk dokumentasi serta data contoh untuk demo.
3. **Kalau ada yang belum sesuai, catat selisihnya lalu ubah bagian yang dibutuhkan.** Misalnya, tambah field atau validasi pada model bawaan, sesuaikan tampilan, atau lengkapi langkah yang belum tersedia. Gunakan [`models/`](models/), [`wizard/`](wizard/), [`views/`](views/), dan [`security/`](security/) sesuai jenis perubahan. Jika menyentuh data atau alur yang dipakai fitur lain, koordinasikan dengan pemilik fitur tersebut sebelum digabung.
4. **Uji ulang sebelum membuka PR.** Ulangi alur yang diperbaiki dengan peran yang sesuai dan cek fitur terkait yang memakai data yang sama. Di PR, tulis apa yang sudah berfungsi, apa yang berubah, cara mengujinya, dan bagaimana menjalankan demo.

| Fitur | Yang perlu dicoba dulu |
|---|---|
| **F-01 Integrasi POS** | Jalankan mock API, aktifkan koneksi dan sinkronisasi tiap 15 menit. Periksa transaksi sumber, jurnal draf harian, duplikasi, dan riwayat kesalahan. [Panduan F-01/F-07](../../docs/f01-f07.md). |
| **F-02 Rekonsiliasi harian** | Coba alur Captain mengirim rekap, Accounting memeriksa selisih, lalu klarifikasi dan validasi. Gunakan contoh yang sudah tersedia di `odoo_demo`. |
| **F-03 Pemasukan dan pengeluaran** | Sebagai Finance atau Accounting, coba *Customer Invoice* untuk pendapatan non-POS dan *Vendor Bill* untuk pengeluaran. Cek outlet, jurnal hasil konfirmasi, dan kemungkinan pencatatan ganda dengan penjualan POS. |
| **F-04 HPP dan omzet** | Sebagai Cost Control, coba pembelian, distribusi, dan pemakaian bahan. Cocokkan hasil analisis dua periode dengan jurnal terposting dan cek apakah data sumber serta hasil pemeriksaan dapat ditelusuri. |
| **F-05 Buku besar** | Sebagai Accounting, pilih akun dan periode, lalu cek saldo awal, mutasi, saldo berjalan, saldo akhir, dan tautan ke jurnal sumber. |
| **F-06 Laporan bulanan** | Cocokkan laba rugi dan arus kas dengan jurnal sumber. Jalankan pemeriksaan dan revisi bersama Business Support, lalu catat keputusan dengan akun CEO. |
| **F-07 Impor historis** | Gunakan dua CSV contoh berisi masing-masing 200 baris melalui impor native, periksa cutoff dan External ID jurnal/baris, posting setelah verifikasi, lalu cocokkan saldo kas Rp19.410.000. Skenario acuan kecil Rp2.500.000 tersedia dari dua baris pertama setiap berkas. [Panduan F-01/F-07](../../docs/f01-f07.md). |
| **F-08 Pengguna dan hak akses** | Atur pengguna serta perannya, lalu masuk dengan akun tersebut. Cek menu dan tindakan yang boleh dilakukan, termasuk akses Captain ke outlet penugasannya. |

## Isi demo untuk fitur masing-masing

**Setiap pemilik fitur menyiapkan data demo dan cara mencobanya**, termasuk jika fitur sudah berjalan lewat Odoo bawaan dan tidak perlu perubahan kode.

- Untuk record yang perlu tersedia sebelum demo dimulai, buat file XML di folder `demo/` untuk fitur tersebut, misalnya `demo/03_transactions.xml`. Gunakan awalan XML ID sesuai fitur, seperti `demo_f03_`.
- Untuk berkas yang akan diunggah saat demo, simpan contoh di [`docs/demo-data/`](../../docs/demo-data/). Catat peran, outlet, periode, langkah, dan hasil yang diharapkan.
- Gunakan akun per peran dan pemetaan yang sudah disiapkan di [`demo/00_shared.xml`](demo/00_shared.xml). Untuk Buku Besar dan Laporan Bulanan, rujuk jurnal bersama jika sudah cukup untuk menunjukkan hasilnya. Untuk contoh impor historis, gunakan External ID yang tetap pada jurnal dan tiap barisnya.
- Koordinasikan jurnal bersama dan beri referensi unik supaya data satu fitur tidak menggandakan atau mengubah angka demo fitur lain tanpa disadari.
- Beri tahu PIC setup file apa yang perlu didaftarkan di `__manifest__.py` dan apakah file itu bergantung pada data fitur lain. Muat fondasi bersama lebih dulu, lalu muat data sebelum file yang merujuknya.
- Uji hasil akhir di `odoo_demo`. Pemuat menjalankan tiap file sekali per database. Untuk menguji perubahan isi file yang sudah dimuat, siapkan database demo baru sesuai [panduan demo](../../docs/demo-data/README.md).

## Tes otomatis

Jalankan tes add-on di database terpisah sebelum menggabungkan perubahan kode.

```sh
docker compose up -d --wait db
docker compose run --rm -T --no-deps web odoo -d odoo_test -i terminal_coffee_finance --test-enable --test-tags /terminal_coffee_finance --stop-after-init --no-http --without-demo=all
```

Gunakan `-u` jika add-on sudah terpasang di `odoo_test`. [Tes yang tersedia](tests/) mencakup rekonsiliasi, pembentukan jurnal POS, perhitungan laporan dan buku besar, HPP, serta navigasi dan hak akses. Tetap jalankan alur fitur di browser dengan akun yang akan dipakai saat demo.
