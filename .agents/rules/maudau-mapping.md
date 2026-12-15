---
trigger: always_on
description: Guardrails for MAUDAU marketplace category mapping, semantic routing, and QA verification
---

# MAUDAU Marketplace Mapping & Feed Invariants

1. **Valid MAUDAU Taxonomy (`maudau_portal_ids.json`)**:
   - Every `portal_id` assigned in `category_mapping.json`, `virtual_category_router.py`, `maudau_taxonomy.py`, and `maudau_sku_overrides.json` must exist in `maudau_portal_ids.json` and must target a **leaf** category whenever a leaf exists.
   - Maintain dual-key parity (`test_raw_dual_key_matches_a_twin`) and preserve `mapping_decisions.json` pins (`test_every_decision_is_pinned`).

2. **Offer-Level Semantic Routing (`maudau_taxonomy.py`) & SKU Overrides (`maudau_sku_overrides.json`)**:
   - Gendered bags/perfumes, cat ↔ dog pet categories, and electric kitchen appliances trapped inside cookware/tableware are refined automatically by `apply_maudau_semantic_policy()`.
   - When adding electric kitchen appliance detection in cookware, strip stove compatibility (`"для електричної плити"`, `"сендвіч" дно`, `"каструля-фритюрниця"`) first and never reroute mug/jar design names (`276`, `1494`).
   - Exact single-SKU fixes go into `maudau_sku_overrides.json` (`"<offer_id>": "<leaf_portal_id>" | "__EXCLUDE__"`).

3. **Supplier Pricing & Availability**:
   - Never modify markups or supplier `enabled` toggles in `markup_config.py` unless explicitly requested.
   - Always check `is_offer_available()` across both attribute `available`, child tag `<available>` (`forus`), empty `available=""` (`websklad`), and `stock_quantity`/`quantity_in_stock` `<= 0`.

4. **Mandatory Verification Before Push**:
   - `$env:PYTHONPATH="."; uv run --with pytest --with lxml --with requests pytest tests/` (0 failures)
   - `python scripts/maudau_audit/audit_maudau_mapping.py --strict` (exit 0)
