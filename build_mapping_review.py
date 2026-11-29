# Builds the human review workflow for category mapping decisions:
#   mapping_review.xlsx      - review queue (evidence + candidates + empty decision columns)
#   mapping_quarantine.json  - locked pairs (locked until a human decision is applied)
# Sources: Помилки Maudau.xlsx (rejections), .feed_cache (product titles),
#          category_mapping.json, maudau_portal_ids.json (official catalog snapshot).
# NOTHING here decides a mapping: candidates are deterministic text matches only;
# the decision columns are filled by a human via apply_mapping_decisions.py.
import argparse
import collections
import glob
import io
import json
import os
import re
from datetime import datetime

import lxml.etree as ET
import openpyxl
from openpyxl.styles import Font

from maudau_xml_generator import SanitizedBytesReader

ROOT = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(ROOT, ".feed_cache")
REVIEW_XLSX = os.path.join(ROOT, "mapping_review.xlsx")
QUARANTINE_JSON = os.path.join(ROOT, "mapping_quarantine.json")

PREFIX_BY_SID = {
    "yavshoke": "321_", "opt-drop": "1000_", "dropt": "2010_", "aveon": "3001_",
    "websklad": "9999_", "royal-toys": "5555_", "lugi": "3333_", "forus": "1100_",
    "posudograd": "7777_",
}
STOPWORDS = {
    "для", "та", "і", "інші", "в", "у", "з", "на", "по", "до", "від", "від", "не",
    "ін", "the", "and", "of", "for", "товари", "дому", "каталог", "категорія",
}


def norm(s):
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def tokens(s):
    return {t for t in re.split(r"[^\w]+", norm(s)) if t and t not in STOPWORDS}


