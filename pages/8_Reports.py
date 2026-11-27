# pages/8_Reports.py
from pathlib import Path
import pandas as pd
import streamlit as st
from utils import (
    APP_DIR,
    fresh_rows,
    live_polling_fragment,
    calculate_live_times,
    calculate_efficiency,
    safe_int,
    t,
    render_active_user_selector,
    enforce_page_access,
)

st.set_page_config(
    page_title=f"{t('menu_reports')} · {t('title')}",
    page_icon="📊",
    layout="wide",
)

active_user = render_active_user_selector()
enforce_page_access("reports")
current_actor_name = (active_user or {}).get("full_name") or "Francesco Brazzale"
WAITING_STATUSES = ("waiting_parts", "waiting_warranty", "waiting_approval")

st.markdown("## Reports & Statistics")
st.caption("Labor efficiency, waiting time analysis, parts reorders, and reject returns")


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


def _effective_job_metrics(job: dict) -> tuple[int, int, int, int]:
    """
    Returns (net_minutes, net_seconds, waiting_minutes, waiting_seconds)
    including any currently open active_since or waiting_since interval up to now.
    """
    j_status = str(job.get("status") or "not_started").lower()
    net_m, wait_m, extra_s = calculate_live_times(job)
    saved_net_s = safe_int(job.get("net_seconds"), 0)
    saved_wait_s = safe_int(job.get("waiting_seconds"), 0)

    net_s = extra_s if j_status == "in_progress" else saved_net_s
    wait_s = extra_s if j_status in WAITING_STATUSES else saved_wait_s
    return net_m, net_s, wait_m, wait_s


def _norm_name(val: object) -> str:
    return " ".join(str(val or "").strip().lower().split())


def _can_view_all_reports_records(user: dict) -> bool:
    role = _norm_name((user or {}).get("role"))
    dept = _norm_name((user or {}).get("department"))
    privileged = {"admin", "administrator", "dashboard", "manager", "management"}
    return role in privileged or dept in privileged


def _job_belongs_to_user(job: dict, user_name: str) -> bool:
    target = _norm_name(user_name)
    if not target:
        return False
    for field in (
        job.get("assigned_to_name"),
        job.get("active_technician_name"),
        job.get("completed_by_name"),
        job.get("technician_name"),
    ):
        nf = _norm_name(field)
        if nf and (nf == target or target in nf):
            return True
    return False


def _matches_overview_search(record: dict, query: str, extra_fields: list[object] | None = None) -> bool:
    q = _norm_name(query)
    if not q:
        return True
    candidates = [
        record.get("id"),
        record.get("work_order_id"),
        record.get("job_id"),
        record.get("ro_number"),
        record.get("part_name"),
        record.get("part_number"),
        record.get("component"),
        record.get("component_name"),
        record.get("claim_number"),
        record.get("removed_component"),
        record.get("replacement_component"),
        record.get("job_title"),
        record.get("title"),
        record.get("summary"),
        record.get("requested_by_name"),
        record.get("submitted_by_name"),
        record.get("technician_name"),
        record.get("assigned_to_name"),
        record.get("created_by"),
        record.get("manufacturer"),
        record.get("vendor"),
        record.get("supplier"),
        record.get("reason"),
        record.get("notes"),
        record.get("description"),
    ]
    if extra_fields:
        candidates.extend(extra_fields)
    haystack = " ".join(str(val or "") for val in candidates).lower()
    return q in haystack


