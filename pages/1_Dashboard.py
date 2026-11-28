# pages/1_Dashboard.py
from datetime import datetime
from pathlib import Path
import uuid
import pandas as pd
import streamlit as st
from utils import (
    APP_DIR,
    db,
    get_rows,
    get_record,
    fresh_rows,
    fresh_record,
    live_polling_fragment,
    save_record,
    save_uploaded_file,
    calculate_live_times,
    get_consolidated_job_timer_payload,
    safe_float,
    safe_int,
    t,
    render_active_user_selector,
    enforce_page_access,
)
from inspection_checklists import (
    build_checklist_state,
    calculate_inspection_minutes,
    detect_inspection_tiers,
)

st.set_page_config(
    page_title=f"{t('menu_dashboard')} · {t('title')}",
    page_icon="📊",
    layout="wide",
)

active_user = render_active_user_selector()
enforce_page_access("dashboard")
current_actor_name = (active_user or {}).get("full_name") or "Francesco Brazzale"

if "modal_damages" not in st.session_state:
    st.session_state.modal_damages = []
if "modal_jobs" not in st.session_state:
    st.session_state.modal_jobs = []
if "show_wo_modal" not in st.session_state:
    st.session_state.show_wo_modal = False

tech_users = [
    u.get("full_name")
    for u in get_rows("User")
    if u.get("department") in ("technician", "details") and u.get("full_name")
] or ["Francesco Brazzale"]


def _resolve_media_path(raw_path: object) -> Path | None:
    p_str = str(raw_path or "").strip()
    if not p_str:
        return None
    p = Path(p_str)
    if not p.is_absolute():
        p = APP_DIR / p
    return p if p.exists() and p.is_file() else None


def _extract_saved_id(saved_obj: object, fallback_id: object = None) -> object:
    if isinstance(saved_obj, dict) and saved_obj.get("id") is not None:
        return saved_obj.get("id")
    if saved_obj is not None and not isinstance(saved_obj, dict):
        obj_id = getattr(saved_obj, "id", None)
        if obj_id is not None:
            return obj_id
        if isinstance(saved_obj, (str, int)):
            return saved_obj
    return fallback_id


def _is_notif_for_dashboard(notif: dict, user: dict) -> bool:
    if bool(notif.get("read_dash", notif.get("read", False))):
        return False
    target_role = str(notif.get("target_role") or "").strip().lower()
    target_dept = str(notif.get("target_department") or "").strip().lower()
    if target_role or target_dept:
        role_ok = bool(target_role and str((user or {}).get("role") or "").strip().lower() == target_role)
        dept_ok = bool(target_dept and str((user or {}).get("department") or "").strip().lower() == target_dept)
        return role_ok or dept_ok
    return True


def _format_checklist_reading(item_label: str, reading_val: str) -> str:
    raw = str(reading_val or "").strip()
    if not raw:
        return ""

    parts = [p.strip() for p in raw.split(" / ") if p.strip() != ""]
    blanks_count = item_label.count("___")

    if blanks_count >= 2 and len(parts) > 1:
        labels = []
        chunks = item_label.split("___")
        for idx in range(len(parts)):
            if idx < len(chunks) - 1:
                tokens = chunks[idx].strip().split()
                lbl = tokens[-1] if tokens else f"Val {idx + 1}"
                if lbl in ("/", "-", "—", ":"):
                    lbl = f"Val {idx + 1}"
            else:
                lbl = f"Val {idx + 1}"
            labels.append(f"{lbl}: {parts[idx]}")
        return " | ".join(labels)

    return raw


@live_polling_fragment(run_every=5)
def _render_dashboard_notifications_popover(actor_name: str, user_obj: dict):
    all_notifs = fresh_rows("Notification")
    unread_dash = [n for n in all_notifs if _is_notif_for_dashboard(n, user_obj)]

    pop_label = f"🔔 {t('notif_button')} ({len(unread_dash)})"
    with st.popover(pop_label, use_container_width=True):
        h1, h2 = st.columns([2.2, 1])
        h1.markdown(f"**🔔 {t('notif_title')}**")
        if unread_dash:
            if h2.button("✓ Read all", key="btn_read_dash_fixed", use_container_width=True):
                for n in unread_dash:
                    save_record("Notification", {**n, "read_dash": True}, rid=n["id"], actor=actor_name)
                st.rerun()

            ordered_unread = list(reversed(unread_dash))
            show_all_notifs = st.checkbox(
                f"Show all ({len(ordered_unread)})",
                value=len(ordered_unread) <= 8,
                key="chk_show_all_notifs",
            )
            items_to_show = ordered_unread if show_all_notifs else ordered_unread[:6]

            with st.container(height=280, border=False):
                for idx, n in enumerate(items_to_show):
                    title_txt = str(n.get("title") or "Notification").strip()
                    body_txt = str(n.get("body") or "").strip()
                    st.markdown(f"**{title_txt}**")
                    if body_txt:
                        st.caption(body_txt)
                    if idx < len(items_to_show) - 1:
                        st.markdown("<hr style='margin: 6px 0; opacity: 0.2;'>", unsafe_allow_html=True)
        else:
            st.info(t("notif_empty"))


@live_polling_fragment(run_every=5)
def _render_live_kpi_board():
    wos_live = fresh_rows("WorkOrder")
    jobs_live = fresh_rows("Job")
    approvals_live = fresh_rows("WorkApprovalRequest")
    parts_live = fresh_rows("PartsRequest")
    warr_live = fresh_rows("WarrantyClaim")
    rejects_live = fresh_rows("RejectRecord")

    open_cnt = sum(1 for w in wos_live if str(w.get("status") or "").lower() in ("open", "in_progress"))
    jobs_cnt = sum(1 for j in jobs_live if str(j.get("status") or "").lower() == "in_progress")
    pend_app_cnt = sum(1 for wa in approvals_live if str(wa.get("status") or "").lower() == "pending_approval")
    parts_cnt = sum(
        1 for p in parts_live
        if str(p.get("status") or "new").lower() not in ("delivered", "approved", "completed", "cancelled")
    )
    warr_cnt = sum(
        1 for c in warr_live
        if str(c.get("status") or "submitted").lower() not in ("approved", "completed", "closed", "rejected")
    )
    rej_cnt = len(rejects_live)

    r1_c1, r1_c2, r1_c3, r1_c4 = st.columns(4)
    r1_c1.metric(t("open_wo"), open_cnt)
    r1_c2.metric(t("jobs_prog"), jobs_cnt)
    r1_c3.metric("📝 PENDING APPROVALS", pend_app_cnt)
    r1_c4.metric(t("parts_pend"), parts_cnt)

    r2_c1, r2_c2, r2_c3 = st.columns(3)
    r2_c1.metric(t("warr_pend"), warr_cnt)
    r2_c2.metric(t("reject_returns"), rej_cnt)
    r2_c3.metric(t("total_wo"), len(wos_live))


