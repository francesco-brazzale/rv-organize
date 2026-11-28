# pages/15_Customers.py
from datetime import datetime
from pathlib import Path
import pandas as pd
import streamlit as st
from utils import (
    APP_DIR,
    fresh_rows,
    save_record,
    safe_float,
    safe_int,
    t,
    render_active_user_selector,
    enforce_page_access,
)

st.set_page_config(
    page_title=f"Customers · {t('title')}",
    page_icon="👥",
    layout="wide",
)

active_user = render_active_user_selector()
enforce_page_access("customers")
current_actor_name = (active_user or {}).get("full_name") or "Francesco Brazzale"


def _resolve_media_path(raw_path: object) -> Path | None:
    p_str = str(raw_path or "").strip()
    if not p_str:
        return None
    p = Path(p_str)
    if not p.is_absolute():
        p = APP_DIR / p
    return p if p.exists() and p.is_file() else None


def _norm_text(val: object) -> str:
    return " ".join(str(val or "").strip().lower().split())


def _customer_key(wo: dict) -> str:
    name_k = _norm_text(wo.get("customer_name"))
    phone_digits = "".join(ch for ch in str(wo.get("customer_phone") or "") if ch.isdigit())
    email_k = _norm_text(wo.get("customer_email"))

    if name_k and phone_digits:
        return f"{name_k}|{phone_digits}"
    if name_k and email_k:
        return f"{name_k}|{email_k}"
    if name_k:
        return name_k
    if phone_digits:
        return f"phone:{phone_digits}"
    if email_k:
        return f"email:{email_k}"
    return f"wo:{wo.get('id') or wo.get('ro_number') or 'unknown'}"


def _build_customer_profiles(
    wos: list[dict],
    jobs: list[dict],
    parts_reqs: list[dict],
    rejects: list[dict],
    approvals: list[dict],
    warranties: list[dict],
) -> list[dict]:
    wo_by_id = {w.get("id"): w for w in wos if w.get("id")}
    wo_by_ro = {str(w.get("ro_number") or "").strip(): w for w in wos if str(w.get("ro_number") or "").strip()}
    job_by_id = {j.get("id"): j for j in jobs if j.get("id")}

    def _resolve_parent_wo(rec: dict) -> dict:
        w_id = rec.get("work_order_id")
        if w_id and w_id in wo_by_id:
            return wo_by_id[w_id]
        j_id = rec.get("job_id")
        if j_id and j_id in job_by_id:
            parent_jid = job_by_id[j_id].get("work_order_id")
            if parent_jid and parent_jid in wo_by_id:
                return wo_by_id[parent_jid]
        ro_s = str(rec.get("ro_number") or "").strip()
        if ro_s and ro_s in wo_by_ro:
            return wo_by_ro[ro_s]
        return {}

    profiles_map: dict[str, dict] = {}

    for w in wos:
        ckey = _customer_key(w)
        if ckey not in profiles_map:
            profiles_map[ckey] = {
                "key": ckey,
                "name": str(w.get("customer_name") or "").strip() or "Unnamed Customer",
                "phone": str(w.get("customer_phone") or "").strip(),
                "email": str(w.get("customer_email") or "").strip(),
                "work_orders": [],
                "jobs": [],
                "parts": [],
                "rejects": [],
                "approvals": [],
                "warranties": [],
            }
        prof = profiles_map[ckey]
        if not prof["phone"] and str(w.get("customer_phone") or "").strip():
            prof["phone"] = str(w.get("customer_phone") or "").strip()
        if not prof["email"] and str(w.get("customer_email") or "").strip():
            prof["email"] = str(w.get("customer_email") or "").strip()
        prof["work_orders"].append(w)

    for j in jobs:
        pw = _resolve_parent_wo(j)
        if pw:
            profiles_map[_customer_key(pw)]["jobs"].append(j)

    for p in parts_reqs:
        pw = _resolve_parent_wo(p)
        if pw:
            profiles_map[_customer_key(pw)]["parts"].append(p)

    for r in rejects:
        pw = _resolve_parent_wo(r)
        if pw:
            profiles_map[_customer_key(pw)]["rejects"].append(r)

    for a in approvals:
        pw = _resolve_parent_wo(a)
        if pw:
            profiles_map[_customer_key(pw)]["approvals"].append(a)

    for wc in warranties:
        pw = _resolve_parent_wo(wc)
        if pw:
            profiles_map[_customer_key(pw)]["warranties"].append(wc)

    profiles_list: list[dict] = []
    for prof in profiles_map.values():
        sorted_wos = sorted(
            prof["work_orders"],
            key=lambda x: str(x.get("created_at") or x.get("ro_number") or ""),
            reverse=True,
        )
        vehicles = []
        seen_veh = set()
        for w in sorted_wos:
            v_label = " ".join(
                part for part in [str(w.get("year") or "").strip(), str(w.get("make") or "").strip(), str(w.get("model") or "").strip()]
                if part
            )
            vid = str(w.get("vehicle_id") or "").strip()
            combined = f"{v_label} (ID: {vid})".strip() if vid else v_label
            if combined and combined.lower() not in seen_veh:
                seen_veh.add(combined.lower())
                vehicles.append(combined)

        total_std_mins = sum(safe_int(j.get("standard_minutes"), 0) for j in prof["jobs"])
        total_net_mins = sum(safe_int(j.get("net_minutes"), 0) for j in prof["jobs"])
        completed_jobs_cnt = sum(1 for j in prof["jobs"] if str(j.get("status") or "").lower() == "completed")
        last_activity = sorted_wos[0].get("created_at") if sorted_wos else ""

        prof["work_orders"] = sorted_wos
        prof["vehicles"] = vehicles
        prof["ro_count"] = len(sorted_wos)
        prof["job_count"] = len(prof["jobs"])
        prof["completed_jobs_count"] = completed_jobs_cnt
        prof["parts_count"] = len(prof["parts"])
        prof["rejects_count"] = len(prof["rejects"])
        prof["total_std_hours"] = round(total_std_mins / 60.0, 2)
        prof["total_net_hours"] = round(total_net_mins / 60.0, 2)
        prof["last_activity"] = str(last_activity or "")[:10]
        profiles_list.append(prof)

    profiles_list.sort(key=lambda p: (p["last_activity"], p["name"].lower()), reverse=True)
    return profiles_list


