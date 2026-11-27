# pages/2_Work_Orders.py
from datetime import datetime
from pathlib import Path
import streamlit as st
from utils import (
    APP_DIR,
    get_rows,
    fresh_rows,
    fresh_record,
    live_polling_fragment,
    save_record,
    calculate_live_times,
    consolidate_job_timers,
    get_help_session_live_minutes,
    safe_float,
    safe_int,
    t,
    render_active_user_selector,
    enforce_page_access,
    render_mechanic_clock_bar,
)

st.set_page_config(
    page_title=f"{t('menu_wo')} · {t('title')}",
    page_icon="📋",
    layout="wide",
)

active_user = render_active_user_selector()
enforce_page_access("work_orders")
current_actor_name = (active_user or {}).get("full_name") or "Francesco Brazzale"
WAITING_STATUSES = ("waiting_parts", "waiting_warranty", "waiting_approval")


def _calc_job_times(job: dict) -> tuple[int, int, int, int]:
    return consolidate_job_timers(job)


def _resolve_media_path(raw_path: object) -> Path | None:
    p_str = str(raw_path or "").strip()
    if not p_str:
        return None
    p = Path(p_str)
    if not p.is_absolute():
        p = APP_DIR / p
    return p if p.exists() and p.is_file() else None


def _is_privileged_or_dashboard_user(user: dict) -> bool:
    role = str((user or {}).get("role") or "").strip().lower()
    dept = str((user or {}).get("department") or "").strip().lower()
    privileged_roles = {"admin", "administrator", "manager", "management", "dashboard", "office"}
    privileged_depts = {"admin", "administrator", "management", "dashboard", "office"}
    return role in privileged_roles or dept in privileged_depts


def _get_active_mechanic_names(users_rows: list[dict]) -> list[str]:
    seen = set()
    names = []
    for u in users_rows:
        u_name = str(u.get("full_name") or "").strip()
        if not u_name or u.get("active", True) is False:
            continue
        role = str(u.get("role") or "").strip().lower()
        dept = str(u.get("department") or "").strip().lower()
        is_tech_like = role in ("technician", "mechanic", "tech") or dept in ("technician", "mechanic", "tech", "service")
        if is_tech_like and u_name.lower() not in seen:
            seen.add(u_name.lower())
            names.append(u_name)
    return names


def _transfer_job_record(job: dict, target_mech: str, actor: str):
    fresh_j = fresh_record("Job", job.get("id")) or job
    now_iso = datetime.now().isoformat()
    net_acc, net_s_acc, wait_acc, wait_s_acc = consolidate_job_timers(fresh_j)
    was_running = str(fresh_j.get("status") or "").lower() == "in_progress"
    new_status = "paused" if was_running else (fresh_j.get("status") or "not_started")

    notes_hist = list(fresh_j.get("job_notes_history") or [])
    notes_hist.append({
        "text": f"Transferred from {fresh_j.get('assigned_to_name') or 'Unassigned'} to {target_mech} (by {actor}).",
        "author": actor,
        "date": now_iso,
    })

    save_record(
        "Job",
        {
            **fresh_j,
            "assigned_to_name": target_mech,
            "active_technician_name": None if was_running else fresh_j.get("active_technician_name"),
            "active_since": None if was_running else fresh_j.get("active_since"),
            "status": new_status,
            "net_minutes": net_acc,
            "net_seconds": net_s_acc,
            "waiting_minutes": wait_acc,
            "waiting_seconds": wait_s_acc,
            "transferred_from_name": fresh_j.get("assigned_to_name") or actor,
            "transferred_to_name": target_mech,
            "job_notes_history": notes_hist,
            "updated_at": now_iso,
        },
        rid=fresh_j["id"],
        actor=actor,
    )

    save_record(
        "Notification",
        {
            "title": f"🔀 Assigned Job Transfer — RO #{fresh_j.get('ro_number') or 'N/A'} (Job #{fresh_j.get('job_number') or ''})",
            "body": (
                f"{actor} assigned '{fresh_j.get('title') or 'Job'}' "
                f"(RO #{fresh_j.get('ro_number') or 'N/A'}, Job #{fresh_j.get('job_number') or ''}) to {target_mech}."
            ),
            "source": "work_orders",
            "target_role": "technician",
            "target_department": "technician",
            "target_technician": target_mech,
            "requested_by_name": actor,
            "read": False,
            "read_dash": True,
            "read_mech": False,
        },
        actor=actor,
    )


