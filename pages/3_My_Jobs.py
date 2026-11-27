# pages/3_My_Jobs.py
from datetime import datetime
from pathlib import Path
import streamlit as st
from utils import (
    APP_DIR,
    get_rows,
    get_record,
    fresh_rows,
    fresh_record,
    live_polling_fragment,
    save_record,
    save_uploaded_file,
    calculate_live_times,
    consolidate_job_timers,
    calculate_efficiency,
    is_technician_user,
    get_help_session_live_minutes,
    compute_technician_help_stats,
    safe_float,
    safe_int,
    t,
    render_active_user_selector,
    enforce_page_access,
    render_mechanic_clock_bar,
    compute_mechanic_monthly_performance,
)

st.set_page_config(
    page_title=f"{t('menu_jobs')} · {t('title')}",
    page_icon="⏱️",
    layout="wide",
)

active_user = render_active_user_selector()
enforce_page_access("my_jobs")
current_actor_name = (active_user or {}).get("full_name") or "Francesco Brazzale"
current_user_role = str((active_user or {}).get("role") or "Mechanic")
actor_is_tech = is_technician_user(active_user)

WAITING_STATUSES = ("waiting_parts", "waiting_warranty", "waiting_approval")


def _calc_live_times(job: dict) -> tuple[int, int, int]:
    return calculate_live_times(job)


def _consolidate_job_timers_4(job: dict) -> tuple[int, int, int, int]:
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


def _extract_notif_target_mechanic(notif: dict) -> str:
    for field in (
        "target_technician",
        "target_mechanic",
        "mechanic_name",
        "technician_name",
        "recipient_name",
        "requested_by_name",
    ):
        val = str(notif.get(field) or "").strip()
        if val:
            return val
    return ""


def _is_restricted_source_notif(notif: dict) -> bool:
    meta_text = " ".join([
        str(notif.get("source") or ""),
        str(notif.get("module") or ""),
        str(notif.get("category") or ""),
        str(notif.get("type") or ""),
        str(notif.get("target_role") or ""),
        str(notif.get("target_department") or ""),
        str(notif.get("title") or ""),
    ]).lower()
    return any(
        kw in meta_text
        for kw in ("part", "parts", "warranty", "reject", "dashboard", "approval", "estimate")
    )


def _is_notif_for_current_user(notif: dict, user: dict) -> bool:
    if bool(notif.get("read_mech", False)):
        return False

    user_name = str((user or {}).get("full_name") or "").strip().lower()
    is_priv = _is_privileged_or_dashboard_user(user)
    target_mech = _extract_notif_target_mechanic(notif).lower()
    target_role = str(notif.get("target_role") or "").strip().lower()
    target_dept = str(notif.get("target_department") or "").strip().lower()

    if is_priv:
        if target_role or target_dept:
            role_ok = bool(target_role and str(user.get("role") or "").strip().lower() == target_role)
            dept_ok = bool(target_dept and str(user.get("department") or "").strip().lower() == target_dept)
            if target_role in ("technician", "mechanic") and target_dept in ("technician", "mechanic", ""):
                return True
            if not (role_ok or dept_ok):
                return False
        return True

    if target_mech:
        return bool(user_name and user_name == target_mech)

    if _is_restricted_source_notif(notif):
        return False

    if target_role or target_dept:
        role_ok = bool(target_role and str(user.get("role") or "").strip().lower() == target_role)
        dept_ok = bool(target_dept and str(user.get("department") or "").strip().lower() == target_dept)
        return role_ok or dept_ok

    return False


@live_polling_fragment(run_every=5)
def _render_my_jobs_notifications(user_obj: dict, actor_name: str):
    all_notifs_live = fresh_rows("Notification")
    unread_list = [n for n in all_notifs_live if _is_notif_for_current_user(n, user_obj)]

    with st.expander(f"🔔 {t('notif_shop_button')} ({len(unread_list)})", expanded=False):
        st.markdown(f"### 🔔 {t('notif_title')}")
        if unread_list:
            for n in reversed(unread_list):
                st.markdown(f"**{n.get('title') or 'Notification'}**")
                st.write(n.get("body") or "")
                st.divider()

            col_mark, _ = st.columns(2)
            with col_mark:
                if st.button(t("notif_mark_read"), key="btn_read_my_jobs_fixed", use_container_width=True):
                    for n in unread_list:
                        save_record("Notification", {**n, "read_mech": True}, rid=n["id"], actor=actor_name)
                    st.rerun()
        else:
            st.info(t("notif_empty"))


@live_polling_fragment(run_every=1)
def _render_job_live_timer_line(job_id: str, fallback_job: dict):
    live_j = fresh_record("Job", job_id) or fallback_job
    st_raw = str(live_j.get("status") or "not_started").lower()
    net_m, wait_m, live_s = _calc_live_times(live_j)
    saved_net_s = safe_int(live_j.get("net_seconds"), 0)
    saved_wait_s = safe_int(live_j.get("waiting_seconds"), 0)
    std_t = safe_int(live_j.get("standard_minutes"), 0)
    std_disp = f"`{std_t} mins`" if std_t > 0 else "`Not set`"

    if st_raw == "in_progress":
        net_lbl = f"`{net_m}m {live_s:02d}s`"
        wait_lbl = f"`{wait_m}m {saved_wait_s:02d}s`" if saved_wait_s > 0 else f"`{wait_m} mins`"
    elif st_raw in WAITING_STATUSES:
        net_lbl = f"`{net_m}m {saved_net_s:02d}s`" if saved_net_s > 0 else f"`{net_m} mins`"
        wait_lbl = f"`{wait_m}m {live_s:02d}s`"
    else:
        net_lbl = f"`{net_m}m {saved_net_s:02d}s`" if saved_net_s > 0 else f"`{net_m} mins`"
        wait_lbl = f"`{wait_m}m {saved_wait_s:02d}s`" if saved_wait_s > 0 else f"`{wait_m} mins`"

    st.markdown(f"⏱ **Net Production:** {net_lbl} | ⏳ **Waiting Time:** {wait_lbl} | 🎯 **Standard Target:** {std_disp}")


@live_polling_fragment(run_every=1)
def _render_active_assist_banner(hr_id: str, fallback_hr: dict):
    live_hr = fresh_record("HelpRequest", hr_id) or fallback_hr
    live_h_mins = get_help_session_live_minutes(live_hr)
    st.success(
        f"🟢 **ASSISTING NOW** on **RO #{live_hr.get('ro_number') or 'N/A'} — Job #{live_hr.get('job_number') or ''} ({live_hr.get('job_title') or 'Job'})** "
        f"| Requested by **{live_hr.get('requester_name') or 'N/A'}** | Live Assist Timer: **`{live_h_mins:.1f} mins`**"
    )


