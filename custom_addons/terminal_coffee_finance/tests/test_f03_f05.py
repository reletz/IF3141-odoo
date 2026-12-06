from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestF03F05(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company

        def account(code, kind, name=None, reconcile=False):
            return cls.env['account.account'].create({
                'code': code,
                'name': name or ('TC test ' + code),
                'account_type': kind,
                'company_id': cls.company.id,
                'reconcile': reconcile,
            })

        cls.account_receivable = account('TCT0301', 'asset_receivable', 'Piutang Test', reconcile=True)
        cls.account_income = account('TCT0302', 'income', 'Pendapatan Test')
        cls.account_income_pos = account('TCT0303', 'income', 'Pendapatan POS Test')
        cls.account_expense = account('TCT0304', 'expense', 'Biaya Test')
        cls.account_payable = account('TCT0305', 'liability_payable', 'Utang Test', reconcile=True)
        cls.account_cash = account('TCT0306', 'asset_cash', 'Kas Test')
        cls.account_equity = account('TCT0307', 'equity', 'Modal Test')

        cls.journal = cls.env['account.journal'].create({
            'name': 'TC F03F05 Test', 'code': 'TCF35', 'type': 'general',
            'company_id': cls.company.id,
        })

        cls.outlet = cls.env['terminal.coffee.outlet'].create({
            'name': 'Test Outlet F03', 'code': 'TCF03',
        })
        cls.outlet_pos = cls.env['terminal.coffee.outlet'].create({
            'name': 'Test Outlet POS', 'code': 'TCF03P',
        })
        cls.outlet_pos.pos_income_account_id = cls.account_income_pos

        cls.partner_customer = cls.env['res.partner'].create({
            'name': 'Panitia Seminar Kampus (Test)',
            'property_account_receivable_id': cls.account_receivable.id,
        })
        cls.partner_vendor = cls.env['res.partner'].create({
            'name': 'Kantor Sewa Makmur (Test)',
            'property_account_payable_id': cls.account_payable.id,
        })

        def user(login, group_xmlid):
            return cls.env['res.users'].create({
                'name': login,
                'login': login,
                'groups_id': [Command.set(cls.env.ref(group_xmlid).ids)],
            })

        cls.captain = user('tc_f35_captain', 'terminal_coffee_finance.group_reconciliation_captain')
        cls.accounting = user('tc_f35_accounting', 'terminal_coffee_finance.group_reconciliation_accounting')
        cls.finance = user('tc_f35_finance', 'terminal_coffee_finance.group_finance')
        cls.cost_control = user('tc_f35_cost', 'terminal_coffee_finance.group_cost_control')
        cls.support = user('tc_f35_support', 'terminal_coffee_finance.group_business_support')
        cls.ceo = user('tc_f35_ceo', 'terminal_coffee_finance.group_ceo')
        cls.developer = user('tc_f35_developer', 'terminal_coffee_finance.group_developer')

    # ------------------------------------------------------------------ helpers
    def _invoice_vals(self, **kwargs):
        vals = {
            'move_type': 'out_invoice',
            'partner_id': self.partner_customer.id,
            'tc_outlet_id': self.outlet.id,
            'invoice_line_ids': [Command.create({
                'name': 'Paket Coffee Break',
                'account_id': self.account_income.id,
                'quantity': 50,
                'price_unit': 25000,
                'tax_ids': [Command.clear()],
            })],
        }
        vals.update(kwargs)
        return vals

    def _bill_vals(self, **kwargs):
        vals = {
            'move_type': 'in_invoice',
            'partner_id': self.partner_vendor.id,
            'tc_outlet_id': self.outlet.id,
            'invoice_date': '2026-11-01',
            'invoice_line_ids': [Command.create({
                'name': 'Sewa Kantor November 2026',
                'account_id': self.account_expense.id,
                'quantity': 1,
                'price_unit': 1500000,
                'tax_ids': [Command.clear()],
            })],
        }
        vals.update(kwargs)
        return vals

    def _entry(self, date, lines, posted=True):
        move = self.env['account.move'].with_user(self.accounting).create({
            'move_type': 'entry',
            'date': date,
            'journal_id': self.journal.id,
            'line_ids': [Command.create(line) for line in lines],
        })
        if posted:
            move.with_user(self.accounting).action_post()
        return move

    # ---------------------------------------------- 1. invoice 50 x 25.000
    def test_01_invoice_posted_by_finance_and_accounting(self):
        for user in (self.finance, self.accounting):
            invoice = self.env['account.move'].with_user(user).create(self._invoice_vals())
            invoice.with_user(user).action_post()
            self.assertEqual(invoice.state, 'posted')
            self.assertEqual(invoice.amount_total, 1250000)
            lines = invoice.line_ids.filtered(lambda line: line.parent_state == 'posted')
            receivable = lines.filtered(lambda line: line.account_id == self.account_receivable)
            income = lines.filtered(lambda line: line.account_id == self.account_income)
            self.assertEqual(receivable.debit, 1250000)
            self.assertEqual(income.credit, 1250000)
            self.assertAlmostEqual(sum(lines.mapped('balance')), 0, places=2)

    # ---------------------------------------------- 2. vendor bill 1.500.000
    def test_02_vendor_bill_posted(self):
        bill = self.env['account.move'].with_user(self.accounting).create(self._bill_vals())
        bill.with_user(self.accounting).action_post()
        self.assertEqual(bill.state, 'posted')
        expense = bill.line_ids.filtered(lambda line: line.account_id == self.account_expense)
        payable = bill.line_ids.filtered(lambda line: line.account_id == self.account_payable)
        self.assertEqual(expense.debit, 1500000)
        self.assertEqual(payable.credit, 1500000)

    # ---------------------------------------------- 3. akun pendapatan POS ditolak
    def test_03_invoice_with_pos_income_account_rejected(self):
        with self.assertRaises(ValidationError) as ctx:
            self.env['account.move'].with_user(self.accounting).create(self._invoice_vals(
                tc_outlet_id=self.outlet_pos.id,
                invoice_line_ids=[Command.create({
                    'name': 'Penjualan POS palsu',
                    'account_id': self.account_income_pos.id,
                    'quantity': 1,
                    'price_unit': 1000,
                    'tax_ids': [Command.clear()],
                })],
            ))
        self.assertIn('akun pendapatan POS', str(ctx.exception))

    # ---------------------------------------------- 4. outlet wajib saat posting
    def test_04_documents_without_outlet_rejected_on_post(self):
        moves = self.env['account.move'].with_user(self.accounting)
        cases = (
            (self._invoice_vals, 'Outlet wajib diisi untuk pendapatan non-POS.'),
            (self._bill_vals, 'Outlet wajib diisi untuk tagihan pemasok.'),
        )
        for build_vals, message in cases:
            with self.subTest(move_type=build_vals()['move_type']):
                move = moves.create(build_vals(tc_outlet_id=False))
                with self.assertRaisesRegex(ValidationError, message):
                    move.action_post()
                self.assertEqual(move.state, 'draft')
                move.tc_outlet_id = self.outlet
                move.action_post()
                self.assertEqual(move.state, 'posted')

    # ---------------------------------------------- 5. data wajib & total
    def test_05_required_data_and_totals(self):
        # Tanpa pelanggan: pesan asli Odoo tentang Customer
        no_partner = self.env['account.move'].with_user(self.accounting).create(
            self._invoice_vals(partner_id=False))
        with self.assertRaises(UserError) as ctx:
            no_partner.with_user(self.accounting).action_post()
        self.assertIn('Customer', str(ctx.exception))

        # Total 0 pada invoice
        zero_invoice = self.env['account.move'].with_user(self.accounting).create(self._invoice_vals(
            invoice_line_ids=[Command.create({
                'name': 'Nol', 'account_id': self.account_income.id,
                'quantity': 1, 'price_unit': 0, 'tax_ids': [Command.clear()]})]))
        with self.assertRaises(ValidationError) as ctx:
            zero_invoice.with_user(self.accounting).action_post()
        self.assertIn('Nilai harus lebih besar dari nol.', str(ctx.exception))

        # Total 0 pada vendor bill
        zero_bill = self.env['account.move'].with_user(self.accounting).create(self._bill_vals(
            invoice_line_ids=[Command.create({
                'name': 'Nol', 'account_id': self.account_expense.id,
                'quantity': 1, 'price_unit': 0, 'tax_ids': [Command.clear()]})]))
        with self.assertRaises(ValidationError) as ctx:
            zero_bill.with_user(self.accounting).action_post()
        self.assertIn('Nilai harus lebih besar dari nol.', str(ctx.exception))

        # Total negatif: UserError asli Odoo (saran credit note)
        negative = self.env['account.move'].with_user(self.accounting).create(self._invoice_vals(
            invoice_line_ids=[Command.create({
                'name': 'Negatif', 'account_id': self.account_income.id,
                'quantity': 1, 'price_unit': -100, 'tax_ids': [Command.clear()]})]))
        with self.assertRaises(UserError):
            negative.with_user(self.accounting).action_post()

    # ---------------------------------------------- 6. hak akses per peran
    def test_06_access_rights_per_role(self):
        # Captain, Business Support, CEO: tidak boleh membuat invoice maupun bill
        for user in (self.captain, self.support, self.ceo):
            with self.assertRaises(AccessError):
                self.env['account.move'].with_user(user).create(self._invoice_vals())
            with self.assertRaises(AccessError):
                self.env['account.move'].with_user(user).create(self._bill_vals())

        # Cost Control: tidak boleh membuat out_invoice
        with self.assertRaises(AccessError):
            self.env['account.move'].with_user(self.cost_control).create(self._invoice_vals())

        # Cost Control: boleh membuat draf in_invoice, tetapi tidak boleh posting
        bill_cc = self.env['account.move'].with_user(self.cost_control).create(self._bill_vals())
        self.assertEqual(bill_cc.state, 'draft')
        with self.assertRaises(AccessError):
            bill_cc.with_user(self.cost_control).action_post()

        # Finance, Accounting, Developer: boleh membuat dan memposting invoice dan bill
        for user in (self.finance, self.accounting, self.developer):
            invoice = self.env['account.move'].with_user(user).create(self._invoice_vals())
            invoice.with_user(user).action_post()
            self.assertEqual(invoice.state, 'posted')
            bill = self.env['account.move'].with_user(user).create(self._bill_vals())
            bill.with_user(user).action_post()
            self.assertEqual(bill.state, 'posted')

    # ---------------------------------------------- 7. unlink jurnal terposting
    def test_07_posted_invoice_unlink(self):
        invoice = self.env['account.move'].with_user(self.accounting).create(self._invoice_vals())
        invoice.with_user(self.accounting).action_post()

        for user in (self.accounting, self.finance):
            with self.assertRaises(UserError):
                invoice.with_user(user).unlink()

        for user in (self.captain, self.cost_control):
            with self.assertRaises(AccessError):
                invoice.with_user(user).unlink()

        # Draf boleh dihapus Accounting
        draft = self.env['account.move'].with_user(self.accounting).create(self._invoice_vals())
        draft.with_user(self.accounting).unlink()
        self.assertFalse(draft.exists())

    # ---------------------------------------------- 8. Buku Besar Kas Nov 2026
    def test_08_ledger_november_2026(self):
        self._entry('2026-10-31', [
            {'name': 'Saldo awal kas', 'account_id': self.account_cash.id, 'debit': 2500000},
            {'name': 'Modal awal', 'account_id': self.account_equity.id, 'credit': 2500000},
        ])
        self._entry('2026-11-14', [
            {'name': 'Penerimaan pembayaran', 'account_id': self.account_cash.id, 'debit': 1250000},
            {'name': 'Pelunasan piutang', 'account_id': self.account_receivable.id, 'credit': 1250000},
        ])
        self._entry('2026-11-20', [
            {'name': 'Pembayaran utang', 'account_id': self.account_payable.id, 'debit': 750000},
            {'name': 'Kas keluar', 'account_id': self.account_cash.id, 'credit': 750000},
        ])
        # Draf di dalam periode: tidak boleh berpengaruh
        self._entry('2026-11-25', [
            {'name': 'Draf tidak terposting', 'account_id': self.account_cash.id, 'debit': 999000},
            {'name': 'Draf lawan', 'account_id': self.account_equity.id, 'credit': 999000},
        ], posted=False)
        # Setelah periode: tidak boleh masuk
        self._entry('2026-12-01', [
            {'name': 'Desember', 'account_id': self.account_cash.id, 'debit': 111000},
            {'name': 'Desember lawan', 'account_id': self.account_equity.id, 'credit': 111000},
        ])

        ledger = self.env['terminal.coffee.ledger'].with_user(self.accounting).create({
            'account_id': self.account_cash.id,
            'date_from': '2026-11-01',
            'date_to': '2026-11-30',
        })
        ledger.action_show()
        self.assertEqual(ledger.opening_balance, 2500000)
        self.assertEqual(sum(ledger.line_ids.mapped('debit')), 1250000)
        self.assertEqual(sum(ledger.line_ids.mapped('credit')), 750000)
        self.assertEqual(ledger.closing_balance, 3000000)
        self.assertEqual(ledger.line_ids.mapped('balance'), [3750000, 3000000])

    # ---------------------------------------------- 9. validasi periode & company
    def test_09_ledger_period_and_company_validation(self):
        ledger = self.env['terminal.coffee.ledger'].with_user(self.accounting).create({
            'account_id': self.account_cash.id,
            'date_from': '2026-12-01',
            'date_to': '2026-11-01',
        })
        with self.assertRaises(UserError) as ctx:
            ledger.action_show()
        self.assertIn('Periksa periode dan perusahaan akun.', str(ctx.exception))

        other_company = self.env['res.company'].create({'name': 'Perusahaan Lain Test'})
        other_account = self.env['account.account'].create({
            'code': 'TCT0399',
            'name': 'Akun Perusahaan Lain',
            'account_type': 'asset_cash',
            'company_id': other_company.id,
        })
        ledger_other = self.env['terminal.coffee.ledger'].with_user(self.accounting).create({
            'account_id': other_account.id,
            'date_from': '2026-11-01',
            'date_to': '2026-11-30',
        })
        with self.assertRaises(UserError) as ctx:
            ledger_other.action_show()
        self.assertIn('Periksa periode dan perusahaan akun.', str(ctx.exception))

    # ---------------------------------------------- 10. hanya Accounting
    def test_10_ledger_only_accounting(self):
        for user in (self.finance, self.captain, self.cost_control,
                     self.support, self.ceo, self.developer):
            with self.assertRaises(AccessError):
                self.env['terminal.coffee.ledger'].with_user(user).create({
                    'account_id': self.account_cash.id,
                    'date_from': '2026-11-01',
                    'date_to': '2026-11-30',
                })
        ledger = self.env['terminal.coffee.ledger'].with_user(self.accounting).create({
            'account_id': self.account_cash.id,
            'date_from': '2026-11-01',
            'date_to': '2026-11-30',
        })
        self.assertTrue(ledger)
