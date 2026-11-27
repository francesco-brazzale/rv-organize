# pages/12_Performance_Mechanic.py
from datetime import datetime
import pandas as pd
import streamlit as st
from utils import (
    APP_DIR,
    fresh_rows,
    live_polling_fragment,
    get_help_session_live_minutes,
    safe_float,
    safe_int,
    t,
    render_active_user_selector,
    enforce_page_access,
    get_available_performance_months,
    compute_mechanic_monthly_performance,
    _attendance_live_minutes,
)

st.set_page_config(
    page_title=f"{t('menu_perf_mech')} · {t('title')}",
    page_icon="📈",
    layout="wide",
)

active_user = render_active_user_selector()
enforce_page_access("performance_mechanic")
current_actor_name = (active_user or {}).get("full_name") or "Francesco Brazzale"
current_role = str((active_user or {}).get("role") or "technician").strip().lower()
is_admin_or_manager = current_role in ("admin", "administrator", "manager")

st.markdown("## 📈 Performance Mechanic — Monthly Payroll & Production")
if is_admin_or_manager:
    st.caption(
        "Complete monthly performance list by mechanic: Shop Clock-In Presence Hours vs. "
        "Completed Jobs & Peer Help Worked Hours."
    )
else:
    st.caption(
        f"Personal monthly performance for **{current_actor_name}** — Shop Clock-In Presence Hours vs. "
        "Completed Jobs & Peer Help Worked Hours."
    )


def _is_same_mechanic(candidate_name: str, target_lower: str) -> bool:
    cand = str(candidate_name or "").strip().lower()
    if not cand or not target_lower:
        return False
    return cand == target_lower or target_lower in cand


def _build_attendance_rows(all_attendance: list[dict], mech_name: str, month_ym: str) -> list[dict]:
    rows = []
    target_lower = str(mech_name or "").strip().lower()
    for rec in sorted(all_attendance, key=lambda x: str(x.get("date") or "")):
        rec_m = str(rec.get("month") or rec.get("date") or "")[:7]
        if rec_m != month_ym:
            continue
        if str(rec.get("technician_name") or "").strip().lower() != target_lower:
            continue
        mins_val = _attendance_live_minutes(rec)
        rows.append({
            "Date": rec.get("date"),
            "Status": str(rec.get("status") or "").upper(),
            "Hours in Shop": round(mins_val / 60.0, 2),
            "Minutes": int(round(mins_val)),
            "Events Count": len(rec.get("events") or []),
        })
    return rows


def _build_completed_work_rows(all_jobs: list[dict], all_help_reqs: list[dict], mech_name: str, month_ym: str) -> list[dict]:
    rows = []
    target_lower = str(mech_name or "").strip().lower()

    for j in all_jobs:
        if str(j.get("status") or "").lower() != "completed":
            continue
        comp_ts = str(j.get("completed_at") or j.get("updated_at") or j.get("created_at") or "")
        if comp_ts[:7] != month_ym:
            continue

        tech_owner = str(
            j.get("assigned_to_name")
            or j.get("completed_by_name")
            or j.get("active_technician_name")
            or ""
        ).strip().lower()
        if not _is_same_mechanic(tech_owner, target_lower):
            continue

        net_m = safe_float(j.get("net_minutes"), 0.0) + (safe_float(j.get("net_seconds"), 0.0) / 60.0)
        rows.append({
            "Type": "Completed Job",
            "RO #": j.get("ro_number") or "N/A",
            "Job #": j.get("job_number", ""),
            "Job Title": j.get("title") or "Untitled",
            "Completed Date": comp_ts[:16].replace("T", " "),
            "Worked Hours": round(net_m / 60.0, 2),
            "Worked Minutes": int(round(net_m)),
        })

    for hr in all_help_reqs:
        if str(hr.get("status") or "").lower() not in ("accepted", "completed"):
            continue
        helper = str(hr.get("helper_technician_name") or "").strip().lower()
        if helper != target_lower:
            continue
        h_ts = str(hr.get("completed_at") or hr.get("accepted_at") or hr.get("created_at") or "")
        if h_ts[:7] != month_ym:
            continue
        h_mins = get_help_session_live_minutes(hr)
        rows.append({
            "Type": f"Peer Help ({hr.get('requester_name') or 'Tech'})",
            "RO #": hr.get("ro_number") or "N/A",
            "Job #": hr.get("job_number", ""),
            "Job Title": hr.get("job_title") or "Untitled",
            "Completed Date": h_ts[:16].replace("T", " "),
            "Worked Hours": round(h_mins / 60.0, 2),
            "Worked Minutes": int(round(h_mins)),
        })

    return rows