@live_polling_fragment(run_every=5)
def _render_live_productivity_cards(actor_name: str):
    live_jobs = fresh_rows("Job")
    live_helps = fresh_rows("HelpRequest")
    live_att = fresh_rows("ShopAttendance")

    actor_l = actor_name.strip().lower()
    comp_jobs = [
        j for j in live_jobs
        if (
            actor_l in str(j.get("assigned_to_name") or "").lower()
            or actor_l in str(j.get("active_technician_name") or "").lower()
            or actor_l in str(j.get("completed_by_name") or "").lower()
        )
        and str(j.get("status") or "").lower() == "completed"
        and safe_int(j.get("standard_minutes"), 0) > 0
    ]

    h_stats = compute_technician_help_stats(actor_name, month_ym=None, help_rows=live_helps, job_rows=live_jobs)
    t_std = sum(safe_int(j.get("standard_minutes"), 0) for j in comp_jobs) + int(round(safe_float(h_stats.get("credited_standard_minutes"), 0.0)))
    t_net = sum(safe_int(j.get("net_minutes"), 0) for j in comp_jobs) + int(round(safe_float(h_stats.get("help_minutes"), 0.0)))
    t_wait = sum(safe_int(j.get("waiting_minutes"), 0) for j in comp_jobs)
    eff = calculate_efficiency(t_std, t_net)

    with st.container(border=True):
        p1, p2 = st.columns([3, 1])
        with p1:
            st.markdown("### 📊 Productivity & Shop Time (Flat-Rate Model)")
            mc1, mc2, mc3, mc4 = st.columns(4)
            mc1.metric("⏱️ Net Production Time", f"{t_net} mins", f"+{int(round(safe_float(h_stats.get('help_minutes'), 0.0)))}m help")
            mc2.metric("⏳ Total Waiting Time", f"{t_wait} mins")
            mc3.metric("🎯 Standard Target (Std)", f"{t_std} mins")
            mc4.metric("⚡ Efficiency Performance", f"{eff}%" if t_std > 0 else "N/A")

            progress_val = min(float(eff) / 150.0, 1.0) if t_std > 0 else 0.0
            st.progress(progress_val, text=f"Efficiency Rating: {eff}% (Includes peer assist time & standard credit)")
        with p2:
            st.markdown("<h2 style='text-align: right;'>⚙️</h2>", unsafe_allow_html=True)

    now_d = datetime.now()
    c_ym = now_d.strftime("%Y-%m")
    p_ym = f"{now_d.year - 1}-12" if now_d.month == 1 else f"{now_d.year}-{now_d.month - 1:02d}"

    c_perf = compute_mechanic_monthly_performance(actor_name, c_ym, live_att, live_jobs, live_helps)
    p_perf = compute_mechanic_monthly_performance(actor_name, p_ym, live_att, live_jobs, live_helps)

    with st.container(border=True):
        st.markdown(f"### 📅 Monthly Production Bonus Tracker — `{c_ym}` (Resets 1st of Month)")
        st.caption("Calculated as: (Completed Jobs + Peer Help Worked Hours) ÷ Total Shop Clock-In Hours (paid out on the 10th for the previous full month)")

        m_col1, m_col2, m_col3, m_col4 = st.columns(4)
        m_col1.metric("🕒 Shop Clock-In Hours", f"{c_perf['shop_hours']:.2f}h", f"{c_perf['days_present']} days")
        m_col2.metric(
            "🛠️ Worked + Help Hours",
            f"{c_perf['worked_job_hours']:.2f}h",
            f"{c_perf['completed_jobs']} jobs · {c_perf['help_hours']:.2f}h help",
        )
        m_col3.metric("📈 Monthly Production %", f"{c_perf['production_pct']:.1f}%")
        m_col4.metric(
            f"📆 Previous Month ({p_ym})",
            f"{p_perf['production_pct']:.1f}%",
            f"{p_perf['worked_job_hours']:.1f}h / {p_perf['shop_hours']:.1f}h",
        )

        st.progress(
            min(max(float(c_perf["production_pct"]) / 100.0, 0.0), 1.0),
            text=f"{c_ym} Production Ratio: {c_perf['worked_job_hours']:.2f}h worked (incl. help) / {c_perf['shop_hours']:.2f}h in shop ({c_perf['production_pct']:.1f}%)",
        )


mj_top_c1, mj_top_c2, mj_top_c3 = st.columns([2.6, 1.8, 0.8])
with mj_top_c1:
    st.markdown("## My Jobs & Tasks")
with mj_top_c2:
    _render_my_jobs_notifications(active_user, current_actor_name)
with mj_top_c3:
    if st.button("🔄 Refresh Timer", use_container_width=True, help="Recalculate live production & waiting timers"):
        st.rerun()

render_mechanic_clock_bar(active_user)

jobs = fresh_rows("Job")
wos = fresh_rows("WorkOrder")
all_parts_reqs = fresh_rows("PartsRequest")
all_warr_claims = fresh_rows("WarrantyClaim")
all_work_approvals = fresh_rows("WorkApprovalRequest")
all_help_reqs = fresh_rows("HelpRequest")

actor_clean_l = current_actor_name.strip().lower()

open_helps = [
    hr for hr in all_help_reqs
    if str(hr.get("status") or "").lower() == "open"
    and str(hr.get("requester_name") or "").strip().lower() != actor_clean_l
]
my_active_helps = [
    hr for hr in all_help_reqs
    if str(hr.get("status") or "").lower() == "accepted"
    and str(hr.get("helper_technician_name") or "").strip().lower() == actor_clean_l
]

