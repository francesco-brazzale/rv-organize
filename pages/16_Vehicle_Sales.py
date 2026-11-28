# pages/16_Vehicle_Sales.py
from datetime import datetime
from pathlib import Path
import pandas as pd
import streamlit as st
from inspection_checklists import (
    calculate_inspection_minutes,
    detect_inspection_tiers,
)
from utils import (
    APP_DIR,
    fresh_rows,
    save_record,
    save_uploaded_file,
    safe_float,
    safe_int,
    t,
    render_active_user_selector,
    enforce_page_access,
)

st.set_page_config(
    page_title=f"Vehicle Sales · {t('title')}",
    page_icon="🚐",
    layout="wide",
)

active_user = render_active_user_selector()
enforce_page_access("vehicle_sales")

current_actor_name = (active_user or {}).get("full_name") or "Francesco Brazzale"
current_role = str((active_user or {}).get("role") or "").strip().lower()
ALLOWED_SALES_ROLES = {"admin", "administrator", "manager", "sales"}

if current_role not in ALLOWED_SALES_ROLES:
    st.error("Access restricted to Admin, Manager, and Sales roles only.")
    st.stop()

STOCK_STATUSES = [
    "available",
    "negotiation",
    "pending_sale",
    "in_pdi",
    "ready_for_delivery",
    "delivered",
]

STATUS_LABELS = {
    "available": "🟢 AVAILABLE",
    "negotiation": "🟠 NEGOTIATION / OFFER",
    "pending_sale": "🟡 PENDING SALE / DEPOSIT",
    "in_pdi": "🔧 IN PDI / SERVICE",
    "ready_for_delivery": "🔵 READY FOR DELIVERY",
    "delivered": "🏁 DELIVERED",
}

PHOTO_ZONES = ["Outside", "Inside", "Roof", "Engine & Bays"]

PDI_PRESETS = [
    "BRONZE",
    "SILVER",
    "GOLD",
    "BRONZE + SILVER",
    "SILVER + GOLD",
    "BRONZE + SILVER + GOLD",
]

PAYMENT_MODES = [
    "Cash",
    "Bank Financing",
    "Credit Union",
    "Pending Approval",
    "Approved",
]


def _resolve_media_path(raw_path: object) -> Path | None:
    p_str = str(raw_path or "").strip()
    if not p_str:
        return None
    p = Path(p_str)
    if not p.is_absolute():
        p = APP_DIR / p
    return p if p.exists() and p.is_file() else None


def _next_internal_ro_number(existing_wos: list[dict]) -> str:
    used = {str(w.get("ro_number") or "").strip() for w in existing_wos}
    candidate = 90001
    while str(candidate) in used:
        candidate += 1
    return str(candidate)


def _checklist_progress(job: dict) -> tuple[int, int]:
    chk = job.get("checklist")
    if not isinstance(chk, dict):
        return 0, 0
    sections = chk.get("sections")
    if not isinstance(sections, dict):
        return 0, 0
    done_cnt = 0
    total_cnt = 0
    for items in sections.values():
        if not isinstance(items, list):
            continue
        for it in items:
            total_cnt += 1
            if bool(it.get("done")):
                done_cnt += 1
    return done_cnt, total_cnt


def _effective_price(unit: dict) -> float:
    sale_p = safe_float(unit.get("sale_price"), 0.0)
    list_p = safe_float(unit.get("list_price"), 0.0)
    return sale_p if sale_p > 0 else list_p


def _reset_sales_filters() -> None:
    st.session_state["sales_search_q"] = ""
    st.session_state["sales_status_filter"] = "All Active"
    st.session_state["sales_cond_filter"] = "All"
    st.session_state["sales_budget_min"] = 0.0
    st.session_state["sales_budget_max"] = 0.0
    st.session_state["sales_include_unpriced"] = False


st.title("🚐 Vehicle Sales & Dealership Inventory")
st.caption(
    "Showroom stock, budget & spec search, zone photos & defects, deal/F&I & buyer docs, "
    "We-Owe items, and Bronze/Silver/Gold PDI work orders."
)

stock_all = fresh_rows("VehicleStock")
wos_all = fresh_rows("WorkOrder")
jobs_all = fresh_rows("Job")

wo_by_id = {w.get("id"): w for w in wos_all if w.get("id")}
jobs_by_wo: dict[str, list[dict]] = {}
for j in jobs_all:
    wid = str(j.get("work_order_id") or "")
    if wid:
        jobs_by_wo.setdefault(wid, []).append(j)

# KPIs
avail_cnt = sum(1 for v in stock_all if v.get("status") == "available")
deal_cnt = sum(1 for v in stock_all if v.get("status") in ("negotiation", "pending_sale"))
pdi_cnt = sum(1 for v in stock_all if v.get("status") in ("in_pdi", "ready_for_delivery"))
delivered_cnt = sum(1 for v in stock_all if v.get("status") == "delivered")
active_stock_val = sum(
    _effective_price(v)
    for v in stock_all
    if v.get("status") != "delivered"
)

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("🟢 Available Stock", avail_cnt)
k2.metric("🟠🟡 Offers & Pending", deal_cnt)
k3.metric("🔧 In PDI / Ready", pdi_cnt)
k4.metric("🏁 Delivered", delivered_cnt)
k5.metric("💰 Active Stock Value", f"${active_stock_val:,.0f}")

st.divider()

