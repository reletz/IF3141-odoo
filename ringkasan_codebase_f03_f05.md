# Ringkasan Codebase: F-03 & F-05 (Tabel 1.1 Milestone 5)

*Catatan penomoran: F-03 = "Pengelolaan Pemasukan dan Pengeluaran" = FR-05 (pemasukan non-POS) + FR-06 (pengeluaran & biaya operasional); F-05 = "Penyusunan Buku Besar" = FR-09 (Tabel 1.1 laporan Milestone 5). "Rekap kas" milik F-02 adalah fitur lain dengan penomoran lama di `docs/demo-data/README.md`.*

---

## A. Inventaris Layar

### F-03: Pemasukan Non-POS (FR-05) dan Pengeluaran (FR-06)

**1. Layar Customer Invoice (Pendapatan Non-POS)**
- **Nama di UI:** "Pendapatan Non-POS" (`views/menus.xml`, `menu_invoices_native`)
- **Jalur Menu:** Aplikasi Terminal Coffee > Keuangan > Pendapatan Non-POS
- **XML ID Action:** `account.action_move_out_invoice_type` (standar Odoo)
- **Model:** `account.move` dengan `move_type: out_invoice`
- **Tipe View:** Form standar Odoo `account.view_move_form`, diwarisi oleh `native_views.xml` (`account_move_form_terminal_coffee`) untuk menambah `tc_outlet_id` dan `tc_pos_reference`
- **Grup menu:** `group_finance`, `group_reconciliation_accounting`

**2. Layar Tagihan dan Pengeluaran**
- **Nama di UI:** "Tagihan dan Pengeluaran" (`views/menus.xml`, `menu_bills_native`)
- **Jalur Menu:** Aplikasi Terminal Coffee > Keuangan > Tagihan dan Pengeluaran
- **XML ID Action:** `account.action_move_in_invoice_type` (standar Odoo)
- **Model:** `account.move` dengan `move_type: in_invoice`
- **Grup menu:** `group_finance`, `group_reconciliation_accounting`

### F-05: Penyusunan Buku Besar (FR-09)

**1. Layar Buku Besar (Terminal Coffee Ledger)**
- **Nama di UI:** "Buku Besar" (`views/wizard_views.xml`, `action_ledger`)
- **Jalur Menu:** Aplikasi Terminal Coffee > Keuangan > Buku Besar (`menu_ledger`)
- **Model:** `terminal.coffee.ledger` (wizard transient) + `terminal.coffee.ledger.line` (`wizard/ledger.py`)
- **Tipe View:** Form kustom (`views/wizard_views.xml`)
- **Grup menu:** hanya `group_reconciliation_accounting`

---

## B. Field, Tombol, Status, Smart Button, Filter

### F-03: Customer Invoice / Vendor Bill

- `partner_id` (Pelanggan/Pemasok): **wajib saat posting**, aturan Odoo. Pesan asli Odoo: *"The field 'Customer' is required, please complete it to validate the Customer Invoice."* (`account/models/account_move.py`). Diverifikasi `test_05_required_data_and_totals`.
- `tc_outlet_id` (Outlet Terminal Coffee): **wajib saat posting untuk `out_invoice`** (`native.py`, `_post`: "Outlet wajib diisi untuk pendapatan non-POS."). Form: `required="move_type == 'out_invoice'"` (`native_views.xml`). Vendor bill tetap opsional. Diverifikasi `test_04_invoice_without_outlet_rejected_on_post`.
- `ref` (Referensi): **opsional**, tidak ditegakkan kode.
- `line_ids` (Rincian): berisi akun, kuantitas, harga satuan, dan pajak bawaan Odoo (`tax_ids`).
- `currency_id`: default mata uang perusahaan (`base.main_company_currency_id` / IDR).

**Tombol:**
- Tidak ada tombol kustom di add-on ini untuk invoice/bill. Tombol standar Odoo adalah **"Confirm"** (UI Bahasa Indonesia: **"Konfirmasi"**) untuk `action_post`, dan tombol buat **"New"** / **"Baru"**. Tombol "Konfirmasi dan Publikasi" dan "Buat Invoice" bukan label yang ada di kode/view Odoo 17.

**Status & Transisi:**
- `draft` → `posted` lewat tombol Confirm (standar Odoo). Draft tidak membentuk jurnal; jurnal terbentuk saat posting.
- Jurnal terposting tidak dapat dihapus langsung (Odoo menolak; lihat Bagian D).

