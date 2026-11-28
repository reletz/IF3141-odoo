# Terminal Coffee Operations — Odoo 17 Community

Add-on Terminal Coffee untuk UI MS4 IF3141. Invoicing, Purchase, Inventory, Import records, Users, dan Groups bawaan Odoo menjadi dasar aplikasi. Penyesuaian berfokus pada rekonsiliasi harian, outlet, pembacaan angka keuangan, serta pemeriksaan laporan bulanan.

## Bahan UI

Dokumentasi memuat 21 tampilan dan 26 screenshot langsung Odoo, termasuk variasi tab serta tahap pada formulir yang sama. Tersedia [bahan Bab UI](../../docs/ms4-native/bahan-bab-user-interface.md), [versi HTML](../../docs/ms4-native/bahan-ui-ms4.html), dan [indeks MS4](../../docs/ms4-native/README.md).

## Pemanfaatan modul bawaan

| Kebutuhan | Dasar implementasi |
| --- | --- |
| Pendapatan, tagihan, pembayaran dan jurnal | `account.move`, `account.move.line`, akun, jurnal dan pembayaran native |
| Pembelian dan penerimaan | `purchase.order`, Receipt dan Vendor Bill native; outlet diteruskan saat pembuatan dokumen lanjutan |
| Distribusi dan pemakaian bahan | `stock.picking` dan `stock.location`; kegiatan, outlet dan rujukan distribusi melengkapi dokumen asli |
| Impor historis | Import records native, jurnal dan Log note untuk pemeriksaan |
| Pengguna dan hak akses | `res.users`, `res.groups`, ACL dan record rules native |
| HPP dan buku besar | Wizard pembaca jurnal terposting dengan tautan ke dokumen sumber |

Model persisten custom berjumlah empat: `terminal.coffee.outlet`, `terminal.coffee.reconciliation`, `terminal.coffee.payment`, dan `terminal.coffee.closing`. Wizard sementara mencakup `terminal.coffee.pos.import`, `terminal.coffee.cost.analysis`, `terminal.coffee.ledger`, dan baris mutasinya. Rekonsiliasi harian menjadi custom add-on dari awal sesuai tutorial IF3141.

## Navigasi dan kewenangan

| Peran | Menu utama sesuai tugas |
| --- | --- |
| Captain | Rekap Kas Saya |
| Finance | Pendapatan Non-POS, Tagihan dan Pengeluaran |
| Cost Control | Pembelian, penerimaan, distribusi, pemakaian, HPP dan omzet |
| Accounting | Rekonsiliasi, hasil POS, transaksi, buku besar, laporan, outlet dan alat impor |
| Kepala Business Support | Laporan dan pemeriksaan |
| CEO | Laporan dan keputusan persetujuan |
| System Developer | Hasil POS, alat impor, dan rincian jurnal |

Accounting yang ditunjuk sebagai administrator fungsional juga memerlukan kewenangan administrasi Users/Groups. Peran Accounting operasional tidak otomatis memperoleh Settings. Hak aplikasi native tetap diperiksa pada tab Access Rights ketika membuat atau mengubah pengguna. Captain dibatasi pada rekonsiliasi outlet penugasannya; akses keuangan native mengikuti perusahaan dan kewenangan aplikasi.

Gambar menggunakan akun pemeriksa yang mempunyai beberapa peran. Pengujian per peran memastikan navigasi pengguna biasa mengikuti tugasnya. Tombol sumber HPP untuk Purchase/Inventory mengikuti hak aplikasi operasional yang dimiliki pengguna.

## Perhitungan dan status

- HPP dan omzet dibaca dari jurnal pendapatan serta biaya langsung yang terposting, dengan outlet dan dua periode pembanding.
- Buku besar menampilkan saldo awal, mutasi, saldo berjalan, dan saldo akhir akun.
- Laporan bulanan memisahkan laba rugi dan arus kas. Arus kas memuat saldo awal, penerimaan, pengeluaran, perubahan, dan saldo akhir; transfer antar akun kas/bank dalam satu jurnal dinetokan.
- Pemeriksaan dan keputusan laporan dibatasi menurut peran serta tahap. Angka disimpan sebagai snapshot ketika disetujui.
- Judul laporan dihitung dari periode dan outlet. Migrasi versi memperbarui judul lama dari data tersebut.
- Filter Outlet Aktif menyaring tampilan awal; dokumen historis tetap tersimpan.

## Batas penerapan berikutnya

UI dan bahan MS4 telah disiapkan. Koneksi API penyedia POS masih memerlukan spesifikasi serta implementasi konektor. Hasil integrasi disajikan melalui jurnal native; impor POS manual tersedia pada Alat Impor.

Penerapan operasional berikutnya melengkapi konfigurasi lokasi outlet, kebijakan valuasi/pengakuan HPP, propagasi outlet pada seluruh alur pembayaran dan valuasi, serta penyiapan berkas historis dengan cut-off dan external ID yang disepakati. Pengujian akuntansi menyeluruh dan penyelarasan diagram kelas dilakukan pada tahap implementasi berikutnya.

Pemasangan add-on menyiapkan outlet DU dan Makmur, jurnal POS jika belum dipetakan, dan lokasi bahan awal untuk perusahaan utama. Pemetaan akun dan penugasan pengguna mengikuti [langkah konfigurasi](../../README.md#konfigurasi-awal-terminal-coffee). Transaksi dan data contoh untuk tampilan MS4 diisi melalui antarmuka Odoo.

## Struktur dan pengujian

| Folder | Isi |
| --- | --- |
| `models/` | Model bisnis dan ekstensi model native |
| `wizard/` | Impor POS manual, perbandingan HPP/omzet, dan buku besar |
| `views/` | Formulir, Kanban, pencarian, menu, dan inherited views |
| `security/` | Grup, ACL dan record rules; CSV pada folder ini merupakan bagian modul |
| `migrations/` | Pembaruan metadata judul laporan |
| `static/` | Ikon, gaya tampilan, dan penyesuaian tipografi dashboard native |
| `tests/` | Rekonsiliasi, jurnal, persetujuan, sumber HPP, periode dan navigasi per peran |

Pengujian menggunakan fixture sementara pada database uji. Pemeriksaan terbaru mencakup 21 pengujian. Gunakan pola perintah README template:

```sh
docker compose run --rm -T --no-deps web odoo -d odoo_test -i terminal_coffee_finance --test-enable --test-tags /terminal_coffee_finance --stop-after-init --no-http --without-demo=all
```

Gunakan `-u` ketika modul telah terpasang pada database uji. Template awal `starter_cats`, konfigurasi dan skrip bawaan repository tetap dipertahankan. Dashboard native tersedia melalui aplikasi Dashboards; navigasi Terminal Coffee berfokus pada delapan use case MS4.
