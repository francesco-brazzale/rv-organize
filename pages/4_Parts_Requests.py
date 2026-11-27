# pages/4_Parts_Requests.py
from datetime import datetime
from pathlib import Path
import streamlit as st
from utils import (
    APP_DIR,
    fresh_rows,
    fresh_record,
    live_polling_fragment,
    save_record,
    get_consolidated_job_timer_payload,
    safe_float,
    t,
    render_active_user_selector,
    enforce_page_access,
)

st.set_page_config(
    page_title=f"{t('menu_parts_req')} · {t('title')}",
    page_icon="📦",
    layout="wide",
)

active_user = render_active_user_selector()
enforce_page_access("parts_requests")
current_actor_name = (active_user or {}).get("full_name") or "Francesco Brazzale"

st.markdown("## Parts Requests & Supplier Orders")

status_list = ["New", "Pending", "Ordered", "Preparing", "Ready for pickup", "Delivered", "Cancelled"]


def _resolve_part_photo(raw_path: object) -> Path | None:
    p_str = str(raw_path or "").strip()
    if not p_str:
        return None
    p = Path(p_str)
    if not p.is_absolute():
        p = APP_DIR / p
    return p if p.exists() and p.is_file() else None


@live_polling_fragment(run_every=5)
def _render_parts_requests_queue(actor_name: str):
    all_reqs = fresh_rows("PartsRequest")
    reqs = [
        r for r in all_reqs
        if str(r.get("status") or "").strip().lower() not in ("delivered", "cancelled")
    ]
    parts_catalog = fresh_rows("Part")

    if not reqs:
        st.info("No active pending parts requests.")
        return

    for r in reqs:
        rid = r.get("id")
        with st.container(border=True):
            pr1, pr2, pr3 = st.columns([3, 1.5, 2.5])
            pr1.write(f"**RO #{r.get('ro_number') or 'N/A'} · {r.get('part_name') or 'Unnamed Part'}**")
            pr1.caption(
                f"Job #{r.get('job_title') or r.get('job_id') or 'N/A'} | "
                f"Requested: **{safe_float(r.get('quantity_requested'), 0.0):g} {r.get('unit_requested') or ''}** | "
                f"Req by: {r.get('requested_by_name') or 'N/A'}"
            )
            if r.get("notes"):
                pr1.write(f"💬 *{r.get('notes')}*")

            photo_path = _resolve_part_photo(r.get("part_photo"))
            if photo_path is not None:
                pr1.image(str(photo_path), width=100)

            curr_status = str(r.get("status") or "New")
            pr2.markdown(f"Status: `{curr_status.upper()}`")

            delivered_qty = safe_float(r.get("quantity_requested"), 1.0)
            delivered_unit = r.get("unit_requested") or "Each"
            part_number_input = str(r.get("part_number") or "")

            idx = next(
                (i for i, s in enumerate(status_list) if s.lower() == curr_status.strip().lower()),
                0,
            )
            new_st = pr3.selectbox("Update Status", status_list, index=idx, key=f"p_st_{rid}")

            if new_st.lower() == "delivered":
                st.markdown("---")
                st.markdown("##### 📥 Confirm Delivery / Part Details")
                dc1, dc2, dc3 = st.columns(3)
                with dc1:
                    delivered_qty = st.number_input(
                        "Quantity Delivered",
                        min_value=0.0,
                        value=safe_float(r.get("quantity_requested"), 1.0),
                        step=1.0,
                        key=f"d_qty_{rid}",
                    )
                with dc2:
                    u_list = ["Each", "Box", "Gallons", "Imperial Gallons", "Liters", "Ounces", "Meters", "Feet"]
                    u_idx = u_list.index(r.get("unit_requested")) if r.get("unit_requested") in u_list else 0
                    delivered_unit = st.selectbox("Unit of Measure", u_list, index=u_idx, key=f"d_unit_{rid}")
                with dc3:
                    part_number_input = st.text_input(
                        "Part Number / SKU",
                        value=str(r.get("part_number") or ""),
                        key=f"d_sku_{rid}",
                    )

            if pr3.button("Save Status & Confirm", key=f"save_p_{rid}", type="primary", use_container_width=True):
                now_dt = datetime.now()
                now_iso = now_dt.isoformat()
                clean_sku = str(part_number_input or "").strip()

                patch = {
                    **r,
                    "status": new_st,
                    "delivered_quantity": float(delivered_qty),
                    "delivered_unit": delivered_unit,
                    "part_number": clean_sku,
                    "updated_at": now_iso,
                }

                if new_st.lower() == "delivered":
                    patch["delivered_at"] = now_iso
                    patch["delivered_by_name"] = actor_name
                    if clean_sku and not str(r.get("part_number") or "").strip():
                        match_p = next(
                            (
                                p for p in parts_catalog
                                if str(p.get("name") or "").strip().lower() == str(r.get("part_name") or "").strip().lower()
                                and not str(p.get("part_number") or "").strip()
                            ),
                            None,
                        )
                        if match_p and match_p.get("id"):
                            save_record(
                                "Part",
                                {**match_p, "part_number": clean_sku, "updated_at": now_iso},
                                rid=match_p["id"],
                                actor=actor_name,
                            )

                save_record("PartsRequest", patch, rid=rid, actor=actor_name)

                job_id = r.get("job_id")
                target_job = fresh_record("Job", job_id) if job_id else None
                if job_id and new_st.lower() in ("ready for pickup", "delivered", "cancelled"):
                    other_open_reqs = [
                        other
                        for other in fresh_rows("PartsRequest")
                        if other.get("job_id") == job_id
                        and other.get("id") != rid
                        and str(other.get("status") or "").strip().lower() not in ("ready for pickup", "delivered", "cancelled")
                    ]
                    if not other_open_reqs and target_job and str(target_job.get("status") or "").lower() == "waiting_parts":
                        timer_payload = get_consolidated_job_timer_payload(target_job)
                        save_record(
                            "Job",
                            {
                                **target_job,
                                **timer_payload,
                                "status": "paused",
                                "waiting_since": None,
                                "updated_at": now_iso,
                            },
                            rid=job_id,
                            actor=actor_name,
                        )

                req_tech = (
                    str(r.get("requested_by_name") or "").strip()
                    or str((target_job or {}).get("assigned_to_name") or "").strip()
                )
                ro_num_val = r.get("ro_number") or "N/A"
                part_nm = r.get("part_name") or "Part"
                current_time_str = now_dt.strftime("%H:%M")

                save_record(
                    "Notification",
                    {
                        "title": f"📦 RO #{ro_num_val} · {part_nm} ➔ {new_st}",
                        "body": f"Parts status for '{part_nm}' updated to **{new_st}** at {current_time_str}.",
                        "source": "parts",
                        "target_technician": req_tech,
                        "requested_by_name": req_tech or actor_name,
                        "read": False,
                        "read_dash": False,
                        "read_mech": False,
                    },
                    actor=actor_name,
                )

                st.success("Status updated successfully and notification sent!")
                st.rerun()


_render_parts_requests_queue(current_actor_name)

logo_path = APP_DIR / "beaver coach logo.webp"
if logo_path.exists():
    st.sidebar.image(str(logo_path), use_container_width=True)
else:
    logo_path_alt = APP_DIR / "beaver coach logo.webp.webp"
    if logo_path_alt.exists():
        st.sidebar.image(str(logo_path_alt), use_container_width=True)
    else:
        st.sidebar.markdown("### 🔧 Beaver Coach Sales")