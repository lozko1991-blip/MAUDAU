import argparse
import codecs
import gzip
import io
import os
import re
import shutil
import sys
import time
import requests
import xml.sax.saxutils as saxutils
from collections import Counter
from datetime import datetime
from html import unescape
from typing import List, Dict, Set, Tuple, Optional

import lxml.etree as ET

from markup_config import calculate_prices, is_category_excluded, check_price_anomaly, is_forced_out_of_stock, is_force_all_out_of_stock, is_supplier_enabled
from category_mapper import get_category_info, format_category_xml
from param_normalizer import normalize_parameters, strip_html
from virtual_category_router import resolve_virtual_category
from maudau_taxonomy import load_maudau_portal_index, load_maudau_sku_overrides, apply_maudau_semantic_policy

# Директорія та TTL кешу постачальників (3 години = 10 800 секунд)
CACHE_DIR = os.path.join(os.path.dirname(__file__), ".feed_cache")
CACHE_TTL = 3 * 3600

# 9 постачальників для інтеграції в єдиний MAUDAU XML фід
SOURCES = [
    {
        "id": "yavshoke",
        "domain": "crm.yavshoke.ua",
        "prefix": "321_",
        "url": "https://crm.yavshoke.ua/media/export/all_drop_opt_price.xml"
    },
    {
        "id": "opt-drop",
        "domain": "opt-drop.com",
        "prefix": "1000_",
        "url": "https://opt-drop.com/storage/xml/opt-drop-1.xml"
    },
    {
        "id": "dropt",
        "domain": "dropt.in.ua",
        "prefix": "2010_",
        "url": "https://dropt.in.ua/index.php?route=export/prom&markup=15&ids=uniq"
    },
    {
        "id": "aveon",
        "domain": "aveon.net.ua",
        "prefix": "3001_",
        "url": "https://aveon.net.ua/products_feed.xml?hash_tag=7b71fadcc4a12f03cf26a304da032fba&sales_notes=&product_ids=&label_ids=&exclude_fields=&html_description=0&yandex_cpa=&process_presence_sure=&languages=uk%2Cru&extra_fields=keywords&group_ids="
    },
    {
        "id": "websklad",
        "domain": "www.websklad.biz.ua",
        "prefix": "9999_",
        "url": "https://www.websklad.biz.ua/wp-content/uploads/randomize_prom_84230_2026_09_25_07_02.xml"
    },
    {
        "id": "royal-toys",
        "domain": "dwn.royaltoys.com.ua",
        "prefix": "5555_",
        "cat_prefix": "",  # Категорії вже мають префікс у вивантаженні (напр. 12001185)
        "url": "https://dwn.royaltoys.com.ua/my/export/v2/fea90e63-40d8-46c9-8dc8-67b34d0f958b.xml"
    },
    {
        "id": "lugi",
        "domain": "feed.lugi.com.ua",
        "prefix": "3333_",
        "url": "https://feed.lugi.com.ua/index.php?route=extension/feed/unixml/ukr_ru"
    },
    {
        "id": "forus",
        "domain": "forus.com.ua",
        "prefix": "1100_",
        "url": "https://forus.com.ua/vugruzka/forus_opt_prom_stock.xml"
    },
    {
        "id": "posudograd",
        "domain": "posudograd.ua",
        "prefix": "7777_",
        "url": "https://posudograd.ua/dropship/19155/prom"
    }
]

def clean_control_chars(val: str) -> str:
    """Видаляє недруковані керуючі символи ASCII 0-31 (крім табуляції та перенесення рядків)."""
    if not val:
        return ""
    return re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', str(val))

def escape_xml(val: str) -> str:
    """Екранує спецсимволи XML (&, <, >) та видаляє недруковані керуючі символи."""
    if not val:
        return ""
    clean = clean_control_chars(val)
    return saxutils.escape(clean)

def escape_attr(val: str) -> str:
    """Екранує спецсимволи XML для атрибутів (&, <, >, \", ')."""
    if not val:
        return ""
    clean = clean_control_chars(val)
    return saxutils.escape(clean, entities={'"': '&quot;', "'": '&apos;'})

