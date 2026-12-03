# Синхронізація SOURCES (генератор) <-> SUPPLIER_CONFIGS (націнки).
# Ловить нових постачальників без конфігу: calculate_prices мовчки застосував би
# націнку yavshoke (+30%), і товари пішли б за хибною ціною без жодного сигналу.
import unittest

from markup_config import SUPPLIER_CONFIGS
from maudau_xml_generator import SOURCES


class TestSourcesConfigSync(unittest.TestCase):
    def test_every_source_domain_configured(self):
        for src in SOURCES:
            self.assertIn(
                src["domain"], SUPPLIER_CONFIGS,
                f"Домен {src['domain']} ({src['id']}) відсутній у SUPPLIER_CONFIGS — "
                f"calculate_prices мовчки візьме націнку yavshoke!")

    def test_prefixes_match_config(self):
        for src in SOURCES:
            cfg = SUPPLIER_CONFIGS.get(src["domain"])
            if cfg is None:
                continue  # ловить test_every_source_domain_configured
            self.assertEqual(
                src["prefix"], cfg["id_prefix"],
                f"Префікс {src['id']}: генератор={src['prefix']}, конфіг={cfg['id_prefix']}")

    def test_markup_sanity_bounds(self):
        for domain, cfg in SUPPLIER_CONFIGS.items():
            with self.subTest(domain=domain):
                self.assertTrue(1.0 <= cfg["markup_percent"] <= 2.0,
                                f"{domain}: markup_percent={cfg['markup_percent']} поза [1.0, 2.0]")
                self.assertIn(cfg["min_price_final"], (300.0, 350.0),
                              f"{domain}: min_price_final={cfg['min_price_final']}")
                self.assertIn("min_price_raw", cfg, f"{domain}: відсутній min_price_raw")
                self.assertGreaterEqual(cfg["min_price_raw"], 0.0,
                                        f"{domain}: min_price_raw={cfg['min_price_raw']} < 0")
        self.assertEqual(SUPPLIER_CONFIGS["feed.lugi.com.ua"]["min_price_raw"], 600.0)

    def test_id_prefixes_unique_per_supplier(self):
        seen = {}
        for domain, cfg in SUPPLIER_CONFIGS.items():
            name = cfg["name"]
            prefix = cfg["id_prefix"]
            if name in seen:
                # Один домен-псевдонім (напр. websklad.biz.ua / www.websklad.biz.ua)
                # може повторювати префікс свого ж імені, але не чужий.
                self.assertEqual(seen[name], prefix,
                                 f"{domain}: префікс {prefix} не збігається з {seen[name]} для {name}")
            else:
                self.assertNotIn(
                    prefix, seen.values(),
                    f"{domain}: префікс {prefix} у {name} вже зайнятий іншим постачальником")
                seen[name] = prefix


if __name__ == "__main__":
    unittest.main()
