"""Run with: python3 -m unittest discover -s scripts/tests -v"""

import importlib.util
import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[2]


def load_source(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


mock_pos = load_source("mock_pos", ROOT / "scripts/mock_pos.py")
provider = load_source("pos_provider", ROOT / "custom_addons/terminal_coffee_finance/services/pos_provider.py")


class TestMockPOS(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.dataset = Path(cls.directory.name) / "sales.json"
        cls.server = mock_pos.create_server("127.0.0.1", 0, cls.dataset)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = "http://127.0.0.1:%s" % cls.server.server_port

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.directory.cleanup()

    def setUp(self):
        self.dataset.write_text((ROOT / "docs/demo-data/f01_pos.json").read_text())

    def test_real_http_adapter_and_acceptance_totals(self):
        rows = provider.fetch_transactions(self.url, "2026-12-01", "2026-12-02")
        self.assertEqual(len(rows), 14)
        normalized = [provider.normalize_transaction(row) for row in rows]
        du = [row for row in normalized if row["outlet_code"] == "DU" and row["date"] == "2026-12-01"]
        self.assertEqual(sum(row["amount"] for row in du if row["payment_method"] == "cash"), 2000000)
        self.assertEqual(sum(row["amount"] for row in du if row["payment_method"] != "cash"), 3000000)
        self.assertEqual(len({row["external_id"] for row in normalized}), 14)

    def test_date_filtering_and_late_source_reload(self):
        self.assertEqual(len(provider.fetch_transactions(self.url, "2026-12-02", "2026-12-02")), 2)
        self.dataset.write_text('{"transactions": []}')
        self.assertEqual(provider.fetch_transactions(self.url, "2026-12-01", "2026-12-02"), [])

    def test_health_and_invalid_requests(self):
        with urlopen(self.url + "/health") as response:
            self.assertEqual(json.load(response)["status"], "ok")
        for path, status in (("/transactions", 400), ("/unknown", 404),
                             ("/transactions?date_from=2026-12-02&date_to=2026-12-01", 400)):
            with self.assertRaises(HTTPError) as error:
                urlopen(self.url + path)
            self.assertEqual(error.exception.code, status)

    def test_invalid_amount_dates_identifiers_methods(self):
        row = json.loads(self.dataset.read_text())["transactions"][0]
        for key, values in {"amount": (None, True, "NaN", "Infinity", -1, 0, "1.001", 10**13),
                            "date": ("2026-02-30", "2026-12-01T00:00:00Z", None),
                            "transaction_id": ("", "x" * 101, None),
                            "payment_method": ("crypto", [], None)}.items():
            for value in values:
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    provider.normalize_transaction(dict(row, **{key: value}))
        for invalid in ({}, None, [], "invalid"):
            with self.assertRaises(ValueError):
                provider.normalize_transaction(invalid)

    def test_api_failure_is_not_an_empty_success(self):
        self.dataset.write_text("not json")
        with self.assertRaises(provider.requests.HTTPError):
            provider.fetch_transactions(self.url, "2026-12-01", "2026-12-02")


if __name__ == "__main__":
    unittest.main()
