# pages/6_Reject_Returns.py
from datetime import datetime
from pathlib import Path
import streamlit as st
from utils import (
    APP_DIR,
    fresh_rows,
    fresh_record,
    live_polling_fragment,
    save_record,
    calculate_live_times,
    consolidate_job_timers,
    safe_int,
    t,
    render_active_user_selector,
    enforce_page_access,
)

st.set_page_config(
    page_title=f"{t('menu_reject')} · {t('title')}",
    page_icon="🔄",
    layout="wide",
)

active_user = render_active_user_selector()
enforce_page_access("reject_returns")
current_actor_name = (active_user or {}).get("full_name") or "Francesco Brazzale"

WAITING_STATUSES = ("waiting_parts", "waiting_warranty", "waiting_approval")

st.markdown("## Reject & Core Returns")
st.caption("Manage defective parts, DOA replacements, core returns, and linked reorders")


def _consolidate_job_timers(job: dict) -> tuple[int, int, int, int]:
    """Consolidates elapsed production and waiting minutes/seconds into stored totals."""
    return consolidate_job_timers(job)


def _resolve_photo_path(raw_path: object) -> Path | None:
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


@live_polling_fragment(run_every=1)
def _render_reject_job_live_timers(job_id: str, fallback_job: dict):
    live_job = fresh_record("Job", job_id) or fallback_job
    j_status = str(live_job.get("status") or "not_started").lower()
    net_m, wait_m, extra_s = calculate_live_times(live_job)
    net_s_disp = extra_s if j_status == "in_progress" else safe_int(live_job.get("net_seconds"), 0)
    wait_s_disp = extra_s if j_status in WAITING_STATUSES else safe_int(live_job.get("waiting_seconds"), 0)

    net_txt = f"`{net_m}m {net_s_disp:02d}s`" if (j_status == "in_progress" or net_s_disp > 0) else f"`{net_m}m`"
    wait_txt = f"`{wait_m}m {wait_s_disp:02d}s`" if (j_status in WAITING_STATUSES or wait_s_disp > 0) else f"`{wait_m}m`"
    st.caption(f"Job Status: `{j_status}`")
    st.caption(f"Net: {net_txt} | Wait: {wait_txt}")


status_options = ["Registered", "Reorder Requested", "Sent Back to Vendor", "Credited / Closed"]
unit_options = ["Each", "Box", "Gallons", "Imperial Gallons", "Liters", "Ounces", "Meters", "Feet"]

default_show_closed = bool(st.session_state.get("default_show_closed_returns", False))
show_closed = st.checkbox(
    "Show closed / credited returns",
    value=default_show_closed,
    key="reject_show_closed_chk",
)


