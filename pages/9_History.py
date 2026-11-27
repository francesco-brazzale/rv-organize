# pages/9_History.py
from pathlib import Path
import pandas as pd
import streamlit as st
from utils import (
    APP_DIR,
    fresh_rows,
    live_polling_fragment,
    calculate_efficiency,
    get_help_session_live_minutes,
    safe_int,
    t,
    render_active_user_selector,
    enforce_page_access,
)

st.set_page_config(
    page_title=f"{t('menu_history')} · {t('title')}",
    page_icon="📜",
    layout="wide",
)

active_user = render_active_user_selector()
enforce_page_access("history")
current_actor_name = (active_user or {}).get("full_name") or "Francesco Brazzale"
current_role = str((active_user or {}).get("role") or "technician").strip().lower()
is_full_history_viewer = current_role in ("admin", "manager")

st.markdown("## History")
if is_full_history_viewer:
    st.caption("Closed work orders grouped by mechanic, completed jobs, inspection records, parts, rejects, warranty claims, and peer help logs")
else:
    st.caption(f"Personal history for **{current_actor_name}** — closed work orders, completed jobs, checklists, and help logs")


def _fmt_hm(minutes: int, seconds: int = 0) -> str:
    """Formats minutes and seconds into a compact 'Xh Ym Zs' label."""
    total_sec = max(0, int(minutes or 0) * 60 + int(seconds or 0))
    mins = total_sec // 60
    rem_s = total_sec % 60
    hours = mins // 60
    rem_m = mins % 60
    if hours > 0:
        return f"{hours}h {rem_m}m {rem_s:02d}s" if rem_s > 0 else f"{hours}h {rem_m}m ({mins}m)"
    if rem_s > 0:
        return f"{mins}m {rem_s:02d}s"
    return f"{mins}m"


def _job_net_wait_seconds(job: dict) -> tuple[int, int]:
    """Returns (total_net_seconds, total_waiting_seconds) from stored minutes and seconds."""
    net_sec = max(0, safe_int(job.get("net_minutes"), 0) * 60 + safe_int(job.get("net_seconds"), 0))
    wait_sec = max(0, safe_int(job.get("waiting_minutes"), 0) * 60 + safe_int(job.get("waiting_seconds"), 0))
    return net_sec, wait_sec


def _format_reading(item_label: str, reading_val: str) -> str:
    """Formats slash-separated checklist readings cleanly."""
    raw = str(reading_val or "").strip()
    if not raw:
        return ""
    parts = [p.strip() for p in raw.split(" / ") if p.strip() != ""]
    if item_label.count("___") >= 2 and len(parts) > 1:
        chunks = item_label.split("___")
        formatted = []
        for idx, val in enumerate(parts):
            lbl = f"Val {idx + 1}"
            if idx < len(chunks) - 1:
                tokens = chunks[idx].strip().split()
                if tokens and tokens[-1] not in ("/", "-", "—", ":"):
                    lbl = tokens[-1]
            formatted.append(f"{lbl}: {val}")
        return " | ".join(formatted)
    return raw


def _norm_name(val: object) -> str:
    return " ".join(str(val or "").strip().lower().split())


def _job_belongs_to_tech(job: dict, tech_name: str) -> bool:
    target = _norm_name(tech_name)
    if not target:
        return False
    fields = (
        job.get("assigned_to_name"),
        job.get("completed_by_name"),
        job.get("active_technician_name"),
        job.get("technician_name"),
    )
    for f in fields:
        nf = _norm_name(f)
        if nf and (nf == target or target in nf):
            return True
    for hs in (job.get("help_sessions") or []):
        if _norm_name(hs.get("helper_name")) == target or _norm_name(hs.get("requester_name")) == target:
            return True
    return False


def _help_belongs_to_tech(hr: dict, tech_name: str) -> bool:
    target = _norm_name(tech_name)
    if not target:
        return False
    return (
        _norm_name(hr.get("helper_technician_name")) == target
        or _norm_name(hr.get("requester_name")) == target
    )


