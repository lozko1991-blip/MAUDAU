# Цілісність category_mapping.json: анти-галюцинаційний каркас для роботи з мапінгом.
# Кожен інваріант стосується ВСІХ записів словника, а не вибірки.
import json
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(__file__))


def load_json(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return json.load(f)


class TestMappingIntegrity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mapping = load_json("category_mapping.json")
        cls.catalog = load_json("maudau_portal_ids.json")
        cls.decisions = load_json("mapping_decisions.json")

    def test_schema_every_entry(self):
        for key, val in self.mapping.items():
            with self.subTest(key=key):
                self.assertIsInstance(val, dict)
                self.assertTrue(str(val.get("name_ua") or "").strip(),
                                f"{key}: name_ua порожній")
                # portal_id: цифровий рядок, або відсутній — але тоді ОБОВ'ЯЗКОВО
                # зафіксоване рішення SKIP у mapping_decisions.json.
                pid_raw = val.get("portal_id")
                if pid_raw is None:
                    d = self.decisions.get(key)
                    self.assertTrue(d is not None and d.get("portal_id") is None,
                                    f"{key}: portal_id відсутній без рішення SKIP")
                else:
                    self.assertTrue(str(pid_raw).strip().isdigit(),
                                    f"{key}: portal_id={pid_raw!r} має бути цифровим")
                parent = val.get("parentId")
                if parent is not None:
                    parent = str(parent).strip()
                    self.assertTrue(parent in self.mapping or f"_{parent}" in self.mapping,
                                    f"{key}: parentId={parent} не існує в мапінгу")

    def test_portal_id_in_official_catalog(self):
        # Ключовий захист від галюцинацій: вигаданий portal_id не пройде,
        # навіть якщо він "схожий на правильний". Каталог згенеровано з
        # офіційного xlsx через build_portal_catalog.py.
        unknown = {}
        for key, val in self.mapping.items():
            pid = str(val.get("portal_id") or "").strip()
            if not pid:
                continue  # відсутній portal_id = рішення SKIP (перевіряється в decisions)
            if pid not in self.catalog:
                unknown.setdefault(pid, []).append(key)
        if unknown:
            sample = "; ".join(f"portal_id={pid} -> {keys[:3]}"
                               for pid, keys in sorted(unknown.items())[:15])
            self.fail(f"portal_id поза офіційним каталогом MAUDAU ({len(unknown)} шт): {sample}")

    def test_raw_dual_key_matches_a_twin(self):
        # Raw-ключ (без префікса) — dual key якогось одного постачальника,
        # але суфікси ID між постачальниками навмисно колідують
        # (1000_70 = opt-drop "X" і 7777_70 = posudograd "Чарки" при однаковому "70").
        # Тому інваріація: portal_id raw-ключа має збігатися ХОЧА Б З ОДНИМ
        # своїм префікс-двійником (той, що належить «його» постачальнику).
        # Порушення = raw-ключ або виправлений не з twin'ом, або взагалі осиротілий.
        prefixed_keys = [k for k in self.mapping if "_" in k]
        violations = []
        for key, val in self.mapping.items():
            if "_" in key:
                continue
            twins = [pk for pk in prefixed_keys if pk.split("_", 1)[1] == key]
            if not twins:
                violations.append(f"{key}: взагалі немає префікс-двійника")
                continue
            portals = {str(self.mapping[pk].get("portal_id")) for pk in twins}
            if str(val.get("portal_id")) not in portals:
                violations.append(
                    f"{key}={val.get('portal_id')} не збігається ні з одним з "
                    f"{[(pk, self.mapping[pk].get('portal_id')) for pk in twins[:4]]}")
        if violations:
            self.fail(f"Raw-ключи порушили dual-key парність ({len(violations)} шт):\n"
                      + "\n".join(violations[:25]))


if __name__ == "__main__":
    unittest.main()
