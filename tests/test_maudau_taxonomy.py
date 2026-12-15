import io
import json
import os
import tempfile
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch

from maudau_taxonomy import (
    apply_maudau_semantic_policy,
    load_maudau_portal_index,
    load_maudau_sku_overrides,
)
from maudau_xml_generator import generate_maudau_feed
from scripts.maudau_audit.audit_maudau_compliance import audit_xml
from scripts.maudau_audit.audit_maudau_mapping import run_audit


class TestMaudauTaxonomy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.portal_index = load_maudau_portal_index()

    def test_gender_bags_and_perfumes(self):
        # Male leather sling trapped in women bags (2289 -> 2291)
        self.assertEqual(
            apply_maudau_semantic_policy("2289", "Чоловіча шкіряна сумка слінг крос-боді", portal_index=self.portal_index),
            "2291",
        )
        # Women perfume stays 226; men perfume -> 227; kids perfume -> 229
        self.assertEqual(
            apply_maudau_semantic_policy("226", "Парфум для чоловіків Pour Homme 100 мл", portal_index=self.portal_index),
            "227",
        )
        self.assertEqual(
            apply_maudau_semantic_policy("226", "Дитяча туалетна вода для дівчаток Princess", portal_index=self.portal_index),
            "229",
        )
        # Parameter cascade fallback when title has no gender
        self.assertEqual(
            apply_maudau_semantic_policy(
                "226", "Універсальний аромат Fresh 50 мл", params=[("Стать", "Чоловіча")], portal_index=self.portal_index
            ),
            "227",
        )
        # Mixed ambiguous mentions do not overwrite
        self.assertEqual(
            apply_maudau_semantic_policy("2289", "Сумка жіноча та чоловіча унісекс", portal_index=self.portal_index),
            "2289",
        )

    def test_pet_species_pairs_and_1286(self):
        # Cat toys trapped in dog toys (338 -> 368)
        self.assertEqual(
            apply_maudau_semantic_policy("338", "Іграшка для котів М'ячик 4.3 см", portal_index=self.portal_index),
            "368",
        )
        # Cat clippers trapped in dog clippers (1298 -> 1299)
        self.assertEqual(
            apply_maudau_semantic_policy("1298", "Машинка для стрижки котів Gemei", portal_index=self.portal_index),
            "1299",
        )
        # Cat toy trapped in dog harness accessories (1286 -> 368)
        self.assertEqual(
            apply_maudau_semantic_policy("1286", "Набір інтерактивних іграшок м'ячики для кішок", portal_index=self.portal_index),
            "368",
        )
        # Word 'каталог' must NOT match 'кот'
        self.assertEqual(
            apply_maudau_semantic_policy("338", "М'яч для собак з каталогу преміум", portal_index=self.portal_index),
            "338",
        )

    def test_electric_cookware_reroute_and_negative_guards(self):
        # Electric kettle in teapots (1459 -> 1675)
        self.assertEqual(
            apply_maudau_semantic_policy("1459", "Електрочайник Hoffmans 1800W 2 л", portal_index=self.portal_index),
            "1675",
        )
        # Vacuum sealer in kitchen inventory (269 -> 1688)
        self.assertEqual(
            apply_maudau_semantic_policy("269", "Вакууматор для продуктів MK-801", portal_index=self.portal_index),
            "1688",
        )
        # Electric juicer blender in manual juicers (1515 -> 1686)
        self.assertEqual(
            apply_maudau_semantic_policy("1515", "Соковитискач з блендером Zepline 3000 Вт", portal_index=self.portal_index),
            "1686",
        )
        # Negative guard: stove compatibility phrase must NOT reroute cookware
        self.assertEqual(
            apply_maudau_semantic_policy("580", "Каструля 3 л для електричної та газової плити", portal_index=self.portal_index),
            "580",
        )
        # Negative guard: frying pot with 'фритюрниця' / sandwich bottom must stay in cookware
        self.assertEqual(
            apply_maudau_semantic_policy("580", 'Каструля-фритюрниця Edenberg з "сендвіч" дном', portal_index=self.portal_index),
            "580",
        )
        # Negative guard: 276 Чашки & 1494 Банки excluded from electric reroute
        self.assertEqual(
            apply_maudau_semantic_policy("276", "Кружка-міксер 400 мл", portal_index=self.portal_index),
            "276",
        )
        self.assertEqual(
            apply_maudau_semantic_policy("1494", "Набір банок для зберігання Кавомашина 2 предмети", portal_index=self.portal_index),
            "1494",
        )

    def test_bags_backpacks_and_rc_toys(self):
        self.assertEqual(
            apply_maudau_semantic_policy("2272", "Термосумка для пікніка 20 л", portal_index=self.portal_index),
            "1519",
        )
        self.assertEqual(
            apply_maudau_semantic_policy("2279", "Шкільний рюкзак ортопедичний", portal_index=self.portal_index),
            "867",
        )
        self.assertEqual(
            apply_maudau_semantic_policy("115", "Бульдозер на радіокеруванні Z6808A", portal_index=self.portal_index),
            "3326",
        )

    def test_load_maudau_sku_overrides(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = os.path.join(tmpdir, "sku.json")
            with open(p, "w", encoding="utf-8") as f:
                json.dump({"_notes": "ignore", "offers": {"321_10": "260", "_comment": "skip", "321_20": "__EXCLUDE__"}}, f)
            loaded = load_maudau_sku_overrides(p)
            self.assertEqual(loaded, {"321_10": "260", "321_20": "__EXCLUDE__"})

    def test_mapping_audit_script_strict_passes(self):
        self.assertEqual(run_audit(strict=True), 0)

    def test_end_to_end_semantic_and_sku_overrides_in_generator(self):
        from pathlib import Path

        xml_bytes = """<?xml version="1.0" encoding="UTF-8"?>
<yml_catalog><shop><categories>
  <category id="390">Towels</category>
  <category id="180">Kettles</category>
</categories><offers>
  <offer id="1" available="true">
    <price>700</price><categoryId>390</categoryId>
    <name_ua>Standard Towel 1</name_ua><picture>https://example.com/1.jpg</picture>
    <param name="A">1</param><param name="B">2</param><param name="C">3</param>
  </offer>
  <offer id="2" available="true">
    <price>700</price><categoryId>390</categoryId>
    <name_ua>Standard Towel 2</name_ua><picture>https://example.com/2.jpg</picture>
    <param name="A">1</param><param name="B">2</param><param name="C">3</param>
  </offer>
  <offer id="3" available="true">
    <price>700</price><categoryId>390</categoryId>
    <name_ua>Standard Towel 3</name_ua><picture>https://example.com/3.jpg</picture>
    <param name="A">1</param><param name="B">2</param><param name="C">3</param>
  </offer>
  <offer id="4" available="true">
    <price>700</price><categoryId>390</categoryId>
    <name_ua>Kitchen Towel Overridden</name_ua><picture>https://example.com/4.jpg</picture>
    <param name="A">1</param><param name="B">2</param><param name="C">3</param>
  </offer>
  <offer id="5" available="true">
    <price>700</price><categoryId>390</categoryId>
    <name_ua>Excluded Offer</name_ua><picture>https://example.com/5.jpg</picture>
    <param name="A">1</param><param name="B">2</param><param name="C">3</param>
  </offer>
  <offer id="6" available="true">
    <price>850</price><categoryId>180</categoryId>
    <name_ua>Електрочайник скляний 1800W 2 л</name_ua><picture>https://example.com/6.jpg</picture>
    <param name="A">1</param><param name="B">2</param><param name="C">3</param>
  </offer>
</offers></shop></yml_catalog>""".encode("utf-8")

        sources = [{"id": "lugi", "domain": "feed.lugi.com.ua", "prefix": "3333_", "url": "https://example.com/lugi.xml"}]
        with tempfile.TemporaryDirectory() as tmpdir:
            out_xml = os.path.join(tmpdir, "out.xml")
            with (
                patch("maudau_xml_generator.get_source_file_stream", side_effect=lambda *a, **kw: io.BytesIO(xml_bytes)),
                patch("maudau_xml_generator.load_maudau_sku_overrides", return_value={"3333_4": "1531", "3333_5": "__EXCLUDE__"}),
            ):
                generate_maudau_feed(sources=sources, output_file=out_xml, force_refresh=False)

            tree = ET.parse(out_xml)
            cats = {c.get("id"): c.get("portal_id") for c in tree.findall(".//category")}
            offers = {o.get("id"): o.findtext("categoryId") for o in tree.findall(".//offer")}
            self.assertNotIn("3333_5", offers)
            self.assertEqual(offers["3333_4"], "3333_390_p1531")
            self.assertEqual(cats["3333_390_p1531"], "1531")
            # Layer 3 semantic reroute: 3333_180 (586 Чайники для плити) -> 1675 Електрочайники (1 offer survives)
            self.assertEqual(offers["3333_6"], "3333_180_p1675")
            self.assertEqual(cats["3333_180_p1675"], "1675")
            self.assertEqual(audit_xml(Path(out_xml)), 0)


if __name__ == "__main__":
    unittest.main()
