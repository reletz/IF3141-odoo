# Kisah Manis: Pengadaan (FR-05 dan FR-06)

Modul potongan D. Bergantung pada `kisah_manis` (potongan A) dan `purchase_stock`.

## Isi

- Data uji: **Gula Uji** (stok 3 di `WH/Stock`, pemasok CV Pemasok Gula Uji, waktu tunggu 3 hari) dan **Bahan Tanpa Pemasok Uji** (aturan min 5, maks 10). Modul tidak memuat pesanan pembelian.
- Peran Purchasing (`kisah_manis.group_purchasing`) mendapat Administrator Purchase, Pengguna Inventory, hak mengelola aturan pemesanan, dan menu Replenishment.
- Finance (`kisah_manis.group_finance`, tanpa grup tambahan) hanya membaca pesanan pembelian, penerimaan, dan barisnya pada gudang gerai akunnya, lewat menu **Purchase** dan tombol **Receipt**. Semua perubahan ditolak dan data jurnal tidak ditampilkan.
- Validasi: batas minimum dan maksimum tidak boleh negatif, dan minimum tidak boleh melebihi maksimum.

## Pasang dan uji

```powershell
docker compose run --rm web odoo -d km_m5_demo -i kisah_manis_pengadaan --stop-after-init --without-demo=all --no-http
```

```powershell
docker compose run --rm web odoo -d km_m5_uji_pengadaan -i kisah_manis_pengadaan --test-enable --test-tags /kisah_manis_pengadaan --stop-after-init --without-demo=all --no-http
```

Pada pengulangan di database uji yang sama, ganti `-i` dengan `-u`.