@live_polling_fragment(run_every=1)
def _render_wo_job_live_caption(job_id: str, fallback_job: dict):
    live_j = fresh_record("Job", job_id) or fallback_job
    j_status = str(live_j.get("status") or "not_started").lower()
    net_m, wait_m, extra_s = calculate_live_times(live_j)
    net_s_disp = extra_s if j_status == "in_progress" else safe_int(live_j.get("net_seconds"), 0)
    wait_s_disp = extra_s if j_status in WAITING_STATUSES else safe_int(live_j.get("waiting_seconds"), 0)
    std_m = safe_int(live_j.get("standard_minutes"), 0)

    net_str = f"**{net_m}m {net_s_disp:02d}s**" if (j_status == "in_progress" or net_s_disp > 0) else f"**{net_m}m**"
    wait_str = f"**{wait_m}m {wait_s_disp:02d}s**" if (j_status in WAITING_STATUSES or wait_s_disp > 0) else f"**{wait_m}m**"
    st.caption(f"⏱ Net: {net_str} | ⏳ Waiting: {wait_str} | 🎯 Standard: **{std_m}m**")


render_mechanic_clock_bar(active_user)

wos = fresh_rows("WorkOrder")
all_jobs = fresh_rows("Job")
all_users = get_rows("User")
all_work_approvals = fresh_rows("WorkApprovalRequest")
all_parts_reqs = fresh_rows("PartsRequest")
all_help_reqs = fresh_rows("HelpRequest")
wos_by_id = {w["id"]: w for w in wos if w.get("id")}

col_w1, col_w2, col_w3 = st.columns([3, 1, 1.2])
with col_w1:
    st.markdown(f"## {t('menu_wo')}")
    st.caption(f"{len(wos)} {t('menu_wo').lower()}")

st.markdown("---")
st.markdown("### 📌 Work List")

open_jobs_all = [j for j in all_jobs if str(j.get("status") or "").lower() != "completed"]
is_priv_user = _is_privileged_or_dashboard_user(active_user)
mechanic_names = _get_active_mechanic_names(all_users)

if not is_priv_user:
    my_assigned_jobs = [
        j for j in open_jobs_all
        if str(j.get("assigned_to_name") or "").strip().lower() == current_actor_name.strip().lower()
    ]
    st.caption(f"Showing only open jobs assigned to **{current_actor_name}**.")
    if my_assigned_jobs:
        for mj in my_assigned_jobs:
            parent_wo = wos_by_id.get(mj.get("work_order_id"), {})
            with st.container(border=True):
                wl1, wl2, wl3 = st.columns([3.5, 1.8, 1.2])
                wl1.markdown(
                    f"**RO #{mj.get('ro_number') or parent_wo.get('ro_number') or 'N/A'} — "
                    f"Job #{mj.get('job_number') or '1'}: {mj.get('title') or 'Untitled'}**"
                )
                wl1.caption(
                    f"RV: {parent_wo.get('year') or ''} {parent_wo.get('make') or ''} {parent_wo.get('model') or ''} "
                    f"| Customer: {parent_wo.get('customer_name') or 'N/A'}"
                )
                with wl1:
                    _render_wo_job_live_caption(mj["id"], mj)
                wl2.markdown(f"Status: `{str(mj.get('status') or 'not_started').upper()}`")
                if mj.get("work_order_id") and wl3.button("🔍 Open RO", key=f"wl_open_ro_{mj['id']}", use_container_width=True):
                    st.session_state.selected_wo_edit = mj["work_order_id"]
                    st.rerun()
    else:
        st.info("No open jobs currently assigned to you.")