st.title("👥 Customer History & Service Log")
st.caption("Search customers, open a profile, edit customer details, and review full history of Work Orders, completed jobs, replaced/requested parts, rejects, approvals, and warranty claims.")

wos_all = fresh_rows("WorkOrder")
jobs_all = fresh_rows("Job")
parts_all = fresh_rows("PartsRequest")
rejects_all = fresh_rows("RejectRecord")
approvals_all = fresh_rows("WorkApprovalRequest")
warranties_all = fresh_rows("WarrantyClaim")

profiles = _build_customer_profiles(
    wos=wos_all,
    jobs=jobs_all,
    parts_reqs=parts_all,
    rejects=rejects_all,
    approvals=approvals_all,
    warranties=warranties_all,
)

search_c1, search_c2 = st.columns([3, 1.3])
with search_c1:
    search_query = st.text_input(
        "🔍 Search Customer",
        placeholder="Search by customer name, phone, email, RO #, Vehicle ID, make/model, or part...",
        key="cust_search_input",
    ).strip().lower()
with search_c2:
    only_with_parts = st.checkbox("Only with parts / rejects", value=False, key="cust_filter_parts_rej")


def _matches_query(prof: dict, q: str) -> bool:
    if only_with_parts and (prof["parts_count"] + prof["rejects_count"]) == 0:
        return False
    if not q:
        return True

    haystack_parts = [
        prof["name"],
        prof["phone"],
        prof["email"],
        " ".join(prof["vehicles"]),
        " ".join(str(w.get("ro_number") or "") for w in prof["work_orders"]),
        " ".join(str(w.get("vehicle_id") or "") for w in prof["work_orders"]),
        " ".join(str(j.get("title") or "") for j in prof["jobs"]),
        " ".join(str(p.get("part_name") or "") for p in prof["parts"]),
        " ".join(
            f"{r.get('removed_component') or ''} {r.get('replacement_component') or ''}"
            for r in prof["rejects"]
        ),
    ]
    return q in " ".join(haystack_parts).lower()