def clean_description_html(raw_html: str, title: str = "", vendor: str = "") -> str:
    """
    Повне глибоке очищення та форматування HTML-опису товару під вимоги MAUDAU:
    1. Подвійний unescape (для постачальників типу opt-drop з закодованим &lt;p&gt;).
    2. Видалення службових керуючих байтів XML.
    3. Видалення скриптів, стилів, iframe, video, audio та вбудованих тегів <img>.
    4. Видалення зовнішніх URL, доменів, посилань на сторонні сайти.
    5. Видалення контактних номерів телефонів (українські формати +380 / 0xx...).
    6. Видалення месенджерів (Viber, Telegram, WhatsApp, Instagram, Facebook) та рекламних закликів.
    7. Очищення inline-стилів (style, class, id, align, color, loading тощо).
    8. Форматування тексту в читабельні абзаци <p>...</p>, <ul>, <li>, <br/>.
    9. Захист від зламу CDATA (заміна ]]> на ]]&gt;).
    """
    fallback = f"<p>{escape_xml(title)}</p>" if title else ""
    if not raw_html:
        return fallback

    text = unescape(unescape(str(raw_html)))
    text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', text)

    text = re.sub(r'<(script|style|iframe|video|audio|svg|canvas|form|input|button)[^>]*>.*?</\1>', '', text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'<(script|style|iframe|video|audio|img|input)[^>]*\/?>', '', text, flags=re.IGNORECASE)
    text = re.sub(r'<!--.*?-->', '', text, flags=re.DOTALL)

    text = re.sub(r'https?://[^\s<>"\'()]+|www\.[^\s<>"\'()]+', '', text)
    text = re.sub(r'\b[a-zA-Z0-9\.\-_]+\.(?:ua|com|net|org|shop|in\.ua|prom\.ua|rozetka|com\.ua|biz\.ua)\b', '', text, flags=re.IGNORECASE)

    text = re.sub(r'(?:\+?38\s*)?(?:\(?0\d{2}\)?[\s\-\.]*)\d{3}[\s\-\.]*\d{2}[\s\-\.]*\d{2}', '', text)
    text = re.sub(r'(?:\+?380|\b0)\d{9}\b', '', text)

    promo_pattern = r'(?i)(?:viber|вайбер|telegram|телеграм|whatsapp|ватсап|instagram|інстаграм|facebook|фейсбук)[\s\:\-\@\w\.\+\/]*'
    text = re.sub(promo_pattern, '', text)
    cta_pattern = r'(?i)(?:дзвоніть|телефонуйте|наш сайт|замовлення приймаються|звертайтесь за телефоном|деталі за телефоном|переходьте за посиланням|підписуйтесь)[^<\n\.]*'
    text = re.sub(cta_pattern, '', text)

    text = re.sub(r'\s+(?:style|class|id|align|bgcolor|width|height|loading|onerror|onclick|data-[a-z0-9\-]+)="[^"]*"', '', text, flags=re.IGNORECASE)
    text = re.sub(r"\s+(?:style|class|id|align|bgcolor|width|height|loading|onerror|onclick|data-[a-z0-9\-]+)='[^']*'", '', text, flags=re.IGNORECASE)

    text = re.sub(r'</?(?:span|font)[^>]*>', '', text, flags=re.IGNORECASE)

    if not re.search(r'<(?:p|div|ul|ol|li|br|h[1-6])\b', text, re.IGNORECASE):
        paragraphs = [p.strip() for p in re.split(r'\n{2,}', text) if p.strip()]
        if paragraphs:
            text = ''.join(f'<p>{p.replace(chr(10), "<br/>")}</p>' for p in paragraphs)
        else:
            text = f"<p>{text.replace(chr(10), '<br/>')}</p>"

    text = re.sub(r'<div[^>]*>', '<p>', text, flags=re.IGNORECASE)
    text = re.sub(r'</div>', '</p>', text, flags=re.IGNORECASE)

    for _ in range(3):
        text = re.sub(r'<(\w+)[^>]*>\s*(?:&nbsp;|\s)*</\1>', '', text, flags=re.IGNORECASE)

    text = re.sub(r'(?:<br\s*/?>\s*){2,}', '<br/>', text, flags=re.IGNORECASE)

    DESC_LIMIT = 5000
    if len(text) > DESC_LIMIT:
        cut_pos = text.rfind('>', 0, DESC_LIMIT)
        if cut_pos > 0:
            text = text[:cut_pos + 1]
        else:
            text = text[:DESC_LIMIT]

    text = text.strip()

    plain = re.sub(r'<[^>]+>', '', text).strip()
    if len(plain) < 20:
        return fallback

    return text.replace("]]>", "]]&gt;")