else:
    st.caption("Select a mechanic to inspect their assigned jobs and move individual items or their entire list to another mechanic.")

    grouped_jobs: dict[str, list[dict]] = {m_name: [] for m_name in mechanic_names}
    unassigned_jobs: list[dict] = []

    for oj in open_jobs_all:
        assigned_raw = str(oj.get("assigned_to_name") or "").strip()
        if not assigned_raw:
            unassigned_jobs.append(oj)
            continue
        matched_key = next((k for k in grouped_jobs if k.lower() == assigned_raw.lower()), None)
        if matched_key:
            grouped_jobs[matched_key].append(oj)
        else:
            grouped_jobs[assigned_raw] = [oj]

    mech_keys = list(grouped_jobs.keys())
    if unassigned_jobs:
        mech_keys.append("Unassigned")

    if "selected_worklist_mech" not in st.session_state and mech_keys:
        st.session_state.selected_worklist_mech = mech_keys[0]

    if mech_keys:
        cols_per_row = min(len(mech_keys), 4)
        for row_start in range(0, len(mech_keys), cols_per_row):
            m_cols = st.columns(cols_per_row)
            for idx_m, m_name in enumerate(mech_keys[row_start:row_start + cols_per_row]):
                m_count = len(unassigned_jobs) if m_name == "Unassigned" else len(grouped_jobs.get(m_name, []))
                is_selected = st.session_state.get("selected_worklist_mech") == m_name
                btn_lbl = f"{'✅ ' if is_selected else '👷 '}{m_name} ({m_count})"
                if m_cols[idx_m].button(
                    btn_lbl,
                    key=f"wl_mech_btn_{m_name}",
                    use_container_width=True,
                    type="primary" if is_selected else "secondary",
                ):
                    st.session_state.selected_worklist_mech = m_name
                    st.rerun()

        chosen_mech = st.session_state.get("selected_worklist_mech")
        if chosen_mech:
            active_mech_jobs = unassigned_jobs if chosen_mech == "Unassigned" else grouped_jobs.get(chosen_mech, [])
            with st.container(border=True):
                hdr_c1, hdr_c2, hdr_c3 = st.columns([2.5, 1.8, 1.5])
                hdr_c1.markdown(f"#### 👷 {chosen_mech} — Assigned Jobs (`{len(active_mech_jobs)}`)")

                transfer_targets = [
                    name for name in mechanic_names
                    if name.strip().lower() != str(chosen_mech).strip().lower()
                ]
                if active_mech_jobs and transfer_targets:
                    bulk_target = hdr_c2.selectbox(
                        "Move full list to",
                        transfer_targets,
                        key=f"bulk_target_{chosen_mech}",
                        label_visibility="collapsed",
                    )
                    if hdr_c3.button("↪ Move Entire List", key=f"bulk_move_btn_{chosen_mech}", type="primary", use_container_width=True):
                        for item_j in active_mech_jobs:
                            _transfer_job_record(item_j, bulk_target, current_actor_name)
                        st.session_state.selected_worklist_mech = bulk_target
                        st.success(f"Moved {len(active_mech_jobs)} jobs from {chosen_mech} to {bulk_target}!")
                        st.rerun()
                elif active_mech_jobs and not transfer_targets:
                    hdr_c2.caption("No other active mechanics available.")

                if active_mech_jobs:
                    for item_j in active_mech_jobs:
                        p_wo = wos_by_id.get(item_j.get("work_order_id"), {})
                        with st.container(border=True):
                            jc_a, jc_b, jc_c = st.columns([3.2, 1.6, 1.4])
                            jc_a.markdown(
                                f"**RO #{item_j.get('ro_number') or p_wo.get('ro_number') or 'N/A'} — "
                                f"Job #{item_j.get('job_number') or '1'}: {item_j.get('title') or 'Untitled'}**"
                            )
                            jc_a.caption(
                                f"RV: {p_wo.get('year') or ''} {p_wo.get('make') or ''} {p_wo.get('model') or ''} "
                                f"| Status: `{str(item_j.get('status') or 'not_started').upper()}`"
                            )
                            with jc_a:
                                _render_wo_job_live_caption(item_j["id"], item_j)

                            if transfer_targets:
                                single_target = jc_b.selectbox(
                                    "Transfer job",
                                    transfer_targets,
                                    key=f"single_target_{item_j['id']}",
                                    label_visibility="collapsed",
                                )
                                if jc_c.button("Transfer Job", key=f"single_move_{item_j['id']}", use_container_width=True):
                                    _transfer_job_record(item_j, single_target, current_actor_name)
                                    st.success(f"Job moved to {single_target}!")
                                    st.rerun()
                else:
                    st.info(f"No open jobs currently assigned to {chosen_mech}.")