@live_polling_fragment(run_every=1)
def _render_mgr_job_live_timers(job_id: str, fallback_job: dict):
    live_j = fresh_record("Job", job_id) or fallback_job
    j_status = str(live_j.get("status") or "not_started").lower()
    net_m, wait_m, extra_s = calculate_live_times(live_j)
    net_s_display = extra_s if j_status == "in_progress" else safe_int(live_j.get("net_seconds"), 0)
    wait_s_display = (
        extra_s
        if j_status in ("waiting_parts", "waiting_warranty", "waiting_approval")
        else safe_int(live_j.get("waiting_seconds"), 0)
    )
    std_m = safe_int(live_j.get("standard_minutes"), 60)

    tc1, tc2, tc3 = st.columns(3)
    tc1.metric(
        "⏱️ Net Worked Time",
        f"{net_m}m {net_s_display:02d}s" if (j_status == "in_progress" or net_s_display > 0) else f"{net_m} mins",
    )
    tc2.metric(
        "⏳ Waiting Time",
        f"{wait_m}m {wait_s_display:02d}s"
        if (j_status in ("waiting_parts", "waiting_warranty", "waiting_approval") or wait_s_display > 0)
        else f"{wait_m} mins",
    )
    tc3.metric("🎯 Standard Target", f"{std_m} mins ({std_m / 60.0:.2f}h)")


