# pages/7_Inventory.py
import pandas as pd
import streamlit as st
from utils import (
    APP_DIR,
    fresh_rows,
    live_polling_fragment,
    safe_float,
    save_record,
    t,
    render_active_user_selector,
    enforce_page_access,
)

st.set_page_config(
    page_title=f"{t('menu_inventory')} · {t('title')}",
    page_icon="📦",
    layout="wide",
)

active_user = render_active_user_selector()
enforce_page_access("inventory")
current_actor_name = (active_user or {}).get("full_name") or "Francesco Brazzale"

st.markdown("## Inventory & Stock Control")


@live_polling_fragment(run_every=5)
def _render_live_inventory_stock():
    parts = fresh_rows("Part")

    low_stock = []
    for p in parts:
        qty_val = safe_float(p.get("quantity"), 0.0)
        min_val = safe_float(p.get("min_stock"), 30.0)
        if qty_val <= min_val:
            low_stock.append((p, qty_val, min_val))

    if low_stock:
        st.error(
            f"⚠️ LOW STOCK ALERT: {len(low_stock)} item(s) are at or below minimum stock level and may need reorder."
        )
        for ls, qty_val, min_val in low_stock:
            unit_lbl = str(ls.get("unit") or "").strip()
            st.warning(
                f"**{ls.get('part_number') or 'N/A'} · {ls.get('name') or 'Unnamed Part'}**: "
                f"Qty: `{qty_val:g}` {unit_lbl} (Min threshold: `{min_val:g}`)"
            )

    if parts:
        df_parts = pd.DataFrame(parts)
        cols = [
            c
            for c in ["part_number", "name", "location", "quantity", "min_stock", "unit"]
            if c in df_parts.columns
        ]
        st.dataframe(df_parts[cols], use_container_width=True, hide_index=True)
    else:
        st.info("No parts in inventory catalog.")


t_list, t_add = st.tabs(["Stock Catalog", "+ Add New Part"])
with t_list:
    _render_live_inventory_stock()
with t_add:
    with st.form("add_part_f", clear_on_submit=True):
        pn = st.text_input("Part Number *")
        pname = st.text_input("Product Name *")
        pqty = st.number_input("Initial Quantity", min_value=0.0, value=50.0, step=1.0)
        punit = st.selectbox(
            "Unit",
            ["Each", "Box", "Gallons", "Imperial Gallons", "Liters", "Ounces", "Meters", "Feet"],
        )
        pmin = st.number_input("Minimum Stock Level", min_value=0.0, value=30.0, step=1.0)
        ploc = st.text_input("Location / Bin", value="A1")
        if st.form_submit_button("Save Part", type="primary"):
            clean_pn = str(pn or "").strip()
            clean_name = str(pname or "").strip()
            clean_loc = str(ploc or "").strip() or "A1"
            if not clean_pn or not clean_name:
                st.error("Part Number and Product Name are required.")
            else:
                save_record(
                    "Part",
                    {
                        "part_number": clean_pn,
                        "name": clean_name,
                        "quantity": float(pqty),
                        "unit": punit,
                        "min_stock": float(pmin),
                        "location": clean_loc,
                    },
                    actor=current_actor_name,
                )
                st.success(f"Part `{clean_pn}` ({clean_name}) saved.")
                st.rerun()

logo_path = APP_DIR / "beaver coach logo.webp"
if logo_path.exists():
    st.sidebar.image(str(logo_path), use_container_width=True)
else:
    logo_path_alt = APP_DIR / "beaver coach logo.webp.webp"
    if logo_path_alt.exists():
        st.sidebar.image(str(logo_path_alt), use_container_width=True)
    else:
        st.sidebar.markdown("### 🔧 Beaver Coach Sales")