st.markdown("---")
search_q = st.text_input("Search RO / VIN / Customer", placeholder="RO, VIN or customer", label_visibility="collapsed")

f1, f2, f3 = st.columns(3)
if "wo_filter" not in st.session_state:
    st.session_state.wo_filter = "All"

if f1.button("All", use_container_width=True):
    st.session_state.wo_filter = "All"
    st.rerun()
if f2.button("Open", use_container_width=True):
    st.session_state.wo_filter = "Open"
    st.rerun()
if f3.button("Completed", use_container_width=True):
    st.session_state.wo_filter = "Completed"
    st.rerun()

st.markdown("---")
st.markdown(f"#### {t('active_wo')}")


@live_polling_fragment(run_every=5)
def _render_filtered_wo_list(filter_mode: str, query_text: str):
    live_wos = fresh_rows("WorkOrder")
    rows_to_show = live_wos
    if filter_mode == "Open":
        rows_to_show = [w for w in live_wos if str(w.get("status") or "").lower() in ("open", "in_progress", "additional_work")]
    elif filter_mode == "Completed":
        rows_to_show = [w for w in live_wos if str(w.get("status") or "").lower() == "completed"]

    if query_text.strip():
        q = query_text.lower().strip()
        rows_to_show = [
            w for w in rows_to_show
            if q in str(w.get("ro_number") or "").lower()
            or q in str(w.get("vehicle_id") or "").lower()
            or q in str(w.get("customer_name") or "").lower()
        ]

    for w in rows_to_show:
        with st.container(border=True):
            wc1, wc2, wc3, wc4 = st.columns([2, 3, 1.5, 1.5])
            wc1.write(f"**RO {w.get('ro_number') or 'N/A'}**\n\nVIN {w.get('vehicle_id') or 'N/A'}")
            wc2.write(f"**{w.get('year') or ''} {w.get('make') or ''} {w.get('model') or ''}**\n\n{w.get('customer_name') or 'N/A'}")
            wc3.markdown(f"`● {str(w.get('status') or 'open').upper()}`")

            btn_label = "❌ Close Details" if st.session_state.get("selected_wo_edit") == w["id"] else "🔍 Details & Edit"
            if wc4.button(btn_label, key=f"chat_edit_{w['id']}", use_container_width=True):
                if st.session_state.get("selected_wo_edit") == w["id"]:
                    st.session_state.selected_wo_edit = None
                else:
                    st.session_state.selected_wo_edit = w["id"]
                st.rerun()


_render_filtered_wo_list(st.session_state.wo_filter, search_q)

