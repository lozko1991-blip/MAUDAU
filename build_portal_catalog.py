# One-time builder: official MAUDAU category catalog -> maudau_portal_ids.json
# Source: "Категорії MAUDAU.xlsx" (or fallback "Всі категорії MAUDAU (3).xlsx").
# Output is committed so CI can validate category_mapping.json portal_ids against the official catalog.
import glob
import json
import os
import openpyxl

OUT = os.path.join(os.path.dirname(__file__), "maudau_portal_ids.json")

def main():
    root = os.path.dirname(__file__)
    new_xlsx = os.path.join(root, "Категорії MAUDAU.xlsx")
    if os.path.exists(new_xlsx):
        XLSX = new_xlsx
        is_new_format = True
    else:
        matches = [f for f in glob.glob(os.path.join(root, "*MAUDAU (3).xlsx"))
                   if not os.path.basename(f).startswith("~$")]
        if not matches:
            raise SystemExit("Official MAUDAU catalog xlsx not found")
        XLSX = matches[0]
        is_new_format = False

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
        if is_new_format:
            name_uk = str(r[2]).strip() if len(r) > 2 and r[2] else ""
            path = str(r[3]).strip() if len(r) > 3 and r[3] else ""
        else:
            name_uk = str(r[2]).strip() if len(r) > 2 and r[2] else ""
            path = str(r[4]).strip() if len(r) > 4 and r[4] else ""
        catalog[cid] = {
            "name_uk": name_uk,
            "path": path,
        }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(catalog, f, ensure_ascii=False, indent=1, sort_keys=True)
    print(f"Written {len(catalog)} official portal categories -> {OUT}")

if __name__ == "__main__":
    main()