if my_active_helps or open_helps:
    with st.container(border=True):
        st.markdown("### 🤝 Mechanic Help & Assist Center")

        for active_hr in my_active_helps:
            _render_active_assist_banner(active_hr["id"], active_hr)
            hc1, hc2 = st.columns([2, 1.2])
            with hc1:
                if active_hr.get("previous_job_id"):
                    prev_j_info = get_record("Job", active_hr["previous_job_id"])
                    if prev_j_info:
                        st.caption(
                            f"⏸️ Your original job (**RO #{prev_j_info.get('ro_number') or 'N/A'} — Job #{prev_j_info.get('job_number') or ''}**) was automatically paused when you accepted."
                        )
            with hc2:
                if st.button("✅ Done Helping & Return", key=f"finish_help_{active_hr['id']}", type="primary", use_container_width=True):
                    now_dt = datetime.now()
                    now_iso = now_dt.isoformat()
                    final_h_mins = get_help_session_live_minutes(active_hr, now_dt)

                    save_record(
                        "HelpRequest",
                        {
                            **active_hr,
                            "status": "completed",
                            "completed_at": now_iso,
                            "minutes_logged": final_h_mins,
                        },
                        rid=active_hr["id"],
                        actor=current_actor_name,
                    )

                    target_j = fresh_record("Job", active_hr.get("job_id")) if active_hr.get("job_id") else None
                    if target_j:
                        t_net, t_net_s, t_wait, t_wait_s = _consolidate_job_timers_4(target_j)
                        hist_helps = list(target_j.get("help_sessions") or [])
                        hist_helps.append({
                            "help_request_id": active_hr["id"],
                            "helper_name": current_actor_name,
                            "requester_name": active_hr.get("requester_name"),
                            "started_at": active_hr.get("accepted_at"),
                            "completed_at": now_iso,
                            "minutes": final_h_mins,
                        })
                        still_open_for_job = any(
                            str(other.get("status") or "").lower() in ("open", "accepted")
                            and other.get("job_id") == target_j["id"]
                            and other.get("id") != active_hr["id"]
                            for other in all_help_reqs
                        )
                        save_record(
                            "Job",
                            {
                                **target_j,
                                "net_minutes": t_net + int(round(final_h_mins)),
                                "net_seconds": t_net_s,
                                "waiting_minutes": t_wait,
                                "waiting_seconds": t_wait_s,
                                "help_needed": still_open_for_job,
                                "helper_technician_name": None if not still_open_for_job else target_j.get("helper_technician_name"),
                                "helper_active_since": None if not still_open_for_job else target_j.get("helper_active_since"),
                                "help_sessions": hist_helps,
                                "updated_at": now_iso,
                            },
                            rid=target_j["id"],
                            actor=current_actor_name,
                        )

                    if active_hr.get("previous_work_order_id"):
                        st.session_state["selected_my_ro_id"] = active_hr.get("previous_work_order_id")

                    st.success(f"Assist completed ({final_h_mins:.1f} mins logged to your production & efficiency). Click Start on your original job to resume!")
                    st.rerun()

        for open_hr in open_helps:
            o_cols = st.columns([3.4, 1.3])
            with o_cols[0]:
                st.warning(
                    f"🆘 **Help Needed** from **{open_hr.get('requester_name') or 'N/A'}** on "
                    f"**RO #{open_hr.get('ro_number') or 'N/A'} — Job #{open_hr.get('job_number') or ''}: {open_hr.get('job_title') or 'Job'}**"
                )
            with o_cols[1]:
                if st.button("🤝 Accept Help", key=f"accept_help_{open_hr['id']}", type="primary", use_container_width=True):
                    now_iso = datetime.now().isoformat()

                    paused_job_id = None
                    paused_wo_id = None
                    for candidate_j in jobs:
                        if (
                            str(candidate_j.get("status") or "").lower() == "in_progress"
                            and (
                                str(candidate_j.get("active_technician_name") or "").strip().lower() == actor_clean_l
                                or str(candidate_j.get("assigned_to_name") or "").strip().lower() == actor_clean_l
                            )
                        ):
                            p_net, p_net_s, p_wait, p_wait_s = _consolidate_job_timers_4(candidate_j)
                            save_record(
                                "Job",
                                {
                                    **candidate_j,
                                    "status": "paused",
                                    "net_minutes": p_net,
                                    "net_seconds": p_net_s,
                                    "waiting_minutes": p_wait,
                                    "waiting_seconds": p_wait_s,
                                    "active_since": None,
                                    "waiting_since": None,
                                    "paused_for_help_request_id": open_hr["id"],
                                    "updated_at": now_iso,
                                },
                                rid=candidate_j["id"],
                                actor=current_actor_name,
                            )
                            paused_job_id = candidate_j["id"]
                            paused_wo_id = candidate_j.get("work_order_id")
                            break

                    save_record(
                        "HelpRequest",
                        {
                            **open_hr,
                            "status": "accepted",
                            "helper_technician_name": current_actor_name,
                            "accepted_at": now_iso,
                            "minutes_logged": 0.0,
                            "previous_job_id": paused_job_id,
                            "previous_work_order_id": paused_wo_id,
                        },
                        rid=open_hr["id"],
                        actor=current_actor_name,
                    )

                    target_j = fresh_record("Job", open_hr.get("job_id")) if open_hr.get("job_id") else None
                    if target_j:
                        t_net, t_net_s, t_wait, t_wait_s = _consolidate_job_timers_4(target_j)
                        save_record(
                            "Job",
                            {
                                **target_j,
                                "status": "in_progress" if str(target_j.get("status") or "").lower() != "in_progress" else target_j.get("status"),
                                "net_minutes": t_net,
                                "net_seconds": t_net_s,
                                "waiting_minutes": t_wait,
                                "waiting_seconds": t_wait_s,
                                "active_since": target_j.get("active_since") or now_iso,
                                "helper_technician_name": current_actor_name,
                                "helper_active_since": now_iso,
                                "updated_at": now_iso,
                            },
                            rid=target_j["id"],
                            actor=current_actor_name,
                        )
                        if target_j.get("work_order_id"):
                            st.session_state.selected_my_ro_id = target_j["work_order_id"]

                    st.success(f"You accepted help for {open_hr.get('requester_name') or 'colleague'}. Your previous job timer was paused and assist timer started!")
                    st.rerun()

my_jobs = [j for j in jobs if str(j.get("status") or "").lower() != "completed"]

_render_live_productivity_cards(current_actor_name)

st.markdown("---")

