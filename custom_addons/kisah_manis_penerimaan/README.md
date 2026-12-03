# Potongan B — FR-03 dan FR-07 (Odoo Community 17.0)

Modul `kisah_manis_penerimaan` dibangun untuk repository IF3141 K02-G09.

## Isi
- `km.material.request` dan rinciannya: permintaan pengadaan atau operasional, submit, status, hubungan ke purchase order atau internal picking; **tidak memutasi stok saat submit**.
- `km.receipt.inspection`: pemeriksaan per baris PO, pencatatan jumlah datang / layak / ditolak, alasan ketidaksesuaian; setelah `stock.picking` Done, hanya *mencocokkan* jumlah stok native.
- `km.material.return`: tindak lanjut ditolak sebelum masuk stok (tanpa mutasi), atau retur bahan yang sudah diterima dengan wizard Return Odoo (tanpa mutasi tambahan).
- Data native Potongan B: produk `Susu UHT (Purchase 1 L)`, pemasok `PT Dairy Farm (Purchase)`, dan **baris vendor produk (`product.supplierinfo`)** sudah dibuat saat instalasi. Purchase Order contoh tetap dibuat secara terpisah setelah seluruh modul terpasang.

## Prasyarat
1. Gunakan Odoo **17.0** sesuai kontrak M5, bukan Odoo 19.
2. Modul `kisah_manis` dari Dafa sudah ada dalam addons path.
3. Modul Purchase dan Inventory bawaan tersedia melalui `purchase_stock`.
4. Database uji bersih `km_m5_b_test` disarankan. Instalasi **tidak membuat PO otomatis**; nomor PO contoh tetap mengikuti sequence Odoo.
5. Lokasi Bar/Kitchen native dibuat Potongan E (Bernard); modul ini tidak membuatnya ulang. Hubungan `km.location.stock_location_id` perlu terisi sebelum digunakan untuk transaksi perpindahan.

## Instalasi (PowerShell, jalankan di root repo)

```powershell
docker compose up -d db
docker compose run --rm -T web odoo -d km_m5_b_test -i kisah_manis,kisah_manis_pengadaan,kisah_manis_penerimaan --stop-after-init --without-demo=all --no-http
docker compose up -d
```

Untuk meng-upgrade kode ketika sudah terpasang:

```powershell
docker compose run --rm -T web odoo -d km_m5_b_test -u kisah_manis_penerimaan --stop-after-init --without-demo=all --no-http
```

**Uji unit pada DB terpisah:**

Tes membangun PO terkonfirmasi di `setUp()` pada transaksi pengujian, sehingga tidak perlu hook maupun PO contoh. Tidak menjalankan seed demo pun seharusnya bukan alasan tes gagal.

**Skenario data M4 (opsional, jalankan hanya pada database uji bersih):**

Master Susu serta PT Dairy Farm dibuat lewat XML saat instalasi. **Stok awal 20 L dan aturan minimum 30 L/maksimum 40 L tidak dipasang otomatis**, agar tidak mengubah stok database integrasi. Gunakan seed eksplisit berikut **sebelum** membuat PO:

```powershell
Get-Content .\custom_addons\kisah_manis_penerimaan\scripts\seed_m4_milk_baseline.py -Raw | docker compose run --rm -T web odoo shell -d km_m5_b_test --no-http
```

Pada stok 20 L dan belum ada PO, usulan dapat mencapai 20 L menuju maksimum 40 L. **Skenario FR-03 M4 stok 28 L menghasilkan To Order 12 L hanya ketika tidak ada PO aktif dalam forecast**. Skenario FR-07 M4 memakai stok 20 L dan PO 10 L, lalu penerimaan/retur pada alur tersendiri. Gunakan database terpisah atau reset uji terkontrol; jangan mengandalkan keduanya sebagai kondisi awal yang sama.

**Opsional: buat PO demo setelah semua modul dipasang:**

```powershell
Get-Content .\custom_addons\kisah_manis_penerimaan\scripts\seed_demo_po.py -Raw | docker compose run --rm -T web odoo shell -d km_m5_b_test --no-http
```

Skrip menyiapkan relasi `supplierinfo_id` serta PO Susu 10 unit berstatus terkonfirmasi, menggunakan nomor otomatis. Jika XML ID PO sudah ada, tidak dibuat duplikat. Lakukan hanya pada database yang telah dipilih dan setelah integrasi seluruh modul; atau buat PO melalui antarmuka Odoo dan sesuaikan relasi pemasok dari daftar vendor produk. Jangan jalankan seed setelah membuat PO manual yang sama.


```powershell
docker compose run --rm -T web odoo -d km_m5_b_test -u kisah_manis_penerimaan --test-enable --test-tags /kisah_manis_penerimaan --stop-after-init --without-demo=all --no-http
```

Perintah di atas **belum dijalankan otomatis** di lingkungan pembuatan artefak; membutuhkan Docker lokal.

