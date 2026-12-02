"""
FULL ROYALTOYS AUDIT & SYNC RUNNER
Verifies all 360 RoyalToys categories + virtual subcategories against maudau_portal_ids.json,
syncs category_mapping.json (with dual-key parity for cat_prefix=""), and simulates routing.
"""

import json
import os
import sys
from collections import Counter
import lxml.etree as ET

from royaltoys_domain_resolver import ROYALTOYS_MAPPINGS
from virtual_category_router import get_virtual_mapping_entries, resolve_virtual_category

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.abspath(__file__))


def main():
    with open(os.path.join(ROOT, "maudau_portal_ids.json"), encoding="utf-8") as f:
        catalog = json.load(f)

    with open(os.path.join(ROOT, "category_mapping.json"), encoding="utf-8") as f:
        mapping = json.load(f)

    tree = ET.parse(os.path.join(ROOT, ".feed_cache", "royal-toys.xml"))
    xml_cats = {}
    for c in tree.findall(".//category"):
        cid = (c.get("id") or "").strip()
        pid = (c.get("parentId") or "").strip() or None
        xml_cats[cid] = ((c.text or "").strip(), pid)

    missing = set(xml_cats.keys()) - set(ROYALTOYS_MAPPINGS.keys())
    if missing:
        raise SystemExit(f"Missing RoyalToys categories: {sorted(missing)}")

    invalid = [(cid, str(info["portal_id"])) for cid, info in ROYALTOYS_MAPPINGS.items() if str(info["portal_id"]) not in catalog]
    if invalid:
        raise SystemExit(f"Invalid portal_ids in ROYALTOYS_MAPPINGS: {invalid}")

    added_raw = 0
    added_prefixed = 0
    for cid, info in ROYALTOYS_MAPPINGS.items():
        _, xml_parent = xml_cats.get(cid, ("", None))
        pid_str = str(info["portal_id"])

        raw_entry = {"name_ua": info["name_ua"], "portal_id": pid_str}
        if xml_parent and xml_parent in xml_cats:
            raw_entry["parentId"] = xml_parent
        mapping[cid] = raw_entry
        added_raw += 1

        pref_entry = {"name_ua": info["name_ua"], "portal_id": pid_str}
        if xml_parent and xml_parent in xml_cats:
            pref_entry["parentId"] = f"5555_{xml_parent}"
        mapping[f"5555_{cid}"] = pref_entry
        added_prefixed += 1

    virt_entries = get_virtual_mapping_entries()
    invalid_virt = [(k, v["portal_id"]) for k, v in virt_entries.items() if str(v["portal_id"]) not in catalog]
    if invalid_virt:
        raise SystemExit(f"Invalid portal_ids in virtual_category_router: {invalid_virt}")
    for vk, ventry in virt_entries.items():
        mapping[vk] = ventry

    with open(os.path.join(ROOT, "category_mapping.json"), "w", encoding="utf-8") as f:
        json.dump(mapping, f, ensure_ascii=False, indent=2)

    all_categories = dict(xml_cats)
    routed_counts = Counter()
    virtual_hits = 0
    total_avail = 0
    for o in tree.findall(".//offer"):
        if o.get("available") != "true":
            continue
        total_avail += 1
        raw_cid = (o.findtext("categoryId") or "").strip()
        title = (o.findtext("name_ua") or o.findtext("name") or "").strip()
        final_cid = resolve_virtual_category(raw_cid, title, all_categories)
        if final_cid != raw_cid:
            virtual_hits += 1
        routed_counts[final_cid] += 1

    leaf_count = sum(1 for v in ROYALTOYS_MAPPINGS.values() if v.get("is_leaf"))
    print(f"RoyalToys categories verified: {len(xml_cats)}/360 (leaves: {leaf_count}, parents: {len(xml_cats)-leaf_count})")
    print(f"Synced: {added_raw} raw (<cid>), {added_prefixed} prefixed (5555_<cid>), {len(virt_entries)} virtual subcategories")
    print(f"Simulation on {total_avail} available RoyalToys offers: {virtual_hits} routed to virtual subcategories across {len(routed_counts)} target categories")


if __name__ == "__main__":
    main()