if "selected_my_ro_id" in st.session_state and st.session_state.selected_my_ro_id:
    wo = fresh_record("WorkOrder", st.session_state.selected_my_ro_id)
    if wo:
        top_bar_c1, top_bar_c2 = st.columns([4, 1])
        with top_bar_c1:
            st.markdown(f"### 📋 WORK ORDER DETAILS — RO #{wo.get('ro_number') or 'N/A'}")
            st.caption(f"Vehicle: {wo.get('year') or ''} {wo.get('make') or ''} {wo.get('model') or ''} (VIN: {wo.get('vehicle_id') or 'N/A'}) | Customer: {wo.get('customer_name') or 'N/A'}")
            st.caption(f"Classification: `{wo.get('work_classification') or 'CUSTOMER PAY'}`")
        with top_bar_c2:
            if st.button("⬅️ Return to RO List", use_container_width=True, type="secondary"):
                st.session_state.selected_my_ro_id = None
                st.rerun()

        st.markdown("---")

        wo_jobs = sorted(
            [j for j in my_jobs if j.get("work_order_id") == wo["id"]],
            key=lambda x: safe_int(x.get("job_number"), 1),
        )

        if wo_jobs:
            for j in wo_jobs:
                jid = j.get("id")
                with st.container(border=True):
                    status_raw = str(j.get("status") or "not_started").lower()
                    if status_raw == "in_progress":
                        st.success(f"🟢 **JOB #{j.get('job_number') or ''} — STATUS: IN PRODUCTION (TIMER RUNNING)**")
                    elif status_raw == "paused":
                        st.warning(f"🟡 **JOB #{j.get('job_number') or ''} — STATUS: PAUSED (Production stopped)**")
                    elif status_raw == "waiting_approval":
                        st.warning(f"📝 **JOB #{j.get('job_number') or ''} — STATUS: AWAITING FRONT OFFICE / CUSTOMER APPROVAL (Waiting time accumulating)**")
                    elif status_raw == "waiting_parts":
                        st.info(f"📦 **JOB #{j.get('job_number') or ''} — STATUS: AWAITING PARTS (Waiting time accumulating)**")
                    elif status_raw == "waiting_warranty":
                        st.info(f"🛡 **JOB #{j.get('job_number') or ''} — STATUS: AWAITING WARRANTY (Waiting time accumulating)**")
                    else:
                        st.info(f"⚪ **JOB #{j.get('job_number') or ''} — STATUS: STANDBY**")

                    jc1, jc2 = st.columns([3, 1])
                    with jc1:
                        st.markdown(f"#### {j.get('title') or 'Untitled'}")
                        _render_job_live_timer_line(jid, j)

                        if j.get("helper_technician_name"):
                            st.info(f"🤝 **Active Helper:** **{j.get('helper_technician_name')}** is currently assisting on this job.")

                        if j.get("transferred_to_name") and str(j.get("transferred_to_name")).strip().lower() != str(j.get("transferred_from_name") or "").strip().lower():
                            st.caption(
                                f"🔀 Assigned to **{j.get('assigned_to_name') or 'Unassigned'}** "
                                f"(transferred by *{j.get('transferred_from_name') or 'N/A'}*)"
                            )

                        help_hist_list = list(j.get("help_sessions") or [])
                        if help_hist_list:
                            for hs in help_hist_list:
                                st.caption(
                                    f"🤝 Assist logged by **{hs.get('helper_name') or 'N/A'}**: "
                                    f"`{safe_float(hs.get('minutes'), 0.0):.1f} mins`"
                                )

                        st.markdown("##### 💬 Work History")
                        job_notes_history = list(j.get("job_notes_history") or [])

                        if job_notes_history:
                            for idx_n, note_item in enumerate(job_notes_history, 1):
                                st.info(
                                    f"**Note #{idx_n}** ({note_item.get('author') or 'N/A'} - "
                                    f"{str(note_item.get('date') or '')[:16].replace('T', ' ')}):\n\n{note_item.get('text') or ''}"
                                )
                        else:
                            st.caption("No notes on file")

                        can_edit_history = current_user_role.strip().lower() in ("admin", "administrator")
                        if can_edit_history and job_notes_history:
                            with st.expander("🛠️ [Admin] Edit Note History", expanded=False):
                                for idx_n, note_item in enumerate(job_notes_history):
                                    edited_txt = st.text_area(
                                        f"Edit Note #{idx_n+1}",
                                        value=str(note_item.get("text") or ""),
                                        key=f"edit_hist_note_{jid}_{idx_n}",
                                    )
                                    if st.button(f"Update Note #{idx_n+1}", key=f"save_edit_hist_{jid}_{idx_n}"):
                                        job_notes_history[idx_n] = {**note_item, "text": edited_txt}
                                        save_record(
                                            "Job",
                                            {**j, "job_notes_history": job_notes_history, "updated_at": datetime.now().isoformat()},
                                            rid=jid,
                                            actor=current_actor_name,
                                        )
                                        st.success("Historical note updated successfully!")
                                        st.rerun()

                        st.markdown("---")
                        new_note_input = st.text_area(
                            "✍️ Enter New Note",
                            placeholder="Insert note here",
                            key=f"new_note_box_{jid}",
                        )

                        if st.button("➕ Save Note", key=f"submit_note_btn_{jid}", type="primary"):
                            if new_note_input.strip():
                                timestamp = datetime.now().isoformat()
                                new_entry = {
                                    "text": new_note_input.strip(),
                                    "author": current_actor_name,
                                    "date": timestamp,
                                }
                                job_notes_history.append(new_entry)
                                save_record(
                                    "Job",
                                    {**j, "job_notes_history": job_notes_history, "updated_at": timestamp},
                                    rid=jid,
                                    actor=current_actor_name,
                                )
                                st.success("Note saved to history and locked successfully!")
                                st.rerun()
                            else:
                                st.error("Note text cannot be empty.")

                        doc_path = _resolve_media_path(j.get("document"))
                        if doc_path is not None:
                            st.caption(f"📎 Attached Instructions/Documents: {doc_path.name}")
                            with open(doc_path, "rb") as f:
                                doc_bytes = f.read()
                            st.download_button(
                                label="📥 Download Instructions/Documents",
                                data=doc_bytes,
                                file_name=doc_path.name,
                                key=f"my_job_dl_doc_{jid}",
                            )

                        job_cat = j.get("category") or wo.get("work_classification") or "CUSTOMER PAY"
                        st.caption(
                            f"Specialty: {str(j.get('specialty') or '').title()} · "
                            f"Category / Classification: **`{str(job_cat).upper()}`** · "
                            f"Assigned to: **{j.get('assigned_to_name') or 'Unassigned'}**"
                        )

                    with jc2:
                        st.write("")
                        if st.button("🔒 Take Charge", key=f"take_job_{jid}", use_container_width=True, type="secondary"):
                            save_record(
                                "Job",
                                {**j, "assigned_to_name": current_actor_name, "updated_at": datetime.now().isoformat()},
                                rid=jid,
                                actor=current_actor_name,
                            )
                            st.success(f"Assigned to {current_actor_name}!")
                            st.rerun()

                    st.markdown("---")
                    st.markdown("##### ⏱ Job Actions & Timers")
                    act_c1, act_c2 = st.columns([2, 2])

                    with act_c1:
                        is_running = status_raw == "in_progress"
                        if is_running:
                            st.markdown(
                                f"""
                                <style>
                                .st-key-btn_start_{jid} button,
                                div[data-testid="stButton"]:has(button[aria-label="🟢 Running"]) button {{
                                    background-color: #16a34a !important;
                                    border-color: #15803d !important;
                                    color: #ffffff !important;
                                }}
                                .st-key-btn_start_{jid} button:hover,
                                div[data-testid="stButton"]:has(button[aria-label="🟢 Running"]) button:hover {{
                                    background-color: #15803d !important;
                                    border-color: #166534 !important;
                                    color: #ffffff !important;
                                }}
                                </style>
                                """,
                                unsafe_allow_html=True,
                            )

                        ac_sub1, ac_sub2, ac_sub3 = st.columns(3)
                        with ac_sub1:
                            start_label = "🟢 Running" if is_running else "▶ Start"
                            if st.button(
                                start_label,
                                key=f"btn_start_{jid}",
                                use_container_width=True,
                                type="secondary" if is_running else "primary",
                            ):
                                fresh_j = fresh_record("Job", jid) or j
                                now_iso = datetime.now().isoformat()
                                net_acc, net_s_acc, wait_acc, wait_s_acc = _consolidate_job_timers_4(fresh_j)
                                save_record("Job", {
                                    **fresh_j,
                                    "status": "in_progress",
                                    "net_minutes": net_acc,
                                    "net_seconds": net_s_acc,
                                    "waiting_minutes": wait_acc,
                                    "waiting_seconds": wait_s_acc,
                                    "active_since": fresh_j.get("active_since") if str(fresh_j.get("status") or "").lower() == "in_progress" and fresh_j.get("active_since") else now_iso,
                                    "waiting_since": None,
                                    "paused_for_help_request_id": None,
                                    "active_technician_name": current_actor_name,
                                    "updated_at": now_iso,
                                }, rid=jid, actor=current_actor_name)
                                st.success("Production started!")
                                st.rerun()
                        with ac_sub2:
                            if st.button("⏸ Pause", key=f"btn_pause_{jid}", use_container_width=True):
                                fresh_j = fresh_record("Job", jid) or j
                                now_iso = datetime.now().isoformat()
                                net_acc, net_s_acc, wait_acc, wait_s_acc = _consolidate_job_timers_4(fresh_j)
                                save_record("Job", {
                                    **fresh_j,
                                    "status": "paused",
                                    "net_minutes": net_acc,
                                    "net_seconds": net_s_acc,
                                    "waiting_minutes": wait_acc,
                                    "waiting_seconds": wait_s_acc,
                                    "active_since": None,
                                    "waiting_since": None,
                                    "updated_at": now_iso,
                                }, rid=jid, actor=current_actor_name)
                                st.warning("Production paused.")
                                st.rerun()
                        with ac_sub3:
                            if st.button("⏹ Complete", key=f"btn_comp_{jid}", use_container_width=True):
                                fresh_j = fresh_record("Job", jid) or j
                                final_net_time, final_net_s, final_wait_time, final_wait_s = _consolidate_job_timers_4(fresh_j)
                                completed_ts = datetime.now().isoformat()

                                save_record("Job", {
                                    **fresh_j,
                                    "status": "completed",
                                    "net_minutes": final_net_time,
                                    "net_seconds": final_net_s,
                                    "waiting_minutes": final_wait_time,
                                    "waiting_seconds": final_wait_s,
                                    "active_since": None,
                                    "waiting_since": None,
                                    "helper_technician_name": None,
                                    "helper_active_since": None,
                                    "completed_at": completed_ts,
                                    "completed_by_name": current_actor_name,
                                    "inspection_checklist": fresh_j.get("inspection_checklist"),
                                    "updated_at": completed_ts,
                                }, rid=jid, actor=current_actor_name)

                                for hr_item in all_help_reqs:
                                    if hr_item.get("job_id") == jid and str(hr_item.get("status") or "").lower() in ("open", "accepted"):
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

                                chk_snapshot = fresh_j.get("inspection_checklist")
                                wo_parent = fresh_record("WorkOrder", fresh_j.get("work_order_id")) if fresh_j.get("work_order_id") else None
                                if chk_snapshot and wo_parent:
                                    hist_list = list(wo_parent.get("inspection_history") or [])
                                    tot_it = sum(len(v) for v in (chk_snapshot.get("sections") or {}).values())
                                    done_it = sum(1 for v in (chk_snapshot.get("sections") or {}).values() for x in v if x.get("done"))
                                    entry = {
                                        "job_id": jid,
                                        "job_number": fresh_j.get("job_number"),
                                        "job_title": fresh_j.get("title"),
                                        "tier_label": chk_snapshot.get("tier_label"),
                                        "tiers": chk_snapshot.get("tiers", []),
                                        "completed_at": completed_ts,
                                        "completed_by_name": current_actor_name,
                                        "done_count": done_it,
                                        "total_count": tot_it,
                                        "sections": chk_snapshot.get("sections", {}),
                                    }
                                    replaced = False
                                    for idx_h, h_item in enumerate(hist_list):
                                        if h_item.get("job_id") == jid:
                                            hist_list[idx_h] = entry
                                            replaced = True
                                            break
                                    if not replaced:
                                        hist_list.append(entry)

                                    save_record(
                                        "WorkOrder",
                                        {**wo_parent, "inspection_history": hist_list, "updated_at": completed_ts},
                                        rid=wo_parent["id"],
                                        actor=current_actor_name,
                                    )

                                st.success(f"Job Completed! Net Production: {final_net_time}m {final_net_s:02d}s | Waiting: {final_wait_time}m {final_wait_s:02d}s")
                                st.rerun()

                        ex_sub1, ex_sub2 = st.columns(2)
                        with ex_sub1:
                            if st.button("🤝 Request HELP", key=f"help_b_{jid}", use_container_width=True):
                                existing_open = next(
                                    (
                                        hr for hr in all_help_reqs
                                        if hr.get("job_id") == jid
                                        and str(hr.get("status") or "").lower() in ("open", "accepted")
                                    ),
                                    None,
                                )
                                now_iso = datetime.now().isoformat()
                                if not existing_open:
                                    save_record(
                                        "HelpRequest",
                                        {
                                            "work_order_id": j..get("work_order_id"),
                                            "ro_number": j.get("ro_number"),
                                            "job_id": jid,
                                            "job_number": j.get("job_number"),
                                            "job_title": j.get("title"),
                                            "requester_name": current_actor_name,
                                            "helper_technician_name": None,
                                            "status": "open",
                                            "minutes_logged": 0.0,
                                            "created_at": now_iso,
                                        },
                                        actor=current_actor_name,
                                    )
                                    save_record(
                                        "Notification",
                                        {
                                            "title": f"🤝 Help Needed — RO #{j.get('ro_number') or 'N/A'} (Job #{j.get('job_number') or ''})",
                                            "body": f"{current_actor_name} requested help on '{j.get('title') or 'Job'}' (RO #{j.get('ro_number') or 'N/A'}).",
                                            "target_role": "technician",
                                            "target_department": "technician",
                                            "read": True,
                                            "read_dash": True,
                                            "read_mech": False,
                                        },
                                        actor=current_actor_name,
                                    )
                                save_record(
                                    "Job",
                                    {**j, "help_needed": True, "secondary_technician_name": current_actor_name, "updated_at": now_iso},
                                    rid=jid,
                                    actor=current_actor_name,
                                )
                                st.info("Help request sent to mechanics in the shop!")
                                st.rerun()
                        with ex_sub2:
                            all_users_list = get_rows("User")
                            seen_names = set()
                            other_techs = []
                            for u in all_users_list:
                                u_name = str(u.get("full_name") or "").strip()
                                if not u_name:
                                    continue
                                if u_name.lower() == actor_clean_l:
                                    continue
                                if u.get("active", True) is False:
                                    continue
                                if u_name.lower() not in seen_names:
                                    seen_names.add(u_name.lower())
                                    other_techs.append(u_name)

                            if other_techs:
                                target_t = st.selectbox(
                                    "Transfer to",
                                    other_techs,
                                    key=f"trans_s_{jid}",
                                    label_visibility="collapsed",
                                )
                                if st.button("Transfer", key=f"trans_b_{jid}", use_container_width=True):
                                    fresh_j = fresh_record("Job", jid) or j
                                    now_dt = datetime.now()
                                    now_iso = now_dt.isoformat()
                                    net_acc, net_s_acc, wait_acc, wait_s_acc = _consolidate_job_timers_4(fresh_j)

                                    was_running = str(fresh_j.get("status") or "").lower() == "in_progress"
                                    new_status = "paused" if was_running else (fresh_j.get("status") or "not_started")

                                    notes_hist = list(fresh_j.get("job_notes_history") or [])
                                    notes_hist.append({
                                        "text": f"Transferred from {current_actor_name} to {target_t}.",
                                        "author": current_actor_name,
                                        "date": now_iso,
                                    })

                                    save_record(
                                        "Job",
                                        {
                                            **fresh_j,
                                            "assigned_to_name": target_t,
                                            "active_technician_name": None,
                                            "active_since": None,
                                            "status": new_status,
                                            "net_minutes": net_acc,
                                            "net_seconds": net_s_acc,
                                            "waiting_minutes": wait_acc,
                                            "waiting_seconds": wait_s_acc,
                                            "transferred_from_name": current_actor_name,
                                            "transferred_to_name": target_t,
                                            "job_notes_history": notes_hist,
                                            "updated_at": now_iso,
                                        },
                                        rid=jid,
                                        actor=current_actor_name,
                                    )

                                    save_record(
                                        "Notification",
                                        {
                                            "title": f"🔀 Assigned Job Transfer — RO #{fresh_j.get('ro_number') or 'N/A'} (Job #{fresh_j.get('job_number') or ''})",
                                            "body": (
                                                f"{current_actor_name} assigned '{fresh_j.get('title') or 'Job'}' "
                                                f"(RO #{fresh_j.get('ro_number') or 'N/A'}, Job #{fresh_j.get('job_number') or ''}) to you."
                                            ),
                                            "source": "my_jobs",
                                            "target_role": "technician",
                                            "target_department": "technician",
                                            "target_technician": target_t,
                                            "requested_by_name": current_actor_name,
                                            "read": False,
                                            "read_dash": True,
                                            "read_mech": False,
                                        },
                                        actor=current_actor_name,
                                    )

                                    st.success(f"Job assigned to {target_t} and notification sent!")
                                    st.rerun()
                            else:
                                st.caption("No other active team members available.")

                    with act_c2:
                        st.markdown("##### 📋 Forms & Requests")
                        if st.button("📝 Estimate / Work Approval (Dashboard)", key=f"est_r_{jid}", use_container_width=True, type="primary"):
                            st.session_state[f"active_job_est_req_{jid}"] = True

                        if st.button("📦 Request Parts", key=f"part_r_{jid}", use_container_width=True):
                            st.session_state[f"active_job_part_req_{jid}"] = True

                        if st.button("🛡 Warranty Claim", key=f"warr_r_{jid}", use_container_width=True):
                            st.session_state[f"active_job_warr_req_{jid}"] = True

                        if st.button("🔄 Register Reject", key=f"reject_r_{jid}", use_container_width=True):
                            st.session_state[f"active_job_reject_req_{jid}"] = True

                    job_approvals = [wa for wa in all_work_approvals if wa.get("job_id") == jid]
                    if job_approvals:
                        st.info("📝 **Front Office Estimate / Work Approval Status:**")
                        for wa in job_approvals:
                            wa_status = str(wa.get("status") or "pending_approval").upper()
                            req_h = safe_float(wa.get("requested_hours"), 0.0)
                            app_h = wa.get("approved_hours")
                            hrs_disp = f"Approved: **{safe_float(app_h, 0.0):g}h** (Requested: {req_h:g}h)" if app_h is not None else f"Requested: **{req_h:g}h**"
                            part_hint = f" | Part Needed: **{wa.get('part_needed')}**" if wa.get("part_needed") else ""
                            dec_note = f" — *Front Office Note: {wa.get('decision_notes')}*" if wa.get("decision_notes") else ""
                            st.markdown(f"- **{wa.get('work_summary') or 'Work Item'}**{part_hint} | {hrs_disp} | Status: **`{wa_status}`**{dec_note}")

                    job_reqs = [pr for pr in all_parts_reqs if pr.get("job_id") == jid]
                    if job_reqs:
                        st.info("📦 **Parts Request Status for this Job:**")
                        for jr in job_reqs:
                            part_name = jr.get("part_name") or "N/A"
                            qty = safe_float(jr.get("quantity_requested"), 0.0)
                            unit = jr.get("unit_requested") or ""
                            status_str = str(jr.get("status") or "new").upper()
                            st.markdown(f"- Part: **{part_name}** (Qty: {qty:g} {unit}) | Status: **`{status_str}`**")

                    job_warrs = [wc for wc in all_warr_claims if wc.get("job_id") == jid]
                    if job_warrs:
                        st.info("🛡 **Warranty Claim Status for this Job:**")
                        for wc in job_warrs:
                            wc_status = str(wc.get("status") or "submitted").upper()
                            app_h_val = safe_float(
                                wc.get("approved_hours") if wc.get("approved_hours") is not None else wc.get("requested_hours"),
                                0.0,
                            )
                            st.markdown(f"- Component: **{wc.get('component') or 'N/A'}** | Requested/Approved Hours: **{app_h_val:g}h** | Status: **`{wc_status}`**")

                    if j.get("help_needed"):
                        st.warning(f"⚠️ HELP requested by secondary tech: {j.get('secondary_technician_name') or 'N/A'}")

                    checklist = j.get("inspection_checklist")
                    chk_tiers = [str(t_val).upper() for t_val in (checklist.get("tiers") or [])] if checklist else []
                    is_tier_checklist = any(t_val in ("BRONZE", "SILVER", "GOLD", "AV & ENTERTAINMENT") for t_val in chk_tiers)

                    if checklist and checklist.get("sections") and is_tier_checklist:
                        st.markdown("---")
                        total_items = sum(len(v) for v in checklist["sections"].values())
                        done_items = sum(1 for v in checklist["sections"].values() for it in v if it.get("done"))
                        st.markdown(f"##### 📋 {checklist.get('tier_label') or 'Inspection Checklist'} — Completed: **{done_items}/{total_items}**")

                        open_sec_key = f"open_chk_sec_{jid}"
                        active_sec = st.session_state.get(open_sec_key)
                        checklist_changed = False
                        updated_sections = {}

                        for sec_title, sec_items in checklist["sections"].items():
                            sec_done = sum(1 for x in sec_items if x.get("done"))
                            with st.expander(f"🔹 {sec_title} ({sec_done}/{len(sec_items)})", expanded=(active_sec == sec_title)):
                                new_list = []
                                for idx_i, item_obj in enumerate(sec_items):
                                    old_done = bool(item_obj.get("done", False))
                                    old_reading = str(item_obj.get("reading") or "")
                                    item_label = str(item_obj.get("label") or "")
                                    has_fill_line = bool(item_obj.get("needs_input", "___" in item_label))

                                    checked_val = st.checkbox(
                                        item_label,
                                        value=old_done,
                                        key=f"chk_{jid}_{sec_title}_{idx_i}",
                                    )

                                    if has_fill_line:
                                        blanks_count = item_label.count("___")
                                        existing_parts = [p.strip() for p in old_reading.split(" / ")] if old_reading else []

                                        if blanks_count >= 2:
                                            cols_in = st.columns(blanks_count)
                                            collected_vals = []
                                            for b_idx in range(blanks_count):
                                                default_p = existing_parts[b_idx] if b_idx < len(existing_parts) else ""
                                                prefix_chunk = item_label.split("___")[b_idx].strip().split()[-1] if b_idx < len(item_label.split("___")) - 1 else f"#{b_idx+1}"
                                                field_lbl = prefix_chunk if prefix_chunk and prefix_chunk not in ("/", "-", "—") else f"Val {b_idx+1}"
                                                p_val = cols_in[b_idx].text_input(
                                                    field_lbl,
                                                    value=default_p,
                                                    placeholder=field_lbl,
                                                    key=f"read_{jid}_{sec_title}_{idx_i}_{b_idx}",
                                                ).strip()
                                                collected_vals.append(p_val)
                                            reading_val = " / ".join([v for v in collected_vals if v != ""])
                                        else:
                                            reading_val = st.text_input(
                                                "Value",
                                                value=old_reading,
                                                placeholder="Insert value...",
                                                key=f"read_{jid}_{sec_title}_{idx_i}",
                                                label_visibility="collapsed",
                                            ).strip()
                                    else:
                                        reading_val = ""

                                    if checked_val != old_done or reading_val != old_reading:
                                        checklist_changed = True
                                        st.session_state[open_sec_key] = sec_title

                                    new_list.append({
                                        **item_obj,
                                        "done": checked_val,
                                        "reading": reading_val,
                                    })
                                updated_sections[sec_title] = new_list

                        if checklist_changed:
                            new_chk_payload = {**checklist, "sections": updated_sections}
                            save_record(
                                "Job",
                                {**j, "inspection_checklist": new_chk_payload, "updated_at": datetime.now().isoformat()},
                                rid=jid,
                                actor=current_actor_name,
                            )
                            st.rerun()

                    st.markdown("---")
                    st.markdown("##### 📸 Job Photos & Documentation")
                    job_photos = list(j.get("job_photos") or [])

                    valid_photos = [p for p in job_photos if _resolve_media_path(p) is not None]
                    if valid_photos:
                        img_cols = st.columns(min(len(valid_photos), 4))
                        for idx_img, img_p in enumerate(valid_photos):
                            resolved_img = _resolve_media_path(img_p)
                            if resolved_img is not None:
                                with img_cols[idx_img % 4]:
                                    st.image(str(resolved_img), width=120)

                    up_job_img = st.file_uploader("Upload photo for this job", type=["png", "jpg", "jpeg"], key=f"upload_job_img_{jid}")
                    if up_job_img is not None:
                        if st.button("Save photo to job", key=f"save_job_img_btn_{jid}"):
                            saved_p = save_uploaded_file(up_job_img)
                            job_photos.append(saved_p)
                            save_record(
                                "Job",
                                {**j, "job_photos": job_photos, "updated_at": datetime.now().isoformat()},
                                rid=jid,
                                actor=current_actor_name,
                            )
                            st.success("Photo added successfully!")
                            st.rerun()

                if st.session_state.get(f"active_job_est_req_{jid}"):
                    with st.form(f"form_est_req_{jid}", clear_on_submit=True):
                        st.markdown(f"#### 📝 Send Estimate & Work Approval to Front Office - Job #{j.get('job_number') or ''}")
                        st.caption("Front Office will contact the customer for approval. Once confirmed, you will receive a notification and can request parts.")
                        est_summary = st.text_input("Work / Repair Title *", placeholder="e.g. Replace water heater control board")
                        est_part = st.text_input("Component / Part to Replace (if any)", placeholder="e.g. Atwood 91365 Control Board")
                        est_hours = st.number_input("⏱ Estimated Labor Time Needed (Hours) *", min_value=0.1, value=1.0, step=0.5)
                        est_reason = st.text_area("❓ Defect Found / Reason for Customer *")
                        est_work = st.text_area("🛠 Detailed Work to Perform *")
                        est_file = st.file_uploader("📸 Reference Photo", type=["png", "jpg", "jpeg"])
                        col_e1, col_e2 = st.columns(2)
                        with col_e1:
                            if st.form_submit_button("Send to Dashboard for Approval", type="primary"):
                                if est_summary.strip() and est_reason.strip() and est_work.strip():
                                    now_iso = datetime.now().isoformat()
                                    est_photo_uri = save_uploaded_file(est_file) if est_file else None
                                    save_record("WorkApprovalRequest", {
                                        "work_order_id": j.get("work_order_id"),
                                        "ro_number": j.get("ro_number"),
                                        "job_id": jid,
                                        "job_title": j.get("title"),
                                        "work_summary": est_summary.strip(),
                                        "part_needed": est_part.strip(),
                                        "requested_hours": float(est_hours),
                                        "reason": est_reason.strip(),
                                        "work_needed": est_work.strip(),
                                        "photo": est_photo_uri,
                                        "status": "pending_approval",
                                        "requested_by_name": current_actor_name,
                                        "created_at": now_iso,
                                    }, actor=current_actor_name)

                                    fresh_j = fresh_record("Job", jid) or j
                                    net_acc, net_s_acc, wait_acc, wait_s_acc = _consolidate_job_timers_4(fresh_j)
                                    save_record("Job", {
                                        **fresh_j,
                                        "net_minutes": net_acc,
                                        "net_seconds": net_s_acc,
                                        "waiting_minutes": wait_acc,
                                        "waiting_seconds": wait_s_acc,
                                        "active_since": None,
                                        "status": "waiting_approval",
                                        "waiting_since": now_iso,
                                        "updated_at": now_iso,
                                    }, rid=jid, actor=current_actor_name)

                                    save_record("Notification", {
                                        "title": f"📝 Customer Approval Needed (RO #{j.get('ro_number') or 'N/A'})",
                                        "body": f"{current_actor_name} requested approval for '{est_summary.strip()}' ({float(est_hours):g}h) on Job #{j.get('job_number') or ''}.",
                                        "source": "dashboard",
                                        "target_technician": current_actor_name,
                                        "requested_by_name": current_actor_name,
                                        "read": False,
                                        "read_dash": False,
                                        "read_mech": True,
                                    }, actor=current_actor_name)

                                    st.success("Estimate sent directly to Dashboard! Waiting time is now recording.")
                                    st.session_state[f"active_job_est_req_{jid}"] = False
                                    st.rerun()
                                else:
                                    st.error("Please fill in Work Title, Reason, and Work to Perform.")
                        with col_e2:
                            if st.form_submit_button("Cancel"):
                                st.session_state[f"active_job_est_req_{jid}"] = False
                                st.rerun()

                if st.session_state.get(f"active_job_part_req_{jid}"):
                    with st.form(f"form_part_req_{jid}", clear_on_submit=True):
                        st.markdown(f"#### 📦 Parts Request - Job #{j.get('job_number') or ''}")
                        st.caption("Submit part details to Parts Department after Front Office work approval.")
                        pr_name = st.text_input("Component / Part Name *")
                        pc1, pc2 = st.columns(2)
                        with pc1:
                            pr_qty = st.number_input("Quantity Requested", min_value=0.1, value=1.0, step=1.0)
                        with pc2:
                            pr_unit = st.selectbox("Unit of Measure", ["Each", "Box", "Gallons", "Imperial Gallons", "Liters", "Ounces", "Meters", "Feet"])
                        pr_reason = st.text_area("❓ Notes / Part Details for Parts Dept *")
                        pr_file = st.file_uploader("📸 Part / Label Photo", type=["png", "jpg", "jpeg"])
                        col_f1, col_f2 = st.columns(2)
                        with col_f1:
                            if st.form_submit_button("Submit Parts Request", type="primary"):
                                if pr_name.strip():
                                    now_iso = datetime.now().isoformat()
                                    part_photo_uri = save_uploaded_file(pr_file) if pr_file else None
                                    save_record("PartsRequest", {
                                        "work_order_id": j.get("work_order_id"),
                                        "ro_number": j.get("ro_number"),
                                        "job_id": jid,
                                        "job_title": j.get("title"),
                                        "part_name": pr_name.strip(),
                                        "quantity_requested": float(pr_qty),
                                        "unit_requested": pr_unit,
                                        "repair_time_needed_hours": 0.0,
                                        "notes": pr_reason.strip(),
                                        "part_photo": part_photo_uri,
                                        "status": "new",
                                        "requested_by_name": current_actor_name,
                                        "inventory_applied": False,
                                        "created_at": now_iso,
                                    }, actor=current_actor_name)

                                    fresh_j = fresh_record("Job", jid) or j
                                    net_acc, net_s_acc, wait_acc, wait_s_acc = _consolidate_job_timers_4(fresh_j)
                                    save_record("Job", {
                                        **fresh_j,
                                        "net_minutes": net_acc,
                                        "net_seconds": net_s_acc,
                                        "waiting_minutes": wait_acc,
                                        "waiting_seconds": wait_s_acc,
                                        "active_since": None,
                                        "status": "waiting_parts",
                                        "waiting_since": now_iso,
                                        "updated_at": now_iso,
                                    }, rid=jid, actor=current_actor_name)

                                    st.success("Parts request sent to Parts Department! Waiting time is now recording.")
                                    st.session_state[f"active_job_part_req_{jid}"] = False
                                    st.rerun()
                                else:
                                    st.error("Component / Part Name is required.")
                        with col_f2:
                            if st.form_submit_button("Cancel"):
                                st.session_state[f"active_job_part_req_{jid}"] = False
                                st.rerun()

                if st.session_state.get(f"active_job_warr_req_{jid}"):
                    with st.form(f"form_warr_req_{jid}", clear_on_submit=True):
                        st.markdown(f"#### 🛡 Warranty Claim - Job #{j.get('job_number') or ''}")
                        wc_comp = st.text_input("Warranty Component *")
                        wc_reason = st.text_area("❓ Reason / Disputed Defect *")
                        wc_lavoro = st.text_area("🛠 What I need to do to repair / replace *")
                        wc_hours = st.number_input("⏱ Requested Labor Hours *", min_value=0.1, value=2.0, step=0.5)
                        wc_file = st.file_uploader("📸 Defect Photo / Warranty Document *", type=["png", "jpg", "jpeg", "pdf"])
                        col_w1, col_w2 = st.columns(2)
                        with col_w1:
                            if st.form_submit_button("Submit Warranty Claim", type="primary"):
                                if wc_comp.strip() and wc_reason.strip() and wc_lavoro.strip():
                                    now_iso = datetime.now().isoformat()
                                    warr_doc_uri = save_uploaded_file(wc_file) if wc_file else None
                                    save_record("WarrantyClaim", {
                                        "work_order_id": j.get("work_order_id"),
                                        "ro_number": j.get("ro_number"),
                                        "job_id": jid,
                                        "job_title": j.get("title"),
                                        "component": wc_comp.strip(),
                                        "problem_description": wc_reason.strip(),
                                        "work_needed": wc_lavoro.strip(),
                                        "requested_hours": float(wc_hours),
                                        "warranty_doc_uri": warr_doc_uri,
                                        "status": "submitted",
                                        "requested_by_name": current_actor_name,
                                        "created_at": now_iso,
                                    }, actor=current_actor_name)

                                    fresh_j = fresh_record("Job", jid) or j
                                    net_acc, net_s_acc, wait_acc, wait_s_acc = _consolidate_job_timers_4(fresh_j)
                                    base_std = safe_int(fresh_j.get("standard_minutes"), 60)
                                    new_std = base_std + int(round(float(wc_hours) * 60.0)) if wc_hours > 0 else base_std
                                    save_record("Job", {
                                        **fresh_j,
                                        "standard_minutes": new_std,
                                        "net_minutes": net_acc,
                                        "net_seconds": net_s_acc,
                                        "waiting_minutes": wait_acc,
                                        "waiting_seconds": wait_s_acc,
                                        "active_since": None,
                                        "status": "waiting_warranty",
                                        "waiting_since": now_iso,
                                        "updated_at": now_iso,
                                    }, rid=jid, actor=current_actor_name)

                                    st.success("Warranty claim sent! Waiting time is now recording separately.")
                                    st.session_state[f"active_job_warr_req_{jid}"] = False
                                    st.rerun()
                                else:
                                    st.error("Please fill in Warranty Component, Reason / Disputed Defect, and Work Needed.")
                        with col_w2:
                            if st.form_submit_button("Cancel"):
                                st.session_state[f"active_job_warr_req_{jid}"] = False
                                st.rerun()

                if st.session_state.get(f"active_job_reject_req_{jid}"):
                    with st.form(f"form_reject_req_{jid}", clear_on_submit=True):
                        st.markdown(f"#### 🔄 Register Reject - Job #{j.get('job_number') or ''}")
                        rj_comp = st.text_input("Removed Component / Old Part")
                        rj_new_comp = st.text_input("Replacement Component / New Part")
                        rj_reason = st.text_area("❓ Reason for Reject / Replacement *")
                        rj_note = st.text_area("📝 Additional Notes on Return")
                        rj_file = st.file_uploader("📸 Removed Part Photo / Label", type=["png", "jpg", "jpeg"])
                        col_r1, col_r2 = st.columns(2)
                        with col_r1:
                            if st.form_submit_button("Register Reject", type="primary"):
                                if rj_reason.strip():
                                    now_iso = datetime.now().isoformat()
                                    rj_photo_uri = save_uploaded_file(rj_file) if rj_file else None
                                    save_record("RejectRecord", {
                                        "work_order_id": j.get("work_order_id"),
                                        "ro_number": j.get("ro_number"),
                                        "job_id": jid,
                                        "job_title": j.get("title"),
                                        "removed_component": rj_comp.strip(),
                                        "replacement_component": rj_new_comp.strip(),
                                        "reason": rj_reason.strip(),
                                        "notes": rj_note.strip(),
                                        "photo": rj_photo_uri,
                                        "status": "registered",
                                        "technician_name": current_actor_name,
                                        "created_at": now_iso,
                                    }, actor=current_actor_name)
                                    st.success("Reject registered!")
                                    st.session_state[f"active_job_reject_req_{jid}"] = False
                                    st.rerun()
                                else:
                                    st.error("Reason for Reject / Replacement is required.")
                        with col_r2:
                            if st.form_submit_button("Cancel"):
                                st.session_state[f"active_job_reject_req_{jid}"] = False
                                st.rerun()
        else:
            st.info("All job points for this RO have been completed or there are no active tasks.")