# Add New Vehicle to Stock
with st.expander("➕ Add New / Used / Trade-In / Consignment RV", expanded=False):
    with st.form("form_add_vehicle_stock", clear_on_submit=True):
        st.markdown("#### 1. Identification & Type")
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            in_stock_no = st.text_input("Stock Number *", placeholder="e.g. RV-2026-01")
        with c2:
            in_veh_id = st.text_input("Vehicle ID (4 digits) *", placeholder="e.g. 4821")
        with c3:
            in_vin = st.text_input("Full VIN", placeholder="17-character VIN")
        with c4:
            in_cond = st.selectbox("Condition / Source", ["New", "Used", "Trade-In", "Consignment"])

        c5, c6, c7, c8 = st.columns(4)
        with c5:
            in_year = st.number_input("Year", min_value=1980, max_value=2030, value=2026, step=1)
        with c6:
            in_make = st.text_input("Make *", placeholder="e.g. Newmar, Tiffin, Winnebago")
        with c7:
            in_model = st.text_input("Model / Floorplan *", placeholder="e.g. Dutch Star 4369")
        with c8:
            in_pdi_tier = st.selectbox("Default PDI Tier", PDI_PRESETS, index=0)

        st.markdown("#### 2. Engine, Chassis, Systems & Accessories")
        t1, t2, t3, t4 = st.columns(4)
        with t1:
            in_engine = st.text_input("Engine", placeholder="e.g. Cummins L9 450HP / Ford 7.3L")
        with t2:
            in_chassis = st.text_input("Chassis", placeholder="e.g. Freightliner XCR / Ford F-53")
        with t3:
            in_trans = st.text_input("Transmission", placeholder="e.g. Allison 3000MH / 6-speed")
        with t4:
            in_odom = st.text_input("Odometer & Gen Hours", placeholder="e.g. 1,200 mi · Gen 18h")

        t5, t6, t7, t8 = st.columns(4)
        with t5:
            in_slides = st.text_input("Slide-Outs", placeholder="e.g. 3 full-wall slides")
        with t6:
            in_gen = st.text_input("Generator", placeholder="e.g. Onan 8000W Quiet Diesel")
        with t7:
            in_tanks_hvac = st.text_input("Tanks & HVAC", placeholder="e.g. 100g fresh · 2x A/C + Aqua-Hot")
        with t8:
            in_lot_spot = st.text_input("Lot Spot / Location", placeholder="e.g. Front Row A-3")

        in_accessories = st.text_area(
            "Accessories, Packages & Spec Sheet Notes",
            placeholder="e.g. Solar panels, lithium bank, satellite dish, hydraulic leveling, awnings, dimensions...",
            height=70,
        )

        st.markdown("#### 3. Pricing, Salesperson & Initial Zone Photo")
        p1, p2, p3, p4 = st.columns(4)
        with p1:
            in_cost = st.number_input("Acquisition Cost ($)", min_value=0.0, value=0.0, step=500.0)
        with p2:
            in_list_price = st.number_input("Asking / List Price ($)", min_value=0.0, value=0.0, step=500.0)
        with p3:
            in_salesperson = st.text_input("Salesperson", value=current_actor_name)
        with p4:
            in_photo_zone = st.selectbox("Initial Photo Zone", PHOTO_ZONES, index=0)

        in_photo = st.file_uploader("Upload Photo (Outside / Inside / Roof / Engine & Bays)", type=["png", "jpg", "jpeg", "webp"])
        in_unit_notes = st.text_area("Notes / Appraisal / Defects Summary", height=70)

        if st.form_submit_button("💾 Save Unit to Inventory", type="primary"):
            if not in_stock_no.strip() or not in_make.strip() or not in_model.strip():
                st.error("Stock Number, Make, and Model are required.")
            else:
                photo_path = save_uploaded_file(in_photo) if in_photo is not None else None
                photos_list = []
                if photo_path:
                    photos_list.append({
                        "zone": in_photo_zone,
                        "path": photo_path,
                        "caption": f"Initial {in_photo_zone} photo",
                        "uploaded_by": current_actor_name,
                        "uploaded_at": datetime.now().isoformat(timespec="seconds"),
                    })

                now_iso = datetime.now().isoformat(timespec="seconds")
                save_record(
                    "VehicleStock",
                    {
                        "stock_number": in_stock_no.strip(),
                        "vehicle_id": in_veh_id.strip() or in_stock_no.strip()[-4:],
                        "vin": in_vin.strip(),
                        "condition": in_cond,
                        "year": int(in_year),
                        "make": in_make.strip(),
                        "model": in_model.strip(),
                        "pdi_tier": in_pdi_tier,
                        "engine": in_engine.strip(),
                        "chassis": in_chassis.strip(),
                        "transmission": in_trans.strip(),
                        "odometer": in_odom.strip(),
                        "slides": in_slides.strip(),
                        "generator": in_gen.strip(),
                        "tanks_hvac": in_tanks_hvac.strip(),
                        "accessories_specs": in_accessories.strip(),
                        "lot_location": in_lot_spot.strip(),
                        "salesperson": in_salesperson.strip(),
                        "acquisition_cost": float(in_cost),
                        "list_price": float(in_list_price),
                        "sale_price": 0.0,
                        "trade_in_allowance": 0.0,
                        "deposit_amount": 0.0,
                        "payment_mode": "Cash",
                        "fi_portal_link": "",
                        "docs_checklist": {
                            "id_verified": False,
                            "insurance_verified": False,
                            "title_trade_docs": False,
                            "we_owe_signed": False,
                        },
                        "doc_attachments": [],
                        "status": "available",
                        "buyer_name": "",
                        "buyer_phone": "",
                        "buyer_email": "",
                        "fi_notes": "",
                        "photos": photos_list,
                        "defects": [],
                        "we_owe_items": [],
                        "deal_log": [
                            {
                                "timestamp": now_iso,
                                "actor": current_actor_name,
                                "event": f"Created unit as AVAILABLE (List: ${float(in_list_price):,.0f})",
                            }
                        ],
                        "linked_wo_id": "",
                        "linked_ro_number": "",
                        "unit_notes": in_unit_notes.strip(),
                        "created_at": now_iso,
                    },
                    actor=current_actor_name,
                )
                st.success(f"Unit {in_stock_no.strip()} added to Sales Inventory!")
                st.rerun()

