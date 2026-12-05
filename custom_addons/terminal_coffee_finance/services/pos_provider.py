"""External POS boundary. No Odoo models or accounting operations belong here."""

import json
import re
from datetime import date
from decimal import Decimal, InvalidOperation

import requests


MAX_BYTES = 2_000_000
MAX_TRANSACTIONS = 10_000
PAYMENT_METHODS = {"cash", "non_cash", "qris", "card", "transfer"}


def fetch_transactions(base_url, date_from, date_to):
    """The mock contract returns the complete requested period, never a partial page."""
    with requests.get(
        base_url.rstrip("/") + "/transactions",
        params={"date_from": str(date_from), "date_to": str(date_to)},
        timeout=(3, 15), stream=True,
    ) as response:
        response.raise_for_status()
        payload = bytearray()
        for chunk in response.iter_content(65536):
            payload.extend(chunk)
            if len(payload) > MAX_BYTES:
                raise ValueError("Respons POS melebihi 2 MB; persempit periode sumber.")
        document = json.loads(payload)
    rows = document.get("transactions") if isinstance(document, dict) else None
    if not isinstance(rows, list) or len(rows) > MAX_TRANSACTIONS:
        raise ValueError("Respons harus memuat transactions lengkap (maksimal 10000 transaksi).")
    # Providers with pagination must implement it here before returning any data.
    if document.get("next") or document.get("has_more"):
        raise ValueError("Respons POS belum lengkap; pagination harus ditangani adapter.")
    return rows


def normalize_transaction(row):
    """Convert the provider's record to the small, stable internal sales contract."""
    if not isinstance(row, dict):
        raise ValueError("Transaksi harus berupa objek JSON.")
    identifier = row.get("transaction_id")
    outlet = row.get("outlet_code")
    if not isinstance(identifier, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,100}", identifier):
        raise ValueError("transaction_id wajib diisi, maksimal 100 karakter (huruf, angka, _ . : -).")
    if not isinstance(outlet, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,50}", outlet):
        raise ValueError("outlet_code wajib diisi dengan kode outlet yang valid.")
    value_date = row.get("date")
    if not isinstance(value_date, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value_date):
        raise ValueError("date harus berformat YYYY-MM-DD (tanggal bisnis outlet).")
    date.fromisoformat(value_date)
    method = row.get("payment_method")
    if not isinstance(method, str) or method not in PAYMENT_METHODS:
        raise ValueError("payment_method harus cash, non_cash, qris, card, atau transfer.")
    try:
        if isinstance(row.get("amount"), bool):
            raise ValueError("amount bukan boolean.")
        amount = Decimal(str(row.get("amount")))
        if not amount.is_finite() or amount <= 0 or amount > Decimal("1000000000000"):
            raise ValueError("amount harus positif, terbatas, dan maksimal 1 triliun.")
        if amount != amount.quantize(Decimal("0.01")):
            raise ValueError("amount maksimal dua angka desimal.")
    except InvalidOperation as exc:
        raise ValueError("amount harus berupa angka yang valid.") from exc
    return {"external_id": identifier, "outlet_code": outlet, "date": value_date,
            "amount": float(amount), "payment_method": method}