def load_json(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return json.load(f)


def errors_file():
    for f in glob.glob(os.path.join(ROOT, "*.xlsx")):
        base = os.path.basename(f)
        if base.startswith("~$"):
            continue
        if base[0] == "П" and base.endswith("Maudau.xlsx"):
            return f
    raise SystemExit("Помилки Maudau.xlsx not found")


def load_rejections():
    """sku(prefixed) -> {title, main_category} for every rejected product."""
    wb = openpyxl.load_workbook(errors_file(), read_only=True, data_only=True)
    ws = wb.worksheets[0]
    out = {}
    for r in ws.iter_rows(values_only=True):
        if not r or len(r) < 12 or not r[11] or r[6] is None:
            continue
        sku = str(r[6]).strip()
        if "_" in sku:
            out[sku] = {"title": str(r[1] or "").strip(), "main_cat": str(r[3] or "").strip()}
    return out


def scan_caches(rejected):
    """Returns (groups, cat_names): groups[(sid, raw_cid)] = [sku...],
    cat_names[(sid, raw_cid)] = supplier category name."""
    groups = collections.defaultdict(list)
    cat_names = {}
    for cf in glob.glob(os.path.join(CACHE, "*.xml")):
        sid = os.path.splitext(os.path.basename(cf))[0]
        prefix = PREFIX_BY_SID.get(sid)
        if prefix is None:
            continue
        wanted = {s[len(prefix):]: s for s in rejected if s.startswith(prefix)}
        try:
            with open(cf, "rb") as raw:
                stream = io.BufferedReader(SanitizedBytesReader(raw, chunk_size=262144))
                for _ev, el in ET.iterparse(stream, events=("end",), recover=True, huge_tree=True):
                    if el.tag not in ("category", "offer"):
                        continue
                    if el.tag == "category":
                        cat_names[(sid, el.get("id") or "")] = (el.text or "").strip()
                        el.clear()
                    else:
                        oid = el.get("id") or ""
                        if oid in wanted:
                            c = el.find("categoryId")
                            if c is not None and c.text:
                                groups[(sid, c.text.strip())].append(wanted[oid])
                        el.clear()
                        while el.getprevious() is not None:
                            del el.getparent()[0]
        except Exception as e:
            print(f"  parse error {sid}: {e}")
    return groups, cat_names


def candidate_rows(sup_name, titles, catalog, current_portal, limit=3):
    """Deterministic candidates: normalized name match + token overlap with
    the official name and path. No model, no invention - text matching only."""
    n_name = tokens(sup_name)
    n_titles = set().union(*(tokens(t) for t in titles)) if titles else set()
    scored = []
    for pid, info in catalog.items():
        off_name = info.get("name_uk", "")
        off_path = info.get("path", "")
        n_off = tokens(off_name)
        n_all = n_off | tokens(off_path)
        if not n_off:
            continue
        exact = norm(sup_name) == norm(off_name)
        jacc = len(n_name & n_off) / len(n_name | n_off) if n_name | n_off else 0.0
        cov = len(n_name & n_off) / len(n_name) if n_name else 0.0
        tcov = len(n_titles & n_off) / len(n_off) if n_titles and n_off else 0.0
        score = 10.0 * exact + 4.0 * jacc + 3.0 * cov + 1.5 * tcov
        if score <= 0:
            continue
        match = "exact" if exact else ("fuzzy" if (jacc or tcov) else "none")
        scored.append((score, pid, off_name, off_path, match))
    scored.sort(key=lambda x: (-x[0], int(x[1])))
    top = scored[:limit]
    if current_portal and current_portal not in [t[1] for t in top]:
        info = catalog.get(str(current_portal), {})
        top.append((-1.0, str(current_portal), info.get("name_uk", "?"),
                    info.get("path", "?"), "поточний"))
    return top


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build-quarantine", action="store_true",
                    help="write mapping_quarantine.json from current rejections")
    args = ap.parse_args()

    mapping = load_json("category_mapping.json")
    catalog = load_json("maudau_portal_ids.json")
    try:
        decided = set(load_json("mapping_decisions.json"))
    except (FileNotFoundError, json.JSONDecodeError):
        decided = set()
    rejected = load_rejections()
    groups, cat_names = scan_caches(rejected)
    # Already-decided categories are out of the queue (progress = queue shrinking)
    groups = {k: v for k, v in groups.items()
              if f"{PREFIX_BY_SID[k[0]]}{k[1]}" not in decided}
    print(f"rejected skus: {len(rejected)}, groups: {len(groups)} (undecided)")

    rows = []
    for (sid, raw_cid), skus in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        prefix = PREFIX_BY_SID[sid]
        prefixed = f"{prefix}{raw_cid}"
        sup_name = cat_names.get((sid, raw_cid), "?")
        entry = mapping.get(prefixed)
        cur_portal = str(entry.get("portal_id")) if entry and entry.get("portal_id") else ""
        our_name = entry.get("name_ua", "") if entry else "<немає в мапінгу>"
        off = catalog.get(cur_portal, {})
        off_name = off.get("name_uk", "")
        off_path = off.get("path", "")
        # Class B: our name matches the official one -> mapping looks right,
        # rejections are product-level (see PRODUCTS_REVIEW).
        class_b = bool(off_name) and norm(our_name) == norm(off_name)
        titles = [rejected[s]["title"] for s in skus]
        cands = candidate_rows(sup_name, titles, catalog, cur_portal)
        cand_str = " | ".join(f"{pid}:{nm} [{mt}] ({ps})" for _s, pid, nm, ps, mt in cands)
        rows.append({
            "cnt": len(skus), "sid": sid, "prefixed": prefixed, "sup_name": sup_name,
            "titles": "\n".join(t[:120] for t in titles[:8]),
            "our_name": our_name, "cur_portal": cur_portal,
            "off_name": off_name, "off_path": off_path,
            "class": "B_ТОВАРИ" if class_b else "A_МАПІНГ",
            "cand": cand_str,
            "products": ", ".join(skus[:50]) + (f" ...+{len(skus)-50}" if len(skus) > 50 else ""),
        })

    if args.build_quarantine:
        q = {}
        for r in rows:
            q[r["prefixed"]] = {
                "supplier": r["sid"],
                "locked_portal": r["cur_portal"],
                "rejections": r["cnt"],
                "class": "B" if r["class"].startswith("B") else "A",
                "reason": f"{r['cnt']} відмов модератора: товар не відповідає категорії",
            }
        with open(QUARANTINE_JSON, "w", encoding="utf-8") as f:
            json.dump(q, f, ensure_ascii=False, indent=1, sort_keys=True)
        print(f"quarantine written: {len(q)} locked pairs")

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "QUEUE"
    headers = [
        "CNT", "SUPPLIER", "CAT_ID", "SUPPLIER_CATEGORY",
        "SAMPLE_TITLES_ВІДХИЛЕНІ", "OUR_NAME", "CURRENT_PORTAL",
        "OFFICIAL_NAME", "OFFICIAL_PATH", "CLASS",
        "CANDIDATES_top3", "PRODUCTS_REVIEW",
        "NEW_PORTAL_ID", "KEEP", "SKIP", "NOTE",
    ]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for r in rows:
        ws.append([r["cnt"], r["sid"], r["prefixed"], r["sup_name"], r["titles"],
                   r["our_name"], r["cur_portal"], r["off_name"], r["off_path"],
                   r["class"], r["cand"], r["products"], "", "", "", ""])
    ws.freeze_panes = "A2"
    for col, w in {"A": 6, "B": 11, "C": 16, "D": 34, "E": 60, "F": 30, "G": 8,
                   "H": 26, "I": 44, "J": 10, "K": 70, "L": 40, "M": 14, "N": 6,
                   "O": 6, "P": 30}.items():
        ws.column_dimensions[col].width = w

    wsc = wb.create_sheet("КАТАЛОГ_MAUDAU")
    wsc.append(["PORTAL_ID", "NAME_UK", "PATH"])
    for cell in wsc[1]:
        cell.font = Font(bold=True)
    for pid in sorted(catalog, key=int):
        wsc.append([int(pid), catalog[pid].get("name_uk", ""), catalog[pid].get("path", "")])
    wsc.freeze_panes = "A2"
    wsc.column_dimensions["A"].width = 12
    wsc.column_dimensions["B"].width = 44
    wsc.column_dimensions["C"].width = 70

    wi = wb.create_sheet("ІНСТРУКЦІЯ")
    for line in [
        "ПРАВИЛА ПІДБОРУ КАТЕГОРІЙ (заповнює ТІЛЬКИ ЛЮДИНА):",
        "1. Заповніть РОВНО ОДНУ колонку рішення на рядок: NEW_PORTAL_ID / KEEP / SKIP.",
        "2. NEW_PORTAL_ID - цифра з аркуша КАТАЛОГ_MAUDAU (VLOOKUP/PoШук).",
        "   Кандидати у колонці CANDIDATES - лише текстові збіги, це НЕ рекомендація.",
        "3. SKIP - у каталозі MAUDAU немає придатної полиці: portal_id не ставиться",
        "   (краще не публікувати, ніж поставити на хибну полицю).",
        "4. KEEP - перевірив і підтверджую поточний portal.",
        "5. CLASS=B - мапінг збігається з каталогом, проблема в ТОВАРАХ: бачите їх у",
        "   PRODUCTS_REVIEW; рішення щодо виключення приймаємо окремо.",
        "6. Після заповнення: python apply_mapping_decisions.py",
        "   Потім: python -m unittest discover tests (має бути OK) і коміт.",
        "НІКОЛИ не редагуйте category_mapping.json руками між кроками 6 -",
        "карантин-тест заблокує несанкціоновану зміну.",
    ]:
        wi.append([line])

    wb.save(REVIEW_XLSX)
    print(f"review written: {REVIEW_XLSX} ({len(rows)} rows)")
    print("class split:", collections.Counter(r["class"] for r in rows))


if __name__ == "__main__":
    main()