# Search & Filters (Budget + Keyword + Condition + Status)
f1, f2, f3 = st.columns([2.8, 1.4, 1.3])
with f1:
    q_search = st.text_input(
        "🔍 Search Inventory / Customer Requests",
        placeholder="Search by Stock #, VIN, Vehicle ID, Make/Model, Engine, Chassis, Accessories, Buyer...",
        key="sales_search_q",
    ).strip().lower()
with f2:
    status_filter = st.selectbox(
        "Status Filter",
        ["All Active", "All Units"] + [STATUS_LABELS[s] for s in STOCK_STATUSES],
        key="sales_status_filter",
    )
with f3:
    cond_filter = st.selectbox(
        "Condition",
        ["All", "New", "Used", "Trade-In", "Consignment"],
        key="sales_cond_filter",
    )

b1, b2, b3, b4 = st.columns([1.4, 1.4, 1.5, 1.9])
with b1:
    budget_min = st.number_input(
        "💵 Budget Min ($)",
        min_value=0.0,
        value=0.0,
        step=25000.0,
        key="sales_budget_min",
    )
with b2:
    budget_max = st.number_input(
        "💵 Budget Max ($)",
        min_value=0.0,
        value=0.0,
        step=25000.0,
        help="Leave at 0 for no upper limit (e.g. 300000 to 500000)",
        key="sales_budget_max",
    )
with b3:
    st.write("")
    st.write("")
    include_unpriced = st.checkbox(
        "Include $0 / unpriced units",
        value=False,
        key="sales_include_unpriced",
    )
with b4:
    st.write("")
    st.write("")
    st.button(
        "↺ Reset Filters",
        key="sales_reset_filters",
        on_click=_reset_sales_filters,
        use_container_width=True,
    )

filtered_stock = []
for v in stock_all:
    st_code = str(v.get("status") or "available")
    if status_filter == "All Active" and st_code == "delivered":
        continue
    elif status_filter not in ("All Active", "All Units") and STATUS_LABELS.get(st_code) != status_filter:
        continue

    if cond_filter != "All" and str(v.get("condition") or "") != cond_filter:
        continue

    eff_p = _effective_price(v)
    if budget_min > 0 or budget_max > 0:
        if eff_p <= 0 and not include_unpriced:
            continue
        if eff_p > 0:
            if budget_min > 0 and eff_p < budget_min:
                continue
            if budget_max > 0 and eff_p > budget_max:
                continue

    if q_search:
        hay = " ".join([
            str(v.get("stock_number") or ""),
            str(v.get("vehicle_id") or ""),
            str(v.get("vin") or ""),
            str(v.get("year") or ""),
            str(v.get("make") or ""),
            str(v.get("model") or ""),
            str(v.get("engine") or ""),
            str(v.get("chassis") or ""),
            str(v.get("transmission") or ""),
            str(v.get("slides") or ""),
            str(v.get("generator") or ""),
            str(v.get("tanks_hvac") or ""),
            str(v.get("accessories_specs") or ""),
            str(v.get("buyer_name") or ""),
            str(v.get("linked_ro_number") or ""),
            str(v.get("lot_location") or ""),
        ]).lower()
        if q_search not in hay:
            continue

    filtered_stock.append(v)

if "selected_stock_id" not in st.session_state:
    st.session_state.selected_stock_id = None

if budget_min > 0 or budget_max > 0:
    max_lbl = f"${budget_max:,.0f}" if budget_max > 0 else "No Max"
    st.info(f"Budget filter active: **${budget_min:,.0f} – {max_lbl}** · Showing **{len(filtered_stock)}** matching unit(s).")

if not filtered_stock:
    st.info("No vehicles match the current search or budget filter.")