def modal_new_work_order():
    st.markdown("### VEHICLE & CUSTOMER")
    c1, c2 = st.columns(2)
    with c1:
        ro_number = st.text_input("RO Number (5 digits) *", placeholder="e.g. 11111", key="modal_ro_number")
        vehicle_id = st.text_input("Vehicle ID (4 digits) *", placeholder="e.g. 3333", key="modal_vehicle_id")
        year = st.number_input("Year", min_value=1960, max_value=2100, value=2026, key="modal_year")
        make = st.text_input("Make", placeholder="e.g. Newmar", key="modal_make")
        model = st.text_input("Model", placeholder="e.g. Dutch Star", key="modal_model")
    with c2:
        customer_name = st.text_input("Customer Name", key="modal_customer_name")
        customer_phone = st.text_input("Phone", key="modal_customer_phone")
        customer_email = st.text_input("Email", key="modal_customer_email")
        work_classification = st.selectbox("Work Classification", ["CUSTOMER PAY", "WARRANTY", "STOCK"], key="modal_work_class")
        odometer = st.number_input("Odometer (miles)", min_value=0, value=0, key="modal_odometer")

    reception_notes = st.text_area("Notes / Reception Details", key="modal_reception_notes")

    st.divider()
    st.markdown("### EXISTING DAMAGE - SCRATCHES & CRACKS")

    damages_to_remove = None
    for idx, d in enumerate(st.session_state.modal_damages):
        with st.expander(f"Damage #{idx+1} - {d.get('area') or 'New area'}", expanded=True):
            cd1, cd2, cd3, cd4 = st.columns([3, 2, 2, 1])
            with cd1:
                d["area"] = st.text_input("Area", value=d.get("area") or "", key=f"d_area_{d['id']}", placeholder="e.g. Driver Side")
            with cd2:
                type_opts = ["Scratch", "Crack", "Dent", "Chip", "Other"]
                type_idx = type_opts.index(d.get("type")) if d.get("type") in type_opts else 0
                d["type"] = st.selectbox("Type", type_opts, index=type_idx, key=f"d_type_{d['id']}")
            with cd3:
                sev_opts = ["Minor", "Moderate", "Major"]
                sev_idx = sev_opts.index(d.get("severity")) if d.get("severity") in sev_opts else 0
                d["severity"] = st.selectbox("Severity", sev_opts, index=sev_idx, key=f"d_sev_{d['id']}")
            with cd4:
                st.write("")
                st.write("")
                if st.button("🗑️", key=f"del_dmg_{d['id']}", help="Remove this damage"):
                    damages_to_remove = d["id"]

            d["notes"] = st.text_area("Damage Notes", value=d.get("notes") or "", key=f"d_notes_{d['id']}")
            d_file = st.file_uploader("📸 Damage Photo", type=["png", "jpg", "jpeg"], key=f"d_photo_file_{d['id']}")

            if d_file is not None:
                d["photo"] = save_uploaded_file(d_file)
                st.image(d_file, width=150)
            elif d.get("photo"):
                st.caption(f"Saved photo: {Path(str(d['photo'])).name}")

    if damages_to_remove:
        st.session_state.modal_damages = [x for x in st.session_state.modal_damages if x["id"] != damages_to_remove]
        st.rerun()

    if st.button("+ Add damage", use_container_width=True, key="btn_add_dmg_modal"):
        st.session_state.modal_damages.append({
            "id": uuid.uuid4().hex[:6],
            "area": "",
            "type": "Scratch",
            "severity": "Minor",
            "notes": "",
            "photo": None,
        })
        st.rerun()

    st.divider()
    st.markdown("### JOBS LIST")

    job_to_remove = None
    for idx, j in enumerate(st.session_state.modal_jobs):
        with st.container(border=True):
            cj1, cj2, cj3 = st.columns([1, 4, 1])
            with cj1:
                st.markdown(f"#### Point #{idx+1}")
            with cj2:
                j["title"] = st.text_input("Job Description", value=j.get("title") or "", key=f"j_title_{j['id']}")
                detected = detect_inspection_tiers(j["title"])
                if detected:
                    mins_preview = calculate_inspection_minutes(detected)
                    st.caption(f"📋 Auto-Checklist attached: **{' + '.join(detected)}** (Standard Target: **{mins_preview} mins / {mins_preview / 60.0:.2f}h**)")
            with cj3:
                st.write("")
                if st.button("🗑️", key=f"del_job_{j['id']}", help="Remove this job point", use_container_width=True):
                    job_to_remove = j["id"]

            cj3_sub, cj4, cj5 = st.columns(3)
            with cj3_sub:
                cat_opts = ["CUSTOMER PAY", "WARRANTY", "STOCK"]
                cat_idx = cat_opts.index(j.get("category")) if j.get("category") in cat_opts else 0
                j["category"] = st.selectbox("Payment Option", cat_opts, index=cat_idx, key=f"j_cat_{j['id']}")
            with cj4:
                dept_opts = ["technician", "details"]
                dept_idx = dept_opts.index(j.get("department")) if j.get("department") in dept_opts else 0
                j["department"] = st.selectbox("Department", dept_opts, index=dept_idx, key=f"j_dept_{j['id']}")
            with cj5:
                spec_opts = ["general", "interior", "engine", "body", "detailing"]
                spec_idx = spec_opts.index(j.get("specialty")) if j.get("specialty") in spec_opts else 0
                j["specialty"] = st.selectbox("Specialty", spec_opts, index=spec_idx, key=f"j_spec_{j['id']}")

            cur_std_m = safe_int(j.get("standard_minutes"), 60)
            new_std_h = st.number_input(
                "⏱️ Standard Time (hours)",
                min_value=0.0,
                max_value=100.0,
                value=round(cur_std_m / 60.0, 2),
                step=0.5,
                key=f"j_std_hrs_{j['id']}",
            )
            j["standard_minutes"] = int(round(new_std_h * 60.0))

            j["job_notes"] = st.text_area("Job Notes", value=j.get("job_notes") or "", key=f"j_notes_{j['id']}")

            j_file = st.file_uploader("📄 Attach Document / Instructions", type=["pdf", "png", "jpg", "jpeg", "txt", "docx", "xlsx"], key=f"j_doc_{j['id']}")
            if j_file is not None:
                j["document"] = save_uploaded_file(j_file)
                st.success(f"Document uploaded: {j_file.name}")
            elif j.get("document"):
                st.caption(f"📎 Attached document: {Path(str(j['document'])).name}")

            try:
                tech_idx = tech_users.index(j.get("assigned_to_name")) if j.get("assigned_to_name") in tech_users else 0
            except ValueError:
                tech_idx = 0
            j["assigned_to_name"] = st.selectbox("Assigned Mechanic", tech_users, index=tech_idx, key=f"j_assign_{j['id']}")

    if job_to_remove:
        st.session_state.modal_jobs = [x for x in st.session_state.modal_jobs if x["id"] != job_to_remove]
        st.rerun()

    if st.button("+ Add job point", use_container_width=True, type="secondary", key="btn_add_job_modal"):
        new_num = len(st.session_state.modal_jobs) + 1
        st.session_state.modal_jobs.append({
            "id": uuid.uuid4().hex[:6],
            "job_number": new_num,
            "title": "",
            "category": work_classification,
            "department": "technician",
            "specialty": "general",
            "job_notes": "",
            "assigned_to_name": tech_users[0],
            "standard_minutes": 60,
            "document": None,
        })
        st.rerun()

    st.divider()
    c_btn1, c_btn2 = st.columns(2)
    with c_btn1:
        if st.button(t("cancel"), use_container_width=True, key="btn_modal_cancel"):
            st.session_state.modal_damages = []
            st.session_state.modal_jobs = []
            st.session_state.show_wo_modal = False
            st.rerun()
    with c_btn2:
        if st.button(t("save"), type="primary", use_container_width=True, key="btn_modal_save"):
            clean_ro = str(ro_number or "").strip()
            clean_vid = str(vehicle_id or "").strip()
            if clean_ro and clean_vid:
                now_iso = datetime.now().isoformat()
                saved_wo = save_record("WorkOrder", {
                    "ro_number": clean_ro,
                    "vehicle_id": clean_vid,
                    "year": safe_int(year, 2026),
                    "make": str(make or "").strip(),
                    "model": str(model or "").strip(),
                    "customer_name": str(customer_name or "").strip(),
                    "customer_phone": str(customer_phone or "").strip(),
                    "customer_email": str(customer_email or "").strip(),
                    "odometer": safe_int(odometer, 0),
                    "work_classification": work_classification,
                    "warranty_status": "Not Applicable" if work_classification != "WARRANTY" else "Pending",
                    "status": "open",
                    "reception_notes": str(reception_notes or "").strip(),
                    "damages": st.session_state.modal_damages,
                    "inspection_history": [],
                    "created_at": now_iso,
                }, actor=current_actor_name)
                wo_id = _extract_saved_id(saved_wo)

                for idx_j, j_item in enumerate(st.session_state.modal_jobs):
                    title_val = str(j_item.get("title") or "").strip()
                    tiers = detect_inspection_tiers(title_val)
                    if tiers:
                        std_mins = calculate_inspection_minutes(tiers)
                        checklist_data = build_checklist_state(tiers)
                    else:
                        std_mins = safe_int(j_item.get("standard_minutes"), 60)
                        checklist_data = None

                    save_record("Job", {
                        "work_order_id": wo_id,
                        "ro_number": clean_ro,
                        "vehicle_label": f"RO {clean_ro} · {year} {make} {model} · {customer_name}".strip(" ·"),
                        "job_number": idx_j + 1,
                        "title": title_val,
                        "category": j_item.get("category") or work_classification,
                        "department": j_item.get("department") or "technician",
                        "specialty": j_item.get("specialty") or "general",
                        "job_notes": str(j_item.get("job_notes") or "").strip(),
                        "assigned_to_name": j_item.get("assigned_to_name") or tech_users[0],
                        "status": "not_started",
                        "standard_minutes": std_mins,
                        "net_minutes": 0,
                        "net_seconds": 0,
                        "waiting_minutes": 0,
                        "waiting_seconds": 0,
                        "job_photos": [],
                        "document": j_item.get("document"),
                        "job_notes_history": [],
                        "inspection_checklist": checklist_data,
                        "created_at": now_iso,
                    }, actor=current_actor_name)

                st.session_state.modal_damages = []
                st.session_state.modal_jobs = []
                st.session_state.show_wo_modal = False
                st.success("Work Order successfully saved!")
                st.rerun()
            else:
                st.error("RO Number and Vehicle ID are required!")