@live_polling_fragment(run_every=5)
def _render_live_reports_body(user_obj: dict, actor_name: str):
    wos = fresh_rows("WorkOrder")
    jobs = fresh_rows("Job")
    parts_reqs = fresh_rows("PartsRequest")
    reject_recs = fresh_rows("RejectRecord")
    warranty_claims = fresh_rows("WarrantyClaim")
    work_approvals = fresh_rows("WorkApprovalRequest")
    users = [u for u in fresh_rows("User") if u.get("department") in ("technician", "details")] or [
        {"full_name": actor_name}
    ]

    can_view_all = _can_view_all_reports_records(user_obj)
    actor_norm = _norm_name(actor_name)
    user_job_ids = {j.get("id") for j in jobs if j.get("id") and _job_belongs_to_user(j, actor_name)}

    if can_view_all:
        visible_parts_reqs = parts_reqs
        visible_reject_recs = reject_recs
        visible_warranty_claims = warranty_claims
        visible_work_approvals = work_approvals
    else:
        visible_parts_reqs = [
            p for p in parts_reqs
            if _norm_name(p.get("requested_by_name")) == actor_norm
            or (p.get("job_id") and p.get("job_id") in user_job_ids)
        ]
        visible_reject_recs = [
            r for r in reject_recs
            if _norm_name(r.get("technician_name")) == actor_norm
            or _norm_name(r.get("requested_by_name")) == actor_norm
            or (r.get("job_id") and r.get("job_id") in user_job_ids)
        ]
        visible_warranty_claims = [
            c for c in warranty_claims
            if _norm_name(c.get("requested_by_name")) == actor_norm
            or _norm_name(c.get("submitted_by_name")) == actor_norm
            or _norm_name(c.get("technician_name")) == actor_norm
            or (c.get("job_id") and c.get("job_id") in user_job_ids)
        ]
        visible_work_approvals = [
            wa for wa in work_approvals
            if _norm_name(wa.get("requested_by_name") or wa.get("technician_name")) == actor_norm
            or (wa.get("job_id") and wa.get("job_id") in user_job_ids)
        ]

    open_wos = sum(1 for w in wos if str(w.get("status") or "").lower() != "completed")
    closed_wos = len(wos) - open_wos
    completed_jobs = sum(1 for j in jobs if str(j.get("status") or "").lower() == "completed")

    total_net_sec = 0
    total_wait_sec = 0
    job_metrics_map = {}

    for j in jobs:
        n_m, n_s, w_m, w_s = _effective_job_metrics(j)
        job_metrics_map[j.get("id")] = (n_m, n_s, w_m, w_s)
        total_net_sec += n_m * 60 + n_s
        total_wait_sec += w_m * 60 + w_s

    total_net_mins = total_net_sec // 60
    total_net_rem_s = total_net_sec % 60
    total_wait_mins = total_wait_sec // 60
    total_wait_rem_s = total_wait_sec % 60

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("OPEN WORK ORDERS", str(open_wos), f"{closed_wos} closed / {len(wos)} total")
    k2.metric("JOBS COMPLETED", str(completed_jobs), f"of {len(jobs)} total jobs")
    k3.metric("NET WORKED TIME", _fmt_hm(total_net_mins, total_net_rem_s), "active production time")
    k4.metric("WAITING TIME", _fmt_hm(total_wait_mins, total_wait_rem_s), "parts / warranty / approval")

    open_parts = sum(
        1 for p in visible_parts_reqs
        if str(p.get("status") or "new").lower() not in ("delivered", "approved", "completed", "cancelled")
    )
    reorder_count = sum(1 for p in visible_parts_reqs if bool(p.get("is_reorder")))
    open_rejects = sum(
        1 for r in visible_reject_recs
        if str(r.get("status") or "registered").lower() != "credited / closed"
    )
    open_warranties = sum(
        1 for c in visible_warranty_claims
        if str(c.get("status") or "submitted").lower() not in ("approved", "completed", "closed", "rejected")
    )
    pending_approvals = sum(
        1 for wa in visible_work_approvals
        if str(wa.get("status") or "").lower() == "pending_approval"
    )

    s1, s2, s3, s4, s5 = st.columns(5)
    s1.metric("OPEN PARTS REQUESTS", str(open_parts))
    s2.metric("REORDERS FROM REJECT", str(reorder_count))
    s3.metric("OPEN REJECT / RETURNS", str(open_rejects), f"{len(visible_reject_recs)} total logged")
    s4.metric("OPEN WARRANTY CLAIMS", str(open_warranties))
    s5.metric("PENDING APPROVALS", str(pending_approvals))

    st.divider()

    st.markdown("### Efficiency by Mechanic (%)")
    st.caption("Calculated on completed jobs using Standard Target vs. Net Worked Time")

    tech_rows = []
    for u in users:
        t_name = str(u.get("full_name") or "").strip()
        if not t_name:
            continue

        t_jobs = [
            j for j in jobs
            if t_name.lower() in str(j.get("assigned_to_name") or "").lower()
            or t_name.lower() in str(j.get("active_technician_name") or "").lower()
        ]
        comp_jobs = [j for j in t_jobs if str(j.get("status") or "").lower() == "completed"]

        std_comp_mins = sum(safe_int(j.get("standard_minutes"), 0) for j in comp_jobs)
        net_comp_sec = sum(
            job_metrics_map.get(j.get("id"), (0, 0, 0, 0))[0] * 60 + job_metrics_map.get(j.get("id"), (0, 0, 0, 0))[1]
            for j in comp_jobs
        )
        net_all_sec = sum(
            job_metrics_map.get(j.get("id"), (0, 0, 0, 0))[0] * 60 + job_metrics_map.get(j.get("id"), (0, 0, 0, 0))[1]
            for j in t_jobs
        )
        wait_all_sec = sum(
            job_metrics_map.get(j.get("id"), (0, 0, 0, 0))[2] * 60 + job_metrics_map.get(j.get("id"), (0, 0, 0, 0))[3]
            for j in t_jobs
        )

        net_comp_eff_mins = net_comp_sec / 60.0
        eff = calculate_efficiency(std_comp_mins, net_comp_eff_mins)
        waiting_jobs_count = sum(1 for j in t_jobs if str(j.get("status") or "").lower() in WAITING_STATUSES)
        active_jobs_count = sum(1 for j in t_jobs if str(j.get("status") or "").lower() == "in_progress")

        status_flags = []
        if active_jobs_count > 0:
            status_flags.append(f"{active_jobs_count} active")
        if waiting_jobs_count > 0:
            status_flags.append(f"{waiting_jobs_count} waiting (timer frozen)")
        flag_txt = f" — *({', '.join(status_flags)})*" if status_flags else ""

        with st.container(border=True):
            m_top1, m_top2 = st.columns([3, 1])
            m_top1.markdown(f"**{t_name}**{flag_txt}")
            m_top2.markdown(f"**Efficiency: `{eff:.1f}%`**")
            st.progress(min(max(float(eff) / 140.0, 0.0), 1.0))
            st.caption(
                f"Completed Jobs: **{len(comp_jobs)}/{len(t_jobs)}** | "
                f"Completed Target: **{_fmt_hm(std_comp_mins)}** | "
                f"Completed Net: **{_fmt_hm(net_comp_sec // 60, net_comp_sec % 60)}** | "
                f"Total Net (all jobs): **{_fmt_hm(net_all_sec // 60, net_all_sec % 60)}** | "
                f"Total Waiting: **{_fmt_hm(wait_all_sec // 60, wait_all_sec % 60)}**"
            )

        tech_rows.append({
            "Mechanic": t_name,
            "Assigned Jobs": len(t_jobs),
            "Completed Jobs": len(comp_jobs),
            "Waiting Jobs": waiting_jobs_count,
            "Completed Target (m)": std_comp_mins,
            "Completed Net (m)": round(net_comp_sec / 60.0, 2),
            "Total Net (m)": round(net_all_sec / 60.0, 2),
            "Total Waiting (m)": round(wait_all_sec / 60.0, 2),
            "Efficiency (%)": round(float(eff), 1),
        })

    if tech_rows:
        with st.expander("📄 Mechanic Performance Summary Table", expanded=False):
            st.dataframe(pd.DataFrame(tech_rows), use_container_width=True, hide_index=True)

    st.divider()

    st.markdown("### Job Time & Status Breakdown")

    wo_map = {w.get("id"): w for w in wos}
    ro_choices = ["All"] + sorted({
        str(j.get("ro_number") or wo_map.get(j.get("work_order_id"), {}).get("ro_number") or "").strip()
        for j in jobs
        if str(j.get("ro_number") or wo_map.get(j.get("work_order_id"), {}).get("ro_number") or "").strip()
    })
    tech_choices = ["All"] + [str(u.get("full_name")) for u in users if u.get("full_name")]
    status_choices = ["All", "not_started", "in_progress", "paused", "waiting_parts", "waiting_warranty", "waiting_approval", "completed"]

    fc1, fc2, fc3 = st.columns(3)
    sel_ro = fc1.selectbox("Filter by RO", ro_choices, key="rep_ro_filter")
    sel_tech = fc2.selectbox("Filter by Mechanic", tech_choices, key="rep_tech_filter")
    sel_status = fc3.selectbox("Filter by Job Status", status_choices, key="rep_status_filter")

    job_detail_rows = []
    for j in jobs:
        parent_wo = wo_map.get(j.get("work_order_id"), {})
        ro_val = str(j.get("ro_number") or parent_wo.get("ro_number") or "N/A")
        tech_val = str(j.get("assigned_to_name") or "Unassigned")
        st_val = str(j.get("status") or "not_started")

        if sel_ro != "All" and ro_val != sel_ro:
            continue
        if sel_tech != "All" and tech_val != sel_tech:
            continue
        if sel_status != "All" and st_val.lower() != sel_status.lower():
            continue

        std_m = safe_int(j.get("standard_minutes"), 0)
        n_m, n_s, w_m, w_s = job_metrics_map.get(j.get("id"), (0, 0, 0, 0))
        net_eff_m = (n_m * 60 + n_s) / 60.0
        job_eff = round(float(calculate_efficiency(std_m, net_eff_m)), 1) if st_val.lower() == "completed" else None

        job_detail_rows.append({
            "RO #": ro_val,
            "Job #": j.get("job_number", ""),
            "Job Title": j.get("title") or "Untitled Job",
            "Mechanic": tech_val,
            "Category": j.get("category") or "",
            "Status": st_val,
            "Target (m)": std_m,
            "Net Worked": _fmt_hm(n_m, n_s),
            "Waiting": _fmt_hm(w_m, w_s),
            "Efficiency (%)": job_eff,
        })

    if job_detail_rows:
        st.dataframe(pd.DataFrame(job_detail_rows), use_container_width=True, hide_index=True)
    else:
        st.info("No jobs match the selected filters.")

    st.divider()

    st.markdown("### Parts Requests, Reorders, Reject Returns & Warranty Overview")
    if can_view_all:
        st.caption("Showing full shop history (Admin / Dashboard / Management view)")
    else:
        st.caption(f"Showing personal request & return history for **{actor_name}**")

    overview_query = st.text_input(
        "Quick Search (Name, ID, or RO #)",
        placeholder="Search by part/claim name, record/job ID, RO #, or mechanic name...",
        key="rep_overview_search",
    )

    parts_by_id = {p.get("id"): p for p in parts_reqs}
    filtered_parts_reqs = [
        pr for pr in visible_parts_reqs
        if _matches_overview_search(pr, overview_query)
    ]
    filtered_reject_recs = [
        rr for rr in visible_reject_recs
        if _matches_overview_search(
            rr,
            overview_query,
            extra_fields=[
                rr.get("linked_part_request_id"),
                rr.get("reorder_part_request_id"),
                (parts_by_id.get(rr.get("linked_part_request_id")) or {}).get("part_name"),
                (parts_by_id.get(rr.get("reorder_part_request_id")) or {}).get("part_name"),
            ],
        )
    ]
    filtered_warranty_claims = [
        wc for wc in visible_warranty_claims
        if _matches_overview_search(wc, overview_query)
    ]

    tab_parts, tab_rejects, tab_warranty = st.tabs([
        f"📦 Parts & Reorders ({len(filtered_parts_reqs)})",
        f"🔄 Reject & Core Returns ({len(filtered_reject_recs)})",
        f"🛡️ Warranty Claims ({len(filtered_warranty_claims)})",
    ])

    with tab_parts:
        if filtered_parts_reqs:
            parts_table = []
            for pr in filtered_parts_reqs:
                parts_table.append({
                    "ID": pr.get("id") or "",
                    "RO #": pr.get("ro_number") or "N/A",
                    "Part Name": pr.get("part_name") or "",
                    "Part # / SKU": pr.get("part_number") or "",
                    "Qty": pr.get("quantity_requested") or 0,
                    "Unit": pr.get("unit_requested") or "",
                    "Status": pr.get("status") or "New",
                    "Reorder?": "Yes (Reject)" if pr.get("is_reorder") else "No",
                    "Requested By": pr.get("requested_by_name") or "",
                    "Notes": pr.get("notes") or "",
                })
            st.dataframe(pd.DataFrame(parts_table), use_container_width=True, hide_index=True)
        else:
            st.info("No matching parts requests found.")

    with tab_rejects:
        if filtered_reject_recs:
            reject_table = []
            for rr in filtered_reject_recs:
                linked_pr = parts_by_id.get(rr.get("linked_part_request_id"))
                reorder_pr = parts_by_id.get(rr.get("reorder_part_request_id"))
                reject_table.append({
                    "ID": rr.get("id") or "",
                    "RO #": rr.get("ro_number") or "N/A",
                    "Job": rr.get("job_title") or rr.get("job_id") or "N/A",
                    "Removed / Defective": rr.get("removed_component") or "",
                    "Replacement / New": rr.get("replacement_component") or "",
                    "Reason": rr.get("reason") or "",
                    "Return Status": rr.get("status") or "Registered",
                    "Original Request": (linked_pr or {}).get("part_name") or ("Yes" if rr.get("linked_part_request_id") else "-"),
                    "Reorder Status": (reorder_pr or {}).get("status") or ("Created" if rr.get("reorder_part_request_id") else "-"),
                    "Logged By": rr.get("technician_name") or rr.get("requested_by_name") or "",
                })
            st.dataframe(pd.DataFrame(reject_table), use_container_width=True, hide_index=True)
        else:
            st.info("No matching reject or core return records found.")

    with tab_warranty:
        if filtered_warranty_claims:
            warranty_table = []
            for wc in filtered_warranty_claims:
                claim_title = (
                    wc.get("claim_number")
                    or wc.get("title")
                    or wc.get("component_name")
                    or wc.get("part_name")
                    or wc.get("summary")
                    or "Warranty Claim"
                )
                vendor_val = (
                    wc.get("manufacturer")
                    or wc.get("vendor")
                    or wc.get("supplier")
                    or "-"
                )
                status_val = wc.get("status") or "Submitted"
                notes_val = wc.get("notes") or wc.get("reason") or wc.get("description") or ""
                warranty_table.append({
                    "ID": wc.get("id") or "",
                    "RO #": wc.get("ro_number") or "N/A",
                    "Job": wc.get("job_title") or wc.get("job_id") or "N/A",
                    "Claim / Component": claim_title,
                    "Manufacturer / Vendor": vendor_val,
                    "Status": status_val,
                    "Submitted By": wc.get("submitted_by_name") or wc.get("technician_name") or wc.get("requested_by_name") or wc.get("created_by") or "",
                    "Notes": notes_val,
                })
            st.dataframe(pd.DataFrame(warranty_table), use_container_width=True, hide_index=True)
        else:
            st.info("No matching warranty claims found.")


_render_live_reports_body(active_user, current_actor_name)

logo_path = APP_DIR / "beaver coach logo.webp"
if logo_path.exists():
    st.sidebar.image(str(logo_path), use_container_width=True)
else:
    logo_path_alt = APP_DIR / "beaver coach logo.webp.webp"
    if logo_path_alt.exists():
        st.sidebar.image(str(logo_path_alt), use_container_width=True)
    else:
        st.sidebar.markdown("### 🔧 Beaver Coach Sales")