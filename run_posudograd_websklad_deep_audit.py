"""
DEEP AUDIT & UPGRADE RUNNER FOR POSUDOGRAD (7777_) AND WEBSKLAD (9999_)
Audits categories in batches of 3, upgrades non-leaf/mismatched categories to exact
MAUDAU leaf IDs from maudau_portal_ids.json, and syncs virtual subcategories.
"""

import json
import os
import sys
from virtual_category_router import get_virtual_mapping_entries

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.abspath(__file__))

UPDATES = {
    # Posudograd (7777_)
    "7777_269": ("Набори для пікніку та грилю", "797"),

    # Websklad (9999_)
    "9999_12293047": ("Насоси для перекачування палива", "3564"),
    "9999_389440355": ("Набори для малювання", "1061"),
    "9999_441464379": ("Велокомп'ютери", "2702"),
    "9999_1080071985": ("Туристичний душ", "2248"),
    "9999_1119891333": ("Фарбопульти", "2512"),
    "9999_1304201483": ("Жіноче зимове взуття", "2606"),
    "9999_1496736048": ("Кільцеві лампи", "693"),
    "9999_1857421696": ("Мультиметри", "2569"),
    "9999_1883355892": ("Лазерні указки", "2861"),
    "9999_1968925532": ("Швейні машини", "2598"),
    "9999_1976387086": ("Лічильники банкнот", "3266"),
    "9999_2085148990": ("Жіноче літнє взуття", "2602"),
    "9999_2321134810": ("Дитячі фотоапарати та мініпринтери", "3312"),
    "9999_2417337777": ("Проектори / нічники", "852"),
    "9999_2791721759": ("Запальнички", "1965"),
    "9999_2866009776": ("Чоловіче зимове взуття", "2605"),
    "9999_3036005004": ("Боксерські тренажери", "3039"),
    "9999_3144623691": ("Пастки та відлякувачі", "1145"),
    "9999_3327605906": ("Подушки в авто", "257"),
    "9999_3340435987": ("Детектори валют", "3266"),
    "9999_3498717434": ("Марміти", "1458"),
    "9999_3703539446": ("Скарбнички", "1562"),
    "9999_3948579596": ("Набори кухонного приладдя", "1512"),
    "9999_4107734731": ("Автомобільні пилососи", "3056"),
    "9999_4194419627": ("Чоловіче літнє взуття", "2601"),
}


def main():
    with open(os.path.join(ROOT, "maudau_portal_ids.json"), encoding="utf-8") as f:
        catalog = json.load(f)
    with open(os.path.join(ROOT, "category_mapping.json"), encoding="utf-8") as f:
        mapping = json.load(f)

    for k, (_name, pid) in UPDATES.items():
        assert pid in catalog, f"Invalid portal_id {pid} for {k}"

    updated = 0
    for pkey, (name_ua, pid) in UPDATES.items():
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

    for vk, ventry in get_virtual_mapping_entries().items():
        mapping[vk] = ventry

    with open(os.path.join(ROOT, "category_mapping.json"), "w", encoding="utf-8") as f:
        json.dump(mapping, f, ensure_ascii=False, indent=2)

    print(f"Updated {updated} Posudograd/Websklad categories + synced {len(get_virtual_mapping_entries())} virtual subcategories.")


if __name__ == "__main__":
    main()