col_t1, col_t2, col_t3 = st.columns([3, 1.35, 1.25])
with col_t1:
    st.title(t("shop_overview"))
    st.caption(t("reception_caption"))

with col_t2:
    _render_dashboard_notifications_popover(current_actor_name, active_user)

with col_t3:
    if not st.session_state.show_wo_modal:
        if st.button(t("new_work_order"), type="primary", use_container_width=True, key="btn_main_open_modal"):
            st.session_state.show_wo_modal = True
            st.rerun()

if st.session_state.show_wo_modal:
    st.markdown("---")
    with st.container(border=True):
        modal_new_work_order()
    st.markdown("---")

_render_live_kpi_board()

wos = get_rows("WorkOrder")
jobs = get_rows("Job")
all_work_approvals = get_rows("WorkApprovalRequest")
pending_approvals = [wa for wa in all_work_approvals if str(wa.get("status") or "").lower() == "pending_approval"]

st.divider()
st.markdown(f"### {t('active_wo')}")
active_list = [w for w in wos if str(w.get("status") or "").lower() != "completed"]
if active_list:
    df_active = pd.DataFrame(active_list)
    cols_active = [c for c in ["ro_number", "vehicle_id", "make", "model", "customer_name", "status"] if c in df_active.columns]
    st.dataframe(df_active[cols_active], use_container_width=True, hide_index=True)
else:
    st.info("No active work orders.")

st.divider()
st.markdown(f"### 📝 Pending Work / Estimate Approvals ({len(pending_approvals)})")
st.caption("Labor estimates and repair approvals submitted directly by technicians. Contact the customer to approve or decline.")

all_wo_map = {w["id"]: w for w in wos if w.get("id")}

if pending_approvals:
    for wa in pending_approvals:
        wa_id = wa.get("id")
        parent_wo = all_wo_map.get(wa.get("work_order_id"), {})
        cust_name = parent_wo.get("customer_name") or "N/A"
        cust_phone = parent_wo.get("customer_phone") or "N/A"
        cust_email = parent_wo.get("customer_email") or "N/A"
        veh_label = f"{parent_wo.get('year') or ''} {parent_wo.get('make') or ''} {parent_wo.get('model') or ''}".strip() or "Vehicle N/A"

        with st.container(border=True):
            ac1, ac2 = st.columns([3, 2])
            with ac1:
                st.markdown(f"#### RO #{wa.get('ro_number') or 'N/A'} · {wa.get('work_summary') or 'Work Item'}")
                st.caption(
                    f"Job: **{wa.get('job_title') or wa.get('job_id') or 'N/A'}** | "
                    f"Tech: **{wa.get('requested_by_name') or 'N/A'}** | "
                    f"Vehicle: **{veh_label}**"
                )
                st.info(f"📞 **Customer:** {cust_name} | **Phone:** `{cust_phone}` | **Email:** `{cust_email}`")

                if wa.get("part_needed"):
                    st.markdown(f"🔩 **Part Needed (to be requested after approval):** `{wa.get('part_needed')}`")
                if wa.get("reason"):
                    st.markdown(f"❓ **Defect / Reason:** {wa.get('reason')}")
                if wa.get("work_needed"):
                    st.markdown(f"🛠 **Work to Perform:** {wa.get('work_needed')}")

                wa_photo = _resolve_media_path(wa.get("photo"))
                if wa_photo is not None:
                    st.image(str(wa_photo), width=140)

            with ac2:
                req_h = safe_float(wa.get("requested_hours"), 0.0)
                st.metric("⏱ Requested Labor Hours", f"{req_h:g}h ({int(round(req_h * 60))} mins)")

                approved_hrs_val = st.number_input(
                    "Approved Labor Hours",
                    min_value=0.0,
                    value=req_h,
                    step=0.5,
                    key=f"wa_app_hrs_{wa_id}",
                )
                decision_notes_val = st.text_area(
                    "Front Office Notes for Technician",
                    placeholder="e.g. Customer approved over phone, proceed to order part.",
                    key=f"wa_dec_notes_{wa_id}",
                )

                btn_c1, btn_c2 = st.columns(2)
                with btn_c1:
                    if st.button("✅ Approve", key=f"wa_approve_{wa_id}", type="primary", use_container_width=True):
                        now_iso = datetime.now().isoformat()
                        clean_app_h = float(approved_hrs_val)
                        added_mins = int(round(clean_app_h * 60.0))
                        clean_notes = str(decision_notes_val or "").strip()

                        save_record(
                            "WorkApprovalRequest",
                            {
                                **wa,
                                "status": "approved",
                                "approved_hours": clean_app_h,
                                "decision_notes": clean_notes,
                                "decided_by_name": current_actor_name,
                                "decided_at": now_iso,
                                "updated_at": now_iso,
                            },
                            rid=wa_id,
                            actor=current_actor_name,
                        )

                        target_job_id = wa.get("job_id")
                        target_job = fresh_record("Job", target_job_id) if target_job_id else None
                        if target_job:
                            timer_payload = get_consolidated_job_timer_payload(target_job)
                            current_std = safe_int(target_job.get("standard_minutes"), 0)
                            was_waiting_app = str(target_job.get("status") or "").lower() == "waiting_approval"
                            next_status = "paused" if was_waiting_app else (target_job.get("status") or "paused")
                            save_record(
                                "Job",
                                {
                                    **target_job,
                                    **timer_payload,
                                    "standard_minutes": current_std + added_mins,
                                    "waiting_since": None if not was_waiting_app else target_job.get("waiting_since"),
                                    "status": next_status,
                                    "updated_at": now_iso,
                                },
                                rid=target_job_id,
                                actor=current_actor_name,
                            )

                        req_tech = (
                            str(wa.get("requested_by_name") or "").strip()
                            or str((target_job or {}).get("assigned_to_name") or "").strip()
                        )
                        time_str = datetime.now().strftime("%H:%M")
                        note_suffix = f" Note: {clean_notes}" if clean_notes else ""
                        save_record(
                            "Notification",
                            {
                                "title": f"✅ Work Approved (RO #{wa.get('ro_number') or 'N/A'})",
                                "body": (
                                    f"Front Office approved '{wa.get('work_summary') or 'Work Item'}' with {clean_app_h:g}h "
                                    f"(+{added_mins} mins added to Standard Target). You can now request parts if needed.{note_suffix} ({time_str})"
                                ),
                                "source": "dashboard",
                                "target_technician": req_tech,
                                "requested_by_name": req_tech or current_actor_name,
                                "read": False,
                                "read_dash": True,
                                "read_mech": False,
                            },
                            actor=current_actor_name,
                        )

                        st.success(f"Approved ({clean_app_h:g}h)! Job target updated and technician notified.")
                        st.rerun()

                with btn_c2:
                    if st.button("❌ Decline", key=f"wa_decline_{wa_id}", use_container_width=True):
                        now_iso = datetime.now().isoformat()
                        clean_notes = str(decision_notes_val or "").strip()

                        save_record(
                            "WorkApprovalRequest",
                            {
                                **wa,
                                "status": "declined",
                                "approved_hours": 0.0,
                                "decision_notes": clean_notes,
                                "decided_by_name": current_actor_name,
                                "decided_at": now_iso,
                                "updated_at": now_iso,
                            },
                            rid=wa_id,
                            actor=current_actor_name,
                        )

                        target_job_id = wa.get("job_id")
                        target_job = fresh_record("Job", target_job_id) if target_job_id else None
                        if target_job:
                            timer_payload = get_consolidated_job_timer_payload(target_job)
                            was_waiting_app = str(target_job.get("status") or "").lower() == "waiting_approval"
                            next_status = "paused" if was_waiting_app else (target_job.get("status") or "paused")
                            save_record(
                                "Job",
                                {
                                    **target_job,
                                    **timer_payload,
                                    "waiting_since": None if not was_waiting_app else target_job.get("waiting_since"),
                                    "status": next_status,
                                    "updated_at": now_iso,
                                },
                                rid=target_job_id,
                                actor=current_actor_name,
                            )

                        req_tech = (
                            str(wa.get("requested_by_name") or "").strip()
                            or str((target_job or {}).get("assigned_to_name") or "").strip()
                        )
                        time_str = datetime.now().strftime("%H:%M")
                        note_suffix = f" Note: {clean_notes}" if clean_notes else ""
                        save_record(
                            "Notification",
                            {
                                "title": f"❌ Work Declined by Customer (RO #{wa.get('ro_number') or 'N/A'})",
                                "body": f"Customer declined '{wa.get('work_summary') or 'Work Item'}'. Do not order parts for this item.{note_suffix} ({time_str})",
                                "source": "dashboard",
                                "target_technician": req_tech,
                                "requested_by_name": req_tech or current_actor_name,
                                "read": False,
                                "read_dash": True,
                                "read_mech": False,
                            },
                            actor=current_actor_name,
                        )

                        st.warning("Work estimate declined and technician notified.")
                        st.rerun()