**Smart Button:**
- Tidak ada smart button kustom "Related invoices" di add-on ini (klaim lama dihapus; tidak dibuktikan dari XML `account.view_move_form`).

**Filter/Group-by/Search:**
- Search view `account_move_invoice_search_terminal_coffee` (`native_views.xml`) meng-inherit `account.view_account_invoice_filter` (search view `account.move` yang dipakai action customer invoice dan vendor bill).
- Menambahkan field `tc_outlet_id`, filter group-by **Outlet** (`tc_outlet_group`) dan **Periode** (`tc_period_group`, group by `date`). Tidak ada nama filter ganda.

**Cetak/Ekspor:**
- Report dan ekspor standar Odoo (tidak ada template cetak kustom di add-on ini).

### F-05: Buku Besar

**Field wizard `terminal.coffee.ledger`:**
- `account_id` (Akun): wajib, domain `[('company_id', '=', company_id)]`
- `date_from` (Dari Tanggal): wajib, default hari pertama bulan berjalan
- `date_to` (Sampai Tanggal): wajib, default hari ini
- `opening_balance` (Saldo Awal): readonly, dihitung `action_show`
- `closing_balance` (Saldo Akhir): readonly, dihitung `action_show`
- `line_ids` (Mutasi): readonly One2many ke `terminal.coffee.ledger.line`

**Tombol:**
- `action_show` berlabel **"Tampilkan Mutasi"** (`wizard_views.xml`).

**Status & Transisi:**
- Tidak ada state machine; wizard transient. Validasi hanya di `action_show`.

**Filter/Group-by/Search:**
- Hanya akun dan periode di wizard. Tidak ada filter outlet di wizard; outlet hanya terlihat lewat jurnal sumber.

**Cetak/Ekspor:**
- Tidak ada tombol ekspor/cetak bawaan; data tampil di form dan dapat disalin/dicetak dari browser.

---

## C. Hak Akses: ir.model.access dan ir.rule

### F-03: Akses Invoice/Bill

- **Tidak ada baris `ir.model.access` untuk `account.move` di CSV add-on ini** (`security/ir.model.access.csv` hanya memuat model Terminal Coffee: outlet, rekonsiliasi, pembayaran, closing, ledger, pos import, cost analysis). Akses invoice/bill berasal dari grup bawaan Odoo:
  - **Finance** (`group_finance`) meng-implied `account.group_account_invoice`.
  - **Accounting** (`group_reconciliation_accounting`) meng-implied `account.group_account_manager` dan `account.group_account_user`.
  - **Developer** (`group_developer`) meng-implied `account.group_account_user`.
  - **Kepala Business Support** dan **CEO** meng-implied `account.group_account_readonly`.
  - **Captain** hanya `base.group_user` (tanpa grup akuntansi).
  - **Cost Control** meng-implied `purchase.group_purchase_user`, `stock.group_stock_user`, `account.group_account_readonly`, dan `analytic.group_analytic_accounting`.
- **Perilaku yang diverifikasi** (`test_f03_f05.test_06_access_rights_per_role`):
  - Captain, Business Support, CEO: `AccessError` saat create `out_invoice` maupun `in_invoice`.
  - Cost Control: `AccessError` saat create `out_invoice`; **boleh membuat draf `in_invoice`** (hak Purchase), tetapi `AccessError` saat `action_post`.
  - Finance, Accounting, Developer: boleh membuat dan memposting invoice maupun bill.
- **ir.rule:** tidak ada record rule kustom untuk `account.move` di add-on ini. Rule yang ada hanya untuk `terminal.coffee.outlet`, `terminal.coffee.reconciliation`, `terminal.coffee.payment`, dan `terminal.coffee.closing`.

### F-05: Akses Buku Besar

- CSV (`security/ir.model.access.csv`):
  ```
  access_ledger_group_reconciliation_accounting,...,model_terminal_coffee_ledger,group_reconciliation_accounting,1,1,1,1
  access_ledger_line_group_reconciliation_accounting,...,model_terminal_coffee_ledger_line,group_reconciliation_accounting,1,1,1,1
  ```