def _wo_jobs_for(wo: dict, all_jobs: list[dict]) -> list[dict]:
    wo_id = wo.get("id")
    ro_num = str(wo.get("ro_number") or "").strip()
    return [
        j for j in all_jobs
        if (wo_id and j.get("work_order_id") == wo_id)
        or (ro_num and str(j.get("ro_number") or "").strip() == ro_num)
    ]


def _wo_belongs_to_tech(wo: dict, tech_name: str, all_jobs: list[dict], all_helps: list[dict]) -> bool:
    w_jobs = _wo_jobs_for(wo, all_jobs)
    if any(_job_belongs_to_tech(j, tech_name) for j in w_jobs):
        return True
    wo_id = wo.get("id")
    ro_num = str(wo.get("ro_number") or "").strip()
    for h in all_helps:
        same_wo = (wo_id and h.get("work_order_id") == wo_id) or (ro_num and str(h.get("ro_number") or "").strip() == ro_num)
        if same_wo and _help_belongs_to_tech(h, tech_name):
            return True
    return False


def _wo_mechanics(wo: dict, all_jobs: list[dict], known_mechs: list[str], all_helps: list[dict] | None = None) -> list[str]:
    w_jobs = _wo_jobs_for(wo, all_jobs)
    found = []
    seen = set()

    def _add_candidate(raw_val: object):
        cleaned = " ".join(str(raw_val or "").strip().split())
        if not cleaned:
            return
        matched_known = next((km for km in known_mechs if _norm_name(km) == _norm_name(cleaned)), None)
        final_name = matched_known or cleaned
        key = _norm_name(final_name)
        if key not in seen:
            seen.add(key)
            found.append(final_name)

    for j in w_jobs:
        for rn in (
            j.get("assigned_to_name"),
            j.get("completed_by_name"),
            j.get("active_technician_name"),
            j.get("technician_name"),
        ):
            _add_candidate(rn)
        for hs in (j.get("help_sessions") or []):
            _add_candidate(hs.get("helper_name"))

    if all_helps:
        wo_id = wo.get("id")
        ro_num = str(wo.get("ro_number") or "").strip()
        for h in all_helps:
            same_wo = (wo_id and h.get("work_order_id") == wo_id) or (ro_num and str(h.get("ro_number") or "").strip() == ro_num)
            if same_wo:
                _add_candidate(h.get("helper_technician_name"))

    return found