## Langkah demo
1. Menu **Kisah Manis → Permintaan dan Penerimaan → Permintaan Bahan**: buat permintaan, isi gerai, tujuan untuk operasional, bahan, jumlah; klik **Ajukan Permintaan**. Perhatikan stok *tidak berubah*.
2. Purchasing: tautkan PO yang memproses permintaan, atau Stock Keeper: tautkan perpindahan internal dari modul Bernard. `fulfillment_state` menampilkan progres dari transaksi terhubung.
3. Menu **Penerimaan dan Pemeriksaan**: buat data berdasarkan PO berstatus terkonfirmasi; pilih receipt asli Odoo; isi jumlah datang, layak, dan tidak sesuai serta alasan. Klik **Selesaikan Pemeriksaan**.
4. Klik **Buka Penerimaan Odoo**; atur jumlah *yang layak* pada dokumen penerimaan, lalu Validate hingga Done. Untuk penerimaan parsial, tangani dialog backorder Odoo sesuai skenario. Kembali ke pemeriksaan dan klik **Konfirmasi Setelah Done**. Saldo hanya berubah saat transaksi Odoo Done.
5. Menu **Ketidaksesuaian dan Retur**: untuk bahan yang SUDAH tercatat dalam stok, buat catatan dengan jenis `Sudah Masuk Stok`; buka wizard Return Odoo, masukkan jumlah sesuai catatan, validasi dokumen Return, lalu tautkan dokumen return pada catatan, klik **Selesaikan Retur**.
6. Untuk bahan yang ditolak SEBELUM masuk stok, pilih jenis `Ditolak Sebelum Masuk Stok`, **tanpa** dokumen Return karena stok belum pernah bertambah.

## Batasan integrasi yang disengaja
- Formulir permintaan **tidak membuat stock.picking otomatis**, karena transaksi perpindahan adalah tanggung jawab Potongan E. Tautkan dokumen hasil pemenuhan dari fitur tersebut.
- Pemeriksaan **tidak memodifikasi `stock.quant` langsung**; saat penerimaan sudah Done, jumlah layak harus sama dengan jumlah aktual yang divalidasi Odoo.
- Return Odoo **tidak** dibuat oleh model catatan; gunakan wizard bawaan agar aturan pengembalian native, termasuk riwayat mutasi, tetap benar.
- Instalasi modul tidak membuat PO. Untuk demo, buat PO melalui antarmuka Purchase setelah seluruh modul terpasang, atau gunakan skrip terpisah pada `scripts/seed_demo_po.py`. Pada DB lama, verifikasi produk/pemasok native agar tidak ada duplikasi.
- Setelan **Lock Confirmed Orders** tidak disentuh.

## Perbaikan regresi Potongan B
- `fulfillment_state` dihitung dengan `compute_sudo=True` agar pengguna Operasional yang tidak memiliki akses Purchase/Inventory tetap dapat membaca status. Status `Terpenuhi` dari PO memerlukan `qty_received` penuh; status PO `done` saja tidak cukup.
- Stock Keeper dapat menghapus **baris pemeriksaan Draf**; setelah pemeriksaan diproses, penghapusan tetap ditolak.
- **Seluruh bahan ditolak sebelum masuk stok:** catat jumlah layak 0 dan jumlah tidak sesuai seluruhnya, klik **Selesaikan Pemeriksaan** lalu **Konfirmasi Setelah Done**; Odoo tidak perlu memvalidasi penerimaan 0. Status catatan pemeriksaan menjadi `Tervalidasi`, tetapi PO/picking masih terbuka untuk tindak lanjut pemasok. Buat catatan retur jenis `Ditolak Sebelum Masuk Stok`, tanpa dokumen Return Odoo dan tanpa perubahan stok.
- Setiap dokumen Return native (`stock.picking`) hanya bisa ditautkan pada **satu** `km.material.return` (termasuk status Draf). Constraint database menjaganya saat dua pengguna membuat catatan bersamaan.
- **Sebelum upgrade database yang sudah punya data**, audit kemungkinan satu dokumen Return pernah ditautkan ke lebih dari satu catatan. Constraint unik pada upgrade akan menolak data duplikat tersebut. Tinjau manual dan perbaiki terlebih dahulu, jangan menghapus transaksi secara otomatis:

```powershell
docker compose exec db psql -U odoo -d km_m5_b_test -c "SELECT picking_id, array_agg(id ORDER BY id) AS return_ids, count(*) FROM km_material_return WHERE picking_id IS NOT NULL GROUP BY picking_id HAVING count(*) > 1;"
```

## Uji regresi

```powershell
docker compose run --rm -T web odoo -d km_m5_b_test -u kisah_manis_penerimaan --test-enable --test-tags /kisah_manis_penerimaan --stop-after-init --without-demo=all --no-http
```

Skenario uji mencakup PO done tanpa penerimaan, penolakan 100% tanpa stok, akses hapus rincian Draf, dan pencegahan penggunaan ulang dokumen Return.
