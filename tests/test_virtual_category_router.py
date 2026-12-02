import unittest
from virtual_category_router import resolve_virtual_category


class TestVirtualCategoryRouter(unittest.TestCase):
    def test_lugi_composite_splits(self):
        cats = {
            "3333_13": ("Тримери", "3333_10"),
            "3333_96": ("Вакууматори", "3333_79"),
            "3333_273": ("Килимки", "3333_265"),
            "3333_302": ("Кухонні рушники", "3333_265"),
        }
        # Hair clipper inside Lugi Trimmers -> virtual 3333_13_v1
        cid1 = resolve_virtual_category("3333_13", "Машинка для стрижки VGR професійна V-671", cats)
        self.assertEqual(cid1, "3333_13_v1")
        self.assertIn("3333_13_v1", cats)
        self.assertEqual(cats["3333_13_v1"][1], "3333_13")

        # Vacuum sealer bags inside Vacuum sealers -> virtual 3333_96_v1
        cid2 = resolve_virtual_category("3333_96", "Пакети для вакууматора 19x15 см 100 шт", cats)
        self.assertEqual(cid2, "3333_96_v1")

        # Doormat inside Lugi Mats -> virtual 3333_273_v1
        cid3 = resolve_virtual_category("3333_273", "Килимок придверний діатомітовий", cats)
        self.assertEqual(cid3, "3333_273_v1")

        # Apron inside Lugi Kitchen towels -> virtual 3333_302_v1
        cid4 = resolve_virtual_category("3333_302", "Фартух кухонний з поліестеру 68*75 см", cats)
        self.assertEqual(cid4, "3333_302_v1")

    def test_rejection_splits_and_exclusions(self):
        cats = {
            "321_11939": ("Органайзеры для хранения", None),
            "1000_13": ("Телевізори", None),
            "321_41581": ("Брелоки", None),
        }
        # Jewelry box routed out of Органайзери -> Шкатулки
        self.assertEqual(
            resolve_virtual_category("321_11939", "Органайзер для біжутерії та прикрас 15018", cats),
            "321_11939_v1",
        )
        # TV bracket routed out of Телевізори -> Кронштейни
        self.assertEqual(
            resolve_virtual_category("1000_13", "Кронштейн D807 стельовий для телевізора", cats),
            "1000_13_v1",
        )
        # Badge excluded from Брелоки
        self.assertEqual(
            resolve_virtual_category("321_41581", "Бейдж вертикальний YES Miffy Toy", cats),
            "__EXCLUDE__",
        )


if __name__ == "__main__":
    unittest.main()
