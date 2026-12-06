{
    "name": "Terminal Coffee Operations",
    "summary": "Odoo native untuk keuangan dan pengadaan; rekonsiliasi serta persetujuan khusus Terminal Coffee",
    "version": "17.0.4.3.0",
    "author": "IF3141 K01 G01",
    "license": "LGPL-3",
    "category": "Accounting",
    "depends": ["account", "purchase_stock", "l10n_id", "base_import", "mail", "spreadsheet_dashboard_account", "spreadsheet_dashboard_purchase_stock"],
    "application": True,
    "data": [
        "security/security.xml", "security/ir.model.access.csv", "data/sequence.xml",
        "security/pos_sync.xml", "data/pos_sync.xml",
        "data/initial_configuration.xml",
        "views/reconciliation_views.xml", "views/captain_views.xml", "views/outlet_views.xml",
        "views/native_views.xml", "views/material_views.xml", "views/closing_views.xml", "views/wizard_views.xml", "views/menus.xml",
        "views/pos_sync_views.xml", "views/historical_import_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "terminal_coffee_finance/static/src/scss/operations.scss",
            "terminal_coffee_finance/static/src/scss/dashboard_cards.scss",
            "terminal_coffee_finance/static/src/xml/reconciliation_form_status.xml",
        ],
        "spreadsheet.o_spreadsheet": ["terminal_coffee_finance/static/src/xml/dashboard_cards.xml"],
    },
    "demo": [
        "demo/00_shared.xml",
        "demo/03_cash_recap.xml",
        "demo/05_transactions.xml",
        "demo/02_reconciliation.xml",
        "demo/08_access.xml",
        "demo/04_cost_analysis.xml",
        "demo/06_monthly_report.xml",
        "demo/01_07_integration.xml",
    ],
}