else:
    st.info("No pending work or estimate approvals from the shop.")

st.divider()

if active_list:
    st.markdown(f"### {t('inspect_mgr')}")
    st.caption(t("inspect_caption"))

    ro_options = {
        f"RO {w.get('ro_number') or 'N/A'} · {w.get('make') or ''} {w.get('model') or ''} - Customer: {w.get('customer_name') or 'N/A'}": w
        for w in active_list
    }

    selected_ro_label = st.selectbox(t("select_ro"), list(ro_options.keys()), key="mgr_selected_ro_dropdown")

    if st.button(t("open_mgr_btn"), type="secondary", key="btn_open_selected_ro"):
        st.session_state.active_mgr_ro_id = ro_options[selected_ro_label]["id"]
        mgr_key_state = f"mgr_jobs_{ro_options[selected_ro_label]['id']}"
        st.session_state.pop(mgr_key_state, None)
        st.rerun()

    if "active_mgr_ro_id" in st.session_state and st.session_state.active_mgr_ro_id:
        current_wo = next((w for w in active_list if w["id"] == st.session_state.active_mgr_ro_id), None)

        if current_wo:
            wo_id = current_wo["id"]
            with st.container(border=True):
                col_m1, col_m2 = st.columns([4, 1])
                with col_m1:
                    st.markdown(
                        f"#### 🛠️ Managing RO **{current_wo.get('ro_number') or 'N/A'}** — "
                        f"{current_wo.get('year') or ''} {current_wo.get('make') or ''} {current_wo.get('model') or ''} "
                        f"(Customer: {current_wo.get('customer_name') or 'N/A'})"
                    )
                with col_m2:
                    if st.button(t("close_mgr"), key="btn_close_mgr"):
                        st.session_state.pop(f"mgr_jobs_{wo_id}", None)
                        st.session_state.active_mgr_ro_id = None
                        st.rerun()

                wo_jobs = sorted(
                    [j for j in get_rows("Job") if j.get("work_order_id") == wo_id],
                    key=lambda x: safe_int(x.get("job_number"), 1),
                )
                all_parts_reqs = get_rows("PartsRequest")

                mgr_key_state = f"mgr_jobs_{wo_id}"
                if mgr_key_state not in st.session_state:
                    st.session_state[mgr_key_state] = [
                        {
                            "id": j.get("id"),
                            "_is_new": False,
                            "title": j.get("title") or "",
                            "category": j.get("category") or "CUSTOMER PAY",
                            "department": j.get("department") or "technician",
                            "specialty": j.get("specialty") or "general",
                            "job_notes": j.get("job_notes") or "",
                            "job_notes_history": j.get("job_notes_history") or [],
                            "assigned_to_name": j.get("assigned_to_name") or tech_users[0],
                            "status": j.get("status") or "not_started",
                            "net_minutes": safe_int(j.get("net_minutes"), 0),
                            "net_seconds": safe_int(j.get("net_seconds"), 0),
                            "waiting_minutes": safe_int(j.get("waiting_minutes"), 0),
                            "waiting_seconds": safe_int(j.get("waiting_seconds"), 0),
                            "standard_minutes": safe_int(j.get("standard_minutes"), 60),
                            "active_since": j.get("active_since"),
                            "waiting_since": j.get("waiting_since"),
                            "completed_at": j.get("completed_at"),
                            "completed_by_name": j.get("completed_by_name"),
                            "helper_technician_name": j.get("helper_technician_name"),
                            "help_sessions": j.get("help_sessions") or [],
                            "document": j.get("document"),
                            "inspection_checklist": j.get("inspection_checklist"),
                        }
                        for j in wo_jobs
                    ]

                job_to_del_id = None
                for idx, mj in enumerate(st.session_state[mgr_key_state]):
                    job_status = str(mj.get("status") or "not_started").lower()
                    if job_status == "completed":
                        status_badge = "🟢 [COMPLETED]"
                    elif job_status == "in_progress":
                        status_badge = "🔵 [IN PROGRESS]"
                    elif job_status in ("paused", "waiting_parts", "waiting_warranty", "waiting_approval"):
                        status_badge = "🟡 [PAUSED / WAITING]"
                    else:
                        status_badge = "⚪ [TO START]"

                    with st.expander(f"Job #{idx+1} {status_badge} - {mj.get('title') or 'New Job Point'}", expanded=True):
                        if not mj.get("_is_new") and mj.get("id"):
                            _render_mgr_job_live_timers(mj["id"], mj)
                        else:
                            tc1, tc2, tc3 = st.columns(3)
                            cur_std_disp = safe_int(mj.get("standard_minutes"), 60)
                            tc1.metric("⏱️ Net Worked Time", f"{safe_int(mj.get('net_minutes'), 0)} mins")
                            tc2.metric("⏳ Waiting Time", f"{safe_int(mj.get('waiting_minutes'), 0)} mins")
                            tc3.metric("🎯 Standard Target", f"{cur_std_disp} mins ({cur_std_disp / 60.0:.2f}h)")

                        if mj.get("helper_technician_name"):
                            st.info(f"🤝 **Active Helper:** **{mj.get('helper_technician_name')}**")
                        if mj.get("help_sessions"):
                            for hs in mj["help_sessions"]:
                                st.caption(
                                    f"🤝 Help session: **{hs.get('helper_name') or 'N/A'}** assisted for `{safe_float(hs.get('minutes'), 0.0):.1f} mins`"
                                )

                        st.markdown("---")

                        mc1, mc2, mc3 = st.columns([4, 1, 1])
                        with mc1:
                            mj["title"] = st.text_input("Job Description", value=mj.get("title") or "", key=f"mgr_title_{wo_id}_{idx}_{mj['id']}")
                        with mc3:
                            st.write("")
                            st.write("")
                            if st.button("🗑️ Delete", key=f"mgr_del_{wo_id}_{idx}_{mj['id']}"):
                                job_to_del_id = mj["id"]

                        mc4, mc5, mc6 = st.columns(3)
                        with mc4:
                            cat_opts = ["CUSTOMER PAY", "WARRANTY", "STOCK"]
                            c_idx = cat_opts.index(mj.get("category")) if mj.get("category") in cat_opts else 0
                            mj["category"] = st.selectbox("Payment Option", cat_opts, index=c_idx, key=f"mgr_cat_{wo_id}_{idx}_{mj['id']}")
                        with mc5:
                            dept_opts = ["technician", "details"]
                            d_idx = dept_opts.index(mj.get("department")) if mj.get("department") in dept_opts else 0
                            mj["department"] = st.selectbox("Department", dept_opts, index=d_idx, key=f"mgr_dept_{wo_id}_{idx}_{mj['id']}")
                        with mc6:
                            spec_opts = ["general", "interior", "engine", "body", "detailing"]
                            s_idx = spec_opts.index(mj.get("specialty")) if mj.get("specialty") in spec_opts else 0
                            mj["specialty"] = st.selectbox("Specialty", spec_opts, index=s_idx, key=f"mgr_spec_{wo_id}_{idx}_{mj['id']}")

                        cur_mgr_std_m = safe_int(mj.get("standard_minutes"), 60)
                        new_mgr_std_h = st.number_input(
                            "⏱️ Standard Time (hours)",
                            min_value=0.0,
                            max_value=100.0,
                            value=round(cur_mgr_std_m / 60.0, 2),
                            step=0.5,
                            key=f"mgr_std_hrs_{wo_id}_{idx}_{mj['id']}",
                        )
                        mj["standard_minutes"] = int(round(new_mgr_std_h * 60.0))

                        chk_obj = mj.get("inspection_checklist")
                        if chk_obj and chk_obj.get("sections"):
                            tot_c = sum(len(v) for v in chk_obj["sections"].values())
                            done_c = sum(1 for v in chk_obj["sections"].values() for x in v if x.get("done"))
                            st.info(f"📋 **{chk_obj.get('tier_label') or 'Inspection Checklist'}** — Progress: **{done_c}/{tot_c}** items checked")
                            with st.expander("📄 View Inspection Checklist & Recorded Data", expanded=(job_status == "completed")):
                                for sec_name, sec_items in chk_obj["sections"].items():
                                    st.markdown(f"**{sec_name}**")
                                    for it in sec_items:
                                        mark = "✅" if it.get("done") else "⬜"
                                        formatted_reading = _format_checklist_reading(it.get("label") or "", it.get("reading") or "")
                                        val_txt = f" — **Recorded Data:** `{formatted_reading}`" if formatted_reading else ""
                                        st.write(f"{mark} {it.get('label') or ''}{val_txt}")

                        job_parts = [pr for pr in all_parts_reqs if pr.get("job_id") == mj["id"]]
                        if job_parts:
                            st.markdown("##### 📦 Parts Requested for this Job")
                            for jp in job_parts:
                                p_status = str(jp.get("status") or "new").upper()
                                st.info(
                                    f"- **{jp.get('part_name') or 'Part'}** "
                                    f"(Qty: {safe_float(jp.get('quantity_requested'), 0.0):g} {jp.get('unit_requested') or ''}) — Status: **`{p_status}`**"
                                )
                        else:
                            st.caption("📦 No parts requested for this specific job point.")

                        st.markdown("##### 💬 Work Note History")
                        hist_notes = list(mj.get("job_notes_history") or [])
                        if hist_notes:
                            for idx_n, note_item in enumerate(hist_notes, 1):
                                st.info(
                                    f"**Note #{idx_n}** ({note_item.get('author') or 'N/A'} - "
                                    f"{str(note_item.get('date') or '')[:16].replace('T', ' ')}):\n\n{note_item.get('text') or ''}"
                                )
                        else:
                            st.caption("No notes recorded in history for this point.")

                        mj["job_notes"] = st.text_area("Job Notes (Legacy/General)", value=mj.get("job_notes") or "", key=f"mgr_notes_{wo_id}_{idx}_{mj['id']}")

                        mj_file = st.file_uploader("📄 Attach Document / Instructions", type=["pdf", "png", "jpg", "jpeg", "txt", "docx", "xlsx"], key=f"mgr_doc_{wo_id}_{idx}_{mj['id']}")
                        if mj_file is not None:
                            mj["document"] = save_uploaded_file(mj_file)
                            st.success(f"Document uploaded: {mj_file.name}")
                        elif mj.get("document"):
                            doc_path = _resolve_media_path(mj.get("document"))
                            st.caption(f"📎 Attached document: {Path(str(mj['document'])).name}")
                            if doc_path is not None:
                                with open(doc_path, "rb") as f:
                                    doc_bytes = f.read()
                                st.download_button(
                                    label="📥 Download/View Attachment",
                                    data=doc_bytes,
                                    file_name=doc_path.name,
                                    key=f"mgr_dl_doc_{wo_id}_{idx}_{mj['id']}",
                                )

                        try:
                            t_idx = tech_users.index(mj.get("assigned_to_name")) if mj.get("assigned_to_name") in tech_users else 0
                        except ValueError:
                            t_idx = 0
                        mj["assigned_to_name"] = st.selectbox("Assigned To:", tech_users, index=t_idx, key=f"mgr_assign_{wo_id}_{idx}_{mj['id']}")

                if job_to_del_id:
                    st.session_state[mgr_key_state] = [x for x in st.session_state[mgr_key_state] if x["id"] != job_to_del_id]
                    st.rerun()

                if st.button(t("add_job_btn"), key=f"mgr_add_btn_{wo_id}", type="secondary"):
                    st.session_state[mgr_key_state].append({
                        "id": f"new_{uuid.uuid4().hex[:8]}",
                        "_is_new": True,
                        "title": "",
                        "category": current_wo.get("work_classification") or "CUSTOMER PAY",
                        "department": "technician",
                        "specialty": "general",
                        "job_notes": "",
                        "job_notes_history": [],
                        "assigned_to_name": tech_users[0],
                        "status": "not_started",
                        "net_minutes": 0,
                        "net_seconds": 0,
                        "waiting_minutes": 0,
                        "waiting_seconds": 0,
                        "standard_minutes": 60,
                        "document": None,
                        "inspection_checklist": None,
                    })
                    st.rerun()

                st.divider()
                if st.button(t("save_changes"), type="primary", key=f"mgr_save_btn_{wo_id}"):
                    now_iso = datetime.now().isoformat()
                    db_jobs = {j["id"]: j for j in get_rows("Job") if j.get("work_order_id") == wo_id}
                    current_existing_ids = {
                        j["id"]
                        for j in st.session_state[mgr_key_state]
                        if not j.get("_is_new") and j["id"] in db_jobs
                    }

                    ids_to_delete = set(db_jobs.keys()) - current_existing_ids
                    for del_id in ids_to_delete:
                        db.execute("DELETE FROM records WHERE id=?", (del_id,))
                    db.commit()

                    for idx_j, j_item in enumerate(st.session_state[mgr_key_state]):
                        is_new_job = bool(j_item.get("_is_new")) or (j_item["id"] not in db_jobs)
                        existing_db_rec = {} if is_new_job else db_jobs.get(j_item["id"], {})
                        title_val = str(j_item.get("title") or "").strip()
                        tiers = detect_inspection_tiers(title_val)
                        existing_chk = existing_db_rec.get("inspection_checklist")
                        prev_title = str(existing_db_rec.get("title") or "").strip()

                        if tiers and (not existing_chk or existing_chk.get("tiers") != tiers):
                            checklist_data = build_checklist_state(tiers)
                            std_mins = calculate_inspection_minutes(tiers)
                        elif tiers and title_val != prev_title:
                            checklist_data = existing_chk
                            std_mins = calculate_inspection_minutes(tiers)
                        else:
                            checklist_data = existing_chk
                            std_mins = safe_int(
                                j_item.get("standard_minutes"),
                                safe_int(existing_db_rec.get("standard_minutes"), 60),
                            )

                        save_record("Job", {
                            "work_order_id": wo_id,
                            "ro_number": current_wo.get("ro_number"),
                            "vehicle_label": (
                                f"RO {current_wo.get('ro_number') or 'N/A'} · "
                                f"{current_wo.get('year') or ''} {current_wo.get('make') or ''} {current_wo.get('model') or ''} · "
                                f"{current_wo.get('customer_name') or ''}"
                            ).strip(" ·"),
                            "job_number": idx_j + 1,
                            "title": title_val,
                            "category": j_item.get("category") or "CUSTOMER PAY",
                            "department": j_item.get("department") or "technician",
                            "specialty": j_item.get("specialty") or "general",
                            "job_notes": str(j_item.get("job_notes") or "").strip(),
                            "job_notes_history": j_item.get("job_notes_history") or [],
                            "assigned_to_name": j_item.get("assigned_to_name") or tech_users[0],
                            "status": j_item.get("status") or "not_started",
                            "standard_minutes": std_mins,
                            "net_minutes": safe_int(existing_db_rec.get("net_minutes"), 0),
                            "net_seconds": safe_int(existing_db_rec.get("net_seconds"), 0),
                            "waiting_minutes": safe_int(existing_db_rec.get("waiting_minutes"), 0),
                            "waiting_seconds": safe_int(existing_db_rec.get("waiting_seconds"), 0),
                            "active_since": existing_db_rec.get("active_since"),
                            "waiting_since": existing_db_rec.get("waiting_since"),
                            "completed_at": existing_db_rec.get("completed_at"),
                            "completed_by_name": existing_db_rec.get("completed_by_name"),
                            "helper_technician_name": existing_db_rec.get("helper_technician_name"),
                            "help_sessions": existing_db_rec.get("help_sessions") or [],
                            "job_photos": existing_db_rec.get("job_photos") or [],
                            "document": j_item.get("document"),
                            "inspection_checklist": checklist_data,
                            "updated_at": now_iso,
                        }, rid=None if is_new_job else j_item["id"], actor=current_actor_name)

                    st.session_state.pop(mgr_key_state, None)
                    st.success(t("saved_success"))
                    st.rerun()

                completed_chk_jobs = [
                    j for j in wo_jobs
                    if str(j.get("status") or "").lower() == "completed" and (j.get("inspection_checklist") or {}).get("sections")
                ]
                wo_chk_history = list(current_wo.get("inspection_history") or [])

                if completed_chk_jobs or wo_chk_history:
                    st.markdown("---")
                    st.markdown("##### 🗂️ Vehicle Inspection History (Completed Checklists)")
                    if completed_chk_jobs:
                        for cj in completed_chk_jobs:
                            c_chk = cj.get("inspection_checklist") or {}
                            c_secs = c_chk.get("sections") or {}
                            c_tot = sum(len(v) for v in c_secs.values())
                            c_done = sum(1 for v in c_secs.values() for x in v if x.get("done"))
                            closed_txt = str(cj.get("completed_at") or "")[:16].replace("T", " ")
                            who_txt = cj.get("completed_by_name") or cj.get("assigned_to_name") or "N/A"
                            with st.expander(
                                f"✅ Job #{cj.get('job_number') or ''} · {cj.get('title') or ''} ({c_chk.get('tier_label') or 'Checklist'}) — {c_done}/{c_tot} checked | Closed: {closed_txt} by {who_txt}",
                                expanded=False,
                            ):
                                for s_name, s_items in c_secs.items():
                                    st.markdown(f"**{s_name}**")
                                    for it in s_items:
                                        icon = "✅" if it.get("done") else "⬜"
                                        formatted_reading = _format_checklist_reading(it.get("label") or "", it.get("reading") or "")
                                        val_txt = f" — **Recorded Data:** `{formatted_reading}`" if formatted_reading else ""
                                        st.markdown(f"- {icon} {it.get('label') or ''}{val_txt}")
                    else:
                        for h_rec in reversed(wo_chk_history):
                            h_secs = h_rec.get("sections") or {}
                            closed_txt = str(h_rec.get("completed_at") or "")[:16].replace("T", " ")
                            who_txt = h_rec.get("completed_by_name") or "N/A"
                            with st.expander(
                                f"✅ Job #{h_rec.get('job_number') or ''} · {h_rec.get('job_title') or ''} ({h_rec.get('tier_label') or 'Checklist'}) — {h_rec.get('done_count', 0)}/{h_rec.get('total_count', 0)} checked | Closed: {closed_txt} by {who_txt}",
                                expanded=False,
                            ):
                                for s_name, s_items in h_secs.items():
                                    st.markdown(f"**{s_name}**")
                                    for it in s_items:
                                        icon = "✅" if it.get("done") else "⬜"
                                        formatted_reading = _format_checklist_reading(it.get("label") or "", it.get("reading") or "")
                                        val_txt = f" — **Recorded Data:** `{formatted_reading}`" if formatted_reading else ""
                                        st.markdown(f"- {icon} {it.get('label') or ''}{val_txt}")

