"""MAUDAU portal taxonomy index, SKU overrides, and offer-level semantic policy.

Python 3.10+ stdlib only. Adapted from EVA's Layer 3 semantic routing & QA invariants
for MAUDAU's category tree (maudau_portal_ids.json).
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

DEFAULT_PORTAL_IDS_JSON = Path(__file__).resolve().parent / "maudau_portal_ids.json"
DEFAULT_SKU_OVERRIDES_JSON = Path(__file__).resolve().parent / "maudau_sku_overrides.json"

# Gender & age patterns
_FEMALE_RE = re.compile(
    r"(?<!\w)(?:жіноч\w*|женск\w*|для\s+жінок|для\s+женщин|дівчат\w*|девоч\w*|"
    r"woman|women|wmn|lady|ladies|femme|pour\s+femme|for\s+women|girl\w*)(?!\w)",
    re.IGNORECASE,
)
_MALE_RE = re.compile(
    r"(?<!\w)(?:чоловіч\w*|мужск\w*|мужч\w*|для\s+чоловік\w*|для\s+мужчин\w*|"
    r"хлопч\w*|мальч\w*|homme|pour\s+homme|for\s+men|mens|men's)(?!\w)",
    re.IGNORECASE,
)
_CHILD_RE = re.compile(
    r"(?<!\w)(?:дитяч\w*|детск\w*|малюк\w*|малыш\w*|немовл\w*|младен\w*|"
    r"хлопч\w*|мальч\w*|дівчат\w*|девоч\w*|підліт\w*|подрост\w*)(?!\w)",
    re.IGNORECASE,
)
_GIRL_RE = re.compile(
    r"(?<!\w)(?:дівчат\w*|девоч\w*|для\s+дівчин\w*|для\s+девоч\w*)(?!\w)",
    re.IGNORECASE,
)
_BOY_RE = re.compile(
    r"(?<!\w)(?:хлопч\w*|мальч\w*|для\s+хлопч\w*|для\s+мальч\w*)(?!\w)",
    re.IGNORECASE,
)

# Pet species patterns (koтa(?!лог) avoids matching 'каталог')
_CAT_RE = re.compile(
    r"(?<!\w)(?:кіш\w+|котів|котам|кота(?!лог)|котик\w*|кошен\w*|котяч\w*|"
    r"кошек|кошк\w*|кошач\w*|для\s+кота|для\s+кішок)(?!\w)",
    re.IGNORECASE,
)
_DOG_RE = re.compile(
    r"(?<!\w)(?:собак\w*|пес|пса|цуцен\w*|щенк\w*|щенят\w*|собач\w*|"
    r"для\s+собак\w*|для\s+пса)(?!\w)",
    re.IGNORECASE,
)

_STRUCTURED_PARAM_NAME_RE = re.compile(
    r"(?:стать|пол|для\s+кого|призначення|вік|вікова|категорія|тварин|вид\s+тварини|цільова)",
    re.IGNORECASE,
)

# Strip stove compatibility / false-positive cookware phrases before matching electric appliances
_STOVE_COMPAT_RE = re.compile(
    r"для\s+(?:всіх\s+видів\s+|газов\w*\s+(?:та|і)\s+|індукційн\w*\s+(?:та|і)\s+)?"
    r"електрич\w*(?:\s+(?:та|і)\s+газов\w*)?(?:\s+плит\w*)?|"
    r"каструл\w*[-\s]+фритюрниц\w*|"
    r"сковород\w*[-\s]+фритюрниц\w*|"
    r"сітк\w*\s+для\s+фритюр\w*(?:\s*\([^)]*\))?|"
    r"(?:в|для)\s+мікрохвильов\w*(?:\s+(?:піч\w*|печ\w*))?|"
    r'["\']?сендвіч["\']?\s+дн\w*',
    re.IGNORECASE,
)

_PET_PAIRS: dict[str, tuple[str, str]] = {
    "338": ("338", "368"),   # Іграшки
    "368": ("338", "368"),
    "297": ("297", "305"),   # Миски та контейнери
    "305": ("297", "305"),
    "350": ("350", "376"),   # Спальні місця
    "376": ("350", "376"),
    "320": ("320", "377"),   # Переноски
    "377": ("320", "377"),
    "340": ("340", "383"),   # Фурмінатори
    "383": ("340", "383"),
    "1298": ("1298", "1299"),  # Машинки для стрижки
    "1299": ("1298", "1299"),
    "1296": ("1296", "1297"),  # Аксесуари для грумінгу
    "1297": ("1296", "1297"),
    "353": ("353", "378"),   # Засоби для видалення запаху та плям
    "378": ("353", "378"),
    "307": ("307", "312"),   # Вітаміни
    "312": ("307", "312"),
    "308": ("308", "313"),   # Від бліх та кліщів
    "313": ("308", "313"),
    "309": ("309", "314"),   # Проти глистів
    "314": ("309", "314"),
    "292": ("292", "300"),   # Сухий корм
    "300": ("292", "300"),
    "293": ("293", "301"),   # Вологий корм
    "301": ("293", "301"),
    "296": ("296", "304"),   # Ласощі
    "304": ("296", "304"),
}

_PORTAL_INDEX_CACHE: dict[str, Any] | None = None


def load_maudau_portal_index(path: str | Path | None = None) -> dict[str, Any]:
    """Load maudau_portal_ids.json and compute leaf vs non-leaf portal_ids."""
    global _PORTAL_INDEX_CACHE
    if path is None and _PORTAL_INDEX_CACHE is not None:
        return _PORTAL_INDEX_CACHE

    p = Path(path) if path is not None else DEFAULT_PORTAL_IDS_JSON
    with p.open("r", encoding="utf-8") as f:
        portal_meta: dict[str, dict[str, str]] = json.load(f)

    parent_paths: set[str] = set()
    full_paths: dict[str, str] = {}
    for pid, info in portal_meta.items():
        cat_path = (info.get("path") or "").strip()
        name_uk = (info.get("name_uk") or "").strip()
        full_paths[pid] = f"{cat_path}>{name_uk}" if cat_path else name_uk
        if cat_path:
            parts = cat_path.split(">")
            for i in range(1, len(parts) + 1):
                parent_paths.add(">".join(parts[:i]))

    non_leaf_portal_ids = {pid for pid, full in full_paths.items() if full in parent_paths}
    leaf_portal_ids = set(portal_meta.keys()) - non_leaf_portal_ids

    res = {
        "portal_meta": portal_meta,
        "leaf_portal_ids": leaf_portal_ids,
        "non_leaf_portal_ids": non_leaf_portal_ids,
    }
    if path is None:
        _PORTAL_INDEX_CACHE = res
    return res


def load_maudau_sku_overrides(path: str | Path | None = None) -> dict[str, str]:
    """Load exact per-SKU MAUDAU overrides keyed by final offer id."""
    p = Path(path) if path is not None else DEFAULT_SKU_OVERRIDES_JSON
    if not p.exists():
        return {}
    with p.open("r", encoding="utf-8-sig") as f:
        raw = json.load(f)
    if isinstance(raw, dict) and isinstance(raw.get("offers"), dict):
        data = raw["offers"]
    elif isinstance(raw, dict):
        data = raw
    else:
        return {}
    out: dict[str, str] = {}
    for k, v in data.items():
        ks = str(k).strip()
        if not ks or ks.startswith("_"):
            continue
        vs = str(v).strip()
        if vs:
            out[ks] = vs
    return out


def _extract_structured_params(params: list[tuple[str, str]] | None) -> str:
    if not params:
        return ""
    parts: list[str] = []
    for k, v in params:
        ks = str(k or "").strip()
        vs = str(v or "").strip()
        if ks and vs and _STRUCTURED_PARAM_NAME_RE.search(ks):
            parts.append(f"{ks} {vs}")
    return " ".join(parts)


def _detect_gender(text: str) -> str:
    """Return 'child_girl', 'child_boy', 'child', 'female', 'male', or ''."""
    if not text:
        return ""
    if _GIRL_RE.search(text):
        return "child_girl"
    if _BOY_RE.search(text):
        return "child_boy"
    has_child = bool(_CHILD_RE.search(text))
    has_f = bool(_FEMALE_RE.search(text))
    has_m = bool(_MALE_RE.search(text))
    if has_child and not (has_f or has_m):
        return "child"
    if has_f and not has_m:
        return "female"
    if has_m and not has_f:
        return "male"
    return ""


def _detect_pet_species(text: str) -> str:
    """Return 'cat', 'dog', or '' without guessing when both species appear."""
    if not text:
        return ""
    has_cat = bool(_CAT_RE.search(text))
    has_dog = bool(_DOG_RE.search(text))
    if has_cat and not has_dog:
        return "cat"
    if has_dog and not has_cat:
        return "dog"
    return ""


def _strip_stove_compat(text: str) -> str:
    return _STOVE_COMPAT_RE.sub(" ", text or "")


def _route_electric_kitchen(cleaned_title: str) -> str | None:
    if re.search(r"(?<!\w)(?:електрочайник\w*|чайник\s+електричн\w*)(?!\w)", cleaned_title, re.I):
        return "1675"
    if re.search(r"(?<!\w)(?:вакууматор\w*|вакуумн\w*\s+пакувальник\w*)(?!\w)", cleaned_title, re.I):
        return "1688"
    if re.search(r"(?<!\w)(?:аерогриль\w*|аэрогриль\w*|аерофрит\w*)(?!\w)", cleaned_title, re.I):
        return "1687"
    if re.search(r"(?<!\w)(?:кавомашин\w*|кофемашин\w*)(?!\w)", cleaned_title, re.I):
        return "1695"
    if re.search(r"(?<!\w)(?:кавоварк\w*\s+електр\w*|електр\w*\s+кавоварк\w*)(?!\w)", cleaned_title, re.I):
        return "3136"
    if re.search(r"(?<!\w)(?:кавомолк\w*\s+електр\w*|електр\w*\s+кавомолк\w*)(?!\w)", cleaned_title, re.I):
        return "1465"
    if re.search(r"(?<!\w)блендер\w*(?!\w)", cleaned_title, re.I):
        return "1686"
    if re.search(r"(?<!\w)(?:міксер\w*|миксер\w*)(?!\w)", cleaned_title, re.I):
        return "1681"
    if re.search(r"(?<!\w)мультиварк\w*(?!\w)", cleaned_title, re.I):
        return "1680"
    if re.search(r"(?<!\w)вафельниц\w*(?!\w)", cleaned_title, re.I):
        return "1704"
    if re.search(r"(?<!\w)(?:сендвічниц\w*|сендвічмейкер\w*|сендвичниц\w*|бутербродниц\w*|мультипекар\w*)(?!\w)", cleaned_title, re.I):
        return "1703"
    if re.search(r"(?<!\w)(?:прес-гриль\w*|електрогриль\w*|гриль\s+електр\w*)(?!\w)", cleaned_title, re.I):
        return "1691"
    if re.search(r"(?<!\w)(?:млинниц\w*\s+електр\w*|електр\w*\s+млинниц\w*)(?!\w)", cleaned_title, re.I):
        return "1748"
    if re.search(r"(?<!\w)тостер\w*(?!\w)", cleaned_title, re.I):
        return "1677"
    if re.search(r"(?<!\w)фритюрниц\w*(?!\w)", cleaned_title, re.I):
        return "1750"
    if re.search(r"(?<!\w)(?:м'ясорубк\w*\s+електр\w*|електр\w*\s+м'ясорубк\w*)(?!\w)", cleaned_title, re.I):
        return "1671"
    if re.search(r"(?<!\w)(?:соковижим\w*|соковитискач\w*|соковыжим\w*)(?!\w)", cleaned_title, re.I) and re.search(
        r"електр|(?<![\w-])\d{3,4}\s*(?:вт|ват\w*|w\b)", cleaned_title, re.I
    ):
        return "1693"
    return None


def apply_maudau_semantic_policy(
    portal_id: str,
    title_ua: str,
    params: list[tuple[str, str]] | None = None,
    desc: str = "",
    portal_index: dict[str, Any] | None = None,
) -> str:
    """Refine a MAUDAU portal_id using cascade product metadata (title -> structured params -> desc)."""
    pid = str(portal_id or "").strip()
    if not pid:
        return pid

    idx = portal_index or load_maudau_portal_index()
    portal_meta = idx["portal_meta"]
    if pid not in portal_meta:
        return pid

    title = (title_ua or "").strip()
    structured_params = _extract_structured_params(params)
    desc_clean = re.sub(r"\s+", " ", (desc or "")).strip()[:600]

    def _gender_cascade() -> str:
        return (
            _detect_gender(title)
            or _detect_gender(structured_params)
            or _detect_gender(desc_clean)
        )

    def _pet_cascade() -> str:
        return (
            _detect_pet_species(title)
            or _detect_pet_species(structured_params)
            or _detect_pet_species(desc_clean)
        )

    # 1. Gendered bags
    if pid in ("2289", "2291"):
        g = _gender_cascade()
        if g == "male":
            return "2291"
        if g == "female":
            return "2289"
        return pid

    # 2. Gendered & kids perfume
    if pid in ("226", "227", "229"):
        g = _gender_cascade()
        if g in ("child", "child_girl", "child_boy"):
            return "229"
        if g == "male":
            return "227"
        if g == "female":
            return "226"
        return pid

    # 3. Pet species pairs & accessory->cat toy leak (1286)
    if pid == "1286":
        if _pet_cascade() == "cat" and re.search(r"іграшк|игрушк|м'ячик|дражнил", title, re.I):
            return "368"
        return pid
    if pid in _PET_PAIRS:
        dog_id, cat_id = _PET_PAIRS[pid]
        species = _pet_cascade()
        if species == "cat":
            return cat_id
        if species == "dog":
            return dog_id
        return pid

    # 4. Electric kitchen appliances trapped in cookware/tableware
    cat_path = (portal_meta[pid].get("path") or "").lower()
    if "посуд" in cat_path and "техніка" not in cat_path and pid not in ("276", "1494"):
        cleaned = _strip_stove_compat(title)
        routed = _route_electric_kitchen(cleaned)
        if routed and routed in portal_meta:
            return routed

    # 5. Travel bags / backpacks / RC toys
    if pid == "2272":
        if re.search(r"термосумк", title, re.I):
            return "1519"
        if re.search(r"косметичк", title, re.I):
            return "1177"
        return pid

    if pid == "2279" and re.search(r"шкільн|школьн|ранець|ранец", title, re.I):
        return "867"

    if pid == "115" and re.search(
        r"(?<!\w)(?:радіокерув\w*|радіокеров\w*|радиоуправ\w*|на\s+радіокеруванні|р/у|р/к)(?!\w)",
        title,
        re.I,
    ):
        return "3326"

    return pid
