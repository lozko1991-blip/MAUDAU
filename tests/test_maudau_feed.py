import unittest
import lxml.etree as ET
import os
import re
from markup_config import is_forced_out_of_stock, is_force_all_out_of_stock

FEED_FILE = "maudau_feed.xml"
VALID_PREFIXES = ("321_", "1000_", "2010_", "3001_", "9999_", "5555_", "3333_", "1100_", "7777_")
VALID_CAT_PREFIXES = ("321_", "1000_", "2010_", "3001_", "9999_", "5555_", "3333_", "1100_", "7777_", "1200")

class TestMaudauFeed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.feed_exists = os.path.exists(FEED_FILE)
        
    def test_file_exists_and_non_empty(self):
        if not self.feed_exists:
            self.skipTest(f"Feed file {FEED_FILE} not created yet")
        size = os.path.getsize(FEED_FILE)
        self.assertGreater(size, 1024, "Feed file must be larger than 1KB")

    def test_xml_structure_and_root(self):
        if not self.feed_exists:
            self.skipTest("Feed file not created yet")
            
        parser = ET.XMLParser(huge_tree=True)
        with open(FEED_FILE, "rb") as f:
            tree = ET.parse(f, parser=parser)
            root = tree.getroot()
        self.assertEqual(root.tag, "yml_catalog")
        self.assertIn("date", root.attrib)
        
        shop = root.find("shop")
        self.assertIsNotNone(shop, "Root must contain <shop>")
        
        currencies = shop.find("currencies")
        self.assertIsNotNone(currencies, "<shop> must contain <currencies>")
        uah = currencies.find("./currency[@id='UAH']")
        self.assertIsNotNone(uah, "<currencies> must contain UAH")

    def test_categories_validity(self):
        if not self.feed_exists:
            self.skipTest("Feed file not created yet")
            
        parser = ET.XMLParser(huge_tree=True)
        with open(FEED_FILE, "rb") as f:
            tree = ET.parse(f, parser=parser)
            categories = tree.findall("./shop/categories/category")
        self.assertGreater(len(categories), 0, "Feed must contain categories")
        
        seen_ids = set()
        for c in categories:
            cid = c.get("id")
            self.assertTrue(bool(cid), "Category must have id")
            self.assertTrue(any(cid.startswith(p) for p in VALID_CAT_PREFIXES), f"Category ID {cid} must have a valid supplier prefix")
            self.assertNotIn(cid, seen_ids, f"Duplicate category id: {cid}")
            seen_ids.add(cid)
            name = c.text or ""
            self.assertTrue(bool(name.strip()), f"Category {cid} must have non-empty name")
            # Verify no HTML in category name
            self.assertIsNone(re.search(r'<[^>]+>', name))

    def test_sample_offers_validation(self):
        if not self.feed_exists:
            self.skipTest("Feed file not created yet")
            
        context = ET.iterparse(FEED_FILE, events=("end",), tag="offer")
        offer_count = 0
        
        for event, elem in context:
            offer_count += 1
            if offer_count > 1000: # test sample of up to 1000 offers
                break
                
            oid = elem.get("id")
            avail = elem.get("available")
            self.assertTrue(bool(oid), "Offer must have id")
            self.assertTrue(any(oid.startswith(p) for p in VALID_PREFIXES), f"Offer ID {oid} must have valid prefix")
            if is_forced_out_of_stock(oid):
                self.assertEqual(avail, "false", "Forced out-of-stock items must have available='false'")
            elif is_force_all_out_of_stock():
                if os.environ.get("GITHUB_ACTIONS") == "true":
                    self.assertEqual(avail, "false", f"Global FORCE_ALL_OUT_OF_STOCK is on, expected available='false' for {oid}")
                else:
                    self.assertIn(avail, ("true", "false"))
            else:
                self.assertEqual(avail, "true", f"Only in-stock items should be published (got {avail} for {oid})")
            self.assertIsNone(re.search(r'[\s\u0400-\u04FF]', oid), f"Offer ID {oid} cannot contain Cyrillic or spaces")
            
            cat_el = elem.find("categoryId")
            self.assertIsNotNone(cat_el, f"Offer {oid} must have categoryId")
            self.assertTrue(any(cat_el.text.startswith(p) for p in VALID_CAT_PREFIXES), f"Category ID {cat_el.text} must have valid prefix")
            
            # Price threshold check
            price_el = elem.find("price")
            self.assertIsNotNone(price_el)
            price = float(price_el.text)
            if oid.startswith("321_") or oid.startswith("5555_"):
                self.assertGreaterEqual(price, 300.0, f"Offer {oid} price {price} must be >= 300")
            else:
                self.assertGreaterEqual(price, 350.0, f"Offer {oid} price {price} must be >= 350")
            
            # Price old > price if present
            old_p_el = elem.find("price_old")
            if old_p_el is not None and old_p_el.text:
                old_p = float(old_p_el.text)
                self.assertGreater(old_p, price, f"Offer {oid} price_old must be > price")
                
            # Pictures
            pics = elem.findall("picture")
            self.assertGreaterEqual(len(pics), 1, f"Offer {oid} must have at least 1 picture")
            self.assertLessEqual(len(pics), 12, f"Offer {oid} must have at most 12 pictures")
            for pic in pics:
                purl = pic.text or ""
                self.assertNotIn(" ", purl, f"Picture URL cannot contain spaces: {purl}")
                self.assertIsNone(re.search(r'[\u0400-\u04FF]', purl), f"Picture URL cannot contain Cyrillic: {purl}")
                
            # Name UA - no HTML
            name_ua_el = elem.find("name_ua")
            self.assertIsNotNone(name_ua_el, f"Offer {oid} must have name_ua")
            name_ua = name_ua_el.text or ""
            self.assertLessEqual(len(name_ua), 255)
            self.assertIsNone(re.search(r'<[^>]+>', name_ua), f"Offer {oid} name_ua must not contain HTML")
            
            # Param count >= 3, no duplicates
            params = elem.findall("param")
            self.assertGreaterEqual(len(params), 3, f"Offer {oid} must have at least 3 params (got {len(params)})")
            param_names = [p.get("name") for p in params]
            self.assertEqual(len(param_names), len(set(param_names)), f"Offer {oid} has duplicate param names")
            for p in params:
                pname = p.get("name") or ""
                pval = p.text or ""
                self.assertTrue(bool(pname.strip()), f"Offer {oid} param name cannot be empty")
                self.assertTrue(bool(pval.strip()), f"Offer {oid} param value cannot be empty")
                self.assertIsNone(re.search(r'<[^>]+>', pname), f"Param name cannot contain HTML: {pname}")
                self.assertIsNone(re.search(r'<[^>]+>', pval), f"Param value cannot contain HTML: {pval}")
                
            elem.clear()
            while elem.getprevious() is not None:
                del elem.getparent()[0]

        self.assertGreater(offer_count, 0, "Feed must contain offers")

    def test_is_offer_available_formats(self):
        from maudau_xml_generator import is_offer_available

        self.assertTrue(is_offer_available(ET.fromstring('<offer id="1" available="true"/>')))
        self.assertTrue(is_offer_available(ET.fromstring('<offer id="1b" available=" True "/>')))
        self.assertFalse(is_offer_available(ET.fromstring('<offer id="2" available="false"/>')))
        self.assertFalse(is_offer_available(ET.fromstring('<offer id="2b" available="0"/>')))
        # websklad empty attribute -> out of stock
        self.assertFalse(is_offer_available(ET.fromstring('<offer id="3" available=""><quantity_in_stock>0</quantity_in_stock></offer>')))
        self.assertFalse(is_offer_available(ET.fromstring('<offer id="3b" available=""/>')))
        # forus child <available> tag
        self.assertFalse(is_offer_available(ET.fromstring('<item id="4"><available>false</available></item>')))
        self.assertFalse(is_offer_available(ET.fromstring('<item id="4b"><available></available></item>')))
        self.assertTrue(is_offer_available(ET.fromstring('<item id="5"><available> TRUE </available></item>')))
        # missing both attr and tag -> default available
        self.assertTrue(is_offer_available(ET.fromstring('<offer id="5b"/>')))
        # lugi available="true" but stock_quantity <= 0 -> out of stock
        self.assertFalse(is_offer_available(ET.fromstring('<offer id="6" available="true"><stock_quantity>0</stock_quantity></offer>')))
        self.assertFalse(is_offer_available(ET.fromstring('<offer id="6b" available="true"><quantity>0,0</quantity></offer>')))
        self.assertFalse(is_offer_available(ET.fromstring('<offer id="6c" available="true"><quantity_in_stock>-1</quantity_in_stock></offer>')))
        self.assertTrue(is_offer_available(ET.fromstring('<offer id="6d" available="true"><stock_quantity>5</stock_quantity></offer>')))
        # non-numeric stock text does not crash
        self.assertTrue(is_offer_available(ET.fromstring('<offer id="6e" available="true"><stock_quantity>в наявності</stock_quantity></offer>')))

    def test_generate_feed_filters_oos_and_lugi_min_price_raw(self):
        import io
        import tempfile
        from unittest.mock import patch
        from maudau_xml_generator import generate_maudau_feed

        lugi_xml = b"""<?xml version="1.0" encoding="UTF-8"?>
<yml_catalog><shop><categories>
  <category id="301">Test</category>
</categories><offers>
  <offer id="101" available="true">
    <price>599</price><categoryId>301</categoryId>
    <name_ua>Item Below Min Raw</name_ua><picture>https://example.com/1.jpg</picture>
    <param name="A">1</param><param name="B">2</param><param name="C">3</param>
  </offer>
  <offer id="102" available="true">
    <price>600</price><categoryId>301</categoryId>
    <name_ua>Item Valid 600</name_ua><picture>https://example.com/2.jpg</picture>
    <param name="A">1</param><param name="B">2</param><param name="C">3</param>
  </offer>
  <offer id="103" available="true">
    <price>750,50</price><categoryId>301</categoryId>
    <name_ua>Item Comma Price</name_ua><picture>https://example.com/3.jpg</picture>
    <param name="A">1</param><param name="B">2</param><param name="C">3</param>
  </offer>
  <offer id="104" available="true">
    <price>800</price><categoryId>301</categoryId><stock_quantity>0</stock_quantity>
    <name_ua>Item Zero Stock</name_ua><picture>https://example.com/4.jpg</picture>
    <param name="A">1</param><param name="B">2</param><param name="C">3</param>
  </offer>
  <offer id="105" available="true">
    <price>900</price><categoryId>301</categoryId>
    <name_ua>Item Valid 900</name_ua><picture>https://example.com/5.jpg</picture>
    <param name="A">1</param><param name="B">2</param><param name="C">3</param>
  </offer>
</offers></shop></yml_catalog>"""

        sources = [{"id": "lugi", "domain": "feed.lugi.com.ua", "prefix": "3333_", "url": "https://example.com/lugi.xml"}]
        with tempfile.TemporaryDirectory() as tmpdir:
            out_xml = os.path.join(tmpdir, "out.xml")
            with patch("maudau_xml_generator.get_source_file_stream", side_effect=lambda *a, **kw: io.BytesIO(lugi_xml)):
                generate_maudau_feed(sources=sources, output_file=out_xml, force_refresh=False)
            tree = ET.parse(out_xml)
            offer_ids = [el.get("id") for el in tree.findall(".//offer")]
            self.assertEqual(offer_ids, ["3333_102", "3333_103", "3333_105"])

    def test_generate_feed_skips_disabled_supplier(self):
        import io
        import tempfile
        from unittest.mock import patch
        from maudau_xml_generator import generate_maudau_feed

        opt_drop_xml = b"""<?xml version="1.0" encoding="UTF-8"?>
<yml_catalog><shop><categories>
  <category id="1">Test</category>
</categories><offers>
  <offer id="1" available="true">
    <price>1000</price><categoryId>1</categoryId>
    <name_ua>Should Be Skipped</name_ua><picture>https://example.com/1.jpg</picture>
    <param name="A">1</param><param name="B">2</param><param name="C">3</param>
  </offer>
</offers></shop></yml_catalog>"""

        called_ids = []
        def fake_stream(source, force_refresh=False):
            called_ids.append(source["id"])
            return io.BytesIO(opt_drop_xml)

        sources = [{"id": "opt-drop", "domain": "opt-drop.com", "prefix": "1000_", "url": "https://example.com/opt.xml"}]
        with tempfile.TemporaryDirectory() as tmpdir:
            out_xml = os.path.join(tmpdir, "out.xml")
            with patch("maudau_xml_generator.get_source_file_stream", side_effect=fake_stream):
                generate_maudau_feed(sources=sources, output_file=out_xml, force_refresh=False)
            tree = ET.parse(out_xml)
            self.assertEqual(called_ids, [])
            self.assertEqual(tree.findall(".//offer"), [])

    def test_generate_feed_omits_empty_parent_categories(self):
        import io
        import tempfile
        from unittest.mock import patch
        from maudau_xml_generator import generate_maudau_feed

        sample_xml = b"""<?xml version="1.0" encoding="UTF-8"?>
<yml_catalog><shop><categories>
  <category id="10">Parent</category>
  <category id="11" parentId="10">Child</category>
</categories><offers>
  <offer id="201" available="true">
    <price>700</price><categoryId>11</categoryId>
    <name_ua>Child Item 1</name_ua><picture>https://example.com/1.jpg</picture>
    <param name="A">1</param><param name="B">2</param><param name="C">3</param>
  </offer>
  <offer id="202" available="true">
    <price>750</price><categoryId>11</categoryId>
    <name_ua>Child Item 2</name_ua><picture>https://example.com/2.jpg</picture>
    <param name="A">1</param><param name="B">2</param><param name="C">3</param>
  </offer>
  <offer id="203" available="true">
    <price>800</price><categoryId>11</categoryId>
    <name_ua>Child Item 3</name_ua><picture>https://example.com/3.jpg</picture>
    <param name="A">1</param><param name="B">2</param><param name="C">3</param>
  </offer>
</offers></shop></yml_catalog>"""

        sources = [{"id": "lugi", "domain": "feed.lugi.com.ua", "prefix": "3333_", "url": "https://example.com/lugi.xml"}]
        with tempfile.TemporaryDirectory() as tmpdir:
            out_xml = os.path.join(tmpdir, "out.xml")
            with patch("maudau_xml_generator.get_source_file_stream", side_effect=lambda *a, **kw: io.BytesIO(sample_xml)):
                generate_maudau_feed(sources=sources, output_file=out_xml, force_refresh=False)
            tree = ET.parse(out_xml)
            cats = tree.findall("./shop/categories/category")
            cat_ids = [c.get("id") for c in cats]
            self.assertEqual(cat_ids, ["3333_11"])
            self.assertIsNone(cats[0].get("parentId"))

    def test_generate_feed_force_all_out_of_stock(self):
        import io
        import tempfile
        from unittest.mock import patch
        from maudau_xml_generator import generate_maudau_feed

        sample_xml = b"""<?xml version="1.0" encoding="UTF-8"?>
<yml_catalog><shop><categories>
  <category id="301">Test</category>
</categories><offers>
  <offer id="301" available="true">
    <price>700</price><categoryId>301</categoryId>
    <name_ua>Item 1</name_ua><picture>https://example.com/1.jpg</picture>
    <param name="A">1</param><param name="B">2</param><param name="C">3</param>
  </offer>
  <offer id="302" available="true">
    <price>750</price><categoryId>301</categoryId>
    <name_ua>Item 2</name_ua><picture>https://example.com/2.jpg</picture>
    <param name="A">1</param><param name="B">2</param><param name="C">3</param>
  </offer>
  <offer id="303" available="true">
    <price>800</price><categoryId>301</categoryId>
    <name_ua>Item 3</name_ua><picture>https://example.com/3.jpg</picture>
    <param name="A">1</param><param name="B">2</param><param name="C">3</param>
  </offer>
</offers></shop></yml_catalog>"""

        sources = [{"id": "lugi", "domain": "feed.lugi.com.ua", "prefix": "3333_", "url": "https://example.com/lugi.xml"}]
        with tempfile.TemporaryDirectory() as tmpdir:
            out_xml_off = os.path.join(tmpdir, "out_off.xml")
            with patch("markup_config.FORCE_ALL_OUT_OF_STOCK", True), \
                 patch("maudau_xml_generator.get_source_file_stream", side_effect=lambda *a, **kw: io.BytesIO(sample_xml)):
                generate_maudau_feed(sources=sources, output_file=out_xml_off, force_refresh=False)
            avails_off = [el.get("available") for el in ET.parse(out_xml_off).findall(".//offer")]
            self.assertEqual(avails_off, ["false", "false", "false"])

            out_xml_on = os.path.join(tmpdir, "out_on.xml")
            with patch("markup_config.FORCE_ALL_OUT_OF_STOCK", False), \
                 patch("maudau_xml_generator.get_source_file_stream", side_effect=lambda *a, **kw: io.BytesIO(sample_xml)):
                generate_maudau_feed(sources=sources, output_file=out_xml_on, force_refresh=False)
            avails_on = [el.get("available") for el in ET.parse(out_xml_on).findall(".//offer")]
            self.assertEqual(avails_on, ["true", "true", "true"])

if __name__ == "__main__":
    unittest.main()
