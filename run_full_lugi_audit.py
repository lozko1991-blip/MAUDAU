"""
FULL LUGI AUDIT & SYNC RUNNER
Verifies all 238 Lugi categories + virtual subcategories against maudau_portal_ids.json,
syncs category_mapping.json (with dual-key safety), and simulates routing across lugi.xml.
"""

import json
import os
import sys
from collections import Counter
import lxml.etree as ET

from lugi_domain_resolver import LUGI_MAPPINGS
from virtual_category_router import get_virtual_mapping_entries, resolve_virtual_category

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.abspath(__file__))


def main():
    with open(os.path.join(ROOT, "maudau_portal_ids.json"), encoding="utf-8") as f:
        catalog = json.load(f)

    with open(os.path.join(ROOT, "category_mapping.json"), encoding="utf-8") as f:
        mapping = json.load(f)

    # 1. Verify Lugi XML categories
    tree = ET.parse(os.path.join(ROOT, ".feed_cache", "lugi.xml"))
    xml_cats = {}
    for c in tree.findall(".//category"):
        cid = (c.get("id") or "").strip()
        pid = (c.get("parentId") or "").strip() or None
        xml_cats[cid] = ((c.text or "").strip(), pid)

    missing_in_resolver = set(xml_cats.keys()) - set(LUGI_MAPPINGS.keys())
    if missing_in_resolver:
        raise SystemExit(f"Missing Lugi categories in LUGI_MAPPINGS: {sorted(missing_in_resolver)}")

    # 2. Verify all portal_ids in LUGI_MAPPINGS exist in maudau_portal_ids.json
    invalid_pids = []
    for cid, info in LUGI_MAPPINGS.items():
        pid = str(info["portal_id"])
        if pid not in catalog:
            invalid_pids.append((cid, pid))
    if invalid_pids:
        raise SystemExit(f"Invalid portal_ids in LUGI_MAPPINGS: {invalid_pids}")

    # 3. Sync Lugi base categories into category_mapping.json
    added_prefixed = 0
    added_raw = 0
    for cid, info in LUGI_MAPPINGS.items():
        pkey = f"3333_{cid}"
        _, xml_parent = xml_cats.get(cid, ("", None))
        entry = {
            "name_ua": info["name_ua"],
            "portal_id": str(info["portal_id"]),
        }
        if xml_parent and xml_parent in xml_cats:
            entry["parentId"] = f"3333_{xml_parent}"
        elif "parentId" in entry:
            entry.pop("parentId", None)
        mapping[pkey] = entry
        added_prefixed += 1

        # Add raw dual-key only if not already claimed by another supplier's twin
        if cid not in mapping:
            mapping[cid] = {
                "name_ua": info["name_ua"],
                "portal_id": str(info["portal_id"]),
            }
            if xml_parent and xml_parent in xml_cats:
                mapping[cid]["parentId"] = xml_parent
            added_raw += 1
        elif mapping[cid].get("parentId") == "135" and "135" not in mapping:
            mapping[cid].pop("parentId", None)

    # 4. Sync all virtual subcategories (Lugi + existing suppliers)
    virt_entries = get_virtual_mapping_entries()
    invalid_virt = [(k, v["portal_id"]) for k, v in virt_entries.items() if str(v["portal_id"]) not in catalog]
    if invalid_virt:
        raise SystemExit(f"Invalid portal_ids in virtual_category_router: {invalid_virt}")

    for vk, ventry in virt_entries.items():
        mapping[vk] = ventry

    with open(os.path.join(ROOT, "category_mapping.json"), "w", encoding="utf-8") as f:
        json.dump(mapping, f, ensure_ascii=False, indent=2)

    # 5. Simulate virtual routing over all available Lugi offers
    all_categories = {f"3333_{cid}": (name, f"3333_{pid}" if pid else None) for cid, (name, pid) in xml_cats.items()}
    routed_counts = Counter()
    virtual_hits = 0
    total_avail = 0
    for o in tree.findall(".//offer"):
        if o.get("available") != "true":
            continue
        total_avail += 1
        raw_cid = (o.findtext("categoryId") or "").strip()
        title = (o.findtext("name_ua") or o.findtext("name") or "").strip()
        base_cid = f"3333_{raw_cid}"
        final_cid = resolve_virtual_category(base_cid, title, all_categories)
        if final_cid != base_cid:
            virtual_hits += 1
        routed_counts[final_cid] += 1

    leaf_count = sum(1 for v in LUGI_MAPPINGS.values() if v.get("is_leaf"))
    print(f"Lugi categories verified: {len(xml_cats)}/238 (leaves: {leaf_count}, parents: {len(xml_cats)-leaf_count})")
    print(f"Synced: {added_prefixed} prefixed (3333_*), {added_raw} new raw keys, {len(virt_entries)} virtual subcategories")
    print(f"Simulation on {total_avail} available Lugi offers: {virtual_hits} routed to virtual subcategories across {len(routed_counts)} target categories")


if __name__ == "__main__":
    main()
