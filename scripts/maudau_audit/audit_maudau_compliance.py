"""Strict MAUDAU XML compliance & semantic policy audit gate."""
from __future__ import annotations

import argparse
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from maudau_taxonomy import (
    _detect_gender,
    _detect_pet_species,
    _route_electric_kitchen,
    _strip_stove_compat,
    load_maudau_portal_index,
)

DEFAULT_XML = ROOT / "maudau_feed.xml"


def audit_xml(xml_path: Path, allow_missing: bool = False) -> int:
    if not xml_path.exists():
        msg = f"XML file not found: {xml_path}"
        if allow_missing:
            print(f"SKIP: {msg}")
            return 0
        print(f"ERROR: {msg}")
        return 1

    idx = load_maudau_portal_index(ROOT / "maudau_portal_ids.json")
    portal_meta = idx["portal_meta"]
    non_leaf_ids = idx["non_leaf_portal_ids"]

    errors: list[str] = []
    tree = ET.parse(str(xml_path))
    shop = tree.getroot().find("shop")
    if shop is None:
        print("ERROR: Missing <shop> element")
        return 1

    cats_el = shop.find("categories")
    offers_el = shop.find("offers")
    if cats_el is None or offers_el is None:
        print("ERROR: Missing <categories> or <offers>")
        return 1

    cats: dict[str, tuple[str, str, str]] = {}
    for c in cats_el.findall("category"):
        cid = (c.get("id") or "").strip()
        pid_attr = (c.get("portal_id") or "").strip()
        parent_id = (c.get("parentId") or "").strip()
        cname = (c.text or "").strip()
        if cid in cats:
            errors.append(f"Duplicate category id: {cid}")
        if pid_attr and pid_attr not in portal_meta:
            errors.append(f"Unknown portal_id={pid_attr} on category id={cid}")
        cats[cid] = (pid_attr, parent_id, cname)

    for cid, (_pid_attr, parent_id, _cname) in cats.items():
        if parent_id and parent_id not in cats:
            errors.append(f"Dangling parentId={parent_id} on category id={cid}")

    seen_offers: set[str] = set()
    dup_offers: list[str] = []
    dangling_refs = 0
    missing_pics = 0
    missing_names = 0
    bad_prices = 0
    semantic_leaks: list[tuple[str, str, str, str]] = []
    non_leaf_offer_count = 0
    total_offers = 0

    for o in offers_el.findall("offer"):
        total_offers += 1
        oid = (o.get("id") or "").strip()
        if oid in seen_offers:
            dup_offers.append(oid)
        seen_offers.add(oid)

        cid = (o.findtext("categoryId") or "").strip()
        if cid not in cats:
            dangling_refs += 1
            continue

        if not o.findall("picture"):
            missing_pics += 1
        title = (o.findtext("name_ua") or o.findtext("name") or "").strip()
        if not title:
            missing_names += 1

        try:
            price = float(o.findtext("price") or "0")
            if price <= 0:
                bad_prices += 1
            po_txt = o.findtext("price_old")
            if po_txt is not None and po_txt.strip() and float(po_txt) <= price:
                bad_prices += 1
        except ValueError:
            bad_prices += 1

        portal_id = cats[cid][0]
        if portal_id in non_leaf_ids:
            non_leaf_offer_count += 1

        if portal_id in ("2289", "2291"):
            g = _detect_gender(title)
            if (portal_id == "2289" and g == "male") or (portal_id == "2291" and g == "female"):
                semantic_leaks.append(("gender_bag", oid, portal_id, title[:65]))
        if portal_id in ("226", "227"):
            g = _detect_gender(title)
            if (portal_id == "226" and g == "male") or (portal_id == "227" and g == "female"):
                semantic_leaks.append(("gender_perfume", oid, portal_id, title[:65]))

        path_lower = (portal_meta.get(portal_id, {}).get("path") or "").lower()
        sp = _detect_pet_species(title)
        if ("для собак" in path_lower and "котів" not in path_lower and sp == "cat") or (
            ("для котів" in path_lower or "для кішок" in path_lower) and "собак" not in path_lower and sp == "dog"
        ):
            semantic_leaks.append(("pet_species", oid, portal_id, title[:65]))

        if "посуд" in path_lower and "техніка" not in path_lower and portal_id not in ("276", "1494"):
            routed = _route_electric_kitchen(_strip_stove_compat(title))
            if routed:
                semantic_leaks.append(("electric_in_cookware", oid, portal_id, title[:65]))

    if dup_offers:
        errors.append(f"Duplicate <offer id>: {len(dup_offers)} sample={dup_offers[:5]}")
    if dangling_refs:
        errors.append(f"Offers with dangling categoryId: {dangling_refs}")
    if missing_pics:
        errors.append(f"Offers without pictures: {missing_pics}")
    if missing_names:
        errors.append(f"Offers without name_ua: {missing_names}")
    if bad_prices:
        errors.append(f"Offers with invalid price or price_old <= price: {bad_prices}")
    if semantic_leaks:
        errors.append(f"Semantic leaks detected: {len(semantic_leaks)} sample={semantic_leaks[:10]}")

    print(
        f"MAUDAU XML Compliance: offers={total_offers}, categories={len(cats)}, "
        f"non_leaf_offers={non_leaf_offer_count}, semantic_leaks={len(semantic_leaks)}"
    )
    if errors:
        print("COMPLIANCE GATE FAILED:")
        for err in errors:
            print("  FAIL:", err)
        return 1

    print("COMPLIANCE GATE PASSED (0 errors).")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate generated MAUDAU XML compliance.")
    parser.add_argument("--xml", type=Path, default=DEFAULT_XML)
    parser.add_argument("--allow-missing", action="store_true")
    args = parser.parse_args()
    return audit_xml(args.xml, allow_missing=args.allow_missing)


if __name__ == "__main__":
    sys.exit(main())
