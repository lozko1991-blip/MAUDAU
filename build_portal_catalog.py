# One-time builder: official MAUDAU category catalog -> maudau_portal_ids.json
# Source: "Всі категорії MAUDAU (3).xlsx" (local, gitignored). Output is committed
# so CI can validate category_mapping.json portal_ids against the official catalog.
import glob
import json
import os
import openpyxl

OUT = os.path.join(os.path.dirname(__file__), "maudau_portal_ids.json")

def main():
    matches = [f for f in glob.glob(os.path.join(os.path.dirname(__file__), "*MAUDAU (3).xlsx"))
               if not os.path.basename(f).startswith("~$")]
    if not matches:
        raise SystemExit("Official MAUDAU catalog xlsx (*MAUDAU (3).xlsx) not found")
    XLSX = matches[0]
    wb = openpyxl.load_workbook(XLSX, read_only=True)
    sheet = wb.active
    rows = list(sheet.iter_rows(values_only=True))
    catalog = {}
    for r in rows[1:]:
        cid = r[0]
        if cid is None:
            continue
        cid = str(cid).strip()
        if not cid.isdigit():
            continue
        catalog[cid] = {
            "name_uk": str(r[2]).strip() if r[2] else "",
            "path": str(r[4]).strip() if r[4] else "",
        }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(catalog, f, ensure_ascii=False, indent=1, sort_keys=True)
    print(f"Written {len(catalog)} official portal categories -> {OUT}")

if __name__ == "__main__":
    main()
