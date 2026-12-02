"""
DEEP BATCH-OF-3 AUDIT & UPGRADE RUNNER FOR FORUS (1100_)
Applies verified leaf upgrades from maudau_portal_ids.json (Категорії MAUDAU.xlsx),
records SKIP for unmappable kigurumi, and syncs virtual subcategories.
"""

import json
import os
import sys
from datetime import datetime
from virtual_category_router import get_virtual_mapping_entries

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.abspath(__file__))

FORUS_UPDATES = {
    "1100_00712": ("Підставки та тримачі", "1540"),
    "1100_007122": ("Настінні ключниці", "1548"),
    "1100_00713": ("Інтерактивні іграшки", "126"),
    "1100_007130": ("Оригінальні скарбнички", "1562"),
    "1100_007138": ("Прикольні подарунки", "1814"),
    "1100_007157": ("Товари для немовлят", "108"),
    "1100_007159": ("Скретч-карти світу", "3028"),
    "1100_007162": ("Креативні настінні вішалки", "1406"),
    "1100_007179": ("Листівки та конвертики", "2373"),
    "1100_007183": ("Підставки під біжутерію", "2076"),
    "1100_00719": ("Світильники та нічники", "852"),
    "1100_00720": ("Оригінальні будильники", "1541"),
    "1100_007202": ("Постери", "2057"),
    "1100_007206": ("Будильники механіка", "1541"),
    "1100_00721": ("Краса і здоров'я", "1255"),
    "1100_007212": ("Гамаки", "715"),
    "1100_007213": ("Вічні календарі", "1058"),
    "1100_00722": ("Все для кухні", "1500"),
    "1100_007230": ("Подарункові пакети", "2910"),
    "1100_007237": ("Печиво з передбаченнями", "1228"),
    "1100_007255": ("Карнавальні маски", "2099"),
    "1100_007265": ("Маски для сну", "1528"),
    "1100_007268": ("Кухонне приладдя", "269"),
    "1100_007277": ("Карнавальні головні убори", "2099"),
    "1100_007296": ("Солом'яні капелюхи", "2578"),
    "1100_007328": ("Карнавальні костюми для дорослих", "2099"),
    "1100_007333": ("Перуки", "2099"),
    "1100_007337": ("Маскарадні крила", "2099"),
    "1100_007347": ("Гачки-вішалки для одягу", "1406"),
    "1100_007362": ("Настільні годинники", "1541"),
    "1100_007370": ("Подарункові коробки", "2692"),
    "1100_007376": ("Мудборди", "3786"),
    "1100_007380": ("Металеві таблички", "1550"),
    "1100_00745": ("Для дачі", "2248"),
    "1100_00765": ("Пляж і басейн", "713"),
    "1100_00782": ("Весела канцелярія", "1050"),
}


def main():
    with open(os.path.join(ROOT, "maudau_portal_ids.json"), encoding="utf-8") as f:
        catalog = json.load(f)
    with open(os.path.join(ROOT, "category_mapping.json"), encoding="utf-8") as f:
        mapping = json.load(f)
    with open(os.path.join(ROOT, "mapping_decisions.json"), encoding="utf-8") as f:
        decisions = json.load(f)

    for k, (_name, pid) in FORUS_UPDATES.items():
        assert pid in catalog, f"Invalid portal_id {pid} for {k}"

    updated = 0
    for pkey, (name_ua, pid) in FORUS_UPDATES.items():
        if pkey in mapping:
            mapping[pkey]["portal_id"] = pid
        else:
            mapping[pkey] = {"name_ua": name_ua, "portal_id": pid}
        updated += 1

        raw_cid = pkey.split("_", 1)[1]
        if raw_cid in mapping:
            twins = [k for k in mapping if "_" in k and k.split("_", 1)[1] == raw_cid]
            twin_pids = {str(mapping[k].get("portal_id")) for k in twins}
            if str(mapping[raw_cid].get("portal_id")) not in twin_pids:
                mapping[raw_cid]["portal_id"] = pid

    # SKIP kigurumi (no MAUDAU shelf, matches Yavshoke SKIP decision)
    now = datetime.now().isoformat(timespec="seconds")
    for kig_key in ("1100_007329",):
        old_pid = mapping.get(kig_key, {}).get("portal_id")
        if kig_key in mapping:
            mapping[kig_key]["portal_id"] = None
        decisions[kig_key] = {
            "decision": "SKIP",
            "portal_id": None,
            "previous_portal": old_pid,
            "decided_at": now,
            "note": "Піжами кігурумі -> SKIP (немає відповідної полиці на MAUDAU)",
        }
        raw_cid = kig_key.split("_", 1)[1]
        if raw_cid in mapping:
            twins = [k for k in mapping if "_" in k and k.split("_", 1)[1] == raw_cid]
            twin_pids = {str(mapping[k].get("portal_id")) for k in twins}
            if str(mapping[raw_cid].get("portal_id")) not in twin_pids:
                mapping[raw_cid]["portal_id"] = None
                decisions[raw_cid] = decisions[kig_key]

    for vk, ventry in get_virtual_mapping_entries().items():
        mapping[vk] = ventry

    with open(os.path.join(ROOT, "category_mapping.json"), "w", encoding="utf-8") as f:
        json.dump(mapping, f, ensure_ascii=False, indent=2)
    with open(os.path.join(ROOT, "mapping_decisions.json"), "w", encoding="utf-8") as f:
        json.dump(decisions, f, ensure_ascii=False, indent=2, sort_keys=True)

    print(f"Updated {updated} Forus categories + SKIP for 1100_007329 + synced {len(get_virtual_mapping_entries())} virtual subcategories.")


if __name__ == "__main__":
    main()