filtered_profiles = [p for p in profiles if _matches_query(p, search_query)]

if "selected_customer_key" not in st.session_state:
    st.session_state.selected_customer_key = None

if st.session_state.selected_customer_key and all(p["key"] != st.session_state.selected_customer_key for p in profiles):
    st.session_state.selected_customer_key = None

k1, k2, k3, k4 = st.columns(4)
k1.metric("👥 Customers", len(filtered_profiles))
k2.metric("📄 Work Orders", sum(p["ro_count"] for p in filtered_profiles))
k3.metric("🛠️ Jobs Logged", sum(p["job_count"] for p in filtered_profiles))
k4.metric("🔩 Parts / Rejects", sum(p["parts_count"] + p["rejects_count"] for p in filtered_profiles))

st.divider()

if not filtered_profiles:
    st.info("No matching customers found.")
else:
    st.markdown("### Select a Customer to Open Full History")

    for prof in filtered_profiles:
        is_selected = st.session_state.selected_customer_key == prof["key"]
        with st.container(border=True):
            c_main, c_meta, c_act = st.columns([3.2, 2.5, 1.3])
            with c_main:
                st.markdown(f"#### {'📌 ' if is_selected else ''}{prof['name']}")
                contact_bits = [b for b in [prof["phone"], prof["email"]] if b]
                st.caption(" · ".join(contact_bits) if contact_bits else "No phone or email on file")
                if prof["vehicles"]:
                    st.markdown(f"**Vehicles:** {', '.join(prof['vehicles'])}")
            with c_meta:
                st.markdown(
                    f"**ROs:** `{prof['ro_count']}` · "
                    f"**Jobs:** `{prof['job_count']}` (`{prof['completed_jobs_count']}` done) · "
                    f"**Parts/Rejects:** `{prof['parts_count'] + prof['rejects_count']}`"
                )
                st.caption(
                    f"Std Hours: `{prof['total_std_hours']:g}h` · "
                    f"Net Hours: `{prof['total_net_hours']:g}h`"
                    + (f" · Last RO: `{prof['last_activity']}`" if prof["last_activity"] else "")
                )
            with c_act:
                btn_lbl = "📂 Viewing" if is_selected else "📂 Open History"
                if st.button(btn_lbl, key=f"open_cust_{prof['key']}", type="primary" if is_selected else "secondary", use_container_width=True):
                    st.session_state.selected_customer_key = prof["key"]
                    st.rerun()

selected_prof = next(
    (p for p in profiles if p["key"] == st.session_state.selected_customer_key),
    None,
)

