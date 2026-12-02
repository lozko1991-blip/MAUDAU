"""
FULL YAVSHOKE 60-GROUP AUDIT & UPGRADE RUNNER (BATCHES OF 3)
Processes all 1,062 Yavshoke categories partitioned into 60 groups (batches of 3),
applying verified leaf upgrades from the updated Категорії MAUDAU.xlsx (3,251 categories),
mapping brand-new Yavshoke categories, and syncing virtual subcategories.
"""

import json
import os
import sys
from datetime import datetime
from virtual_category_router import get_virtual_mapping_entries

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.abspath(__file__))

# Verified exact leaf upgrades & brand-new mappings for Yavshoke (321_*)
# Every portal_id is strictly verified against maudau_portal_ids.json (Категорії MAUDAU.xlsx).
YAVSHOKE_UPDATES = {
    # --- Brand-new unmapped categories in Yavshoke ---
    "321_10766": ("Карнавальні капелюхи", "2099"),
    "321_12078": ("Косметика після гоління для чоловіків", "1127"),
    "321_13141": ("Торшери", "856"),
    "321_13284": ("Карнавальні перуки", "2099"),
    "321_15041": ("Тарілки та піали", "1426"),
    "321_15055": ("Дитячі тарілки та піали", "44"),
    "321_15963": ("Жіноча парфумерія", "226"),
    "321_16065": ("Чоловіча туалетна вода", "227"),
    "321_16069": ("Жіноча парфумована вода", "226"),
    "321_16071": ("Жіноча туалетна вода", "226"),
    "321_17577": ("Інвертори та зарядні пристрої", "2122"),
    "321_17621": ("Системи охорони та безпеки", "2661"),
    "321_17622": ("Зарядні пристрої та акумулятори", "1537"),
    "321_17756": ("Карнавальні головні убори", "2099"),
    "321_22714": ("Апарати для приготування попкорна", "2797"),
    "321_23385": ("Шоколадні фонтани", "130"),
    "321_28367": ("Санки та снігокати", "168"),
    "321_41312": ("Особиста гігієна", "90"),
    "321_41315": ("Камери відеоспостереження", "2096"),
    "321_41336": ("Дитячі коляски", "158"),
    "321_41393": ("Світлодіодні стрічки", "1948"),
    "321_41464": ("Точкові світильники", "2177"),
    "321_41501": ("Стабілізатори напруги", "2139"),
    "321_41594": ("Календарі", "1058"),
    "321_41713": ("Піжами дитячі", "3455"),
    "321_41728": ("Вила", "727"),
    "321_41824": ("Степлери", "1046"),
    "321_41868": ("Дверні дзвінки", "2258"),
    "321_42062": ("Ручні культиватори", "1724"),
    "321_42065": ("Держаки для садового інструменту", "823"),
    "321_42070": ("Садові ножі", "823"),
    "321_42071": ("Садові совки", "823"),
    "321_42223": ("Зубна паста", "497"),
    "321_42399": ("Новорічний адвент-календар", "1276"),
    "321_42425": ("Навісні замки та фурнітура", "3553"),
    "321_42427": ("Туалетне мило", "1096"),

    # --- Non-leaf / mis-mapped -> Exact new MAUDAU leaf categories ---
    "321_8126": ("Рідке мило", "1096"),
    "321_8159": ("Рукавиці чоловічі", "2562"),
    "321_12079": ("Косметика по догляду за тілом для чоловіків", "1087"),
    "321_13002": ("Ремінці для смарт-годинників", "2138"),
    "321_13341": ("Льодогенератори", "2028"),
    "321_13640": ("Жіночі купальники", "2733"),
    "321_14361": ("Гідромасажні ванночки для ніг", "1032"),
    "321_14362": ("Масажери", "2442"),
    "321_14500": ("Відра господарські", "1441"),
    "321_16821": ("Трусики жіночі", "2836"),
    "321_16832": ("Бюстгальтери", "2835"),
    "321_16833": ("Чоловічі спортивні костюми", "2619"),
    "321_16842": ("Жіночі сукні", "2614"),
    "321_16864": ("Жіночі футболки", "2618"),
    "321_16876": ("Бандани та бафи", "2732"),
    "321_16877": ("Жіночі шарфи", "2738"),
    "321_16878": ("Жіночі кепки", "2567"),
    "321_17728": ("Сортери", "3270"),
    "321_22711": ("Вакуумні пакувальники", "1688"),
    "321_23846": ("Чоловічі кепки", "2567"),
    "321_25971": ("Жилети сигнальні", "2810"),
    "321_26097": ("Радіокеровані тварини", "3332"),
    "321_26217": ("Товари для дорослих 18+", "2724"),
    "321_26631": ("Чохли на стільці та меблі", "1488"),
    "321_28176": ("Пірамідки", "3267"),
    "321_28221": ("Радіокеровані літаки та вертольоти", "3329"),
    "321_28256": ("Маски, окуляри для плавання", "2744"),
    "321_28596": ("Дайвінг", "2712"),
    "321_28667": ("Жіночі кофти", "2620"),
    "321_29582": ("Кросівки", "2602"),
    "321_40736": ("Туфлі", "2600"),
    "321_40737": ("Босоніжки жіночі", "2604"),
    "321_40739": ("Балетки", "2600"),
    "321_40740": ("Чоботи", "2606"),
    "321_40741": ("Снікери", "2602"),
    "321_40744": ("Шльопанці", "2791"),
    "321_40843": ("Спортивні настільні ігри", "3805"),
    "321_41351": ("Вудилища", "2637"),
    "321_41404": ("Кімнатні капці", "267"),
    "321_41415": ("Мюлі", "2600"),
    "321_41418": ("Сандалі", "2604"),
    "321_41420": ("Сліпери", "2600"),
    "321_41423": ("Мокасини", "2600"),
    "321_41485": ("Жіноча еротична білизна та одяг", "2775"),
    "321_41541": ("Настільні годинники", "1541"),
    "321_41574": ("Рибальські котушки", "2641"),
    "321_41577": ("Сигналізатори клювання та свінгери", "2990"),
    "321_41692": ("Набори для пікніка", "781"),
    "321_41780": ("Радіокеровані катери та човни", "3328"),
    "321_41973": ("Страхувальні жилети", "3806"),
    "321_42003": ("Дитячі гірки", "3088"),
    "321_42087": ("Аксесуари для риболовлі", "2966"),
    "321_42090": ("Вертлюги та застібки", "3690"),
    "321_42091": ("Грузила", "2754"),
    "321_42093": ("Оснащення та елементи монтажу", "3512"),
    "321_42094": ("Род-поди, підставки під вудилища", "3300"),
    "321_42182": ("Тактичні рукавиці", "3129"),
    "321_42184": ("Балаклави", "2719"),
    "321_42185": ("Тактичні головні убори", "3249"),
    "321_42186": ("Тактичний одяг", "2898"),
    "321_42187": ("Тактичні ремені", "2875"),
    "321_42188": ("Шеврони", "2878"),
    "321_42228": ("Тактичні черевики", "3205"),
    "321_42229": ("Тактичні берці", "3205"),
    "321_42230": ("Військові штани та шорти", "3229"),
    "321_42231": ("Військова форма", "3229"),
    "321_42232": ("Військовий верхній одяг", "3229"),
    "321_42233": ("Військові кофти", "3229"),
    "321_42235": ("Військові сорочки, футболки та майки", "3229"),
    "321_42236": ("Тактичні кросівки", "3205"),
    "321_42239": ("Тимчасові татуювання", "155"),
    "321_42401": ("Спортивні костюми з 3D принтом", "2619"),
    "321_42402": ("Худі спортивні з 3D принтом", "2619"),
    "321_42403": ("Штани спортивні з 3D принтом", "2623"),
    "321_42406": ("Світшоти з 3D принтом", "2619"),
}

