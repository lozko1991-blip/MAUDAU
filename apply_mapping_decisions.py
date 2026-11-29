# Applies human-filled decisions from mapping_review.xlsx (QUEUE sheet).
# A row must have EXACTLY ONE decision: NEW_PORTAL_ID / KEEP / SKIP.
#   NEW_PORTAL_ID - must be a digit id present in maudau_portal_ids.json (else refused)
#   KEEP          - human verified the current portal; it gets pinned
#   SKIP          - no fitting shelf on MAUDAU; portal_id is removed (recorded as SKIP)
# Updates category_mapping.json + mapping_decisions.json + mapping_quarantine.json.
# All-or-nothing: if ANY row is invalid - nothing is written.
import json
import os
from datetime import datetime

import openpyxl

ROOT = os.path.dirname(os.path.abspath(__file__))
REVIEW_XLSX = os.path.join(ROOT, "mapping_review.xlsx")


def load_json(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return json.load(f)


def save_json(name, data, **kw):
    path = os.path.join(ROOT, name)
    with open(path, encoding="utf-8") as f:
        raw = f.read()
    trailing = "\n" if raw.endswith("\n") else ""
    with open(path, "w", encoding="utf-8") as f:
        f.write(json.dumps(data, ensure_ascii=False, **kw) + trailing)


def cell_str(v):
    if v is None:
        return ""
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v).strip()


def main():
    if not os.path.exists(REVIEW_XLSX):
        raise SystemExit(f"{REVIEW_XLSX} not found - run build_mapping_review.py first")

    mapping = load_json("category_mapping.json")
    decisions = load_json("mapping_decisions.json")
    quarantine = load_json("mapping_quarantine.json")
    catalog = load_json("maudau_portal_ids.json")

    wb = openpyxl.load_workbook(REVIEW_XLSX, data_only=True)
    ws = wb["QUEUE"]
    headers = {cell_str(c.value): i for i, c in enumerate(ws[1], start=1)}
    for col in ("CAT_ID", "NEW_PORTAL_ID", "KEEP", "SKIP", "NOTE"):
        if col not in headers:
            raise SystemExit(f"QUEUE sheet missing column {col}")

    applied = {"NEW": [], "KEEP": [], "SKIP": []}
    errors = []
    for row in range(2, ws.max_row + 1):
        cat = cell_str(ws.cell(row, headers["CAT_ID"]).value)
        if not cat:
            continue
        new_id = cell_str(ws.cell(row, headers["NEW_PORTAL_ID"]).value)
        keep = cell_str(ws.cell(row, headers["KEEP"]).value)
        skip = cell_str(ws.cell(row, headers["SKIP"]).value)
        note = cell_str(ws.cell(row, headers["NOTE"]).value)
        chosen = [n for n, on in (("NEW", new_id), ("KEEP", keep), ("SKIP", skip)) if on]
        if not chosen:
            continue
        if len(chosen) > 1:
            errors.append(f"рядок {row} ({cat}): заповнено більше одного рішення: {chosen}")
            continue

        entry = mapping.get(cat)
        if entry is None:
            errors.append(f"рядок {row} ({cat}): немає в category_mapping.json")
            continue

        old_portal = str(entry.get("portal_id") or "") or None
        kind = chosen[0]
        if kind == "NEW":
            if not new_id.isdigit():
                errors.append(f"{cat}: NEW_PORTAL_ID={new_id!r} має бути цифрою")
                continue
            if new_id not in catalog:
                errors.append(f"{cat}: {new_id} немає в офіційному каталозі MAUDAU "
                              f"(з аркуша КАТАЛОГ_MAUDAU) - відмова, нічого не вигадуємо")
                continue
            entry["portal_id"] = new_id
            agreed = new_id
        elif kind == "KEEP":
            cur = str(entry.get("portal_id") or "")
            if not cur.isdigit():
                errors.append(f"{cat}: KEEP неможливий - поточний portal_id відсутній")
                continue
            agreed = cur
        else:  # SKIP
            entry["portal_id"] = None
            agreed = None

        decisions[cat] = {
            "portal_id": agreed,
            "decision": kind,
            "decided_at": datetime.now().isoformat(timespec="seconds"),
            "note": note,
        }
        # Raw dual key: sync it whenever it no longer matches ANY of its
        # prefixed twins (it is a legacy mirror; prefixed is authoritative).
        # Covers both fresh decisions and re-runs after a past apply.
        suffix = cat.split("_", 1)[1] if "_" in cat else ""
        raw_entry = mapping.get(suffix) if suffix and suffix != cat else None
        if raw_entry is not None:
            raw_now = str(raw_entry.get("portal_id") or "") or None
            twin_portals = {
                (str(mapping[p + suffix].get("portal_id") or "") or None)
                for p in ("321_", "1000_", "2010_", "3001_", "9999_",
                          "5555_", "3333_", "1100_", "7777_")
                if (p + suffix) in mapping
            }
            if raw_now != agreed and raw_now not in twin_portals:
                raw_entry["portal_id"] = agreed
                decisions[suffix] = {
                    "portal_id": agreed,
                    "decision": kind,
                    "decided_at": datetime.now().isoformat(timespec="seconds"),
                    "note": (note + " | raw twin sync" if note else "raw twin sync"),
                }
        quarantine.pop(cat, None)
        applied[kind].append(cat)

    if errors:
        print("ПОМИЛКИ - нічого не записано (виправте і запустіть ще раз):")
        for e in errors:
            print("  -", e)
        raise SystemExit(1)

    if not applied["NEW"] and not applied["KEEP"] and not applied["SKIP"]:
        print("Немає заповнених рішень у QUEUE - нічого не змінено.")
        return

    save_json("category_mapping.json", mapping, indent=2)
    save_json("mapping_decisions.json", decisions, indent=2, sort_keys=True)
    save_json("mapping_quarantine.json", quarantine, indent=1, sort_keys=True)

    print(f"Застосовано: NEW={len(applied['NEW'])} KEEP={len(applied['KEEP'])} "
          f"SKIP={len(applied['SKIP'])}")
    print(f"Лишилось у карантині: {len(quarantine)}")
    print("Далі: python -m unittest discover tests  (має бути OK) -> коміт.")


if __name__ == "__main__":
    main()
