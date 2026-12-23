"""Unit tests for deterministic receipt field normalization and matching functions."""

from __future__ import annotations

from decimal import Decimal
import unittest

from expense_audit_agent.extract.normalize import (
    amount_abs_error,
    amounts_match,
    currencies_match,
    dates_match,
    line_items_set_f1,
    merchants_match,
    normalize_amount,
    normalize_currency,
    normalize_date,
    normalize_item_name,
    normalize_merchant,
    normalize_quantity,
)


class TestNormalizeAmount(unittest.TestCase):
    def test_indonesian_rupiah_formats(self) -> None:
        self.assertEqual(normalize_amount("Rp 25.000"), Decimal("25000"))
        self.assertEqual(normalize_amount("Rp. 1.250.000"), Decimal("1250000"))
        self.assertEqual(normalize_amount("IDR 25,000"), Decimal("25000"))
        self.assertEqual(normalize_amount("15.000,00"), Decimal("15000.00"))
        self.assertEqual(normalize_amount("25.000,-"), Decimal("25000"))
        self.assertEqual(normalize_amount("25 000"), Decimal("25000"))
        self.assertEqual(normalize_amount("1,250,500"), Decimal("1250500"))
        self.assertEqual(normalize_amount(27500), Decimal("27500"))

    def test_decimal_and_foreign_currency_formats(self) -> None:
        self.assertEqual(normalize_amount("SGD 25.50", currency="SGD"), Decimal("25.50"))
        self.assertEqual(normalize_amount("S$ 1,234.56", currency="SGD"), Decimal("1234.56"))
        self.assertEqual(normalize_amount("USD 0.500", currency="USD"), Decimal("0.500"))
        self.assertEqual(normalize_amount("(5,000)", currency="IDR"), Decimal("-5000"))
        self.assertEqual(normalize_amount("-12.50", currency="SGD"), Decimal("-12.50"))

    def test_invalid_amounts_return_none(self) -> None:
        self.assertIsNone(normalize_amount(None))
        self.assertIsNone(normalize_amount(""))
        self.assertIsNone(normalize_amount("N/A"))
        self.assertIsNone(normalize_amount(True))

    def test_amounts_match_and_abs_error(self) -> None:
        self.assertTrue(amounts_match("Rp 25.000", "25,000.00"))
        self.assertTrue(amounts_match("1.250.000", 1250000))
        self.assertFalse(amounts_match("25,000", "26,000"))
        self.assertEqual(amount_abs_error("25.000", "27,500"), Decimal("2500"))
        self.assertIsNone(amount_abs_error("bad", "25,000"))


class TestNormalizeDate(unittest.TestCase):
    def test_iso_dmy_and_named_months(self) -> None:
        self.assertEqual(normalize_date("2026-12-01"), "2026-12-01")
        self.assertEqual(normalize_date("2026/12/01 14:35:00"), "2026-12-01")
        self.assertEqual(normalize_date("01/12/2026"), "2026-12-01")
        self.assertEqual(normalize_date("25-08-24"), "2024-08-25")
        self.assertEqual(normalize_date("15 Agu 2025"), "2025-08-15")
        self.assertEqual(normalize_date("03 Des 2026"), "2026-12-03")
        self.assertEqual(normalize_date("Dec 9, 2026"), "2026-12-09")
        self.assertEqual(normalize_date("12/25/2026"), "2026-12-25")

    def test_invalid_dates(self) -> None:
        self.assertIsNone(normalize_date("2026-02-30"))
        self.assertIsNone(normalize_date("not a date"))
        self.assertIsNone(normalize_date(None))

    def test_dates_match(self) -> None:
        self.assertTrue(dates_match("01/12/2026", "2026-12-01"))
        self.assertTrue(dates_match("15 Okt 2025", "2025-10-15"))
        self.assertFalse(dates_match("2026-12-01", "2026-12-02"))


class TestNormalizeCurrencyMerchantAndItems(unittest.TestCase):
    def test_currency_aliases(self) -> None:
        self.assertEqual(normalize_currency("Rp."), "IDR")
        self.assertEqual(normalize_currency("Rupiah"), "IDR")
        self.assertEqual(normalize_currency("S$"), "SGD")
        self.assertEqual(normalize_currency("RM"), "MYR")
        self.assertEqual(normalize_currency("฿"), "THB")
        self.assertEqual(normalize_currency("US$"), "USD")
        self.assertTrue(currencies_match("Rp", "IDR"))
        self.assertFalse(currencies_match("IDR", "SGD"))

    def test_merchant_normalization(self) -> None:
        self.assertEqual(normalize_merchant("PT. Kopi Nusantara Tbk"), "kopi nusantara")
        self.assertEqual(normalize_merchant("  KOPI-NUSANTARA! "), "kopi nusantara")
        self.assertTrue(merchants_match("PT. Kopi Nusantara Tbk", "Kopi Nusantara"))
        self.assertTrue(merchants_match("Lumen Grove Pte. Ltd.", "LUMEN GROVE"))
        self.assertFalse(merchants_match("Cafe A", "Cafe B"))

    def test_item_name_and_quantity(self) -> None:
        self.assertEqual(normalize_item_name("2x Iced Latte!"), "iced latte")
        self.assertEqual(normalize_quantity("2x"), Decimal("2"))
        self.assertEqual(normalize_quantity("x 3"), Decimal("3"))
        self.assertEqual(normalize_quantity("1.5 pcs"), Decimal("1.5"))

    def test_line_items_set_f1(self) -> None:
        pred = [
            {"name": "Iced Latte", "line_total": "25.000"},
            {"name": "Croissant", "line_total": "18,000"},
            {"name": "Extra Item", "line_total": "5,000"},
        ]
        gold = [
            {"name": "ICED LATTE", "price": "25,000"},
            {"name": "Croissant!", "price": "18.000"},
        ]
        scores = line_items_set_f1(pred, gold, currency="IDR")
        self.assertAlmostEqual(scores["recall"], 1.0)
        self.assertAlmostEqual(scores["precision"], 2 / 3, places=5)
        self.assertAlmostEqual(scores["f1"], 0.8, places=5)

    def test_line_items_set_f1_empty(self) -> None:
        self.assertEqual(line_items_set_f1([], [])["f1"], 1.0)
        self.assertEqual(line_items_set_f1([{"name": "Tea", "line_total": "10000"}], [])["f1"], 0.0)


if __name__ == "__main__":
    unittest.main()