if "selected_wo_edit" in st.session_state and st.session_state.selected_wo_edit:
    sel = fresh_record("WorkOrder", st.session_state.selected_wo_edit)
    if sel:
        st.divider()
        with st.container(border=True):
            st.markdown(f"### 🛠️ RO Management #{sel.get('ro_number') or 'N/A'} — {sel.get('year') or ''} {sel.get('make') or ''} {sel.get('model') or ''} (Customer: {sel.get('customer_name') or 'N/A'})")

            if sel.get("damages"):
                st.markdown("#### Registered Damages & Photos")
                for dmg in sel.get("damages"):
                    st.write(f"- **{dmg.get('area') or 'Area'}** ({dmg.get('type') or 'N/A'} - {dmg.get('severity') or 'N/A'}): {dmg.get('notes') or ''}")
                    dmg_img = _resolve_media_path(dmg.get("photo"))
                    if dmg_img is not None:
                        st.image(str(dmg_img), width=200)

            st.markdown("#### 📋 Action Items Checklist")

            raw_jobs = [j for j in all_jobs if j.get("work_order_id") == sel["id"]]
            related_jobs = sorted(raw_jobs, key=lambda x: safe_int(x.get("job_number"), 1))

            if related_jobs:
                for idx, rj in enumerate(related_jobs, start=1):
                    with st.container(border=True):
                        chk_c1, chk_c2, chk_c3 = st.columns([3.5, 2, 1.5])
                        chk_c1.write(f"**Job #{idx}**: {rj.get('title') or 'Untitled'}")

                        with chk_c1:
                            _render_wo_job_live_caption(rj["id"], rj)

                        if rj.get("helper_technician_name"):
                            chk_c1.info(f"🤝 **Active Helper:** **{rj.get('helper_technician_name')}**")
                        for hs in (rj.get("help_sessions") or []):
                            chk_c1.caption(
                                f"🤝 Help logged by **{hs.get('helper_name') or 'N/A'}**: `{safe_float(hs.get('minutes'), 0.0):.1f}m`"
                            )

                        job_approvals = [wa for wa in all_work_approvals if wa.get("job_id") == rj["id"]]
                        if job_approvals:
                            for wa in job_approvals:
                                wa_st = str(wa.get("status") or "pending_approval").upper()
                                req_h = safe_float(wa.get("requested_hours"), 0.0)
                                app_h = wa.get("approved_hours")
                                h_txt = f"{safe_float(app_h, 0.0):g}h approved" if app_h is not None else f"{req_h:g}h req"
                                chk_c1.info(f"📝 Work Approval: **{wa.get('work_summary') or 'Work Item'}** ({h_txt}) — `{wa_st}`")

                        job_parts = [pr for pr in all_parts_reqs if pr.get("job_id") == rj["id"]]
                        if job_parts:
                            for pr in job_parts:
                                p_st = str(pr.get("status") or "new").upper()
                                chk_c1.caption(f"📦 Part: **{pr.get('part_name') or 'Part'}** ({safe_float(pr.get('quantity_requested'), 0.0):g} {pr.get('unit_requested') or ''}) — `{p_st}`")

                        job_notes_history = list(rj.get("job_notes_history") or [])
                        if job_notes_history:
                            chk_c1.markdown("💬 **Work Note History:**")
                            for idx_n, note_item in enumerate(job_notes_history, 1):
                                chk_c1.info(
                                    f"**Note #{idx_n}** ({note_item.get('author') or 'N/A'} - "
                                    f"{str(note_item.get('date') or '')[:16].replace('T', ' ')}):\n\n{note_item.get('text') or ''}"
                                )
                        elif rj.get("job_notes"):
                            chk_c1.write(f"💬 *Notes: {rj.get('job_notes')}*")

                        doc_path = _resolve_media_path(rj.get("document"))
                        if doc_path is not None:
                            chk_c1.caption(f"📎 Attached instructions: {doc_path.name}")
                            with open(doc_path, "rb") as f:
                                doc_bytes = f.read()
                            chk_c1.download_button(
                                label="📥 Download Instructions / Document",
                                data=doc_bytes,
                                file_name=doc_path.name,
                                key=f"wo_dl_doc_{rj['id']}",
                            )

                        chk_c1.caption(f"Assigned To: {rj.get('assigned_to_name') or 'Unassigned'} | Category: {rj.get('category') or ''}")

                        j_stat = str(rj.get("status") or "not_started").lower()
                        chk_c2.markdown(f"Status: `{j_stat.upper()}`")

                        if j_stat != "completed":
                            if chk_c3.button(f"✓ Close Point #{idx}", key=f"close_pt_{rj['id']}", use_container_width=True):
                                fresh_rj = fresh_record("Job", rj["id"]) or rj
                                final_net, final_net_s, final_wait, final_wait_s = _calc_job_times(fresh_rj)
                                completed_ts = datetime.now().isoformat()
                                save_record(
                                    "Job",
                                    {
                                        **fresh_rj,
                                        "status": "completed",
                                        "net_minutes": final_net,
                                        "net_seconds": final_net_s,
                                        "waiting_minutes": final_wait,
                                        "waiting_seconds": final_wait_s,
                                        "active_since": None,
                                        "waiting_since": None,
                                        "helper_technician_name": None,
                                        "helper_active_since": None,
                                        "completed_at": completed_ts,
                                        "completed_by_name": current_actor_name,
                                        "updated_at": completed_ts,
                                    },
                                    rid=rj["id"],
                                    actor=current_actor_name,
                                )
                                for hr_item in all_help_reqs:
                                    if hr_item.get("job_id") == rj["id"] and str(hr_item.get("status") or "").lower() in ("open", "accepted"):
                                        logged_m = get_help_session_live_minutes(hr_item, datetime.fromisoformat(completed_ts))
                                        save_record(
                                            "HelpRequest",
                                            {
                                                **hr_item,
                                                "status": "completed",
                                                "completed_at": completed_ts,
                                                "minutes_logged": logged_m,
                                            },
                                            rid=hr_item["id"],
                                            actor=current_actor_name,
                                        )
                                st.success(f"Point #{idx} closed successfully!")
                                st.rerun()
                        else:
                            if chk_c3.button(f"↺ Reopen Point #{idx}", key=f"open_pt_{rj['id']}", use_container_width=True):
                                fresh_rj = fresh_record("Job", rj["id"]) or rj
                                save_record(
                                    "Job",
                                    {
                                        **fresh_rj,
                                        "status": "paused",
                                        "active_since": None,
                                        "waiting_since": None,
                                        "updated_at": datetime.now().isoformat(),
                                    },
                                    rid=rj["id"],
                                    actor=current_actor_name,
                                )
                                st.rerun()
            else:
                st.info("No work points registered for this RO.")

            all_done = len(related_jobs) > 0 and all(str(j.get("status") or "").lower() == "completed" for j in related_jobs)

            st.divider()
            col_sub1, col_sub2 = st.columns(2)
            with col_sub1:
                st.write(f"**Customer:** {sel.get('customer_name') or 'N/A'} | **Phone:** {sel.get('customer_phone') or 'N/A'}")
                st.write(f"**Classification:** `{sel.get('work_classification') or 'CUSTOMER PAY'}`")
            with col_sub2:
                if str(sel.get("status") or "").lower() == "completed":
                    if st.button("🔓 Reopen Order", type="secondary"):
                        save_record(
                            "WorkOrder",
                            {**sel, "status": "open", "updated_at": datetime.now().isoformat()},
                            rid=sel["id"],
                            actor=current_actor_name,
                        )
                        st.success("Order reopened successfully!")
                        st.rerun()
                else:
                    if all_done:
                        if st.button("🔒 Finalize & Archive RO", type="primary", use_container_width=True):
                            closed_ts = datetime.now().isoformat()
                            save_record(
                                "WorkOrder",
                                {
                                    **sel,
                                    "status": "completed",
                                    "closed_at": closed_ts,
                                    "closed_by": current_actor_name,
                                    "updated_at": closed_ts,
                                },
                                rid=sel["id"],
                                actor=current_actor_name,
                            )
                            st.success("All points completed: order closed permanently and archived in History!")
                            st.session_state.selected_wo_edit = None
                            st.rerun()
                    else:
                        st.warning("⚠️ Unable to close the order: you must first complete and close all the items on the list above.")

            if st.button("Close RO Editor", use_container_width=True):
                st.session_state.selected_wo_edit = None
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