if selected_prof:
    st.divider()
    hdr_c1, hdr_c2 = st.columns([4, 1])
    with hdr_c1:
        st.markdown(f"## 📋 Customer Profile: {selected_prof['name']}")
        info_line = []
        if selected_prof["phone"]:
            info_line.append(f"📞 `{selected_prof['phone']}`")
        if selected_prof["email"]:
            info_line.append(f"✉️ `{selected_prof['email']}`")
        if selected_prof["vehicles"]:
            info_line.append(f"🚐 Vehicles: **{', '.join(selected_prof['vehicles'])}**")
        st.markdown(" | ".join(info_line) if info_line else "No additional contact info.")
    with hdr_c2:
        if st.button("✖ Close Profile", key="close_cust_profile", use_container_width=True):
            st.session_state.selected_customer_key = None
            st.rerun()

    with st.expander("✏️ Edit Customer Details", expanded=False):
        with st.form(f"form_edit_customer_{selected_prof['key']}"):
            ed_c1, ed_c2, ed_c3 = st.columns(3)
            with ed_c1:
                new_cust_name = st.text_input(
                    "Customer Name *",
                    value="" if selected_prof["name"] == "Unnamed Customer" else selected_prof["name"],
                )
            with ed_c2:
                new_cust_phone = st.text_input("Phone", value=selected_prof["phone"])
            with ed_c3:
                new_cust_email = st.text_input("Email", value=selected_prof["email"])

            apply_all_wos = st.checkbox(
                f"Update across all Work Orders for this customer ({selected_prof['ro_count']} ROs)",
                value=True,
            )

            if st.form_submit_button("💾 Save Customer Details", type="primary"):
                clean_name = str(new_cust_name or "").strip()
                clean_phone = str(new_cust_phone or "").strip()
                clean_email = str(new_cust_email or "").strip()

                if not clean_name:
                    st.error("Customer Name cannot be empty.")
                else:
                    now_iso = datetime.now().isoformat()
                    target_wos = (
                        selected_prof["work_orders"]
                        if apply_all_wos
                        else selected_prof["work_orders"][:1]
                    )
                    updated_wo_ids = set()

                    for wo_rec in target_wos:
                        wo_id = wo_rec.get("id")
                        if not wo_id:
                            continue
                        updated_wo_ids.add(str(wo_id))
                        save_record(
                            "WorkOrder",
                            {
                                **wo_rec,
                                "customer_name": clean_name,
                                "customer_phone": clean_phone,
                                "customer_email": clean_email,
                                "updated_at": now_iso,
                            },
                            rid=wo_id,
                            actor=current_actor_name,
                        )

                    for jb in jobs_all:
                        if str(jb.get("work_order_id") or "") in updated_wo_ids:
                            old_lbl = str(jb.get("vehicle_label") or "")
                            parts_lbl = [p.strip() for p in old_lbl.split(" · ")]
                            if len(parts_lbl) >= 3:
                                parts_lbl[-1] = clean_name
                                new_lbl = " · ".join(parts_lbl)
                            else:
                                ro_s = jb.get("ro_number") or "N/A"
                                new_lbl = f"RO {ro_s} · {clean_name}"
                            save_record(
                                "Job",
                                {**jb, "vehicle_label": new_lbl, "updated_at": now_iso},
                                rid=jb["id"],
                                actor=current_actor_name,
                            )

                    sample_wo = {
                        **(target_wos[0] if target_wos else {}),
                        "customer_name": clean_name,
                        "customer_phone": clean_phone,
                        "customer_email": clean_email,
                    }
                    st.session_state.selected_customer_key = _customer_key(sample_wo)
                    st.success("Customer details updated!")
                    st.rerun()

    tab_ro, tab_parts_rej, tab_app_warr = st.tabs([
        f"🛠️ Work Orders & Jobs ({selected_prof['ro_count']} ROs / {selected_prof['job_count']} Jobs)",
        f"🔩 Changed / Requested Parts & Rejects ({selected_prof['parts_count'] + selected_prof['rejects_count']})",
        f"📝 Approvals & Warranty ({len(selected_prof['approvals']) + len(selected_prof['warranties'])})",
    ])

    with tab_ro:
        jobs_by_wo: dict[str, list[dict]] = {}
        for j in selected_prof["jobs"]:
            wid = str(j.get("work_order_id") or "")
            jobs_by_wo.setdefault(wid, []).append(j)

        parts_by_job: dict[str, list[dict]] = {}
        for p in selected_prof["parts"]:
            jid = str(p.get("job_id") or "")
            if jid:
                parts_by_job.setdefault(jid, []).append(p)

        for wo in selected_prof["work_orders"]:
            wid = str(wo.get("id") or "")
            ro_code = wo.get("ro_number") or "N/A"
            v_str = f"{wo.get('year') or ''} {wo.get('make') or ''} {wo.get('model') or ''}".strip() or "Vehicle N/A"
            vid_str = wo.get("vehicle_id") or "N/A"
            wo_status = str(wo.get("status") or "open").upper()
            wo_date = str(wo.get("created_at") or "")[:16].replace("T", " ")

            wo_job_list = sorted(
                jobs_by_wo.get(wid, []),
                key=lambda x: safe_int(x.get("job_number"), 1),
            )
            wo_std_mins = sum(safe_int(x.get("standard_minutes"), 0) for x in wo_job_list)
            wo_net_mins = sum(safe_int(x.get("net_minutes"), 0) for x in wo_job_list)

            with st.expander(
                f"RO #{ro_code} · {v_str} (VIN/ID: {vid_str}) — Status: {wo_status} | "
                f"Jobs: {len(wo_job_list)} | Std: {wo_std_mins / 60.0:g}h | Net: {wo_net_mins / 60.0:g}h"
                + (f" | {wo_date}" if wo_date else ""),
                expanded=(wo_status != "COMPLETED"),
            ):
                if wo.get("reception_notes"):
                    st.info(f"**Reception Notes:** {wo.get('reception_notes')}")

                damages_list = list(wo.get("damages") or [])
                if damages_list:
                    st.markdown("**Recorded Vehicle Damages at Reception:**")
                    for dmg in damages_list:
                        d_line = f"- **{dmg.get('area') or 'Area'}** ({dmg.get('type') or 'Damage'} · {dmg.get('severity') or ''})"
                        if dmg.get("notes"):
                            d_line += f": {dmg.get('notes')}"
                        st.markdown(d_line)
                        d_img = _resolve_media_path(dmg.get("photo"))
                        if d_img is not None:
                            st.image(str(d_img), width=140)

                if wo_job_list:
                    st.markdown("**Jobs & Work Performed:**")
                    for jb in wo_job_list:
                        j_std_m = safe_int(jb.get("standard_minutes"), 0)
                        j_net_m = safe_int(jb.get("net_minutes"), 0)
                        j_wait_m = safe_int(jb.get("waiting_minutes"), 0)
                        j_st = str(jb.get("status") or "not_started").upper()
                        with st.container(border=True):
                            st.markdown(
                                f"**Job #{jb.get('job_number') or ''} — {jb.get('title') or 'Untitled'}** · Status: `{j_st}`"
                            )
                            st.caption(
                                f"Tech: **{jb.get('assigned_to_name') or 'N/A'}** · "
                                f"Category: `{jb.get('category') or wo.get('work_classification') or 'CUSTOMER PAY'}` · "
                                f"Std: `{j_std_m}m ({j_std_m / 60.0:g}h)` · "
                                f"Net: `{j_net_m}m ({j_net_m / 60.0:g}h)` · "
                                f"Wait: `{j_wait_m}m`"
                            )

                            j_notes_hist = list(jb.get("job_notes_history") or [])
                            if j_notes_hist:
                                for nh in j_notes_hist:
                                    nh_dt = str(nh.get("date") or "")[:16].replace("T", " ")
                                    st.markdown(f"- *Note ({nh.get('author') or 'N/A'} · {nh_dt}):* {nh.get('text') or ''}")
                            elif jb.get("job_notes"):
                                st.markdown(f"- *Notes:* {jb.get('job_notes')}")

                            linked_parts = parts_by_job.get(str(jb.get("id") or ""), [])
                            if linked_parts:
                                for lp in linked_parts:
                                    st.markdown(
                                        f"- 🔩 **Part:** `{lp.get('part_name') or 'Part'}` "
                                        f"(Qty: {safe_float(lp.get('quantity_requested'), 0.0):g} {lp.get('unit_requested') or ''}) — "
                                        f"Status: `{str(lp.get('status') or 'new').upper()}`"
                                    )
                else:
                    st.caption("No jobs recorded under this Work Order.")

    with tab_parts_rej:
        st.markdown("### 🔩 Parts Requested / Changed")
        if selected_prof["parts"]:
            parts_rows = []
            for p in selected_prof["parts"]:
                parts_rows.append({
                    "Date": str(p.get("created_at") or "")[:16].replace("T", " "),
                    "RO #": p.get("ro_number") or "N/A",
                    "Job": p.get("job_title") or "",
                    "Part / Component": p.get("part_name") or "",
                    "Qty": safe_float(p.get("quantity_requested"), 0.0),
                    "Unit": p.get("unit_requested") or "",
                    "Status": str(p.get("status") or "new").upper(),
                    "Tech": p.get("requested_by_name") or "",
                    "Notes": p.get("notes") or "",
                })
            st.dataframe(pd.DataFrame(parts_rows), use_container_width=True, hide_index=True)
        else:
            st.info("No parts requests recorded for this customer.")

        st.markdown("### 🔄 Replaced / Returned Components (Rejects)")
        if selected_prof["rejects"]:
            for rj in selected_prof["rejects"]:
                with st.container(border=True):
                    rj_dt = str(rj.get("created_at") or "")[:16].replace("T", " ")
                    st.markdown(
                        f"**RO #{rj.get('ro_number') or 'N/A'}** · Job: *{rj.get('job_title') or 'N/A'}* · "
                        f"Tech: **{rj.get('technician_name') or 'N/A'}** ({rj_dt})"
                    )
                    st.markdown(
                        f"- **Removed Part:** `{rj.get('removed_component') or 'N/A'}` → "
                        f"**Replacement Part:** `{rj.get('replacement_component') or 'N/A'}`"
                    )
                    if rj.get("reason"):
                        st.markdown(f"- **Reason:** {rj.get('reason')}")
                    if rj.get("notes"):
                        st.markdown(f"- **Notes:** {rj.get('notes')}")
                    rj_img = _resolve_media_path(rj.get("photo"))
                    if rj_img is not None:
                        st.image(str(rj_img), width=140)
        else:
            st.info("No reject / replaced-part records for this customer.")

    with tab_app_warr:
        st.markdown("### 📝 Work / Estimate Approvals")
        if selected_prof["approvals"]:
            for ap in selected_prof["approvals"]:
                ap_dt = str(ap.get("created_at") or "")[:16].replace("T", " ")
                ap_st = str(ap.get("status") or "pending_approval").upper()
                req_h = safe_float(ap.get("requested_hours"), 0.0)
                app_h = safe_float(ap.get("approved_hours"), 0.0) if ap.get("approved_hours") is not None else None
                hrs_txt = f"Req: {req_h:g}h" + (f" / App: {app_h:g}h" if app_h is not None else "")
                with st.container(border=True):
                    st.markdown(f"**RO #{ap.get('ro_number') or 'N/A'} · {ap.get('work_summary') or 'Work Item'}** — Status: `{ap_st}` ({hrs_txt})")
                    st.caption(f"Tech: **{ap.get('requested_by_name') or 'N/A'}** · Date: {ap_dt}")
                    if ap.get("part_needed"):
                        st.markdown(f"- **Part Needed:** `{ap.get('part_needed')}`")
                    if ap.get("reason"):
                        st.markdown(f"- **Defect / Reason:** {ap.get('reason')}")
                    if ap.get("work_needed"):
                        st.markdown(f"- **Work Needed:** {ap.get('work_needed')}")
                    if ap.get("decision_notes"):
                        st.markdown(f"- **Office Notes:** {ap.get('decision_notes')}")
        else:
            st.info("No estimate or work approvals recorded for this customer.")

        st.markdown("### 🛡 Warranty Claims")
        if selected_prof["warranties"]:
            for wc in selected_prof["warranties"]:
                wc_dt = str(wc.get("created_at") or "")[:16].replace("T", " ")
                wc_st = str(wc.get("status") or "submitted").upper()
                with st.container(border=True):
                    st.markdown(f"**RO #{wc.get('ro_number') or 'N/A'} · Component: `{wc.get('component') or 'N/A'}`** — Status: `{wc_st}`")
                    st.caption(
                        f"Tech: **{wc.get('requested_by_name') or 'N/A'}** · "
                        f"Hours: `{safe_float(wc.get('approved_hours') if wc.get('approved_hours') is not None else wc.get('requested_hours'), 0.0):g}h` · "
                        f"Date: {wc_dt}"
                    )
                    if wc.get("problem_description"):
                        st.markdown(f"- **Issue:** {wc.get('problem_description')}")
                    if wc.get("work_needed"):
                        st.markdown(f"- **Repair / Replacement:** {wc.get('work_needed')}")
        else:
            st.info("No warranty claims recorded for this customer.")

logo_path = APP_DIR / "beaver coach logo.webp"
if logo_path.exists():
    st.sidebar.image(str(logo_path), use_container_width=True)
else:
    logo_path_alt = APP_DIR / "beaver coach logo.webp.webp"
    if logo_path_alt.exists():
        st.sidebar.image(str(logo_path_alt), use_container_width=True)
    else:
        st.sidebar.markdown("### 🔧 Beaver Coach Sales")