- Wizard transient di Odoo 17 tetap memerlukan ACL; baris di atas memberi 1,1,1,1 hanya ke `group_reconciliation_accounting`.
- **Diverifikasi** `test_f03_f05.test_10_ledger_only_accounting`: hanya Accounting bisa membuat wizard; Finance, Captain, Cost Control, Business Support, CEO, dan Developer mendapat `AccessError`.
- **ir.rule:** tidak ada rule kustom untuk model ledger.

---

## D. Validasi dan Pesan Error

### F-03: Validasi Invoice/Bill

**Dari `models/native.py` (kustom, bahasa Indonesia):**
- `"Invoice non-POS tidak boleh memakai akun pendapatan POS. Penjualan POS dicatat lewat integrasi POS."` — `ValidationError` di `_check_no_duplicate_pos_invoice` bila baris invoice `out_invoice` memakai akun `pos_income_account_id` milik outlet mana pun di perusahaan yang sama (dicek dengan `sudo()`). Diuji `test_03_invoice_with_pos_income_account_rejected`.
- `"Outlet wajib diisi untuk pendapatan non-POS."` — `ValidationError` di `_post` untuk `out_invoice` tanpa outlet. Diuji `test_04_invoice_without_outlet_rejected_on_post`.
- `"Nilai harus lebih besar dari nol."` — `ValidationError` di `_post` bila `amount_total` nol (invoice maupun bill). Diuji `test_05_required_data_and_totals`.

**Dari Odoo asli:**
- Pelanggan kosong saat posting: *"The field 'Customer' is required, please complete it to validate the Customer Invoice."*
- Total negatif saat posting: *"You cannot validate an invoice with a negative total amount. You should create a credit note instead. Use the action menu to transform it into a credit note or refund."*
- Keduanya diuji `test_05_required_data_and_totals`.

**Cek Pencatatan Ganda dengan POS:**
- **ADA DI KODE** sejak perbaikan ini: `_check_no_duplicate_pos_invoice` membandingkan akun baris invoice dengan akun pendapatan POS yang dipetakan per outlet (`terminal.coffee.outlet.pos_income_account_id`, sumber pemetaan yang sama dengan integrasi POS FR-01/02). (Klaim lama "TIDAK ADA DI KODE" tidak berlaku lagi.)

### F-05: Validasi Buku Besar

**Dari `wizard/ledger.py`:**
- `"Periksa periode dan perusahaan akun."` (`UserError`) di `action_show` bila `date_from > date_to` atau `account_id.company_id != company_id`. Diuji `test_09_ledger_period_and_company_validation`.

---

## E. Jurnal

### F-03: Jurnal Pemasukan Non-POS

- **Kapan terbentuk:** saat invoice dikonfirmasi (`action_post`); draf tidak membentuk jurnal.
- **Akun demo** (`demo/05_transactions.xml`): `TCDEMO010` Pendapatan Non-POS (Demo), `TCDEMO014` Piutang Non-POS (Demo).
- **Hasil terverifikasi dari data demo `demo_fr05_invoice_campus_du`:**
  ```
  Dr TCDEMO014 Piutang Non-POS      1.250.000
  Cr TCDEMO010 Pendapatan Non-POS           1.250.000
  ```

### F-03: Jurnal Pengeluaran (Vendor Bill)

- **Kapan terbentuk:** saat vendor bill diposting.
- **Akun demo:** `TCDEMO011` Biaya Sewa (Demo), `TCDEMO015` Utang Usaha Sewa (Demo).
- **Hasil terverifikasi dari data demo `demo_fr06_bill_rent_makmur` (Sewa Kantor Makmur Rp1.500.000):**
  ```
  Dr TCDEMO011 Biaya Sewa           1.500.000
  Cr TCDEMO015 Utang Usaha Sewa             1.500.000
  ```

---

## F. Buku Besar (FR-09): Implementasi

- **Pendekatan:** wizard kustom `terminal.coffee.ledger` di atas model native `account.move.line` (bukan laporan tersimpan).
- **Model:** `terminal.coffee.ledger`, `terminal.coffee.ledger.line` (`wizard/ledger.py`)
- **View:** form di `views/wizard_views.xml`; tombol **"Tampilkan Mutasi"**.

**Filter:**
- **Akun:** `account_id` (domain per perusahaan)
- **Periode:** `date_from` dan `date_to`
- **Outlet:** tidak ada di wizard; outlet terlihat lewat jurnal sumber yang dibuka dari baris.