class SanitizedBytesReader(io.RawIOBase):
    """
    Потоковий декодер, який читає бінарний потік, ігнорує «брудні» байти (як одиночні 0x96 у Yavshoke)
    та віддає чистий валідний UTF-8 потік у lxml.iterparse, гарантуючи збереження багатобайтових символів на межах чанків.
    """
    def __init__(self, raw_stream, chunk_size=262144):
        self.raw = raw_stream
        self.chunk_size = chunk_size
        self.decoder = codecs.getincrementaldecoder('utf-8')(errors='ignore')
        self.buffer = b""

    def readable(self) -> bool:
        return True

    def readinto(self, b) -> int:
        while len(self.buffer) < len(b):
            raw_chunk = self.raw.read(self.chunk_size)
            if not raw_chunk:
                final_str = self.decoder.decode(b"", final=True)
                if final_str:
                    self.buffer += final_str.encode('utf-8')
                break
            decoded_str = self.decoder.decode(raw_chunk, final=False)
            self.buffer += decoded_str.encode('utf-8')

        n = min(len(b), len(self.buffer))
        if n == 0:
            return 0
        b[:n] = self.buffer[:n]
        self.buffer = self.buffer[n:]
        return n

def get_source_file_stream(source: dict, force_refresh: bool = False):
    """
    Завантажує та кешує вихідний XML постачальника на 3 години (CACHE_TTL = 10800 сек).
    Якщо кеш валідний і створений менше 3 годин тому — використовується миттєво з локального диску,
    захищаючи від лімітів частоти запитів (429 Too Many Requests) та збоїв мережі.
    """
    os.makedirs(CACHE_DIR, exist_ok=True)
    cache_path = os.path.join(CACHE_DIR, f"{source['id']}.xml")

    use_cache = False
    if os.path.exists(cache_path) and not force_refresh:
        file_age = time.time() - os.path.getmtime(cache_path)
        if file_age < CACHE_TTL and os.path.getsize(cache_path) > 1024:
            use_cache = True
            age_min = file_age / 60.0
            print(f"  [КЕШ 3 ГОДИНИ] Використано збережений файл постачальника (вік кешу: {age_min:.1f} хв / ліміт: 180 хв)")

    if not use_cache:
        print(f"  [МЕРЕЖА] Завантаження свіжого фіду з {source['url']}...")
        resp = requests.get(
            source["url"],
            stream=True,
            timeout=180,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) MAUDAU Feed Aggregator/2.0"}
        )
        resp.raise_for_status()

        temp_cache = cache_path + ".tmp"
        with open(temp_cache, "wb") as f_out:
            for chunk in resp.iter_content(chunk_size=262144):
                if chunk:
                    f_out.write(chunk)

        if os.path.exists(cache_path):
            os.remove(cache_path)
        os.rename(temp_cache, cache_path)
        print(f"  [КЕШ СТВОРЕНО] Збережено в локальний кеш (розмір: {os.path.getsize(cache_path)/(1024*1024):.2f} МБ)")

    return open(cache_path, "rb")

def is_offer_available(elem) -> bool:
    """
    Визначає реальну наявність товару з урахуванням форматів різних постачальників:
    - атрибут available="..." (порожній рядок у websklad означає немає в наявності);
    - дочірній тег <available>...</available> (використовується у forus);
    - теги залишків stock_quantity / quantity_in_stock / quantity <= 0.
    """
    avail_attr = elem.get("available")
    if avail_attr is not None:
        avail_str = avail_attr.strip().lower()
    else:
        avail_tag = elem.findtext("available")
        avail_str = avail_tag.strip().lower() if avail_tag is not None else "true"

    if avail_str != "true":
        return False

    for tag_name in ("stock_quantity", "quantity_in_stock", "quantity"):
        qty_text = elem.findtext(tag_name)
        if qty_text is not None and qty_text.strip():
            try:
                if float(qty_text.strip().replace(",", ".")) <= 0:
                    return False
            except ValueError:
                pass
    return True