st.divider()
st.markdown("### 📋 Recorded Inspection Readings (All Work Orders)")

ro_groups = {}

for j in jobs:
    chk = j.get("inspection_checklist")
    if not chk or not chk.get("sections"):
        continue

    has_any_recorded = any(
        it.get("done") or bool(_format_checklist_reading(it.get("label") or "", it.get("reading") or ""))
        for sec_items in chk["sections"].values()
        for it in sec_items
    )
    if not has_any_recorded:
        continue

    parent_wo = all_wo_map.get(j.get("work_order_id"), {})
    ro_code = str(j.get("ro_number") or parent_wo.get("ro_number") or "N/A")
    veh_info = f"{parent_wo.get('year') or ''} {parent_wo.get('make') or ''} {parent_wo.get('model') or ''}".strip()
    cust_name = parent_wo.get("customer_name") or "N/A"
    group_key = f"{ro_code}|{j.get('work_order_id') or j.get('id')}"

    if group_key not in ro_groups:
        ro_groups[group_key] = {
            "ro": ro_code,
            "vehicle": veh_info or "Vehicle N/A",
            "customer": cust_name,
            "entries": [],
        }

    ro_groups[group_key]["entries"].append({
        "job_number": j.get("job_number"),
        "job_title": j.get("title") or "",
        "status": j.get("status") or "",
        "tier_label": chk.get("tier_label") or "Inspection Checklist",
        "sections": chk["sections"],
    })