else:
    st.markdown("### Showroom & Lot Units")
    for unit in filtered_stock:
        uid = unit.get("id")
        st_code = str(unit.get("status") or "available")
        is_sel = st.session_state.selected_stock_id == uid
        unit_title = f"{unit.get('year') or ''} {unit.get('make') or ''} {unit.get('model') or ''}".strip()

        linked_wid = str(unit.get("linked_wo_id") or "")
        linked_jobs = jobs_by_wo.get(linked_wid, [])
        pdi_std_h = round(sum(safe_int(j.get("standard_minutes"), 0) for j in linked_jobs) / 60.0, 2)
        pdi_done = sum(1 for j in linked_jobs if str(j.get("status") or "").lower() == "completed")

        photos_list = list(unit.get("photos") or [])
        thumb_path = _resolve_media_path(photos_list[-1].get("path")) if photos_list else None

        with st.container(border=True):
            c_img, c_info, c_deal, c_btn = st.columns([1.1, 2.8, 2.4, 1.3])
            with c_img:
                if thumb_path is not None:
                    st.image(str(thumb_path), use_container_width=True)
                else:
                    st.markdown("🚐\n\n*No photo*")
            with c_info:
                st.markdown(f"#### {'📌 ' if is_sel else ''}Stock #{unit.get('stock_number')} · {unit_title}")
                st.caption(
                    f"**{unit.get('condition') or 'New'}** · PDI: `{unit.get('pdi_tier') or 'BRONZE'}` · "
                    f"Veh ID: `{unit.get('vehicle_id') or 'N/A'}` · VIN: `{unit.get('vin') or 'N/A'}`"
                )
                spot_txt = f"📍 Spot: `{unit.get('lot_location')}`" if unit.get("lot_location") else "📍 Spot: *Unassigned*"
                ro_txt = (
                    f" · 🔧 RO `#{unit.get('linked_ro_number')}` ({pdi_done}/{len(linked_jobs)} jobs, {pdi_std_h:g}h)"
                    if unit.get("linked_ro_number")
                    else ""
                )
                def_cnt = len(unit.get("defects") or [])
                def_txt = f" · ⚠️ Defects: `{def_cnt}`" if def_cnt else ""
                st.markdown(f"{spot_txt}{ro_txt}{def_txt}")
            with c_deal:
                st.markdown(f"**Status:** {STATUS_LABELS.get(st_code, st_code.upper())}")
                list_p = safe_float(unit.get("list_price"), 0.0)
                sale_p = safe_float(unit.get("sale_price"), 0.0)
                price_line = f"List: `${list_p:,.0f}`" + (f" · **Deal:** `${sale_p:,.0f}`" if sale_p > 0 else "")
                st.markdown(price_line)
                if unit.get("buyer_name"):
                    st.caption(f"👤 Buyer: **{unit.get('buyer_name')}** ({unit.get('buyer_phone') or 'No phone'})")
                else:
                    st.caption(f"Salesperson: {unit.get('salesperson') or 'Unassigned'}")
            with c_btn:
                if st.button(
                    "📂 Managing" if is_sel else "📂 Open Unit",
                    key=f"open_stock_{uid}",
                    type="primary" if is_sel else "secondary",
                    use_container_width=True,
                ):
                    st.session_state.selected_stock_id = uid
                    st.rerun()

selected_unit = next((u for u in stock_all if u.get("id") == st.session_state.selected_stock_id), None)

