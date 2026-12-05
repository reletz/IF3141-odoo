import base64
from odoo import Command
from lxml import etree
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestNativeIntegration(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company=cls.env.company
        def account(code,kind):
            return cls.env['account.account'].create({'code':code,'name':'TC test '+code,
                'account_type':kind,'company_id':cls.company.id})
        cls.cash=account('TESTTC01','asset_cash')
        cls.bank=account('TESTTC02','asset_cash')
        cls.sales=account('TESTTC03','income')
        cls.journal=cls.env['account.journal'].create({'name':'TC Integration Test','code':'TCTST',
            'type':'general','company_id':cls.company.id})
        cls.outlet=cls.env['terminal.coffee.outlet'].create({'name':'Test Native','code':'TCTESTN'})
        cls.accountant=cls.env['res.users'].create({'name':'TC Test Accountant','login':'tc_native_test_accountant',
            'groups_id':[Command.set(cls.env.ref('terminal_coffee_finance.group_reconciliation_accounting').ids)]})
        cls.support=cls.env['res.users'].create({'name':'TC Test Support','login':'tc_native_test_support',
            'groups_id':[Command.set(cls.env.ref('terminal_coffee_finance.group_business_support').ids)]})
        cls.ceo=cls.env['res.users'].create({'name':'TC Test CEO','login':'tc_native_test_ceo',
            'groups_id':[Command.set(cls.env.ref('terminal_coffee_finance.group_ceo').ids)]})
        for key, role in [('finance','group_finance'),('cost_control','group_cost_control'),
                          ('captain','group_reconciliation_captain'),('developer','group_developer')]:
            user=cls.env['res.users'].create({'name':'TC Test '+key,'login':'tc_native_test_'+key,
                'groups_id':[Command.set(cls.env.ref('terminal_coffee_finance.'+role).ids)]})
            setattr(cls,key,user)

    def importer(self, rows='reference,date,cash,non_cash\nTEST-01,2026-11-01,300,700'):
        return self.env['terminal.coffee.pos.import'].with_user(self.accountant).create({
            'outlet_id':self.outlet.id,'journal_id':self.journal.id,'sales_account_id':self.sales.id,
            'cash_account_id':self.cash.id,'bank_account_id':self.bank.id,
            'file_data':base64.b64encode(rows.encode())})

    def test_pos_creates_balanced_native_draft_and_skips_duplicates(self):
        wizard=self.importer();wizard.action_import();wizard.action_import()
        moves=self.env['account.move'].search([('tc_pos_reference','=','TCTESTN/TEST-01')])
        self.assertEqual(len(moves),1)
        self.assertEqual(moves.state,'draft')
        self.assertEqual(sum(moves.line_ids.mapped('balance')),0)
        self.assertEqual(moves.tc_outlet_id,self.outlet)

    def test_invalid_csv_is_atomic(self):
        wizard=self.importer('reference,date,cash,non_cash\nOK,2026-11-01,300,700\nBAD,2026-11-02,-100,0')
        with self.assertRaises(UserError):wizard.action_import()
        self.assertFalse(self.env['account.move'].search([('tc_pos_reference','=','TCTESTN/OK')]))

    def test_report_uses_posted_native_lines_and_enforces_approval(self):
        self.importer().action_import()
        move=self.env['account.move'].search([('tc_pos_reference','=','TCTESTN/TEST-01')])
        move.action_post()
        report=self.env['terminal.coffee.closing'].with_user(self.accountant).with_context(default_state='approved').create({'name':'Test November',
            'date_from':'2026-11-01','date_to':'2026-11-30','outlet_id':self.outlet.id})
        self.assertEqual(report.revenue,1000)
        self.assertEqual(report.state,'draft')
        self.assertEqual(report.profit,1000)
        with self.assertRaises(AccessError):report.write({'state':'approved'})
        report.action_submit()
        with self.assertRaises(AccessError):report.with_user(self.accountant).action_approve()
        report.with_user(self.support).review_note='Checked sources'
        report.with_user(self.support).action_review()
        report.with_user(self.ceo).action_approve()
        self.assertEqual(report.approved_snapshot['revenue'],1000)
        with self.assertRaises(UserError):report.write({'name':'Changed'})
        with self.assertRaises(UserError):report.unlink()

    def test_ledger_opening_running_balance_and_source(self):
        self.importer('reference,date,cash,non_cash\nOLD,2026-10-31,100,0\nNEW,2026-11-01,300,700').action_import()
        moves=self.env['account.move'].search([('tc_outlet_id','=',self.outlet.id)])
        moves.action_post()
        ledger=self.env['terminal.coffee.ledger'].with_user(self.accountant).create({'account_id':self.cash.id,
            'date_from':'2026-11-01','date_to':'2026-11-30'})
        ledger.action_show()
        self.assertEqual(ledger.opening_balance,100)
        self.assertEqual(ledger.closing_balance,400)
        self.assertEqual(ledger.line_ids.balance,400)
        self.assertEqual(ledger.line_ids.action_open_source()['res_model'],'account.move')

    def test_user_assignment_is_actual_outlet_relation(self):
        self.accountant.tc_outlet_ids=[Command.link(self.outlet.id)]
        self.assertIn(self.accountant,self.outlet.captain_ids)
        self.assertTrue(self.accountant.has_group('account.group_account_user'))

    def test_cost_comparison_scopes_posted_sales_costs_and_periods(self):
        cost = self.env['account.account'].create({'code':'TESTTC04','name':'TC direct costs',
            'account_type':'expense_direct_cost','company_id':self.company.id})
        other = self.env['terminal.coffee.outlet'].create({'name':'Other Outlet','code':'TCOTHER'})

        def move(date, revenue, cogs, outlet=None, posted=True):
            entry = self.env['account.move'].create({'move_type':'entry','date':date,
                'journal_id':self.journal.id,'tc_outlet_id':(outlet or self.outlet).id,
                'line_ids':[
                    Command.create({'account_id':self.cash.id,'debit':revenue}),
                    Command.create({'account_id':self.sales.id,'credit':revenue}),
                    Command.create({'account_id':cost.id,'debit':cogs}),
                    Command.create({'account_id':self.cash.id,'credit':cogs}),
                ]})
            if posted:
                entry.action_post()
            return entry

        move('2026-10-31',1000,200)
        move('2026-11-30',2000,600)
        move('2026-11-30',10000,8000,outlet=other)
        move('2026-11-30',9000,8000,posted=False)
        analysis=self.env['terminal.coffee.cost.analysis'].with_user(self.accountant).create({
            'outlet_id':self.outlet.id,'date_from':'2026-11-01','date_to':'2026-11-30',
            'compare_from':'2026-10-01','compare_to':'2026-10-31'})
        self.assertEqual((analysis.revenue,analysis.cogs,analysis.ratio),(2000,600,30))
        self.assertEqual((analysis.previous_revenue,analysis.previous_cogs,analysis.previous_ratio),(1000,200,20))
        self.assertEqual((analysis.revenue_change,analysis.cogs_change,analysis.ratio_change),(1000,400,10))
        self.assertIn(('tc_outlet_id','=',self.outlet.id),analysis.action_consumption()['domain'])
        self.assertEqual(analysis.action_consumption()['context']['default_tc_material_purpose'],'consumption')

    def test_purchase_outlet_propagates_to_native_receipt_and_bill(self):
        vendor=self.env['res.partner'].create({'name':'TC supplier'})
        order=self.env['purchase.order'].create({'partner_id':vendor.id,'tc_outlet_id':self.outlet.id})
        self.assertEqual(order._prepare_invoice()['tc_outlet_id'],self.outlet.id)
        self.assertEqual(order._prepare_picking()['tc_outlet_id'],self.outlet.id)

    def test_cash_report_excludes_transfer_between_cash_and_bank(self):
        self.importer().action_import()
        self.env['account.move'].search([('tc_pos_reference','=','TCTESTN/TEST-01')]).action_post()
        transfer=self.env['account.move'].create({'move_type':'entry','date':'2026-11-02',
            'journal_id':self.journal.id,'tc_outlet_id':self.outlet.id,'line_ids':[
                Command.create({'account_id':self.bank.id,'debit':100}),
                Command.create({'account_id':self.cash.id,'credit':100})]})
        transfer.action_post()
        report=self.env['terminal.coffee.closing'].create({'date_from':'2026-11-01',
            'date_to':'2026-11-30','outlet_id':self.outlet.id})
        self.assertEqual((report.cash_in,report.cash_out,report.cash_change,report.closing_cash),(1000,0,1000,1000))

    def test_report_stages_follow_business_order(self):
        self.env['terminal.coffee.closing'].create({'date_from':'2026-11-01',
            'date_to':'2026-11-30','outlet_id':self.outlet.id})
        groups=self.env['terminal.coffee.closing'].read_group([],['state'],['state'])
        self.assertEqual([group['state'] for group in groups],['draft','review','revision','ceo','approved'])

    def test_business_navigation_matches_each_roles_tasks(self):
        def menus(user):
            return self.env['ir.ui.menu'].with_user(user)._visible_menu_ids()
        def check(user,allowed,hidden):
            visible=menus(user)
            for name in allowed:
                self.assertIn(self.env.ref('terminal_coffee_finance.'+name).id,visible,(user.name,name))
            for name in hidden:
                self.assertNotIn(self.env.ref('terminal_coffee_finance.'+name).id,visible,(user.name,name))
        check(self.captain,['menu_captain'],['menu_reconciliation','menu_procurement','menu_financial','menu_closing','menu_configuration'])
        check(self.finance,['menu_invoices_native','menu_bills_native'],['menu_daily','menu_procurement','menu_ledger','menu_closing','menu_configuration'])
        check(self.cost_control,['menu_purchase_native','menu_distribution','menu_consumption','menu_cost_analysis'],
            ['menu_invoices_native','menu_ledger','menu_closing','menu_configuration'])
        check(self.accountant,['menu_reconciliation','menu_pos_journals','menu_ledger','menu_closing','menu_outlet','menu_historical_import'],
            ['menu_purchase_native','menu_consumption','menu_users_native'])
        check(self.ceo,['menu_closing'],['menu_daily','menu_procurement','menu_financial','menu_configuration'])
        check(self.support,['menu_closing'],['menu_daily','menu_procurement','menu_financial','menu_configuration'])
        check(self.developer,['menu_pos_journals','menu_historical_import','menu_entries_native','menu_items_native'],
            ['menu_captain','menu_reconciliation','menu_procurement','menu_invoices_native','menu_bills_native','menu_ledger','menu_closing','menu_users_native'])
        administrator=self.env['res.users'].create({'name':'TC Functional Administrator','login':'tc_functional_administrator',
            'groups_id':[Command.set((self.env.ref('terminal_coffee_finance.group_reconciliation_accounting')|
                self.env.ref('base.group_system')).ids)]})
        check(administrator,['menu_users_native','menu_business_roles'],[])

    def test_cost_source_buttons_follow_operational_app_access(self):
        view=self.env.ref('terminal_coffee_finance.cost_analysis_form')
        def buttons(user):
            arch=self.env['terminal.coffee.cost.analysis'].with_user(user).get_view(view.id,'form')['arch']
            return {button.get('name') for button in etree.fromstring(arch).iter('button')}
        self.assertEqual(buttons(self.accountant),{'action_journal_items'})
        self.assertEqual(buttons(self.cost_control),{'action_verify','action_reset_draft','action_purchases','action_distribution','action_consumption','action_journal_items'})

    def test_source_periods_use_local_calendar_boundaries(self):
        vendor=self.env['res.partner'].create({'name':'TC period supplier'})
        inside=self.env['purchase.order'].create({'partner_id':vendor.id,'tc_outlet_id':self.outlet.id,
            'date_order':'2026-10-31 18:00:00'})
        outside=self.env['purchase.order'].create({'partner_id':vendor.id,'tc_outlet_id':self.outlet.id,
            'date_order':'2026-11-30 18:00:00'})
        analysis=self.env['terminal.coffee.cost.analysis'].with_user(self.cost_control).with_context(tz='Asia/Jakarta').create({
            'outlet_id':self.outlet.id,'date_from':'2026-11-01','date_to':'2026-11-30',
            'compare_from':'2026-10-01','compare_to':'2026-10-31'})
        orders=self.env['purchase.order'].with_user(self.cost_control).search(analysis.action_purchases()['domain'])
        self.assertIn(inside,orders)
        self.assertNotIn(outside,orders)

    def test_material_operations_require_an_outlet(self):
        picking_type=self.env['stock.picking.type'].with_context(active_test=False).search([
            ('company_id','=',self.company.id),('code','=','internal')],limit=1)
        source=self.env['stock.location'].search([('company_id','=',self.company.id),('usage','=','internal')],limit=1)
        destination=self.env['stock.location'].create({'name':'TC test consumption','usage':'inventory','company_id':self.company.id})
        values={'picking_type_id':picking_type.id,'location_id':source.id,'location_dest_id':destination.id,
            'tc_material_purpose':'consumption'}
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env['stock.picking'].with_user(self.cost_control).create(values)
        picking=self.env['stock.picking'].with_user(self.cost_control).create(dict(values,tc_outlet_id=self.outlet.id))
        self.assertEqual(picking.tc_outlet_id,self.outlet)
