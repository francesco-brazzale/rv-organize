# pages/5_Warranty_Claims.py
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
    safe_int,
    t,
    render_active_user_selector,
    enforce_page_access,
)

st.set_page_config(
    page_title=f"{t('menu_warranty')} · {t('title')}",
    page_icon="🛡️",
    layout="wide",
)

active_user = render_active_user_selector()
enforce_page_access("warranty_claims")
current_actor_name = (active_user or {}).get("full_name") or "Francesco Brazzale"

st.markdown("## Warranty Claims Department")


def _resolve_doc_path(raw_uri: object) -> Path | None:
    p_str = str(raw_uri or "").strip()
    if not p_str:
        return None
    p = Path(p_str)
    if not p.is_absolute():
        p = APP_DIR / p
    return p if p.exists() and p.is_file() else None


@live_polling_fragment(run_every=5)
def _render_warranty_claims_queue(actor_name: str):
    all_claims = fresh_rows("WarrantyClaim")
    claims = [
        c for c in all_claims
        if str(c.get("status") or "").strip().lower() in ("submitted", "in_review")
    ]

    if not claims:
        st.info("No warranty claims pending review.")
        return

    for c in claims:
        cid = c.get("id")
        with st.container(border=True):
            st.markdown(f"**RO #{c.get('ro_number') or 'N/A'} · Component: {c.get('component') or 'N/A'}**")
            st.write(f"❓ **Reason:** {c.get('problem_description') or 'N/A'}")
            st.write(f"🛠 **Work Needed:** {c.get('work_needed') or 'N/A'}")
            req_hours_val = safe_float(c.get("requested_hours"), 0.0)
            st.caption(
                f"Hours Requested by Technician: **{req_hours_val:g} Hours** | "
                f"Requested by: {c.get('requested_by_name') or 'N/A'}"
            )

            doc_file = _resolve_doc_path(c.get("warranty_doc_uri"))
            if doc_file is not None:
                st.image(str(doc_file), width=150)

            default_app_h = safe_float(
                c.get("approved_hours") if c.get("approved_hours") is not None else c.get("requested_hours"),
                0.0,
            )
            app_h = st.number_input(
                "Approved Hours",
                min_value=0.0,
                value=default_app_h,
                step=0.25,
                key=f"w_app_{cid}",
            )
            w_status_opts = ["approved", "declined"]
            w_dec = st.selectbox("Decision", w_status_opts, key=f"w_dec_{cid}")
            d_notes = st.text_area(
                "Decision Notes",
                value=str(c.get("decision_notes") or ""),
                key=f"w_notes_{cid}",
            )

            if st.button("Register Warranty Decision", key=f"reg_w_{cid}", type="primary"):
                now_iso = datetime.now().isoformat()
                effective_approved_h = float(app_h) if w_dec == "approved" else 0.0

                save_record(
                    "WarrantyClaim",
                    {
                        **c,
                        "status": w_dec,
                        "approved_hours": effective_approved_h,
                        "decision_notes": str(d_notes or "").strip(),
                        "decided_by_name": actor_name,
                        "decided_at": now_iso,
                        "updated_at": now_iso,
                    },
                    rid=cid,
                    actor=actor_name,
                )

                job_id = c.get("job_id")
                job_rec = fresh_record("Job", job_id) if job_id else None
                if job_rec:
                    current_std = safe_int(job_rec.get("standard_minutes"), 60)
                    is_waiting_warr = str(job_rec.get("status") or "").strip().lower() == "waiting_warranty"
                    timer_payload = get_consolidated_job_timer_payload(job_rec) if is_waiting_warr else {}

                    req_mins = int(round(req_hours_val * 60.0))
                    app_mins = int(round(effective_approved_h * 60.0))

                    if w_dec == "approved":
                        adjusted_std = max(60, current_std - req_mins + app_mins)
                    else:
                        adjusted_std = max(60, current_std - req_mins)

                    save_record(
                        "Job",
                        {
                            **job_rec,
                            **timer_payload,
                            "standard_minutes": adjusted_std,
                            "waiting_since": None if is_waiting_warr else job_rec.get("waiting_since"),
                            "status": "paused" if is_waiting_warr else job_rec.get("status", "in_progress"),
                            "updated_at": now_iso,
                        },
                        rid=job_id,
                        actor=actor_name,
                    )

                req_tech = (
                    str(c.get("requested_by_name") or "").strip()
                    or str((job_rec or {}).get("assigned_to_name") or "").strip()
                )
                ro_num_val = c.get("ro_number") or "N/A"
                comp_nm = c.get("component") or "Component"
                notif_title = (
                    f"🛡 Warranty Approved (RO #{ro_num_val})"
                    if w_dec == "approved"
                    else f"🛡 Warranty Denied (RO #{ro_num_val})"
                )
                notif_body = (
                    f"The claim for '{comp_nm}' on RO #{ro_num_val} was {w_dec.upper()} "
                    f"({effective_approved_h:g} hours approved)."
                )

                save_record(
                    "Notification",
                    {
                        "title": notif_title,
                        "body": notif_body,
                        "source": "warranty",
                        "target_technician": req_tech,
                        "requested_by_name": req_tech or actor_name,
                        "read": False,
                        "read_dash": False,
                        "read_mech": False,
                    },
                    actor=actor_name,
                )

                st.success("Decision recorded, Job Standard Target updated, and notification sent!")
                st.rerun()


_render_warranty_claims_queue(current_actor_name)

logo_path = APP_DIR / "beaver coach logo.webp"
if logo_path.exists():
    st.sidebar.image(str(logo_path), use_container_width=True)
else:
    logo_path_alt = APP_DIR / "beaver coach logo.webp.webp"
    if logo_path_alt.exists():
        st.sidebar.image(str(logo_path_alt), use_container_width=True)
    else:
        st.sidebar.markdown("### 🔧 Beaver Coach Sales")