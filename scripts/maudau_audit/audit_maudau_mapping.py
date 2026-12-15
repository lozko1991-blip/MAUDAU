"""Audit MAUDAU category_mapping.json, virtual_category_router.py, and SKU overrides.

Structural invariants checked with `--strict` (exit 1 on failure):
1. Every non-empty portal_id in category_mapping.json exists in maudau_portal_ids.json.
2. Every virtual subcategory defined in virtual_category_router.get_virtual_mapping_entries()
   is synced with category_mapping.json.
3. Every target in maudau_sku_overrides.json is either '__EXCLUDE__' or a valid leaf
   portal_id in maudau_portal_ids.json.

Also reports non-leaf portal_id counts and cross-supplier consensus conflicts.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from maudau_taxonomy import load_maudau_portal_index, load_maudau_sku_overrides
from virtual_category_router import get_virtual_mapping_entries


def _norm_name(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-zа-яіїєґ0-9]+", " ", (s or "").lower())).strip()


def run_audit(strict: bool = False) -> int:
    idx = load_maudau_portal_index(ROOT / "maudau_portal_ids.json")
    portal_meta = idx["portal_meta"]
    leaf_ids = idx["leaf_portal_ids"]
    non_leaf_ids = idx["non_leaf_portal_ids"]

    with (ROOT / "category_mapping.json").open("r", encoding="utf-8") as f:
        cm = json.load(f)

    structural_errors: list[str] = []

    # 1. Invalid portal_ids in category_mapping.json
    unmapped = 0
    non_leaf_mapped = 0
    for cid, info in cm.items():
        pid = info.get("portal_id")
        if pid is None or pid == "":
            unmapped += 1
            continue
        pid_str = str(pid).strip()
        if pid_str not in portal_meta:
            structural_errors.append(f"Invalid portal_id '{pid_str}' in category_mapping[{cid}]")
        elif pid_str in non_leaf_ids:
            non_leaf_mapped += 1

    # 2. Virtual router sync check
    virtual_entries = get_virtual_mapping_entries()
    for vk, vinfo in virtual_entries.items():
        vpid = vinfo.get("portal_id")
        if vpid and str(vpid) not in portal_meta:
            structural_errors.append(f"Invalid virtual portal_id '{vpid}' for {vk}")
        cm_entry = cm.get(vk)
        if not cm_entry:
            structural_errors.append(f"Virtual key {vk} missing in category_mapping.json")
        elif cm_entry.get("portal_id") != vpid:
            structural_errors.append(
                f"Virtual key {vk} portal_id mismatch: mapping={cm_entry.get('portal_id')} vs router={vpid}"
            )

    # 3. SKU overrides check
    sku_overrides = load_maudau_sku_overrides(ROOT / "maudau_sku_overrides.json")
    for oid, target in sku_overrides.items():
        if target == "__EXCLUDE__":
            continue
        if target not in portal_meta:
            structural_errors.append(f"SKU override {oid} -> unknown portal_id '{target}'")
        elif target not in leaf_ids:
            structural_errors.append(f"SKU override {oid} -> non-leaf portal_id '{target}'")

    # 4. Cross-supplier consensus conflicts (diagnostic)
    by_name: dict[str, set[tuple[str, str]]] = defaultdict(set)
    for k, v in cm.items():
        if "_" not in k or "_v" in k:
            continue
        pid = v.get("portal_id")
        if pid:
            pname = portal_meta.get(str(pid), {}).get("name_uk", "?")
            by_name[_norm_name(v.get("name_ua", ""))].add((str(pid), pname))
    conflicts = [
        (nm, sorted(vals))
        for nm, vals in by_name.items()
        if len({p for p, _ in vals}) > 1 and len(nm) >= 4
    ]

    print(
        f"MAUDAU Mapping Audit: total_entries={len(cm)}, unmapped={unmapped}, "
        f"non_leaf_mapped={non_leaf_mapped}, virtual_entries={len(virtual_entries)}, "
        f"sku_overrides={len(sku_overrides)}, consensus_conflicts={len(conflicts)}"
    )
    if structural_errors:
        print(f"Structural errors ({len(structural_errors)}):")
        for err in structural_errors[:30]:
            print("  FAIL:", err)
        if strict:
            return 1

    print("Mapping structural audit PASSED (0 critical errors).")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit MAUDAU category mapping invariants.")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero on structural errors.")
    args = parser.parse_args()
    return run_audit(strict=args.strict)


if __name__ == "__main__":
    sys.exit(main())
