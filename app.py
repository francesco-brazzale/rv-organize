# app.py - Main Launcher for RV Service Central


import streamlit as st
from utils import (
    APP_DIR,
    ALL_APP_PAGES,
    OWNER_ADMIN_NAME,
    OWNER_ADMIN_RID,
    get_rows,
    save_record,
    t,
    render_active_user_selector,
    is_francesco_user,
    is_francesco_authenticated,
    verify_owner_password,
)

ALL_PAGE_KEYS = [k for k, _ in ALL_APP_PAGES]


def _ensure_francesco_record_and_select(force_select: bool = False) -> str:
    """Ensure Francesco Brazzale exists in User records with full admin pages."""
    users = get_rows("User")
    target_user = None

    for u in users:
        if u.get("id") == OWNER_ADMIN_RID or str(u.get("full_name") or "").strip().lower() == OWNER_ADMIN_NAME.lower():
            target_user = u
            break

    needs_update = (
        target_user is None
        or str(target_user.get("role") or "").lower() != "admin"
        or target_user.get("active") is False
        or set(target_user.get("allowed_pages") or []) != set(ALL_PAGE_KEYS)
    )

    if needs_update:
        payload = {
            **(target_user or {}),
            "full_name": OWNER_ADMIN_NAME,
            "role": "admin",
            "department": (target_user.get("department") if target_user else None) or "management",
            "active": True,
            "allowed_pages": list(ALL_PAGE_KEYS),
        }
        rid = save_record(
            "User",
            payload,
            rid=(target_user or {}).get("id") or OWNER_ADMIN_RID,
            actor=OWNER_ADMIN_NAME,
        )
    else:
        rid = target_user["id"]

    if force_select:
        st.session_state["active_user_id"] = rid

    return rid


_ensure_francesco_record_and_select(force_select=False)

st.set_page_config(
    page_title=f"{t('title')} · Beaver Coach Sales",
    page_icon="🔧",
    layout="wide",
)

active_user = render_active_user_selector()
current_actor_name = (active_user or {}).get("full_name") or OWNER_ADMIN_NAME
user_dept = (active_user or {}).get("department") or "admin"

# Sidebar Logo
logo_path = APP_DIR / "beaver coach logo.webp"
if logo_path.exists():
    st.sidebar.image(str(logo_path), use_container_width=True)
else:
    logo_path_alt = APP_DIR / "beaver coach logo.webp.webp"
    if logo_path_alt.exists():
        st.sidebar.image(str(logo_path_alt), use_container_width=True)
    else:
        st.sidebar.markdown("### 🔧 Beaver Coach Sales")

st.sidebar.caption(f"User: **{current_actor_name}** ({user_dept.upper()})")

if is_francesco_user(active_user):
    if is_francesco_authenticated():
        st.sidebar.success("🔓 Admin unlocked")
        if st.sidebar.button("🔒 Lock Admin Session", use_container_width=True):
            st.session_state["francesco_auth_ok"] = False
            st.rerun()
    else:
        with st.sidebar.expander("🔑 Francesco Brazzale Login", expanded=True):
            with st.form("sidebar_owner_login_form"):
                pw_val = st.text_input("Password", type="password", key="sb_owner_pw")
                if st.form_submit_button("Unlock & Restore Admin", type="primary", use_container_width=True):
                    if verify_owner_password(pw_val):
                        _ensure_francesco_record_and_select(force_select=True)
                        st.success("Admin access unlocked and restored.")
                        st.rerun()
                    else:
                        st.error("Wrong password.")
else:
    with st.sidebar.expander("🔑 Switch to Francesco Brazzale", expanded=False):
        with st.form("sidebar_owner_recover_form"):
            pw_val = st.text_input("Admin Password", type="password", key="sb_owner_rec_pw")
            if st.form_submit_button("Login as Francesco Brazzale", use_container_width=True):
                if verify_owner_password(pw_val):
                    _ensure_francesco_record_and_select(force_select=True)
                    st.success("Switched to Francesco Brazzale.")
                    st.rerun()
                else:
                    st.error("Wrong password.")

st.sidebar.divider()

st.title("🔧 RV Service Management System")
st.subheader("Welcome to the Beaver Coach Sales Workshop Management Portal")
st.markdown("""
Select your user account in the left sidebar and use the navigation menu to access the available operational modules:

- **1. Dashboard**: Shop overview, real-time KPIs, new Repair Order (RO) intake, customer estimate approvals, quick RO job manager, and recorded inspection readings.
- **2. Work Orders**: Complete management of active Repair Orders, vehicle details, damage documentation, and assigned job points.
- **3. My Jobs**: Technician workstation to track active jobs, run live work/waiting timers, complete PDI/inspection checklists, log notes, upload photos, and request parts or estimate approvals.
- **4. Parts Requests**: Parts department queue to review, order, track, and fulfill parts requested by technicians.
- **5. Warranty Claims**: Warranty administration to prepare, submit, track, and manage manufacturer warranty claims.
- **6. Rejects & Returns**: Tracking and resolution of defective, wrong, or damaged parts returned to vendors.
- **7. Inventory**: Stock levels, part numbers, bin locations, and warehouse inventory adjustments.
- **8. Reports**: Labor efficiency analytics, net worked vs. waiting time breakdowns, parts reorder metrics, and return statistics.
- **9. History**: Archive of closed Repair Orders, completed jobs, past inspection checklists, parts history, rejects, and closed warranty claims.
- **10. Settings**: Application preferences, language selection, and shop configuration.
- **11. Team & Access**: User accounts, technician/department roles, and module-level access permissions.
- **12. Performance Mechanic**: Monthly shop clock-in presence hours vs. completed job hours and production bonus percentage by technician.
- **13. Manufacturers & Service**: Directory of RV manufacturers, component tech support phone lines, emails, attached service emails/bulletins, and quick search for technicians.
- **14. Lot Map**: Interactive yard map to place and sync `+` coordinates, search vehicles/ROs, filter slots, zoom/cluster markers, assign or move RVs across spots/lanes, mark vehicles In Shop or Delivered, check lane blockers, and manage vehicle photos.
- **15. Customers**: Searchable customer profiles, contact editing, and full history of Repair Orders, jobs, requested/changed parts, rejects, approvals, and warranty claims.
""")