@live_polling_fragment(run_every=5)
def _render_reject_returns_list(include_closed: bool, actor_name: str):
    all_rejects = fresh_rows("RejectRecord")
    all_parts_reqs = fresh_rows("PartsRequest")
    parts_by_id = {pr.get("id"): pr for pr in all_parts_reqs if pr.get("id") is not None}

    rejects = [
        r for r in all_rejects
        if include_closed or str(r.get("status") or "Registered").strip().lower() != "credited / closed"
    ]

    if not rejects:
        st.info("No reject or core return records found.")
        return

    for r in rejects:
        rid = r.get("id")
        with st.container(border=True):
            c1, c2, c3 = st.columns([3, 1.6, 2.4])

            linked_pr = parts_by_id.get(r.get("linked_part_request_id"))
            default_part_name = (
                str(r.get("replacement_component") or "").strip()
                or str(r.get("removed_component") or "").strip()
                or (str((linked_pr or {}).get("part_name") or "").strip())
            )

            with c1:
                st.markdown(f"**RO #{r.get('ro_number') or 'N/A'} · Job: {r.get('job_title') or r.get('job_id') or 'N/A'}**")
                st.write(f"🔴 **Removed / Defective Part:** {r.get('removed_component') or 'N/A'}")
                st.write(f"🟢 **Replacement / New Part:** {r.get('replacement_component') or 'N/A'}")
                if linked_pr:
                    st.caption(
                        f"🔗 Linked Parts Request: **{linked_pr.get('part_name')}** "
                        f"({linked_pr.get('quantity_requested')} {linked_pr.get('unit_requested')} · "
                        f"Status: `{str(linked_pr.get('status') or '').upper()}`)"
                    )
                if r.get("reorder_part_request_id"):
                    re_pr = parts_by_id.get(r.get("reorder_part_request_id"))
                    re_status = str((re_pr or {}).get("status") or "New").upper()
                    st.success(f"🔁 Reorder created (`{re_status}`) · Part Request ID: `{r.get('reorder_part_request_id')}`")

                st.write(f"❓ **Reason / Defect:** {r.get('reason') or 'N/A'}")
                if r.get("notes"):
                    st.write(f"📝 **Notes:** {r.get('notes')}")

                created_disp = str(r.get("created_at") or "")[:16].replace("T", " ")
                st.caption(f"Logged by: {r.get('technician_name') or 'N/A'}" + (f" on {created_disp}" if created_disp else ""))

                photo_file = _resolve_photo_path(r.get("photo"))
                if photo_file is not None:
                    st.image(str(photo_file), width=150)

            curr_status = str(r.get("status") or "Registered")
            target_job = fresh_record("Job", r.get("job_id")) if r.get("job_id") else None
            with c2:
                st.markdown(f"Status: `{curr_status.upper()}`")
                if target_job and r.get("job_id"):
                    _render_reject_job_live_timers(r["job_id"], target_job)

            with c3:
                st_idx = next(
                    (i for i, s in enumerate(status_options) if s.lower() == curr_status.strip().lower()),
                    0,
                )
                new_st = st.selectbox("Update Return Status", status_options, index=st_idx, key=f"rej_st_{rid}")

                already_reordered = bool(r.get("reorder_part_request_id"))
                trigger_reorder = st.checkbox(
                    "Reorder replacement part in Parts Requests",
                    value=False,
                    disabled=already_reordered,
                    key=f"rej_reorder_{rid}",
                )

                reorder_part_name = default_part_name
                reorder_qty = float((linked_pr or {}).get("quantity_requested") or 1.0)
                reorder_unit = (linked_pr or {}).get("unit_requested") or "Each"
                pause_job_without_wait = False

                if trigger_reorder and not already_reordered:
                    reorder_part_name = st.text_input(
                        "Part Name to Reorder *",
                        value=default_part_name,
                        key=f"rej_pname_{rid}",
                    )
                    rc1, rc2 = st.columns(2)
                    with rc1:
                        reorder_qty = st.number_input(
                            "Reorder Qty",
                            min_value=0.1,
                            value=float((linked_pr or {}).get("quantity_requested") or 1.0),
                            step=1.0,
                            key=f"rej_qty_{rid}",
                        )
                    with rc2:
                        u_idx = unit_options.index(reorder_unit) if reorder_unit in unit_options else 0
                        reorder_unit = st.selectbox("Unit", unit_options, index=u_idx, key=f"rej_unit_{rid}")
                elif not already_reordered:
                    pause_job_without_wait = st.checkbox(
                        "Consolidate active timer & pause job (no part wait)",
                        value=False,
                        key=f"rej_pause_{rid}",
                    )

                if st.button("Save Return & Sync", key=f"save_rej_{rid}", type="primary", use_container_width=True):
                    fresh_job = fresh_record("Job", r.get("job_id")) if r.get("job_id") else None
                    now_iso = datetime.now().isoformat()

                    effective_rej_status = (
                        "Reorder Requested"
                        if (trigger_reorder and not already_reordered and new_st == "Registered")
                        else new_st
                    )
                    patch_rej = {
                        **r,
                        "status": effective_rej_status,
                        "updated_at": now_iso,
                    }

                    if trigger_reorder and not already_reordered:
                        clean_part_name = str(reorder_part_name or "").strip()
                        if not clean_part_name:
                            st.error("Please enter a Part Name to reorder.")
                            st.stop()

                        req_tech = (
                            str(r.get("technician_name") or "").strip()
                            or str((linked_pr or {}).get("requested_by_name") or "").strip()
                            or str((fresh_job or {}).get("assigned_to_name") or "").strip()
                        )
                        saved_pr = save_record(
                            "PartsRequest",
                            {
                                "work_order_id": r.get("work_order_id"),
                                "ro_number": r.get("ro_number"),
                                "job_id": r.get("job_id"),
                                "job_title": r.get("job_title"),
                                "part_name": clean_part_name,
                                "quantity_requested": float(reorder_qty),
                                "unit_requested": reorder_unit,
                                "repair_time_needed_hours": 0.0,
                                "notes": f"REORDER FROM REJECT ({r.get('reason') or 'Defective part'}): {r.get('notes') or ''}".strip(),
                                "part_photo": r.get("photo"),
                                "status": "New",
                                "requested_by_name": req_tech or actor_name,
                                "inventory_applied": False,
                                "is_reorder": True,
                                "reject_id": rid,
                                "linked_part_request_id": r.get("linked_part_request_id"),
                                "created_at": now_iso,
                            },
                            actor=actor_name,
                        )
                        patch_rej["reorder_part_request_id"] = _extract_saved_id(saved_pr)

                        if fresh_job and str(fresh_job.get("status") or "").lower() != "completed":
                            net_acc, net_s_acc, wait_acc, wait_s_acc = _consolidate_job_timers(fresh_job)
                            was_already_waiting = str(fresh_job.get("status") or "").lower() in WAITING_STATUSES
                            save_record(
                                "Job",
                                {
                                    **fresh_job,
                                    "status": "waiting_parts",
                                    "net_minutes": net_acc,
                                    "net_seconds": net_s_acc,
                                    "waiting_minutes": wait_acc,
                                    "waiting_seconds": wait_s_acc,
                                    "active_since": None,
                                    "waiting_since": (fresh_job.get("waiting_since") if was_already_waiting else now_iso),
                                    "updated_at": now_iso,
                                },
                                rid=fresh_job["id"],
                                actor=actor_name,
                            )

                        save_record(
                            "Notification",
                            {
                                "title": f"🔁 RO #{r.get('ro_number') or 'N/A'} · Reorder from Reject ({clean_part_name})",
                                "body": f"Replacement reorder ({float(reorder_qty):g} {reorder_unit}) created from Reject record and queued in Parts Requests.",
                                "source": "reject",
                                "target_technician": req_tech,
                                "requested_by_name": req_tech or actor_name,
                                "read": False,
                                "read_dash": False,
                                "read_mech": False,
                            },
                            actor=actor_name,
                        )

                    elif pause_job_without_wait and fresh_job and str(fresh_job.get("status") or "").lower() != "completed":
                        net_acc, net_s_acc, wait_acc, wait_s_acc = _consolidate_job_timers(fresh_job)
                        save_record(
                            "Job",
                            {
                                **fresh_job,
                                "status": "paused",
                                "net_minutes": net_acc,
                                "net_seconds": net_s_acc,
                                "waiting_minutes": wait_acc,
                                "waiting_seconds": wait_s_acc,
                                "active_since": None,
                                "waiting_since": None,
                                "updated_at": now_iso,
                            },
                            rid=fresh_job["id"],
                            actor=actor_name,
                        )

                    save_record("RejectRecord", patch_rej, rid=rid, actor=actor_name)
                    st.success("Reject record updated and synchronized!")
                    st.rerun()


_render_reject_returns_list(show_closed, current_actor_name)

logo_path = APP_DIR / "beaver coach logo.webp"
if logo_path.exists():
    st.sidebar.image(str(logo_path), use_container_width=True)
else:
    logo_path_alt = APP_DIR / "beaver coach logo.webp.webp"
    if logo_path_alt.exists():
        st.sidebar.image(str(logo_path_alt), use_container_width=True)
    else:
        st.sidebar.markdown("### 🔧 Beaver Coach Sales")