def generate_maudau_feed(sources: List[dict] = SOURCES, output_file: str = "maudau_feed.xml", force_refresh: bool = False):
    start_time = time.time()
    print("=" * 75)
    print("СТАРТ ГЕНЕРАЦІЇ МУЛЬТИ-ПОСТАЧАЛЬНИЦЬКОГО ФІДУ MAUDAU XML")
    print(f"Постачальників у списку: {len(sources)} | Кеш постачальників: 3 години")
    for s in sources:
        status_flag = "" if (s.get("enabled", True) and is_supplier_enabled(s["domain"])) else " [ВИМКНЕНО]"
        print(f"  - [{s['prefix']}] {s['id']} ({s['domain']}){status_flag}")
    if is_force_all_out_of_stock():
        print("  [УВАГА] Увімкнено FORCE_ALL_OUT_OF_STOCK=True — ВСІ товари вивантажуються з available='false'!")
    print("=" * 75)

    stats = {
        "total_source_offers": 0,
        "out_of_stock_offers": 0,
        "excluded_category_offers": 0,
        "below_min_price_offers": 0,
        "anomaly_price_offers": 0,
        "duplicate_offers": 0,
        "duplicate_title_offers": 0,
        "invalid_offers": 0,
        "candidate_offers": 0,
        "thin_offers_removed": 0,
        "published_offers": 0,
        "categories_total": 0,
        "categories_pruned_thin": 0,
        "categories_final": 0,
        "categories_mapped_portal_id": 0
    }

    temp_offers_path = output_file + ".offers.tmp"

    seen_offer_ids: Set[str] = set()
    cat_direct_counts: Counter = Counter()
    # all_categories: prefixed_cid -> (name_raw, prefixed_pid)
    all_categories: Dict[str, Tuple[str, Optional[str]]] = {}
    portal_index = load_maudau_portal_index()
    sku_overrides = load_maudau_sku_overrides()
    dynamic_cat_overrides: Dict[str, Tuple[str, str]] = {}

    print("\n[КРОК 1/3] Завантаження/кешування та фільтрація товарів від усіх постачальників...")

    with open(temp_offers_path, "w", encoding="utf-8") as out_temp:
        for s_idx, source in enumerate(sources, 1):
            s_name = source["id"]
            prefix = source["prefix"]
            cat_prefix = source.get("cat_prefix", prefix)
            domain = source["domain"]

            if not source.get("enabled", True) or not is_supplier_enabled(domain):
                print(f"\n--- [{s_idx}/{len(sources)}] [ВИМКНЕНО] Пропущено: {s_name} ({domain}) ---")
                continue

            print(f"\n--- [{s_idx}/{len(sources)}] Обробка: {s_name} (префікс: {prefix}, домен: {domain}) ---")

            try:
                raw_file_stream = get_source_file_stream(source, force_refresh=force_refresh)
                stream = io.BufferedReader(SanitizedBytesReader(raw_file_stream, chunk_size=262144))
                context = ET.iterparse(
                    stream,
                    events=("end",),
                    tag=("category", "offer", "item"),
                    recover=True,
                    huge_tree=True
                )

                last_log_time = time.time()
                supplier_offers_count = 0
                supplier_candidates = 0
                supplier_seen_titles: Set[str] = set()
                supplier_seen_codes: Set[str] = set()

                for event, elem in context:
                    if elem.tag == "category":
                        raw_cid = (elem.get("id") or "").strip().rstrip('\\')
                        if not raw_cid:
                            elem.clear()
                            continue

                        raw_pid = (elem.get("parentId") or elem.get("parentID") or elem.get("parent_id") or "").strip().rstrip('\\')
                        if raw_pid in ("0", "-1", "none", "None", ""):
                            raw_pid = ""

                        cname = (elem.text or "").strip()
                        prefixed_cid = f"{cat_prefix}{raw_cid}"
                        prefixed_pid = f"{cat_prefix}{raw_pid}" if raw_pid else None
                        all_categories[prefixed_cid] = (cname, prefixed_pid)

                        elem.clear()
                        while elem.getprevious() is not None:
                            del elem.getparent()[0]

                    elif elem.tag in ("offer", "item"):
                        stats["total_source_offers"] += 1
                        supplier_offers_count += 1
                        raw_id = (elem.get("id") or "").strip()
                        is_avail = is_offer_available(elem)
                        is_forced_oos = is_forced_out_of_stock(f"{prefix}{raw_id}", raw_id)

                        # 1. Тільки товари в наявності (крім примусово помічених як не в наявності для MAUDAU)
                        if not is_avail and not is_forced_oos:
                            stats["out_of_stock_offers"] += 1
                            elem.clear()
                            while elem.getprevious() is not None:
                                del elem.getparent()[0]
                            continue

                        # 2. Категорія товару
                        cat_el = elem.find("categoryId")
                        raw_cat_id = (cat_el.text or "").strip().rstrip('\\') if cat_el is not None else ""
                        if not raw_cat_id or raw_cat_id in ("0", "None"):
                            stats["invalid_offers"] += 1
                            elem.clear()
                            while elem.getprevious() is not None:
                                del elem.getparent()[0]
                            continue

                        prefixed_cat_id = f"{cat_prefix}{raw_cat_id}"
                        cat_name_raw, _ = all_categories.get(prefixed_cat_id, ("", None))

                        # 3. Назва товару
                        name_ua_el = elem.find("name_ua")
                        name_ru_el = elem.find("name")
                        title_ua = strip_html(name_ua_el.text if name_ua_el is not None and name_ua_el.text else "")
                        title_ru = strip_html(name_ru_el.text if name_ru_el is not None and name_ru_el.text else "")

                        if not title_ua:
                            title_ua = title_ru
                        if not title_ru:
                            title_ru = title_ua

                        # Перевірка на заборонені категорії (ролети, тарілки у Yavshoke)
                        if is_category_excluded(raw_cat_id, cat_name=cat_name_raw, product_title=title_ua):
                            stats["excluded_category_offers"] += 1
                            elem.clear()
                            while elem.getprevious() is not None:
                                del elem.getparent()[0]
                            continue

                        # Маршрутизація збірних категорій у віртуальні підкатегорії або точкове виключення
                        prefixed_cat_id = resolve_virtual_category(prefixed_cat_id, title_ua, all_categories)
                        if prefixed_cat_id == "__EXCLUDE__":
                            stats["excluded_category_offers"] += 1
                            elem.clear()
                            while elem.getprevious() is not None:
                                del elem.getparent()[0]
                            continue

                        # 4. Розрахунок цін та фільтр мінімальної ціни (вхідної та фінальної)
                        price_el = elem.find("price")
                        try:
                            raw_price = float(price_el.text.strip().replace(",", ".")) if price_el is not None and price_el.text else 0.0
                        except (ValueError, TypeError):
                            raw_price = 0.0

                        final_price, old_price, is_allowed = calculate_prices(domain, raw_price)
                        if not is_allowed:
                            stats["below_min_price_offers"] += 1
                            elem.clear()
                            while elem.getprevious() is not None:
                                del elem.getparent()[0]
                            continue

                        # 4.1 Захист від аномальних цін (помилок/описок постачальника)
                        is_price_valid, anomaly_reason = check_price_anomaly(title_ua, raw_price, raw_cat_id)
                        if not is_price_valid:
                            stats["anomaly_price_offers"] += 1
                            elem.clear()
                            while elem.getprevious() is not None:
                                del elem.getparent()[0]
                            continue

                        # Валідація назви
                        if not title_ua or len(title_ua) < 3:
                            stats["invalid_offers"] += 1
                            elem.clear()
                            while elem.getprevious() is not None:
                                del elem.getparent()[0]
                            continue

                        # 4.2 Внутрішня дедуплікація постачальника за назвою
                        norm_title = re.sub(r'\s+', ' ', title_ua.strip().lower())
                        if norm_title in supplier_seen_titles:
                            stats["duplicate_title_offers"] += 1
                            elem.clear()
                            while elem.getprevious() is not None:
                                del elem.getparent()[0]
                            continue
                        supplier_seen_titles.add(norm_title)

                        # 4.3 Внутрішня дедуплікація постачальника за артикулом/кодом
                        vendor_code_el = elem.find("vendorCode")
                        if vendor_code_el is None:
                            vendor_code_el = elem.find("article")
                        raw_code = (vendor_code_el.text or "").strip() if vendor_code_el is not None else ""
                        if raw_code and raw_code != raw_id:
                            if raw_code in supplier_seen_codes:
                                stats["duplicate_offers"] += 1
                                elem.clear()
                                while elem.getprevious() is not None:
                                    del elem.getparent()[0]
                                continue
                            supplier_seen_codes.add(raw_code)

                        title_ua = escape_xml(title_ua[:255])
                        title_ru = escape_xml(title_ru[:255])

                        # 5. Очищення та форматування описів
                        desc_ua_el = elem.find("description_ua")
                        desc_ru_el = elem.find("description")
                        desc_ua_raw = desc_ua_el.text if desc_ua_el is not None and desc_ua_el.text else ""
                        desc_ru_raw = desc_ru_el.text if desc_ru_el is not None and desc_ru_el.text else ""

                        if not desc_ua_raw:
                            desc_ua_raw = desc_ru_raw
                        if not desc_ru_raw:
                            desc_ru_raw = desc_ua_raw

                        vendor_el = elem.find("vendor")
                        vendor = escape_xml(vendor_el.text.strip() if vendor_el is not None and vendor_el.text else "")

                        desc_ua = clean_description_html(desc_ua_raw, title=title_ua, vendor=vendor)
                        desc_ru = clean_description_html(desc_ru_raw, title=title_ru, vendor=vendor)

                        # 6. Фотографії (1-12 шт, валідні URL без пробілів та кирилиці)
                        pictures = []
                        for pic in elem.findall("picture") + elem.findall("image"):
                            purl = (pic.text or "").strip()
                            if purl and " " not in purl and not re.search(r'[\u0400-\u04FF]', purl):
                                pictures.append(escape_xml(purl))
                                if len(pictures) >= 12:
                                    break

                        if not pictures:
                            stats["invalid_offers"] += 1
                            elem.clear()
                            while elem.getprevious() is not None:
                                del elem.getparent()[0]
                            continue

                        # 7. Країна, штрихкод
                        country_el = elem.find("country")
                        country = escape_xml(country_el.text.strip() if country_el is not None and country_el.text else "")

                        barcode_el = elem.find("barcode")
                        barcode = escape_xml(barcode_el.text.strip() if barcode_el is not None and barcode_el.text else "")

                        # 8. Характеристики з авто-підгонкою під базу MAUDAU
                        raw_params = []
                        for param in elem.findall("param"):
                            pname = param.get("name", "").strip()
                            pval = (param.text or "").strip()
                            if pname and pval:
                                raw_params.append((pname, pval))

                        offer_id = escape_attr(f"{prefix}{raw_id}")
                        if offer_id in seen_offer_ids:
                            stats["duplicate_offers"] += 1
                            elem.clear()
                            while elem.getprevious() is not None:
                                del elem.getparent()[0]
                            continue

                        _, portal_id = get_category_info(prefixed_cat_id, default_name=cat_name_raw)

                        # 8.1 Layer 3: точкові SKU-перевизначення та семантична політика MAUDAU
                        sku_pid = sku_overrides.get(offer_id)
                        if sku_pid == "__EXCLUDE__":
                            stats["excluded_category_offers"] += 1
                            elem.clear()
                            while elem.getprevious() is not None:
                                del elem.getparent()[0]
                            continue

                        if sku_pid and sku_pid in portal_index["portal_meta"]:
                            target_pid = sku_pid
                        elif portal_id:
                            target_pid = apply_maudau_semantic_policy(
                                portal_id,
                                title_ua,
                                params=raw_params,
                                desc=desc_ua,
                                portal_index=portal_index,
                            )
                        else:
                            target_pid = None

                        if target_pid and target_pid != portal_id and target_pid in portal_index["portal_meta"]:
                            virt_cid = f"{prefixed_cat_id}_p{target_pid}"
                            target_name = portal_index["portal_meta"][target_pid]["name_uk"]
                            if virt_cid not in all_categories:
                                all_categories[virt_cid] = (target_name, prefixed_cat_id)
                            dynamic_cat_overrides[virt_cid] = (target_name, target_pid)
                            prefixed_cat_id = virt_cid
                            portal_id = target_pid

                        norm_params = normalize_parameters(
                            raw_params,
                            vendor=vendor,
                            country=country,
                            portal_id=portal_id
                        )

                        # 9. Унікальність offer id
                        seen_offer_ids.add(offer_id)

                        # 10. Запис кандидата у тимчасовий буфер
                        cat_direct_counts[prefixed_cat_id] += 1
                        supplier_candidates += 1
                        stats["candidate_offers"] += 1

                        out_temp.write(f"###OFFER:{prefixed_cat_id}\n")
                        final_avail = "false" if (is_forced_oos or is_force_all_out_of_stock()) else "true"
                        out_temp.write(f'        <offer id="{offer_id}" available="{final_avail}">\n')
                        out_temp.write(f'            <price>{final_price}</price>\n')
                        if old_price > final_price:
                            out_temp.write(f'            <price_old>{old_price}</price_old>\n')
                        out_temp.write('            <currencyId>UAH</currencyId>\n')
                        out_temp.write(f'            <categoryId>{prefixed_cat_id}</categoryId>\n')

                        for pic_url in pictures:
                            out_temp.write(f'            <picture>{pic_url}</picture>\n')

                        out_temp.write(f'            <name_ua>{title_ua}</name_ua>\n')
                        out_temp.write(f'            <name_ru>{title_ru}</name_ru>\n')
                        out_temp.write(f'            <description_ua><![CDATA[{desc_ua}]]></description_ua>\n')
                        out_temp.write(f'            <description_ru><![CDATA[{desc_ru}]]></description_ru>\n')

                        if vendor:
                            out_temp.write(f'            <vendor>{vendor}</vendor>\n')
                        if country:
                            out_temp.write(f'            <country>{country}</country>\n')
                        if barcode:
                            out_temp.write(f'            <barcode>{barcode}</barcode>\n')

                        for pname, pval in norm_params:
                            clean_pname = escape_attr(pname)
                            clean_pval = escape_xml(pval)
                            out_temp.write(f'            <param name="{clean_pname}">{clean_pval}</param>\n')

                        out_temp.write('        </offer>\n')
                        out_temp.write('###END_OFFER\n')

                        elem.clear()
                        while elem.getprevious() is not None:
                            del elem.getparent()[0]

                        if supplier_offers_count % 10000 == 0 or (time.time() - last_log_time > 15):
                            print(f"  [STREAM {s_name}] Оброблено: {supplier_offers_count} товарів | Кандидатів: {supplier_candidates}")
                            last_log_time = time.time()

                raw_file_stream.close()
                print(f"  Успішно оброблено {s_name}: всього {supplier_offers_count}, пройшло фільтри {supplier_candidates}")

            except Exception as e:
                print(f"  [ПОМИЛКА] Не вдалося обробити {s_name}: {e}")

    print("\n[КРОК 2/3] Фільтрація категорій (< 3 товарів) та побудова дерева категорій...")

    parent_cids = {pid for _, pid in all_categories.values() if pid and pid in all_categories}

    named_categories = set()
    category_names_cache: Dict[str, Tuple[str, Optional[str]]] = {}
    for cid, (raw_cname, _) in all_categories.items():
        if cid in dynamic_cat_overrides:
            name_ua, portal_id = dynamic_cat_overrides[cid]
        else:
            name_ua, portal_id = get_category_info(cid, default_name=raw_cname)
        clean_name_ua = (name_ua or "").strip()
        if clean_name_ua:
            named_categories.add(cid)
            category_names_cache[cid] = (clean_name_ua, portal_id)

    thin_cat_ids = {
        cid for cid, count in cat_direct_counts.items()
        if (count < 3 and cid not in parent_cids and cid not in dynamic_cat_overrides) or (cid not in named_categories)
    }

    stats["categories_pruned_thin"] = len(thin_cat_ids)
    print(f"  Знайдено тонких/невалідних категорій: {len(thin_cat_ids)}")

    valid_cat_ids = {cid for cid, count in cat_direct_counts.items() if cid not in thin_cat_ids}

    # Публікуємо лише активні категорії з прямими товарами (без порожніх предків,
    # чиї non-leaf portal_id викликають ручне зіставлення при імпорті в MAUDAU).
    final_cat_ids: Set[str] = {cid for cid in valid_cat_ids if cid in named_categories}

    stats["categories_total"] = len(all_categories)
    stats["categories_final"] = len(final_cat_ids)

    print(f"  Всього категорій у джерелах: {stats['categories_total']}")
    print(f"  Фінальних категорій у фіді (активні >= 3, без порожніх предків): {stats['categories_final']}")

    print("\n[КРОК 3/3] Запис підсумкового XML та генерація GZIP архіву...")

    cur_date = datetime.now().strftime("%Y-%m-%d %H:%M")

    with open(output_file, "w", encoding="utf-8") as out:
        out.write('<?xml version="1.0" encoding="UTF-8"?>\n')
        out.write(f'<yml_catalog date="{cur_date}">\n')
        out.write('    <shop>\n')
        out.write('        <name>MAUDAU Store</name>\n')
        out.write('        <company>MAUDAU Store</company>\n')
        out.write('        <url>https://maudau.com.ua</url>\n')
        out.write('        <currencies>\n')
        out.write('            <currency id="UAH" rate="1"/>\n')
        out.write('        </currencies>\n')
        out.write('        <categories>\n')

        for cid in sorted(list(final_cat_ids)):
            name_ua, portal_id = category_names_cache.get(cid, ("", None))
            if not name_ua:
                continue

            _, pid = all_categories.get(cid, ("", None))
            our_pid = pid if pid and pid in final_cat_ids else None
            cat_xml = format_category_xml(cid, name_ua, portal_id=portal_id, parent_id=our_pid)
            out.write(f'            {cat_xml}\n')

            if portal_id:
                stats["categories_mapped_portal_id"] += 1

        out.write('        </categories>\n')
        out.write('        <offers>\n')

        with open(temp_offers_path, "r", encoding="utf-8") as in_temp:
            cur_cat_id = None
            offer_buffer = []

            for line in in_temp:
                if line.startswith("###OFFER:"):
                    cur_cat_id = line[9:].strip()
                    offer_buffer = []
                elif line.startswith("###END_OFFER"):
                    if cur_cat_id and cur_cat_id in final_cat_ids and cur_cat_id not in thin_cat_ids:
                        out.write("".join(offer_buffer))
                        stats["published_offers"] += 1
                    else:
                        stats["thin_offers_removed"] += 1
                    cur_cat_id = None
                    offer_buffer = []
                else:
                    offer_buffer.append(line)

        out.write('        </offers>\n')
        out.write('    </shop>\n')
        out.write('</yml_catalog>\n')

    if os.path.exists(temp_offers_path):
        os.remove(temp_offers_path)

    gz_output_file = output_file + ".gz"
    with open(output_file, "rb") as f_in:
        with gzip.open(gz_output_file, "wb", compresslevel=6) as f_out:
            shutil.copyfileobj(f_in, f_out)

    elapsed = time.time() - start_time
    file_size_mb = os.path.getsize(output_file) / (1024 * 1024)
    gz_size_mb = os.path.getsize(gz_output_file) / (1024 * 1024)

    print("\n" + "=" * 75)
    print("ГЕНЕРАЦІЮ ЗАВЕРШЕНО УСПІШНО!")
    print(f"Час виконання: {elapsed:.2f} сек")
    print(f"Розмір згенерованого XML: {file_size_mb:.2f} МБ (GZIP: {gz_size_mb:.2f} МБ)")
    print("-" * 75)
    print(f"Всього товарів у джерелах: {stats['total_source_offers']}")
    print(f"Відсіяно не в наявності (available != true): {stats['out_of_stock_offers']}")
    print(f"Відсіяно заборонених категорій (ролети/тарілки): {stats['excluded_category_offers']}")
    print(f"Відсіяно за ціною (< 300 / < 350 грн на MAUDAU): {stats['below_min_price_offers']}")
    print(f"Відсіяно аномально низьких цін (помилок постачальника): {stats['anomaly_price_offers']}")
    print(f"Відсіяно з категорій з < 3 товарів / без назви: {stats['thin_offers_removed']}")
    print(f"Відсіяно некоректних (без фото/назви/категорії): {stats['invalid_offers']}")
    print(f"Відсіяно дублів ID: {stats['duplicate_offers']}")
    print(f"Відсіяно дублів назв всередині постачальників: {stats['duplicate_title_offers']}")
    print(f"ОПУБЛІКОВАНО ТОВАРІВ У ФІДІ: {stats['published_offers']}")
    print(f"Категорій у фіді: {stats['categories_final']} (з прив'язаним portal_id: {stats['categories_mapped_portal_id']})")
    print(f"Видалено тонких/некоректних категорій: {stats['categories_pruned_thin']}")
    print("=" * 75)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="MAUDAU Multi-Supplier Feed Generator")
    parser.add_argument("--force", action="store_true", help="Force refresh cache from network")
    args = parser.parse_args()
    generate_maudau_feed(SOURCES, output_file="maudau_feed.xml", force_refresh=args.force)