**Kolom tabel mutasi** (`wizard_views.xml`): **Tanggal** (`date`), **Jurnal** (`reference`), **Keterangan** (`label`), **Debit**, **Kredit**, **Saldo Berjalan** (`balance`), plus tombol **"Jurnal Sumber"** per baris. Akun tidak tampil sebagai kolom; akun dipilih di bagian atas form.

**Logika saldo awal:**
- `opening = sum(Line.search(domain + [("date", "<", self.date_from)]).mapped("balance"))`
- Domain: `[("company_id", "=", self.company_id.id), ("account_id", "=", self.account_id.id), ("parent_state", "=", "posted")]`

**Perlakuan jurnal draf:** tidak ikut karena domain `parent_state = posted`. Diverifikasi `test_08_ledger_november_2026` (entry draf dalam periode tidak berpengaruh) dan entry setelah `date_to` tidak masuk.

**Saldo berjalan:** `balance` kumulatif per baris terurut tanggal; `closing_balance = opening + Σ(balance mutasi)`. Diverifikasi `test_08_ledger_november_2026`: opening 2.500.000, saldo berjalan 3.750.000 lalu 3.000.000, closing 3.000.000.

**Drill-down jurnal sumber:** `action_open_source` ada di model **baris** `terminal.coffee.ledger.line` (bukan wizard) memakai `move_line_id.move_id`, membuka form `account.move`. Diverifikasi `test_native.test_ledger_opening_running_balance_and_source`.

**Data demo Buku Besar:** jurnal umum `TCLDG` (`demo_fr09_journal`) dengan tiga entry terposting: `demo_fr09_move_opening` (31 Okt 2026, Dr Kas 2.500.000 / Cr Modal), `demo_fr09_move_receipt` (14 Nov 2026, Dr Kas 1.250.000 / Cr Piutang), `demo_fr09_move_payment` (20 Nov 2026, Dr Utang 750.000 / Cr Kas 750.000). Wizard akun `TCDEMO012` periode Nov 2026 menghasilkan opening 2.500.000, debit 1.250.000, kredit 750.000, closing 3.000.000 (diverifikasi di shell `odoo_demo`).

---

## G. Data Demo

**Akun demo** (`demo/00_shared.xml`, dimuat `scripts/load_demo.py`): `accounting.demo` (Accounting), `finance.demo` (Finance), `captain.du.demo`, `captain.makmur.demo` (Captain), `cost.demo` (Cost Control), `support.demo` (Kepala Business Support), `ceo.demo` (CEO), `developer.demo` (System Developer). Kata sandi diisi lewat `TC_DEMO_PASSWORD`.

**Outlet:** seed `Terminal Coffee DU` (kode **DU**) dan `Terminal Coffee Makmur` (kode **MAKMUR**) dari `data/initial_configuration.xml`. Kode "MC" dipakai record demo F-02 di `03_cash_recap.xml` dan bukan outlet seed.

**Dokumen demo F-03/F-05 (`demo/05_transactions.xml`, prefix `demo_fr05_`/`demo_fr06_`/`demo_fr09_`):**

1. **Invoice Non-POS 50 paket × Rp25.000 = Rp1.250.000** (`demo_fr05_invoice_campus_du`, terposting)
   - Langkah UI: login `accounting.demo`/`finance.demo` → menu **Keuangan > Pendapatan Non-POS** → tombol **Baru/New** → Pelanggan "Panitia Seminar Kampus", Outlet "Terminal Coffee DU", tanggal 14 November 2026 → rincian 50 × Rp25.000 akun "Pendapatan Non-POS (Demo)" (`TCDEMO010`) → **Konfirmasi/Confirm**.
   - Hasil: Dr `TCDEMO014` 1.250.000 / Cr `TCDEMO010` 1.250.000.

2. **Vendor Bill Sewa Makmur Rp1.500.000** (`demo_fr06_bill_rent_makmur`, terposting)
   - Langkah UI: login `accounting.demo` → **Keuangan > Tagihan dan Pengeluaran** → **Baru/New** → Pemasok "Kantor Sewa Makmur", Outlet "Terminal Coffee Makmur", 1 November 2026 → rincian "Sewa Kantor November 2026" Rp1.500.000 akun "Biaya Sewa (Demo)" (`TCDEMO011`) → **Konfirmasi/Confirm**.
   - Hasil: Dr `TCDEMO011` 1.500.000 / Cr `TCDEMO015` 1.500.000.