if selected_unit:
    st.divider()
    uid = selected_unit["id"]
    unit_title = f"{selected_unit.get('year') or ''} {selected_unit.get('make') or ''} {selected_unit.get('model') or ''}".strip()

    h1, h2 = st.columns([4, 1])
    with h1:
        st.markdown(f"## 🧾 Unit Jacket: Stock #{selected_unit.get('stock_number')} — {unit_title}")
    with h2:
        if st.button("✖ Close Unit", key="close_stock_deal", use_container_width=True):
            st.session_state.selected_stock_id = None
            st.rerun()

    tab_tech, tab_photos_def, tab_deal_fi, tab_pdi_bridge = st.tabs([
        "⚙️ Tech Specs, Engine & Accessories",
        f"📸 Zone Photos & Defects ({len(selected_unit.get('photos') or [])} photos / {len(selected_unit.get('defects') or [])} defects)",
        f"💼 Deal, F&I, Docs & We-Owe ({len(selected_unit.get('we_owe_items') or [])})",
        "🔧 Bronze/Silver/Gold PDI & Service RO",
    ])

    with tab_tech:
        with st.form(f"form_update_tech_{uid}"):
            st.markdown("#### Engine, Chassis & Drivetrain")
            e1, e2, e3, e4 = st.columns(4)
            with e1:
                ed_eng = st.text_input("Engine", value=str(selected_unit.get("engine") or ""))
            with e2:
                ed_chs = st.text_input("Chassis", value=str(selected_unit.get("chassis") or ""))
            with e3:
                ed_trn = st.text_input("Transmission", value=str(selected_unit.get("transmission") or ""))
            with e4:
                ed_odo = st.text_input("Odometer & Gen Hours", value=str(selected_unit.get("odometer") or ""))

            st.markdown("#### RV Systems & Equipment")
            s1, s2, s3, s4 = st.columns(4)
            with s1:
                ed_vin = st.text_input("Full VIN", value=str(selected_unit.get("vin") or ""))
            with s2:
                ed_sl = st.text_input("Slide-Outs", value=str(selected_unit.get("slides") or ""))
            with s3:
                ed_gn = st.text_input("Generator", value=str(selected_unit.get("generator") or ""))
            with s4:
                ed_th = st.text_input("Tanks & HVAC", value=str(selected_unit.get("tanks_hvac") or ""))

            ed_acc = st.text_area(
                "Accessories, Packages & Spec Sheet Details",
                value=str(selected_unit.get("accessories_specs") or ""),
                height=100,
            )
            ed_unotes = st.text_area(
                "Appraisal / Inspection / General Notes",
                value=str(selected_unit.get("unit_notes") or ""),
                height=80,
            )

            if st.form_submit_button("💾 Save Technical Specs", type="primary"):
                save_record(
                    "VehicleStock",
                    {
                        **selected_unit,
                        "engine": ed_eng.strip(),
                        "chassis": ed_chs.strip(),
                        "transmission": ed_trn.strip(),
                        "odometer": ed_odo.strip(),
                        "vin": ed_vin.strip(),
                        "slides": ed_sl.strip(),
                        "generator": ed_gn.strip(),
                        "tanks_hvac": ed_th.strip(),
                        "accessories_specs": ed_acc.strip(),
                        "unit_notes": ed_unotes.strip(),
                        "updated_at": datetime.now().isoformat(timespec="seconds"),
                    },
                    rid=uid,
                    actor=current_actor_name,
                )
                st.success("Technical specifications saved.")
                st.rerun()

    with tab_photos_def:
        st.markdown("#### 📸 Add Zone Photo (Outside / Inside / Roof / Engine & Bays)")
        with st.form(f"form_add_zone_photo_{uid}", clear_on_submit=True):
            ph_c1, ph_c2, ph_c3 = st.columns([1.4, 2.6, 2.2])
            with ph_c1:
                ph_zone = st.selectbox("Zone", PHOTO_ZONES, key=f"ph_zone_{uid}")
            with ph_c2:
                ph_cap = st.text_input("Photo Description / Area", placeholder="e.g. Roof front seam, Kitchen slide, Driver side")
            with ph_c3:
                ph_file = st.file_uploader("Image File", type=["png", "jpg", "jpeg", "webp"], key=f"ph_up_{uid}")
            if st.form_submit_button("➕ Add Zone Photo"):
                if ph_file is None:
                    st.error("Please select an image first.")
                else:
                    saved_p = save_uploaded_file(ph_file)
                    p_list = list(selected_unit.get("photos") or [])
                    p_list.append({
                        "zone": ph_zone,
                        "caption": ph_cap.strip() or ph_zone,
                        "path": saved_p,
                        "uploaded_by": current_actor_name,
                        "uploaded_at": datetime.now().isoformat(timespec="seconds"),
                    })
                    save_record("VehicleStock", {**selected_unit, "photos": p_list}, rid=uid, actor=current_actor_name)
                    st.success("Photo added to unit gallery.")
                    st.rerun()

        photos_all = list(selected_unit.get("photos") or [])
        for z_name in PHOTO_ZONES:
            z_photos = [p for p in photos_all if str(p.get("zone") or "Outside") == z_name]
            with st.expander(f"🖼️ {z_name} ({len(z_photos)} photos)", expanded=bool(z_photos)):
                if not z_photos:
                    st.caption(f"No {z_name.lower()} photos uploaded yet.")
                else:
                    cols_per_row = 3
                    for start_i in range(0, len(z_photos), cols_per_row):
                        row_items = z_photos[start_i : start_i + cols_per_row]
                        g_cols = st.columns(cols_per_row)
                        for idx_c, p_item in enumerate(row_items):
                            with g_cols[idx_c]:
                                rp = _resolve_media_path(p_item.get("path"))
                                if rp is not None:
                                    st.image(str(rp), use_container_width=True)
                                st.caption(f"{p_item.get('caption') or z_name} · {p_item.get('uploaded_by') or ''}")

        st.divider()
        st.markdown("#### ⚠️ Recorded Defects & Condition Items")
        defects_list = list(selected_unit.get("defects") or [])
        with st.form(f"form_add_defect_{uid}", clear_on_submit=True):
            d1, d2, d3, d4 = st.columns([1.3, 1.3, 2.6, 1.3])
            with d1:
                d_zone = st.selectbox("Zone", PHOTO_ZONES, key=f"def_zone_{uid}")
            with d2:
                d_sev = st.selectbox("Severity", ["Minor", "Moderate", "Major / Safety"], key=f"def_sev_{uid}")
            with d3:
                d_desc = st.text_input("Defect / Issue Description *", placeholder="e.g. Scratched entry grab handle, awning arm squeak")
            with d4:
                d_disp = st.selectbox("Action / Handling", ["Fix Before Sale", "Add to We-Owe", "As-Is / Noted"], key=f"def_disp_{uid}")
            if st.form_submit_button("➕ Log Defect"):
                if not d_desc.strip():
                    st.error("Please enter a defect description.")
                else:
                    defects_list.append({
                        "zone": d_zone,
                        "severity": d_sev,
                        "description": d_desc.strip(),
                        "disposition": d_disp,
                        "resolved": False,
                        "logged_by": current_actor_name,
                        "logged_at": datetime.now().isoformat(timespec="seconds"),
                    })
                    save_record("VehicleStock", {**selected_unit, "defects": defects_list}, rid=uid, actor=current_actor_name)
                    st.rerun()

        if defects_list:
            for df in defects_list:
                st_badge = "✅ Resolved" if df.get("resolved") else f"⏳ {df.get('disposition') or 'Open'}"
                st.markdown(f"- **[{df.get('zone')}]** {df.get('description')} — *{df.get('severity')}* · `{st_badge}`")
        else:
            st.info("No defects logged for this unit.")

    with tab_deal_fi:
        with st.form(f"form_update_deal_{uid}"):
            st.markdown("#### Status, Location & Pricing")
            u1, u2, u3, u4 = st.columns(4)
            with u1:
                cur_st = str(selected_unit.get("status") or "available")
                st_idx = STOCK_STATUSES.index(cur_st) if cur_st in STOCK_STATUSES else 0
                ed_status = st.selectbox(
                    "Deal / Unit Status",
                    STOCK_STATUSES,
                    index=st_idx,
                    format_func=lambda s: STATUS_LABELS.get(s, s),
                )
            with u2:
                ed_lot = st.text_input("Lot Spot / Location", value=str(selected_unit.get("lot_location") or ""))
            with u3:
                ed_pdi_sel = st.selectbox(
                    "PDI Tier",
                    PDI_PRESETS,
                    index=PDI_PRESETS.index(selected_unit.get("pdi_tier")) if selected_unit.get("pdi_tier") in PDI_PRESETS else 0,
                )
            with u4:
                ed_salesp = st.text_input("Salesperson", value=str(selected_unit.get("salesperson") or ""))

            p_a, p_b, p_c, p_d = st.columns(4)
            with p_a:
                ed_list = st.number_input("List Price ($)", min_value=0.0, value=safe_float(selected_unit.get("list_price"), 0.0), step=500.0)
            with p_b:
                ed_sale = st.number_input("Agreed / Offer Price ($)", min_value=0.0, value=safe_float(selected_unit.get("sale_price"), 0.0), step=500.0)
            with p_c:
                ed_acq = st.number_input("Acquisition Cost ($)", min_value=0.0, value=safe_float(selected_unit.get("acquisition_cost"), 0.0), step=500.0)
            with p_d:
                ed_trade = st.number_input("Trade-In Allowance ($)", min_value=0.0, value=safe_float(selected_unit.get("trade_in_allowance"), 0.0), step=500.0)

            st.markdown("#### Buyer & F&I (Financing / External Portal / Protection)")
            b1, b2, b3, b4 = st.columns(4)
            with b1:
                ed_buyer = st.text_input("Buyer Full Name", value=str(selected_unit.get("buyer_name") or ""))
            with b2:
                ed_phone = st.text_input("Buyer Phone", value=str(selected_unit.get("buyer_phone") or ""))
            with b3:
                ed_email = st.text_input("Buyer Email", value=str(selected_unit.get("buyer_email") or ""))
            with b4:
                ed_dep = st.number_input("Deposit Received ($)", min_value=0.0, value=safe_float(selected_unit.get("deposit_amount"), 0.0), step=250.0)

            f_col1, f_col2 = st.columns([1.5, 2.5])
            with f_col1:
                cur_pay = str(selected_unit.get("payment_mode") or "Cash")
                ed_pay = st.selectbox(
                    "Payment / Financing Status",
                    PAYMENT_MODES,
                    index=PAYMENT_MODES.index(cur_pay) if cur_pay in PAYMENT_MODES else 0,
                )
            with f_col2:
                ed_portal = st.text_input(
                    "External Lender / F&I Portal Reference or Link",
                    value=str(selected_unit.get("fi_portal_link") or ""),
                    placeholder="e.g. External bank portal / lender application reference",
                )

            ed_fi = st.text_area(
                "F&I Notes (Extended Warranty, GAP, Protection Packages, Lender Terms)",
                value=str(selected_unit.get("fi_notes") or ""),
                height=75,
            )

            st.markdown("#### Buyer & Deal Documents Checklist")
            docs_chk = dict(selected_unit.get("docs_checklist") or {})
            dc1, dc2, dc3, dc4 = st.columns(4)
            with dc1:
                chk_id = st.checkbox("ID / Driver License Checked", value=bool(docs_chk.get("id_verified")))
            with dc2:
                chk_ins = st.checkbox("Proof of Insurance Checked", value=bool(docs_chk.get("insurance_verified")))
            with dc3:
                chk_ttl = st.checkbox("Title / Trade-In Docs Ready", value=bool(docs_chk.get("title_trade_docs")))
            with dc4:
                chk_wo = st.checkbox("We-Owe / Deal Sheet Signed", value=bool(docs_chk.get("we_owe_signed")))

            if st.form_submit_button("💾 Save Deal, F&I & Docs Checklist", type="primary"):
                now_iso = datetime.now().isoformat(timespec="seconds")
                prev_status = str(selected_unit.get("status") or "available")
                log_list = list(selected_unit.get("deal_log") or [])
                if prev_status != ed_status or safe_float(selected_unit.get("sale_price"), 0.0) != float(ed_sale):
                    log_list.append({
                        "timestamp": now_iso,
                        "actor": current_actor_name,
                        "event": f"Status: {ed_status} · Sale/Offer: ${float(ed_sale):,.0f} · Payment: {ed_pay}",
                    })

                updated_unit = {
                    **selected_unit,
                    "status": ed_status,
                    "lot_location": ed_lot.strip(),
                    "pdi_tier": ed_pdi_sel,
                    "salesperson": ed_salesp.strip(),
                    "list_price": float(ed_list),
                    "sale_price": float(ed_sale),
                    "acquisition_cost": float(ed_acq),
                    "trade_in_allowance": float(ed_trade),
                    "deposit_amount": float(ed_dep),
                    "payment_mode": ed_pay,
                    "fi_portal_link": ed_portal.strip(),
                    "buyer_name": ed_buyer.strip(),
                    "buyer_phone": ed_phone.strip(),
                    "buyer_email": ed_email.strip(),
                    "fi_notes": ed_fi.strip(),
                    "docs_checklist": {
                        "id_verified": bool(chk_id),
                        "insurance_verified": bool(chk_ins),
                        "title_trade_docs": bool(chk_ttl),
                        "we_owe_signed": bool(chk_wo),
                    },
                    "deal_log": log_list,
                    "updated_at": now_iso,
                }
                if ed_status == "delivered" and not selected_unit.get("delivered_at"):
                    updated_unit["delivered_at"] = now_iso

                save_record("VehicleStock", updated_unit, rid=uid, actor=current_actor_name)

                linked_wid = str(selected_unit.get("linked_wo_id") or "")
                if linked_wid and linked_wid in wo_by_id and ed_buyer.strip():
                    parent_wo = wo_by_id[linked_wid]
                    save_record(
                        "WorkOrder",
                        {
                            **parent_wo,
                            "customer_name": ed_buyer.strip(),
                            "customer_phone": ed_phone.strip(),
                            "customer_email": ed_email.strip(),
                            "updated_at": now_iso,
                        },
                        rid=linked_wid,
                        actor=current_actor_name,
                    )

                st.success("Deal, F&I, and documents checklist saved.")
                st.rerun()

        st.markdown("#### 📎 Attach Customer / Deal Document Photo or Scan")
        with st.form(f"form_add_deal_doc_{uid}", clear_on_submit=True):
            ad1, ad2, ad3 = st.columns([1.5, 2.5, 2.2])
            with ad1:
                doc_type = st.selectbox(
                    "Document Type",
                    ["ID / Driver License", "Insurance Card", "Title / Registration", "Trade-In Docs", "Signed Contract / We-Owe"],
                    key=f"doc_type_{uid}",
                )
            with ad2:
                doc_lbl = st.text_input("Label / Notes", placeholder="e.g. Front ID / Policy #", key=f"doc_lbl_{uid}")
            with ad3:
                doc_file = st.file_uploader("Upload Image / Scan", type=["png", "jpg", "jpeg", "webp"], key=f"doc_up_{uid}")
            if st.form_submit_button("📎 Attach Document"):
                if doc_file is None:
                    st.error("Select a file to attach.")
                else:
                    saved_doc = save_uploaded_file(doc_file)
                    d_atts = list(selected_unit.get("doc_attachments") or [])
                    d_atts.append({
                        "type": doc_type,
                        "label": doc_lbl.strip() or doc_type,
                        "path": saved_doc,
                        "uploaded_by": current_actor_name,
                        "uploaded_at": datetime.now().isoformat(timespec="seconds"),
                    })
                    save_record("VehicleStock", {**selected_unit, "doc_attachments": d_atts}, rid=uid, actor=current_actor_name)
                    st.success("Document attached.")
                    st.rerun()

        doc_atts = list(selected_unit.get("doc_attachments") or [])
        if doc_atts:
            for att in doc_atts:
                rp = _resolve_media_path(att.get("path"))
                with st.expander(f"📄 {att.get('type')} — {att.get('label')} ({att.get('uploaded_at') or ''})", expanded=False):
                    if rp is not None:
                        st.image(str(rp), width=420)
                    st.caption(f"Uploaded by: {att.get('uploaded_by') or 'N/A'}")

        st.divider()
        st.markdown("#### 📋 We-Owe / Due Bill Items")
        we_owe_list = list(selected_unit.get("we_owe_items") or [])
        with st.form(f"form_add_we_owe_{uid}", clear_on_submit=True):
            w1, w2, w3 = st.columns([3.2, 1.3, 1])
            with w1:
                wo_item_desc = st.text_input("We-Owe Item *", placeholder="e.g. Install solar kit / replace entry step mat")
            with w2:
                wo_item_resp = st.selectbox("Department", ["Technician", "Parts", "Details", "Sales"])
            with w3:
                wo_item_hrs = st.number_input("Est. Hours", min_value=0.25, value=1.0, step=0.25)
            if st.form_submit_button("➕ Add We-Owe Item"):
                if wo_item_desc.strip():
                    we_owe_list.append({
                        "description": wo_item_desc.strip(),
                        "department": wo_item_resp,
                        "est_hours": float(wo_item_hrs),
                        "completed": False,
                        "added_by": current_actor_name,
                        "added_at": datetime.now().isoformat(timespec="seconds"),
                    })
                    save_record("VehicleStock", {**selected_unit, "we_owe_items": we_owe_list}, rid=uid, actor=current_actor_name)
                    st.rerun()

        if we_owe_list:
            for item in we_owe_list:
                done_mark = "✅" if item.get("completed") else "⬜"
                st.markdown(
                    f"- {done_mark} **{item.get('description')}** · Dept: `{item.get('department')}` · Est: `{safe_float(item.get('est_hours'), 0.0):g}h`"
                )
        else:
            st.info("No We-Owe items recorded for this unit.")

        deal_log = list(selected_unit.get("deal_log") or [])
        if deal_log:
            with st.expander("🕒 Deal & Status History", expanded=False):
                for ev in reversed(deal_log[-15:]):
                    st.caption(f"`{ev.get('timestamp')}` · **{ev.get('actor')}** — {ev.get('event')}")

    with tab_pdi_bridge:
        linked_wid = str(selected_unit.get("linked_wo_id") or "")
        linked_wo = wo_by_id.get(linked_wid)

        if linked_wo:
            ro_num = linked_wo.get("ro_number") or selected_unit.get("linked_ro_number")
            wo_jobs = jobs_by_wo.get(linked_wid, [])
            st.success(f"Linked to Internal Service RO **#{ro_num}** (Status: `{str(linked_wo.get('status') or 'open').upper()}`)")

            for jb in wo_jobs:
                done_c, tot_c = _checklist_progress(jb)
                chk_info = f" · Checklist: `{done_c}/{tot_c}`" if tot_c > 0 else ""
                st.markdown(
                    f"- **Job #{jb.get('job_number')} — {jb.get('title')}** · "
                    f"Status: `{str(jb.get('status') or 'not_started').upper()}` · "
                    f"Std: `{round(safe_int(jb.get('standard_minutes'), 0) / 60.0, 2):g}h`{chk_info}"
                )
        else:
            st.info("Create an internal PDI Work Order using your Bronze / Silver / Gold checklist tiers.")
            with st.form(f"form_create_pdi_wo_{uid}"):
                p_c1, p_c2, p_c3 = st.columns([1.4, 2.2, 2.4])
                with p_c1:
                    suggested_ro = _next_internal_ro_number(wos_all)
                    new_ro_num = st.text_input("Internal RO # *", value=suggested_ro)
                with p_c2:
                    chosen_pdi_tier = st.selectbox(
                        "PDI Tier",
                        PDI_PRESETS,
                        index=PDI_PRESETS.index(selected_unit.get("pdi_tier")) if selected_unit.get("pdi_tier") in PDI_PRESETS else 0,
                    )
                with p_c3:
                    include_we_owe = st.checkbox(
                        f"Include pending We-Owe items ({sum(1 for x in (selected_unit.get('we_owe_items') or []) if not x.get('completed'))})",
                        value=True,
                    )

                detected_tiers = detect_inspection_tiers(f"PDI [{chosen_pdi_tier}]")
                auto_pdi_mins = calculate_inspection_minutes(detected_tiers)
                st.caption(
                    f"Standard PDI time from `inspection_checklists.py`: **{auto_pdi_mins} min ({auto_pdi_mins / 60.0:g}h)** "
                    f"for tiers `{', '.join(detected_tiers)}`"
                )

                if st.form_submit_button("🔧 Create Internal PDI Work Order", type="primary"):
                    now_iso = datetime.now().isoformat(timespec="seconds")
                    cust_display = (
                        str(selected_unit.get("buyer_name") or "").strip()
                        or f"STOCK #{selected_unit.get('stock_number')} (INTERNAL SALES)"
                    )
                    wo_payload = {
                        "ro_number": new_ro_num.strip(),
                        "vehicle_id": str(selected_unit.get("vehicle_id") or selected_unit.get("stock_number") or "0000"),
                        "year": selected_unit.get("year") or "",
                        "make": selected_unit.get("make") or "",
                        "model": selected_unit.get("model") or "",
                        "customer_name": cust_display,
                        "customer_phone": str(selected_unit.get("buyer_phone") or "").strip(),
                        "customer_email": str(selected_unit.get("buyer_email") or "").strip(),
                        "work_classification": "INTERNAL / SALES",
                        "odometer": str(selected_unit.get("odometer") or ""),
                        "reception_notes": (
                            f"Internal Sales PDI [{chosen_pdi_tier}] — Stock #{selected_unit.get('stock_number')}. "
                            f"{selected_unit.get('unit_notes') or ''}"
                        ).strip(),
                        "status": "open",
                        "damages": [],
                    }
                    new_wid = save_record("WorkOrder", wo_payload, actor=current_actor_name)

                    veh_lbl = f"RO {new_ro_num.strip()} · {unit_title} · {cust_display}"
                    save_record(
                        "Job",
                        {
                            "work_order_id": new_wid,
                            "ro_number": new_ro_num.strip(),
                            "vehicle_label": veh_lbl,
                            "job_number": 1,
                            "title": f"PDI [{chosen_pdi_tier}] — Stock #{selected_unit.get('stock_number')}",
                            "category": "INTERNAL / SALES",
                            "department": "Technician",
                            "specialty": "PDI",
                            "standard_minutes": int(auto_pdi_mins),
                            "net_minutes": 0,
                            "net_seconds": 0,
                            "waiting_minutes": 0,
                            "waiting_seconds": 0,
                            "status": "not_started",
                            "job_notes": str(selected_unit.get("fi_notes") or ""),
                        },
                        actor=current_actor_name,
                    )

                    if include_we_owe:
                        job_idx = 2
                        for item in (selected_unit.get("we_owe_items") or []):
                            if item.get("completed"):
                                continue
                            save_record(
                                "Job",
                                {
                                    "work_order_id": new_wid,
                                    "ro_number": new_ro_num.strip(),
                                    "vehicle_label": veh_lbl,
                                    "job_number": job_idx,
                                    "title": f"[We-Owe] {item.get('description')}",
                                    "category": "INTERNAL / SALES",
                                    "department": item.get("department") or "Technician",
                                    "specialty": "Accessories / Prep",
                                    "standard_minutes": int(round(safe_float(item.get("est_hours"), 1.0) * 60)),
                                    "net_minutes": 0,
                                    "net_seconds": 0,
                                    "waiting_minutes": 0,
                                    "waiting_seconds": 0,
                                    "status": "not_started",
                                },
                                actor=current_actor_name,
                            )
                            job_idx += 1

                    log_list = list(selected_unit.get("deal_log") or [])
                    log_list.append({
                        "timestamp": now_iso,
                        "actor": current_actor_name,
                        "event": f"Created Internal RO #{new_ro_num.strip()} with PDI [{chosen_pdi_tier}] ({auto_pdi_mins} min)",
                    })

                    save_record(
                        "VehicleStock",
                        {
                            **selected_unit,
                            "status": "in_pdi",
                            "pdi_tier": chosen_pdi_tier,
                            "linked_wo_id": new_wid,
                            "linked_ro_number": new_ro_num.strip(),
                            "deal_log": log_list,
                            "updated_at": now_iso,
                        },
                        rid=uid,
                        actor=current_actor_name,
                    )
                    st.success(f"Internal RO #{new_ro_num.strip()} created with PDI [{chosen_pdi_tier}]!")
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