@live_polling_fragment(run_every=5)
def _render_live_history_body(actor_name: str, full_viewer: bool):
    wos = fresh_rows("WorkOrder")
    jobs = fresh_rows("Job")
    parts_reqs = fresh_rows("PartsRequest")
    reject_recs = fresh_rows("RejectRecord")
    warranty_claims = fresh_rows("WarrantyClaim")
    help_reqs = fresh_rows("HelpRequest")
    users = fresh_rows("User")

    closed_wos_all = [w for w in wos if str(w.get("status") or "").lower() == "completed"]
    completed_jobs_all = [j for j in jobs if str(j.get("status") or "").lower() == "completed"]
    logged_helps_all = [
        hr for hr in help_reqs
        if str(hr.get("status") or "").lower() in ("accepted", "completed")
    ]

    if full_viewer:
        closed_wos = closed_wos_all
        completed_jobs = completed_jobs_all
        logged_helps = logged_helps_all
    else:
        closed_wos = [w for w in closed_wos_all if _wo_belongs_to_tech(w, actor_name, jobs, logged_helps_all)]
        completed_jobs = [j for j in completed_jobs_all if _job_belongs_to_tech(j, actor_name)]
        logged_helps = [hr for hr in logged_helps_all if _help_belongs_to_tech(hr, actor_name)]

    my_job_ids = {j.get("id") for j in completed_jobs if j.get("id")}
    my_ro_nums = {
        str(w.get("ro_number") or "").strip()
        for w in closed_wos
        if str(w.get("ro_number") or "").strip()
    } | {
        str(j.get("ro_number") or "").strip()
        for j in completed_jobs
        if str(j.get("ro_number") or "").strip()
    }

    if full_viewer:
        parts_scoped = parts_reqs
        rejects_scoped = reject_recs
        warranties_scoped = warranty_claims
    else:
        parts_scoped = [
            p for p in parts_reqs
            if _norm_name(p.get("requested_by_name")) == _norm_name(actor_name)
            or (p.get("job_id") and p.get("job_id") in my_job_ids)
            or (str(p.get("ro_number") or "").strip() in my_ro_nums)
        ]
        rejects_scoped = [
            r for r in reject_recs
            if _norm_name(r.get("technician_name")) == _norm_name(actor_name)
            or (r.get("job_id") and r.get("job_id") in my_job_ids)
            or (str(r.get("ro_number") or "").strip() in my_ro_nums)
        ]
        warranties_scoped = [
            c for c in warranty_claims
            if _norm_name(c.get("submitted_by_name") or c.get("technician_name")) == _norm_name(actor_name)
            or (c.get("job_id") and c.get("job_id") in my_job_ids)
            or (str(c.get("ro_number") or "").strip() in my_ro_nums)
        ]

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("CLOSED WORK ORDERS", str(len(closed_wos)), f"of {len(closed_wos_all)} closed total")
    k2.metric("COMPLETED JOBS", str(len(completed_jobs)), f"of {len(completed_jobs_all)} completed total")
    k3.metric("PARTS & REORDERS", str(len(parts_scoped)), f"{sum(1 for p in parts_scoped if p.get('is_reorder'))} from reject")
    k4.metric("REJECTS & CLAIMS", str(len(rejects_scoped) + len(warranties_scoped)), f"{len(logged_helps)} help logs · {len(warranties_scoped)} warranty")

    st.divider()

    ro_values = sorted({
        str(w.get("ro_number") or "").strip()
        for w in closed_wos
        if str(w.get("ro_number") or "").strip()
    })
    f1, f2 = st.columns([1.5, 2.5])
    sel_ro = f1.selectbox("Filter by RO #", ["All"] + ro_values, key="hist_ro_filter")
    search_q = f2.text_input(
        "Search by RO, RV / Vehicle, Customer, or Mechanic",
        placeholder="e.g. 11111, Newmar, Johnson, RV-042...",
        key="hist_search_input",
    ).strip().lower()

    wo_by_id = {w.get("id"): w for w in wos}
    wo_by_ro = {str(w.get("ro_number") or "").strip(): w for w in wos if str(w.get("ro_number") or "").strip()}

    def _matches_wo_query(wo: dict, extra_tech_label: str = "") -> bool:
        ro_str = str(wo.get("ro_number") or "").strip()
        if sel_ro != "All" and ro_str != sel_ro:
            return False
        if not search_q:
            return True
        haystack = " ".join([
            str(wo.get("ro_number") or ""),
            str(wo.get("vehicle_id") or ""),
            str(wo.get("rv_number") or ""),
            str(wo.get("year") or ""),
            str(wo.get("make") or ""),
            str(wo.get("model") or ""),
            str(wo.get("customer_name") or ""),
            str(wo.get("work_classification") or ""),
            str(wo.get("status") or ""),
            extra_tech_label,
        ]).lower()
        return search_q in haystack

    def _matches_job_query(j: dict) -> bool:
        ro_str = str(j.get("ro_number") or "").strip()
        if sel_ro != "All" and ro_str != sel_ro:
            return False
        if not search_q:
            return True
        parent_wo = wo_by_id.get(j.get("work_order_id")) or wo_by_ro.get(ro_str) or {}
        hay = " ".join([
            str(j.get("ro_number") or ""),
            str(j.get("title") or ""),
            str(j.get("assigned_to_name") or ""),
            str(j.get("completed_by_name") or ""),
            str(j.get("vehicle_label") or ""),
            str(parent_wo.get("customer_name") or ""),
            str(parent_wo.get("vehicle_id") or ""),
            str(parent_wo.get("year") or ""),
            str(parent_wo.get("make") or ""),
            str(parent_wo.get("model") or ""),
        ]).lower()
        return search_q in hay

    filtered_closed_wos = [w for w in closed_wos if _matches_wo_query(w)]
    filtered_completed_jobs = [j for j in completed_jobs if _matches_job_query(j)]

    def _render_wo_expander_card(w: dict):
        ro_num = str(w.get("ro_number") or "N/A")
        wo_id = w.get("id")
        veh_str = " ".join(str(x) for x in [w.get("year"), w.get("make"), w.get("model")] if x).strip() or "Vehicle N/A"
        veh_id_str = str(w.get("vehicle_id") or "").strip()
        veh_badge = f"{veh_str}" + (f" [ID: {veh_id_str}]" if veh_id_str else "")
        cust_str = w.get("customer_name") or "N/A"
        closed_str = str(w.get("closed_at") or w.get("updated_at") or "")[:16].replace("T", " ")

        with st.expander(f"RO #{ro_num} · {veh_badge} — {cust_str}" + (f" (Closed: {closed_str})" if closed_str else ""), expanded=False):
            w_jobs = _wo_jobs_for(w, jobs)
            if not full_viewer:
                w_jobs = [j for j in w_jobs if _job_belongs_to_tech(j, actor_name)]

            w_parts = [p for p in parts_scoped if (wo_id and p.get("work_order_id") == wo_id) or (ro_num != "N/A" and str(p.get("ro_number") or "").strip() == ro_num)]
            w_rejects = [r for r in rejects_scoped if (wo_id and r.get("work_order_id") == wo_id) or (ro_num != "N/A" and str(r.get("ro_number") or "").strip() == ro_num)]
            w_claims = [c for c in warranties_scoped if (wo_id and c.get("work_order_id") == wo_id) or (ro_num != "N/A" and str(c.get("ro_number") or "").strip() == ro_num)]
            w_helps = [h for h in logged_helps if (wo_id and h.get("work_order_id") == wo_id) or (ro_num != "N/A" and str(h.get("ro_number") or "").strip() == ro_num)]

            if w.get("reception_notes"):
                st.write(f"**Reception Notes:** {w.get('reception_notes')}")

            st.markdown("**Jobs & Time Summary**")
            if w_jobs:
                for j in sorted(w_jobs, key=lambda x: safe_int(x.get("job_number"), 1)):
                    std_m = safe_int(j.get("standard_minutes"), 0)
                    net_sec, wait_sec = _job_net_wait_seconds(j)
                    eff_txt = f" | Eff: **{calculate_efficiency(std_m, net_sec / 60.0):.1f}%**" if str(j.get("status") or "").lower() == "completed" else ""
                    st.markdown(
                        f"- **Job #{j.get('job_number', '')} · {j.get('title') or 'Untitled'}** "
                        f"(`{j.get('status', 'N/A')}`) — Tech: *{j.get('assigned_to_name') or 'N/A'}* | "
                        f"Target: `{std_m}m` · Net: `{_fmt_hm(net_sec // 60, net_sec % 60)}` · Wait: `{_fmt_hm(wait_sec // 60, wait_sec % 60)}`{eff_txt}"
                    )
                    for hs in (j.get("help_sessions") or []):
                        st.caption(
                            f"  🤝 Peer Assist: **{hs.get('helper_name')}** helped *{hs.get('requester_name') or 'tech'}* "
                            f"(`{float(hs.get('minutes') or 0):.1f}m`)"
                        )
                    chk = j.get("inspection_checklist") or {}
                    if chk.get("sections"):
                        for sec_name, sec_items in chk["sections"].items():
                            recorded_lines = []
                            for it in sec_items:
                                r_val = _format_reading(it.get("label", ""), it.get("reading", ""))
                                if it.get("done") or r_val:
                                    mark = "✅" if it.get("done") else "⬜"
                                    recorded_lines.append(f"{mark} {it.get('label', '')}" + (f" (`{r_val}`)" if r_val else ""))
                            if recorded_lines:
                                st.caption(f"  *{sec_name}:* " + " · ".join(recorded_lines))
            else:
                st.caption("No jobs recorded for this work order.")

            if w_parts or w_rejects or w_claims or w_helps:
                st.markdown("**Related Parts, Rejects, Warranty & Help**")
                for p in w_parts:
                    re_tag = " [REORDER]" if p.get("is_reorder") else ""
                    st.caption(f"📦 Part{re_tag}: **{p.get('part_name')}** ({p.get('quantity_requested')} {p.get('unit_requested')}) — `{p.get('status')}`")
                for r in w_rejects:
                    st.caption(f"🔄 Reject: **{r.get('removed_component')}** → *{r.get('replacement_component') or 'N/A'}* — `{r.get('status') or 'Registered'}` ({r.get('reason') or ''})")
                for c in w_claims:
                    c_name = c.get("claim_number") or c.get("component_name") or c.get("part_name") or c.get("title") or "Warranty Claim"
                    st.caption(f"🛡️ Warranty: **{c_name}** — `{c.get('status') or 'Submitted'}`")
                for h in w_helps:
                    h_mins = get_help_session_live_minutes(h)
                    st.caption(
                        f"🤝 Help: **{h.get('helper_technician_name') or 'N/A'}** assisted *{h.get('requester_name') or 'N/A'}* "
                        f"on Job #{h.get('job_number', '')} (`{h_mins:.1f}m` · `{h.get('status')}`)"
                    )

    tab_wos, tab_jobs, tab_records = st.tabs([
        f"📁 Closed Work Orders ({len(filtered_closed_wos)})",
        f"🛠️ Completed Jobs & Checklists ({len(filtered_completed_jobs)})",
        f"📦 Parts, Rejects, Warranty & Help ({len(parts_scoped) + len(rejects_scoped) + len(warranties_scoped) + len(logged_helps)})",
    ])

    with tab_wos:
        if full_viewer:
            known_mechs = sorted({
                " ".join(str(u.get("full_name") or "").strip().split())
                for u in users
                if str(u.get("full_name") or "").strip()
                and (
                    str(u.get("department") or "").lower() in ("technician", "details")
                    or str(u.get("role") or "").lower() == "technician"
                )
            })

            grouped_wos: dict[str, list[dict]] = {m: [] for m in known_mechs}
            unassigned_wos: list[dict] = []

            for w in closed_wos_all:
                wo_mechs = _wo_mechanics(w, jobs, known_mechs, logged_helps_all)
                if not wo_mechs:
                    if _matches_wo_query(w, extra_tech_label="unassigned"):
                        unassigned_wos.append(w)
                    continue
                for m_name in wo_mechs:
                    grouped_wos.setdefault(m_name, [])
                    if _matches_wo_query(w, extra_tech_label=m_name):
                        grouped_wos[m_name].append(w)

            active_mech_groups = [(m_name, w_list) for m_name, w_list in grouped_wos.items() if w_list]
            total_matched_wos = sum(len(w_list) for _, w_list in active_mech_groups) + len(unassigned_wos)
            st.caption(f"{total_matched_wos} closed work order entries across {len(active_mech_groups)} mechanics")

            if active_mech_groups or unassigned_wos:
                for m_name, w_list in active_mech_groups:
                    m_jobs_count = sum(
                        len([j for j in _wo_jobs_for(w, jobs) if _job_belongs_to_tech(j, m_name)])
                        for w in w_list
                    )
                    expand_by_default = bool(search_q or sel_ro != "All")
                    with st.expander(f"🛠️ {m_name} — {len(w_list)} Closed ROs · {m_jobs_count} Jobs", expanded=expand_by_default):
                        wo_summary_rows = []
                        for w in w_list:
                            w_jobs_m = [j for j in _wo_jobs_for(w, jobs) if _job_belongs_to_tech(j, m_name)] or _wo_jobs_for(w, jobs)
                            net_sec_sum = sum(_job_net_wait_seconds(j)[0] for j in w_jobs_m)
                            wait_sec_sum = sum(_job_net_wait_seconds(j)[1] for j in w_jobs_m)
                            veh_str = " ".join(str(x) for x in [w.get("year"), w.get("make"), w.get("model")] if x).strip() or "N/A"
                            wo_summary_rows.append({
                                "RO #": w.get("ro_number") or "N/A",
                                "Vehicle ID": w.get("vehicle_id") or "N/A",
                                "Vehicle": veh_str,
                                "Customer": w.get("customer_name") or "N/A",
                                "Classification": w.get("work_classification") or "",
                                "Closed At": str(w.get("closed_at") or w.get("updated_at") or "")[:16].replace("T", " "),
                                "Net Worked": _fmt_hm(net_sec_sum // 60, net_sec_sum % 60),
                                "Waiting": _fmt_hm(wait_sec_sum // 60, wait_sec_sum % 60),
                            })
                        st.dataframe(pd.DataFrame(wo_summary_rows), use_container_width=True, hide_index=True)

                        st.markdown("#### Closed Work Order Details")
                        for w in w_list:
                            _render_wo_expander_card(w)

                if unassigned_wos:
                    with st.expander(f"📋 Unassigned / Shop Only — {len(unassigned_wos)} Closed ROs", expanded=bool(search_q or sel_ro != "All")):
                        for w in unassigned_wos:
                            _render_wo_expander_card(w)
            else:
                st.info("No closed work orders match the active filters.")
        else:
            st.caption(f"{len(filtered_closed_wos)} closed work orders in your history matching current filter")
            if filtered_closed_wos:
                wo_summary_rows = []
                for w in filtered_closed_wos:
                    w_jobs_mine = [j for j in _wo_jobs_for(w, jobs) if _job_belongs_to_tech(j, actor_name)] or _wo_jobs_for(w, jobs)
                    net_sec_sum = sum(_job_net_wait_seconds(j)[0] for j in w_jobs_mine)
                    wait_sec_sum = sum(_job_net_wait_seconds(j)[1] for j in w_jobs_mine)
                    veh_str = " ".join(str(x) for x in [w.get("year"), w.get("make"), w.get("model")] if x).strip() or "N/A"
                    wo_summary_rows.append({
                        "RO #": w.get("ro_number") or "N/A",
                        "Vehicle ID": w.get("vehicle_id") or "N/A",
                        "Vehicle": veh_str,
                        "Customer": w.get("customer_name") or "N/A",
                        "Classification": w.get("work_classification") or "",
                        "Closed At": str(w.get("closed_at") or w.get("updated_at") or "")[:16].replace("T", " "),
                        "Net Worked": _fmt_hm(net_sec_sum // 60, net_sec_sum % 60),
                        "Waiting": _fmt_hm(wait_sec_sum // 60, wait_sec_sum % 60),
                    })

                st.dataframe(pd.DataFrame(wo_summary_rows), use_container_width=True, hide_index=True)

                st.markdown("#### Closed Work Order Details")
                for w in filtered_closed_wos:
                    _render_wo_expander_card(w)
            else:
                st.info("No closed work orders in your history yet.")

    with tab_jobs:
        if filtered_completed_jobs:
            comp_rows = []
            for j in filtered_completed_jobs:
                std_m = safe_int(j.get("standard_minutes"), 0)
                net_sec, wait_sec = _job_net_wait_seconds(j)
                comp_rows.append({
                    "RO #": j.get("ro_number") or "N/A",
                    "Job #": j.get("job_number", ""),
                    "Job Title": j.get("title") or "Untitled Job",
                    "Mechanic": j.get("assigned_to_name") or "N/A",
                    "Target (m)": std_m,
                    "Net": _fmt_hm(net_sec // 60, net_sec % 60),
                    "Wait": _fmt_hm(wait_sec // 60, wait_sec % 60),
                    "Efficiency (%)": round(float(calculate_efficiency(std_m, net_sec / 60.0)), 1),
                    "Completed At": str(j.get("completed_at") or j.get("updated_at") or "")[:16].replace("T", " "),
                })
            st.dataframe(pd.DataFrame(comp_rows), use_container_width=True, hide_index=True)
        else:
            st.info("No completed jobs match the active filter.")

    with tab_records:
        st.markdown("#### Parts Requests & Reorders")
        if parts_scoped:
            p_rows = [{
                "RO #": p.get("ro_number") or "N/A",
                "Part Name": p.get("part_name") or "",
                "SKU": p.get("part_number") or "",
                "Qty": p.get("quantity_requested") or 0,
                "Unit": p.get("unit_requested") or "",
                "Status": p.get("status") or "New",
                "Reorder": "Yes" if p.get("is_reorder") else "No",
                "Requested By": p.get("requested_by_name") or "",
            } for p in parts_scoped]
            st.dataframe(pd.DataFrame(p_rows), use_container_width=True, hide_index=True)
        else:
            st.caption("No parts requests found.")

        st.markdown("#### Reject & Core Returns")
        if rejects_scoped:
            r_rows = [{
                "RO #": r.get("ro_number") or "N/A",
                "Job": r.get("job_title") or r.get("job_id") or "N/A",
                "Removed Part": r.get("removed_component") or "",
                "Replacement": r.get("replacement_component") or "",
                "Reason": r.get("reason") or "",
                "Status": r.get("status") or "Registered",
                "Technician": r.get("technician_name") or "",
            } for r in rejects_scoped]
            st.dataframe(pd.DataFrame(r_rows), use_container_width=True, hide_index=True)
        else:
            st.caption("No reject records found.")

        st.markdown("#### Warranty Claims")
        if warranties_scoped:
            w_rows = [{
                "RO #": c.get("ro_number") or "N/A",
                "Job": c.get("job_title") or c.get("job_id") or "N/A",
                "Claim / Component": c.get("claim_number") or c.get("component_name") or c.get("part_name") or c.get("title") or "Warranty Claim",
                "Vendor": c.get("manufacturer") or c.get("vendor") or c.get("supplier") or "-",
                "Status": c.get("status") or "Submitted",
                "Notes": c.get("notes") or c.get("reason") or "",
            } for c in warranties_scoped]
            st.dataframe(pd.DataFrame(w_rows), use_container_width=True, hide_index=True)
        else:
            st.caption("No warranty claims found.")

        st.markdown("#### Peer Help & Assist Logs")
        if logged_helps:
            h_rows = [{
                "RO #": h.get("ro_number") or "N/A",
                "Job #": h.get("job_number", ""),
                "Job Title": h.get("job_title") or "Untitled Job",
                "Requested By": h.get("requester_name") or "N/A",
                "Helper Tech": h.get("helper_technician_name") or "N/A",
                "Assist Mins": round(get_help_session_live_minutes(h), 1),
                "Status": str(h.get("status") or "").upper(),
                "Logged At": str(h.get("completed_at") or h.get("accepted_at") or h.get("created_at") or "")[:16].replace("T", " "),
            } for h in logged_helps]
            st.dataframe(pd.DataFrame(h_rows), use_container_width=True, hide_index=True)
        else:
            st.caption("No peer help logs found.")


_render_live_history_body(current_actor_name, is_full_history_viewer)

logo_path = APP_DIR / "beaver coach logo.webp"
if logo_path.exists():
    st.sidebar.image(str(logo_path), use_container_width=True)
else:
    logo_path_alt = APP_DIR / "beaver coach logo.webp.webp"
    if logo_path_alt.exists():
        st.sidebar.image(str(logo_path_alt), use_container_width=True)
    else:
        st.sidebar.markdown("### 🔧 Beaver Coach Sales")