else:
    st.markdown("#### 📋 ACTIVE WORK ORDERS (RO)")

    @live_polling_fragment(run_every=5)
    def _render_active_ro_cards():
        live_jobs_ro = fresh_rows("Job")
        live_wos_ro = fresh_rows("WorkOrder")
        open_jobs_ro = [j for j in live_jobs_ro if str(j.get("status") or "").lower() != "completed"]
        active_ids = {j.get("work_order_id") for j in open_jobs_ro if j.get("work_order_id")}
        act_wos = [w for w in live_wos_ro if w.get("id") in active_ids]

        if act_wos:
            for item_wo in act_wos:
                w_id = item_wo["id"]
                w_jobs = [j for j in open_jobs_ro if j.get("work_order_id") == w_id]

                with st.container(border=True):
                    rc1, rc2, rc3, rc4 = st.columns([2, 3, 1.5, 1.5])
                    rc1.write(f"**RO {item_wo.get('ro_number') or 'N/A'}**\n\nVIN {item_wo.get('vehicle_id') or 'N/A'}")
                    rc2.write(f"**{item_wo.get('year') or ''} {item_wo.get('make') or ''} {item_wo.get('model') or ''}**\n\nCustomer: {item_wo.get('customer_name') or 'N/A'}")
                    rc3.markdown(f"`{len(w_jobs)} Open point`")

                    if rc4.button("🔍 Open RO & View Jobs", key=f"btn_open_ro_{w_id}", use_container_width=True):
                        st.session_state.selected_my_ro_id = w_id
                        st.rerun()
        else:
            st.info("No active tasks pending at the moment.")

    _render_active_ro_cards()

logo_path = APP_DIR / "beaver coach logo.webp"
if logo_path.exists():
    st.sidebar.image(str(logo_path), use_container_width=True)
else:
    logo_path_alt = APP_DIR / "beaver coach logo.webp.webp"
    if logo_path_alt.exists():
        st.sidebar.image(str(logo_path_alt), use_container_width=True)
    else:
        st.sidebar.markdown("### 🔧 Beaver Coach Sales")