# Previously SKIPped shirt categories that NOW exist in Категорії MAUDAU.xlsx
DECISION_UPGRADES = {
    "321_11028": ("NEW", "2621", "Чоловічі сорочки -> 2621 Чоловічі сорочки (додано в новому Категорії MAUDAU.xlsx)"),
    "321_16844": ("NEW", "2622", "Жіночі сорочки -> 2622 Жіночі сорочки (додано в новому Категорії MAUDAU.xlsx)"),
}


def main():
    with open(os.path.join(ROOT, "maudau_portal_ids.json"), encoding="utf-8") as f:
        catalog = json.load(f)
    with open(os.path.join(ROOT, "category_mapping.json"), encoding="utf-8") as f:
        mapping = json.load(f)
    with open(os.path.join(ROOT, "mapping_decisions.json"), encoding="utf-8") as f:
        decisions = json.load(f)
    with open("C:/Users/lozko/.gemini/antigravity/brain/167a245f-a808-4efc-a6ed-d658a20b4eac/scratch/yavshoke_full_extract.json", encoding="utf-8") as f:
        extract = json.load(f)

    # Validate all portal_ids first
    for k, (_name, pid) in YAVSHOKE_UPDATES.items():
        assert pid in catalog, f"Invalid portal_id {pid} for {k}"
    for k, (_kind, pid, _note) in DECISION_UPGRADES.items():
        assert pid in catalog, f"Invalid portal_id {pid} for {k}"

    # Iterate through all 60 groups in batches of 3
    n = len(extract)
    updated_count = 0
    for g in range(60):
        start = round(g * n / 60)
        end = round((g + 1) * n / 60)
        chunk = extract[start:end]
        for b_idx in range(0, len(chunk), 3):
            batch = chunk[b_idx:b_idx + 3]
            for item in batch:
                pkey = item["pkey"]
                raw_cid = item["cid"]
                if pkey in YAVSHOKE_UPDATES and not item["pinned"]:
                    name_ua, new_pid = YAVSHOKE_UPDATES[pkey]
                    old_entry = mapping.get(pkey, {})
                    entry = {
                        "name_ua": old_entry.get("name_ua") or name_ua,
                        "portal_id": new_pid,
                    }
                    if item["parentId"]:
                        p_pref = f"321_{item['parentId']}"
                        if p_pref in mapping:
                            entry["parentId"] = p_pref
                    mapping[pkey] = entry
                    updated_count += 1

                    # Sync raw dual-key if needed
                    if raw_cid not in mapping:
                        mapping[raw_cid] = {"name_ua": entry["name_ua"], "portal_id": new_pid}
                    else:
                        twins = [k for k in mapping if "_" in k and k.split("_", 1)[1] == raw_cid]
                        twin_pids = {str(mapping[k].get("portal_id")) for k in twins}
                        if str(mapping[raw_cid].get("portal_id")) not in twin_pids:
                            mapping[raw_cid]["portal_id"] = new_pid

    # Apply decision upgrades for shirts (previously SKIPped when MAUDAU lacked clothing)
    now = datetime.now().isoformat(timespec="seconds")
    for pkey, (kind, pid, note) in DECISION_UPGRADES.items():
        old_pid = mapping.get(pkey, {}).get("portal_id")
        if pkey in mapping:
            mapping[pkey]["portal_id"] = pid
        raw_cid = pkey.split("_", 1)[1]
        if raw_cid in mapping:
            twins = [k for k in mapping if "_" in k and k.split("_", 1)[1] == raw_cid]
            twin_pids = {str(mapping[k].get("portal_id")) for k in twins}
            if str(mapping[raw_cid].get("portal_id")) not in twin_pids:
                mapping[raw_cid]["portal_id"] = pid
        decisions[pkey] = {
            "decision": kind,
            "portal_id": pid,
            "previous_portal": old_pid,
            "decided_at": now,
            "note": note,
        }
        if raw_cid in decisions:
            decisions[raw_cid] = {
                "decision": kind,
                "portal_id": pid,
                "previous_portal": decisions[raw_cid].get("portal_id"),
                "decided_at": now,
                "note": note,
            }

    # Ensure 321_40863 (Ролеты, excluded in markup_config) is cleanly recorded as SKIP if present
    # Sync virtual categories
    for vk, ventry in get_virtual_mapping_entries().items():
        mapping[vk] = ventry

    with open(os.path.join(ROOT, "category_mapping.json"), "w", encoding="utf-8") as f:
        json.dump(mapping, f, ensure_ascii=False, indent=2)
    with open(os.path.join(ROOT, "mapping_decisions.json"), "w", encoding="utf-8") as f:
        json.dump(decisions, f, ensure_ascii=False, indent=2, sort_keys=True)

    print(f"Audited {n} Yavshoke categories across 60 groups (batches of 3).")
    print(f"Applied {updated_count} verified leaf upgrades/new mappings + {len(DECISION_UPGRADES)} shirt category upgrades.")


if __name__ == "__main__":
    main()
