# Карантин-замок: пари (категорія постачальника -> portal_id), визнані хибними
# за відгуками модератора MAUDAU, ЗАМОРОЖЕНІ у стані, записаному в
# mapping_quarantine.json. Будь-яка зміна такого запису БЕЗ застосування
# людського рішення через apply_mapping_decisions.py → тест падає.
# Рішення приймає тільки людина; інструмент прибирає запис із карантину.
import json
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(__file__))


def load_json(name):
    path = os.path.join(ROOT, name)
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class TestMappingQuarantine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mapping = load_json("category_mapping.json")
        cls.quarantine = load_json("mapping_quarantine.json")

    def test_quarantine_is_not_empty(self):
        # Карантин може бути порожнім лише тоді, коли всі 59+ рішень зафіксовані в mapping_decisions.json
        decisions = load_json("mapping_decisions.json")
        self.assertTrue(
            len(self.quarantine) > 0 or len(decisions) >= 59,
            "Карантин порожній без зафіксованих рішень: захист від повторної галюцинації втрачено",
        )

    def test_locked_pairs_unchanged_without_decision(self):
        violations = []
        for cat, q in sorted(self.quarantine.items()):
            entry = self.mapping.get(cat)
            locked = str(q.get("locked_portal", ""))
            if entry is None:
                violations.append(f"{cat}: запис зник із мапінгу без рішення")
                continue
            current = str(entry.get("portal_id") or "")
            if current != locked:
                violations.append(
                    f"{cat}: portal_id={current or '<порожньо>'} "
                    f"замість заблокованого {locked} (редагування без рішення людини)")
        if violations:
            self.fail("Карантинні пари змінені без застосування рішення:\n"
                      + "\n".join(violations))


if __name__ == "__main__":
    unittest.main()