3. **Buku Besar akun Kas** (`demo_fr09_move_*`)
   - Langkah UI: login `accounting.demo` → **Keuangan > Buku Besar** → akun "Kas Buku Besar (Demo)" (`TCDEMO012`) → periode 1–30 November 2026 → tombol **Tampilkan Mutasi**.
   - Hasil: saldo awal 2.500.000; debit 1.250.000; kredit 750.000; saldo berjalan 3.750.000 lalu 3.000.000; saldo akhir 3.000.000.

File `05_transactions.xml` hanya bergantung pada outlet seed dan akunnya sendiri, bukan pada `03_cash_recap.xml` (F-02).

---

## H. Status Implementasi Tabel 1.1

### F-03: Pengelolaan Pemasukan dan Pengeluaran (FR-05 + FR-06)

| No | Operasi | Status | Bukti |
|---|---|---|---|
| 1 | Membuat customer invoice non-POS (`out_invoice`) | Selesai | `test_f03_f05.test_01_invoice_posted_by_finance_and_accounting` (oleh Finance dan Accounting) |
| 2 | Konfirmasi invoice & pembentukan jurnal seimbang | Selesai | `test_01_invoice_posted_by_finance_and_accounting` (Dr piutang 1.250.000 / Cr pendapatan 1.250.000) |
| 3 | Membuat vendor bill & jurnal biaya/utang | Selesai | `test_02_vendor_bill_posted` (Dr biaya 1.500.000 / Cr utang 1.500.000) |
| 4 | Mencegah pencatatan ganda pendapatan POS | Selesai | `test_03_invoice_with_pos_income_account_rejected` |
| 5 | Outlet wajib untuk pendapatan non-POS | Selesai | `test_04_invoice_without_outlet_rejected_on_post` |
| 6 | Validasi data wajib & nominal | Selesai | `test_05_required_data_and_totals` |
| 7 | Hak akses per peran | Selesai | `test_06_access_rights_per_role` |
| 8 | Jurnal terposting tidak dapat dihapus | Selesai | `test_07_posted_invoice_unlink` |
| 9 | Filter/telusuri menurut outlet & periode | **Belum ada tes** | Search view `account_move_invoice_search_terminal_coffee` ada di `native_views.xml`; belum diuji otomatis |

### F-05: Penyusunan Buku Besar (FR-09)

| No | Operasi | Status | Bukti |
|---|---|---|---|
| 1 | Menjalankan wizard Buku Besar | Selesai | `test_08_ledger_november_2026`, `test_09_ledger_period_and_company_validation`, `test_10_ledger_only_accounting` |
| 2 | Menampilkan mutasi per akun & periode (jurnal terposting saja) | Selesai | `test_08_ledger_november_2026` |
| 3 | Saldo awal, saldo berjalan, saldo akhir | Selesai | `test_08_ledger_november_2026` (2.500.000 → 3.750.000/3.000.000 → 3.000.000) |
| 4 | Membuka jurnal sumber dari baris mutasi | Selesai | `test_native.test_ledger_opening_running_balance_and_source` |

---

## I. Daftar Layar Tabel 1.3

| No | Nama Layar | Fungsi | Pengguna |
|---|---|---|---|
| 1 | Pendapatan Non-POS | Membuat invoice pelanggan non-POS, konfirmasi, pembentukan jurnal | Finance, Accounting |
| 2 | Tagihan dan Pengeluaran | Membuat vendor bill pengeluaran operasional | Finance, Accounting |
| 3 | Buku Besar (Terminal Coffee) | Menampilkan mutasi jurnal per akun & periode, saldo berjalan | Accounting |
| 4 | Rekap Kas Captain | Mencatat penerimaan kas harian (F-02, tim lain) | Captain |

**Layar yang dipakai bersama fitur lain:**
- **Pendapatan Non-POS** dan **Tagihan dan Pengeluaran** berbagi model `account.move` dan grup akuntansi bawaan Odoo.
- **Buku Besar** membaca `account.move.line` dan membuka `account.move` sebagai jurnal sumber.

---

*Catatan: semua klaim di atas mengacu pada kode di `custom_addons/terminal_coffee_finance` dan hasil tes `test_f03_f05` / `test_native`. Hal yang belum diuji otomatis ditandai "Belum ada tes".*
