import os
import sys
import tempfile
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND_DIR = os.path.join(PROJECT_ROOT, "backend")
sys.path.insert(0, BACKEND_DIR)

import database
from data_model import DailyPriceSnapshot, DataMerger, UnifiedPriceEntry


class PriceMergerTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_db_path = database.DB_PATH
        database.DB_PATH = os.path.join(self.temp_dir.name, "test.db")
        database.init_db()

    def tearDown(self):
        database.DB_PATH = self.original_db_path
        self.temp_dir.cleanup()

    def _insert_price(self, date, sku, source, unit_price):
        database.insert_price({
            "date": date,
            "sku": sku,
            "standard": "FB",
            "featherType": "WD",
            "specification": 90,
            "unitPrice": unit_price,
            "source": source,
        })

    def test_missing_source_uses_previous_day_price(self):
        sku = "FB-WD-90"
        self._insert_price("2026-05-24", sku, "cn_down", 600)
        self._insert_price("2026-05-24", sku, "cfd", 610)
        self._insert_price("2026-05-24", sku, "downmall", 590)

        cn_snapshot = DailyPriceSnapshot(date="2026-05-25", sources=["cn_down"])
        cn_snapshot.entries[sku] = UnifiedPriceEntry(
            sku=sku,
            standard="FB",
            feather_type="WD",
            specification=90,
            unit_price=606,
            date="2026-05-25",
            source="cn_down",
        )

        merged = DataMerger.merge([cn_snapshot])
        entry = merged.entries[sku]

        self.assertEqual(entry.source_count, 3)
        self.assertEqual(entry.source_prices["downmall"].unit_price, 590)
        self.assertTrue(entry.source_prices["downmall"].is_fallback)
        self.assertEqual(entry.our_price, 602.0)
        self.assertIn("with_fallback", entry.algorithm)

    def test_daily_outlier_is_excluded_from_weighted_price(self):
        sku = "FB-WD-90"
        self._insert_price("2026-05-24", sku, "cn_down", 600)
        self._insert_price("2026-05-24", sku, "cfd", 610)

        cn_snapshot = DailyPriceSnapshot(date="2026-05-25", sources=["cn_down"])
        cn_snapshot.entries[sku] = UnifiedPriceEntry(
            sku=sku,
            standard="FB",
            feather_type="WD",
            specification=90,
            unit_price=600,
            date="2026-05-25",
            source="cn_down",
        )
        cfd_snapshot = DailyPriceSnapshot(date="2026-05-25", sources=["cfd"])
        cfd_snapshot.entries[sku] = UnifiedPriceEntry(
            sku=sku,
            standard="FB",
            feather_type="WD",
            specification=90,
            unit_price=700,
            date="2026-05-25",
            source="cfd",
        )

        merged = DataMerger.merge([cn_snapshot, cfd_snapshot])
        entry = merged.entries[sku]

        self.assertEqual(entry.our_price, 600)
        self.assertEqual(entry.source_count, 1)
        self.assertTrue(entry.source_prices["cfd"].is_outlier)
        self.assertIn("outlier_excluded", entry.algorithm)


if __name__ == "__main__":
    unittest.main()
