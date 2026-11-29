# Пін підтверджених людських рішень: категорія, яку людина перевірила і
# зафіксувала в mapping_decisions.json, більше НІКОЛИ не може бути переписана
# (навіть на "валідний" portal_id з офіційного каталогу) без нового рішення.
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


class TestMappingDecisions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mapping = load_json("category_mapping.json")
        cls.decisions = load_json("mapping_decisions.json")
        cls.catalog = load_json("maudau_portal_ids.json")

    def test_every_decision_is_pinned(self):
        violations = []
        for cat, d in sorted(self.decisions.items()):
            entry = self.mapping.get(cat)
            if entry is None:
                violations.append(f"{cat}: запису немає в мапінгу")
                continue
            agreed = d.get("portal_id")
            current = str(entry.get("portal_id") or "") or None
            if agreed is None:
                # SKIP: людина вирішила не ставити portal_id
                if current is not None:
                    violations.append(f"{cat}: рішення SKIP, а portal_id={current}")
            else:
                if current != str(agreed):
                    violations.append(f"{cat}: portal_id={current} замість погодженого {agreed}")
                if str(agreed) not in self.catalog:
                    violations.append(f"{cat}: погоджений {agreed} відсутній в офіційному каталозі")
        if violations:
            self.fail("Порушення пінів рішень:\n" + "\n".join(violations))


if __name__ == "__main__":
    unittest.main()