@live_polling_fragment(run_every=5)
def _render_live_performance_body(actor_name: str, full_list_viewer: bool):
    all_users = fresh_rows("User")
    all_attendance = fresh_rows("ShopAttendance")
    all_jobs = fresh_rows("Job")
    all_help_reqs = fresh_rows("HelpRequest")

    available_months = get_available_performance_months()
    now = datetime.now()
    curr_ym = now.strftime("%Y-%m")
    prev_ym = f"{now.year - 1}-12" if now.month == 1 else f"{now.year}-{now.month - 1:02d}"

    default_month = prev_ym if (now.day <= 12 and prev_ym in available_months) else curr_ym
    default_idx = available_months.index(default_month) if default_month in available_months else 0

    f1, f2 = st.columns([1.8, 3.2])
    with f1:
        selected_month = st.selectbox(
            "Select Payroll / Reference Month (YYYY-MM)",
            available_months,
            index=default_idx,
            key="perf_mech_month_select",
        )
    with f2:
        st.info(
            f"📌 Viewing **{selected_month}** · Paid on the **10th of the following month** based on "
            f"`(Completed Jobs + Peer Help Hours) ÷ Shop Presence Hours`."
        )

    if not full_list_viewer:
        perf = compute_mechanic_monthly_performance(
            actor_name,
            selected_month,
            all_attendance,
            all_jobs,
            all_help_reqs,
        )

        k1, k2, k3, k4 = st.columns(4)
        k1.metric("📅 Days Clocked In", str(perf["days_present"]))
        k2.metric("🕒 Shop Clock-In Hours", f"{perf['shop_hours']:.2f}h")
        k3.metric("🛠️ Worked + Help Hours", f"{perf['worked_job_hours']:.2f}h", f"{perf['completed_jobs']} jobs · {perf['help_hours']:.2f}h help")
        k4.metric("⚡ Monthly Production %", f"{perf['production_pct']:.1f}%")

        st.progress(
            min(max(perf["production_pct"] / 100.0, 0.0), 1.0),
            text=f"{selected_month} Production Ratio: {perf['worked_job_hours']:.2f}h worked (incl. help) / {perf['shop_hours']:.2f}h in shop ({perf['production_pct']:.1f}%)",
        )

        st.divider()
        st.markdown(f"### 🗂️ My Monthly Log — `{selected_month}`")

        tab_att, tab_comp_jobs = st.tabs(["🕒 Daily Shop Clock-In Log", "✅ Completed Jobs & Help in Month"])

        with tab_att:
            mech_att_rows = _build_attendance_rows(all_attendance, actor_name, selected_month)
            if mech_att_rows:
                st.dataframe(pd.DataFrame(mech_att_rows), use_container_width=True, hide_index=True)
            else:
                st.info(f"No shop clock-in records for {actor_name} in {selected_month}.")

        with tab_comp_jobs:
            mech_job_rows = _build_completed_work_rows(all_jobs, all_help_reqs, actor_name, selected_month)
            if mech_job_rows:
                st.dataframe(pd.DataFrame(mech_job_rows), use_container_width=True, hide_index=True)
            else:
                st.info(f"No completed jobs or help sessions recorded for {actor_name} in {selected_month}.")
        return

    mech_names = []
    seen_lower = set()

    def _add_mech_name(raw_name: str):
        clean_name = str(raw_name or "").strip()
        key = clean_name.lower()
        if clean_name and key not in seen_lower:
            seen_lower.add(key)
            mech_names.append(clean_name)

    for u in all_users:
        dept = str(u.get("department") or "").lower()
        role = str(u.get("role") or "").lower()
        if dept in ("technician", "details") or role == "technician":
            _add_mech_name(u.get("full_name") or "")

    for rec in all_attendance:
        _add_mech_name(rec.get("technician_name") or "")

    for hr in all_help_reqs:
        _add_mech_name(hr.get("helper_technician_name") or "")

    sorted_mechs = sorted(mech_names, key=lambda x: x.lower())
    summary_rows = []
    total_shop_h = 0.0
    total_worked_h = 0.0
    per_mech_data = {}

    for mech_name in sorted_mechs:
        perf = compute_mechanic_monthly_performance(
            mech_name,
            selected_month,
            all_attendance,
            all_jobs,
            all_help_reqs,
        )
        per_mech_data[mech_name] = perf
        total_shop_h += perf["shop_hours"]
        total_worked_h += perf["worked_job_hours"]
        summary_rows.append({
            "Mechanic Name": perf["technician_name"],
            "Days Clocked In": perf["days_present"],
            "Shop Hours (Clock-In)": round(perf["shop_hours"], 2),
            "Completed Jobs": perf["completed_jobs"],
            "Help Hours": round(perf["help_hours"], 2),
            "Worked Hours (Jobs + Help)": round(perf["worked_job_hours"], 2),
            "Production %": round(perf["production_pct"], 1),
        })

    shop_avg_pct = round((total_worked_h / total_shop_h) * 100.0, 1) if total_shop_h > 0 else 0.0

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("👷 Mechanics Tracked", len(summary_rows))
    k2.metric("🕒 Total Shop Hours", f"{total_shop_h:.2f}h")
    k3.metric("🛠️ Total Worked + Help Hours", f"{total_worked_h:.2f}h")
    k4.metric("⚡ Shop Average Production %", f"{shop_avg_pct:.1f}%")

    st.divider()
    st.markdown(f"### 📋 Mechanic Performance Summary — `{selected_month}`")

    if summary_rows:
        df_perf = pd.DataFrame(summary_rows)
        max_prod_val = max(100.0, float(df_perf["Production %"].max()))
        st.dataframe(
            df_perf,
            use_container_width=True,
            hide_index=True,
            column_config={
                "Shop Hours (Clock-In)": st.column_config.NumberColumn(format="%.2f h"),
                "Help Hours": st.column_config.NumberColumn(format="%.2f h"),
                "Worked Hours (Jobs + Help)": st.column_config.NumberColumn(format="%.2f h"),
                "Production %": st.column_config.ProgressColumn(
                    "Production %",
                    format="%.1f%%",
                    min_value=0,
                    max_value=max_prod_val,
                ),
            },
        )

        csv_bytes = df_perf.to_csv(index=False).encode("utf-8")
        st.download_button(
            label=f"📥 Export {selected_month} Payroll Performance (CSV)",
            data=csv_bytes,
            file_name=f"mechanic_performance_{selected_month}.csv",
            mime="text/csv",
            key=f"dl_perf_csv_{selected_month}",
        )

        st.divider()
        st.markdown(f"### 🗂️ Individual Mechanic Breakdown (`{selected_month}`)")

        for mech_name in sorted_mechs:
            perf = per_mech_data[mech_name]
            with st.expander(
                f"🛠️ {mech_name} — {perf['production_pct']:.1f}% · "
                f"{perf['worked_job_hours']:.2f}h worked / {perf['shop_hours']:.2f}h shop · "
                f"{perf['completed_jobs']} jobs",
                expanded=False,
            ):
                m_c1, m_c2, m_c3, m_c4 = st.columns(4)
                m_c1.metric("Days Clocked In", str(perf["days_present"]))
                m_c2.metric("Shop Hours", f"{perf['shop_hours']:.2f}h")
                m_c3.metric("Worked + Help Hours", f"{perf['worked_job_hours']:.2f}h", f"+{perf['help_hours']:.2f}h help")
                m_c4.metric("Production %", f"{perf['production_pct']:.1f}%")

                tab_att, tab_comp_jobs = st.tabs(["🕒 Daily Shop Clock-In Log", "✅ Completed Jobs & Help in Month"])

                with tab_att:
                    mech_att_rows = _build_attendance_rows(all_attendance, mech_name, selected_month)
                    if mech_att_rows:
                        st.dataframe(pd.DataFrame(mech_att_rows), use_container_width=True, hide_index=True)
                    else:
                        st.info(f"No shop clock-in records for {mech_name} in {selected_month}.")

                with tab_comp_jobs:
                    mech_job_rows = _build_completed_work_rows(all_jobs, all_help_reqs, mech_name, selected_month)
                    if mech_job_rows:
                        st.dataframe(pd.DataFrame(mech_job_rows), use_container_width=True, hide_index=True)
                    else:
                        st.info(f"No completed jobs or help sessions recorded for {mech_name} in {selected_month}.")
    else:
        st.info("No mechanics found to display.")


_render_live_performance_body(current_actor_name, is_admin_or_manager)

logo_path = APP_DIR / "beaver coach logo.webp"
if logo_path.exists():
    st.sidebar.image(str(logo_path), use_container_width=True)
else:
    logo_path_alt = APP_DIR / "beaver coach logo.webp.webp"
    if logo_path_alt.exists():
        st.sidebar.image(str(logo_path_alt), use_container_width=True)
    else:
        st.sidebar.markdown("### 🔧 Beaver Coach Sales")