if ro_groups:
    ro_filter_opts = ["All"] + sorted({g["ro"] for g in ro_groups.values() if g["ro"] != "N/A"})
    sel_ro_filter = st.selectbox("Filter by RO", ro_filter_opts, key="dash_readings_ro_filter")

    filtered_groups = [
        g for g in ro_groups.values()
        if sel_ro_filter == "All" or g["ro"] == sel_ro_filter
    ]

    for g in filtered_groups:
        header_txt = f"RO {g['ro']} · {g['vehicle']} — Customer: {g['customer']}"
        with st.container(border=True):
            st.markdown(f"#### {header_txt}")
            for entry in g["entries"]:
                with st.expander(
                    f"📋 Inspection Checklist — Job #{entry['job_number'] or ''} ({entry['tier_label']}) · Status: {entry['status']}",
                    expanded=False,
                ):
                    for sec_name, sec_items in entry["sections"].items():
                        st.markdown(f"**{sec_name}**")
                        for it in sec_items:
                            formatted_reading = _format_checklist_reading(it.get("label") or "", it.get("reading") or "")
                            if it.get("done") or formatted_reading:
                                mark = "✅" if it.get("done") else "⬜"
                                val_txt = f" — **Recorded Data:** `{formatted_reading}`" if formatted_reading else ""
                                st.markdown(f"- {mark} {it.get('label') or ''}{val_txt}")
else:
    st.info("No inspection checklist items or readings recorded yet.")

logo_path = APP_DIR / "beaver coach logo.webp"
if logo_path.exists():
    st.sidebar.image(str(logo_path), use_container_width=True)
else:
    logo_path_alt = APP_DIR / "beaver coach logo.webp.webp"
    if logo_path_alt.exists():
        st.sidebar.image(str(logo_path_alt), use_container_width=True)
    else:
        st.sidebar.markdown("### 🔧 Beaver Coach Sales")