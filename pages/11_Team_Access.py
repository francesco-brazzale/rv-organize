# pages/11_Team_Access.py
import pandas as pd
import streamlit as st
from utils import (
    APP_DIR,
    OWNER_ADMIN_NAME,
    OWNER_ADMIN_RID,
    db,
    get_rows,
    save_record,
    reset_shop_database,
    ensure_owner_admin_exists,
    t,
    render_active_user_selector,
    enforce_page_access,
)

st.set_page_config(
    page_title=f"{t('menu_team')} · {t('title')}",
    page_icon="👥",
    layout="wide",
)

active_user = render_active_user_selector()
enforce_page_access("team_access")

st.markdown("## Team & Access Control")
st.caption("Manage team members, roles, and allowed application modules")

current_actor_name = (active_user or {}).get("full_name") or OWNER_ADMIN_NAME

ALL_SECTIONS = [
    ("dashboard", "Dashboard"),
    ("work_orders", "Work Orders"),
    ("my_jobs", "My Jobs"),
    ("parts_requests", "Parts Requests"),
    ("inventory", "Inventory"),
    ("warranty_claims", "Warranty Claims"),
    ("reject_returns", "Reject & Core Returns"),
    ("history", "History"),
    ("reports", "Reports"),
    ("performance_mechanic", "Performance Mechanic"),
    ("settings", "Settings"),
    ("team_access", "Team & Access"),
    ("manufacturers_service", "Manufacturers Service"),
    ("lot_map", "Lot Map"),
    ("customers", "Customers"),
    ("vehicle_sales", "Vehicle Sales"),
]
SECTION_KEYS = [k for k, _ in ALL_SECTIONS]
SECTION_LABELS = {k: lbl for k, lbl in ALL_SECTIONS}
SALES_ALLOWED_ROLES = {"admin", "administrator", "manager", "sales"}

PAGE_KEY_ALIASES = {
    "manufactures_service": "manufacturers_service",
    "manufactures service": "manufacturers_service",
    "manufacturers service": "manufacturers_service",
    "manufacturers_service": "manufacturers_service",
}


def _normalize_page_key(raw_key: str) -> str:
    k = str(raw_key or "").strip().lower().replace("-", "_")
    return PAGE_KEY_ALIASES.get(k, k)


def _normalize_page_list(pages, role_key: str | None = None) -> list[str]:
    if not isinstance(pages, list):
        return []
    role_clean = str(role_key or "").strip().lower()
    normalized = []
    for p in pages:
        nk = _normalize_page_key(p)
        if nk == "vehicle_sales" and role_clean and role_clean not in SALES_ALLOWED_ROLES:
            continue
        if nk in SECTION_KEYS and nk not in normalized:
            normalized.append(nk)
    return normalized


def _is_owner_admin_record(user_rec: dict | None) -> bool:
    if not user_rec:
        return False
    rid = str(user_rec.get("id") or "").strip()
    name = str(user_rec.get("full_name") or "").strip().lower()
    return rid == OWNER_ADMIN_RID or name == OWNER_ADMIN_NAME.lower()


ROLE_PRESETS = {
    "technician": {
        "label": "Technician",
        "department": "technician",
        "pages": [
            "work_orders",
            "my_jobs",
            "reports",
            "history",
            "settings",
            "manufacturers_service",
            "lot_map",
        ],
    },
    "manager": {
        "label": "Manager",
        "department": "management",
        "pages": list(SECTION_KEYS),
    },
    "office": {
        "label": "Office / Front Desk",
        "department": "office",
        "pages": [k for k in SECTION_KEYS if k != "vehicle_sales"],
    },
    "warehouse": {
        "label": "Warehouse / Parts",
        "department": "warehouse",
        "pages": ["parts_requests", "inventory", "reject_returns", "settings"],
    },
    "sales": {
        "label": "Sales",
        "department": "sales",
        "pages": ["vehicle_sales", "customers", "lot_map", "settings"],
    },
    "admin": {
        "label": "Admin",
        "department": "management",
        "pages": list(SECTION_KEYS),
    },
}

DEPT_OPTIONS = ["technician", "details", "management", "office", "warehouse", "sales"]

if "ta_edit_user_id" not in st.session_state:
    st.session_state.ta_edit_user_id = None
if "ta_pending_reset" not in st.session_state:
    st.session_state.ta_pending_reset = False
if "ta_pending_load_id" not in st.session_state:
    st.session_state.ta_pending_load_id = None
if "ta_pending_preset_role" not in st.session_state:
    st.session_state.ta_pending_preset_role = None


def _sync_page_checkboxes(selected_keys: list[str], role_key: str | None = None) -> None:
    allowed_set = set(_normalize_page_list(selected_keys, role_key=role_key))
    for key in SECTION_KEYS:
        st.session_state[f"perm_chk_{key}"] = key in allowed_set


def _load_user_into_form(user_rec: dict) -> None:
    if _is_owner_admin_record(user_rec):
        st.session_state.ta_edit_user_id = OWNER_ADMIN_RID
        st.session_state.ta_full_name = OWNER_ADMIN_NAME
        st.session_state.ta_role_select = "admin"
        st.session_state.ta_dept_select = str(user_rec.get("department") or "management").lower()
        st.session_state.ta_active_chk = True
        _sync_page_checkboxes(list(SECTION_KEYS), role_key="admin")
        return

    role_k = str(user_rec.get("role") or "technician").lower()
    if role_k not in ROLE_PRESETS:
        role_k = "technician"

    dept_k = str(user_rec.get("department") or ROLE_PRESETS[role_k]["department"]).lower()
    if dept_k not in DEPT_OPTIONS:
        dept_k = ROLE_PRESETS[role_k]["department"]

    p_list = _normalize_page_list(user_rec.get("allowed_pages"), role_key=role_k)
    if not p_list:
        p_list = ROLE_PRESETS[role_k]["pages"]

    st.session_state.ta_edit_user_id = user_rec.get("id")
    st.session_state.ta_full_name = str(user_rec.get("full_name") or "")
    st.session_state.ta_role_select = role_k
    st.session_state.ta_dept_select = dept_k
    st.session_state.ta_active_chk = bool(user_rec.get("active", True))
    _sync_page_checkboxes(p_list, role_key=role_k)


def _reset_form_to_defaults() -> None:
    st.session_state.ta_edit_user_id = None
    st.session_state.ta_full_name = ""
    st.session_state.ta_role_select = "technician"
    st.session_state.ta_dept_select = "technician"
    st.session_state.ta_active_chk = True
    _sync_page_checkboxes(ROLE_PRESETS["technician"]["pages"], role_key="technician")


for key in SECTION_KEYS:
    if f"perm_chk_{key}" not in st.session_state:
        st.session_state[f"perm_chk_{key}"] = key in ROLE_PRESETS["technician"]["pages"]

if "ta_role_select" not in st.session_state:
    st.session_state.ta_role_select = "technician"
if "ta_dept_select" not in st.session_state:
    st.session_state.ta_dept_select = "technician"
if "ta_active_chk" not in st.session_state:
    st.session_state.ta_active_chk = True

owner_admin = ensure_owner_admin_exists()
users = get_rows("User")
users_by_id = {u.get("id"): u for u in users if u.get("id")}

with st.container(border=True):
    st.markdown("### 🛡️ Fixed Owner Admin Account")
    st.caption(
        f"**{OWNER_ADMIN_NAME}** is permanently configured as **Admin** (`role = admin`, `active = True`) "
        "with access to all modules and protected from accidental deletion or role downgrade."
    )

if st.session_state.ta_pending_reset:
    st.session_state.ta_pending_reset = False
    _reset_form_to_defaults()

if st.session_state.ta_pending_load_id:
    target_id = st.session_state.ta_pending_load_id
    st.session_state.ta_pending_load_id = None
    if target_id in users_by_id:
        _load_user_into_form(users_by_id[target_id])

if st.session_state.ta_pending_preset_role:
    preset_role = st.session_state.ta_pending_preset_role
    st.session_state.ta_pending_preset_role = None
    if preset_role in ROLE_PRESETS:
        st.session_state.ta_role_select = preset_role
        st.session_state.ta_dept_select = ROLE_PRESETS[preset_role]["department"]
        _sync_page_checkboxes(ROLE_PRESETS[preset_role]["pages"], role_key=preset_role)

if st.session_state.ta_edit_user_id and st.session_state.ta_edit_user_id not in users_by_id:
    st.session_state.ta_edit_user_id = None

editing_user = users_by_id.get(st.session_state.ta_edit_user_id) if st.session_state.ta_edit_user_id else None
editing_owner = _is_owner_admin_record(editing_user)

with st.container(border=True):
    st.markdown("### Add or Edit Team Member")

    top_c1, top_c2, top_c3 = st.columns([2.2, 1.5, 1.3])
    with top_c1:
        full_name = st.text_input(
            "Full Name *",
            placeholder="e.g. John Smith",
            key="ta_full_name",
        )
    with top_c2:
        role_keys = list(ROLE_PRESETS.keys())
        if editing_owner:
            st.session_state.ta_role_select = "admin"
        elif st.session_state.ta_role_select not in ROLE_PRESETS:
            st.session_state.ta_role_select = "technician"
        role_choice = st.selectbox(
            "Role Preset",
            role_keys,
            format_func=lambda r: ROLE_PRESETS[r]["label"],
            key="ta_role_select",
            disabled=editing_owner,
        )
        if editing_owner:
            role_choice = "admin"
    with top_c3:
        if st.session_state.ta_dept_select not in DEPT_OPTIONS:
            st.session_state.ta_dept_select = ROLE_PRESETS[role_choice]["department"]
        department = st.selectbox(
            "Department",
            DEPT_OPTIONS,
            key="ta_dept_select",
        )

    preset_c1, preset_c2, preset_c3 = st.columns([2, 1.5, 1.5])
    with preset_c1:
        if editing_owner:
            st.session_state.ta_active_chk = True
        is_active = st.checkbox("Active account", key="ta_active_chk", disabled=editing_owner)
        if editing_owner:
            is_active = True
    with preset_c2:
        if st.button("Apply Role Preset", key="btn_apply_role_preset", use_container_width=True):
            st.session_state.ta_pending_preset_role = role_choice
            st.rerun()
    with preset_c3:
        if editing_user:
            if st.button("Cancel Edit", key="btn_cancel_user_edit", use_container_width=True):
                st.session_state.ta_pending_reset = True
                st.rerun()

    st.markdown("**Allowed Pages / Modules**")
    st.caption("Select which sections this team member can access. Vehicle Sales is restricted to Admin, Manager, and Sales.")
    chk_cols = st.columns(3)
    for idx, (sec_key, sec_label) in enumerate(ALL_SECTIONS):
        with chk_cols[idx % 3]:
            if editing_owner:
                st.session_state[f"perm_chk_{sec_key}"] = True
                is_chk_disabled = True
            else:
                is_chk_disabled = (sec_key == "vehicle_sales" and str(role_choice).lower() not in SALES_ALLOWED_ROLES)
                if is_chk_disabled:
                    st.session_state[f"perm_chk_{sec_key}"] = False
            st.checkbox(sec_label, key=f"perm_chk_{sec_key}", disabled=is_chk_disabled)

    selected_pages = (
        list(SECTION_KEYS)
        if editing_owner
        else [
            sec_key
            for sec_key, _ in ALL_SECTIONS
            if st.session_state.get(f"perm_chk_{sec_key}", False)
            and (sec_key != "vehicle_sales" or str(role_choice).lower() in SALES_ALLOWED_ROLES)
        ]
    )

    if st.button(
        "💾 Update Team Member" if editing_user else "➕ Save Team Member",
        type="primary",
        key="btn_save_team_member",
        use_container_width=True,
    ):
        clean_name = str(full_name or "").strip()
        if not clean_name:
            st.error("Full Name is required.")
        else:
            is_owner_target = editing_owner or clean_name.lower() == OWNER_ADMIN_NAME.lower()
            target_rid = OWNER_ADMIN_RID if is_owner_target else (editing_user.get("id") if editing_user else None)
            base_rec = owner_admin if is_owner_target else (editing_user or {})

            payload = {
                **base_rec,
                "full_name": OWNER_ADMIN_NAME if is_owner_target else clean_name,
                "role": "admin" if is_owner_target else role_choice,
                "department": department,
                "active": True if is_owner_target else bool(is_active),
                "allowed_pages": list(SECTION_KEYS) if is_owner_target else selected_pages,
            }
            save_record(
                "User",
                payload,
                rid=target_rid,
                actor=current_actor_name,
            )
            ensure_owner_admin_exists()
            if hasattr(st, "cache_data"):
                st.cache_data.clear()
            st.session_state.ta_pending_reset = True
            st.success(f"Saved access permissions for {payload['full_name']}.")
            st.rerun()

st.divider()

st.markdown("### Registered Team Members")
if users:
    table_rows = []
    for u in users:
        u_role = str(u.get("role") or "technician").lower()
        pages_norm = _normalize_page_list(u.get("allowed_pages"), role_key=u_role)
        if pages_norm:
            pages_txt = ", ".join(SECTION_LABELS.get(k, k) for k in pages_norm)
        else:
            fallback_pages = ROLE_PRESETS.get(u_role, ROLE_PRESETS["technician"])["pages"]
            pages_txt = ", ".join(SECTION_LABELS.get(k, k) for k in fallback_pages)

        is_fixed_owner = _is_owner_admin_record(u)
        table_rows.append({
            "Name": u.get("full_name") or "Unnamed",
            "Role": "Fixed Owner Admin" if is_fixed_owner else ROLE_PRESETS.get(u_role, {}).get("label", u.get("role") or "Technician"),
            "Department": u.get("department") or "",
            "Active": "Yes" if u.get("active", True) else "No",
            "Allowed Sections": pages_txt,
        })

    st.dataframe(pd.DataFrame(table_rows), use_container_width=True, hide_index=True)

    sel_c1, sel_c2, sel_c3 = st.columns([3, 1, 1])
    user_options = {
        f"{u.get('full_name') or 'Unnamed'} ({'Fixed Admin' if _is_owner_admin_record(u) else (u.get('role') or 'technician')})": u
        for u in users
        if u.get("id")
    }
    if user_options:
        picked_label = sel_c1.selectbox("Select user to edit or remove", list(user_options.keys()), key="ta_pick_user")
        picked_user = user_options[picked_label]
        picked_is_owner = _is_owner_admin_record(picked_user)

        with sel_c2:
            st.write("")
            if st.button("✏️ Load User", key="btn_load_user_edit", use_container_width=True):
                st.session_state.ta_pending_load_id = picked_user["id"]
                st.rerun()

        with sel_c3:
            st.write("")
            if picked_is_owner:
                st.button("🔒 Protected", key="btn_delete_user_protected", use_container_width=True, disabled=True)
            else:
                if st.button("🗑️ Remove", key="btn_delete_user", use_container_width=True):
                    db.execute("DELETE FROM records WHERE id=? AND entity='User'", (picked_user["id"],))
                    if st.session_state.get("active_user_id") == picked_user["id"]:
                        st.session_state["active_user_id"] = OWNER_ADMIN_RID
                    if hasattr(st, "cache_data"):
                        st.cache_data.clear()
                    if st.session_state.ta_edit_user_id == picked_user["id"]:
                        st.session_state.ta_pending_reset = True
                    st.success(f"Removed {picked_user.get('full_name')}.")
                    st.rerun()
else:
    st.info("No users registered.")

if current_actor_name.strip().lower() == OWNER_ADMIN_NAME.lower():
    st.markdown("---")
    with st.expander("⚠️ Danger Zone · Admin Test Data Reset", expanded=False):
        st.warning(
            "Warning: This action will permanently delete all test data "
            "(Work Orders, Jobs, Parts Requests, Warranty Claims, Reject Records, Manufacturers Service, and Notifications) from the database."
        )

        confirm_reset = st.checkbox(
            "I confirm that I want to reset all test data in the system",
            key="confirm_reset_db_checkbox",
        )

        if confirm_reset:
            if st.button("🗑️ Reset All Shop Database Now", type="primary", key="btn_execute_db_reset"):
                reset_shop_database()
                ensure_owner_admin_exists()
                st.session_state["active_user_id"] = OWNER_ADMIN_RID
                st.session_state.ta_pending_reset = True
                if hasattr(st, "cache_data"):
                    st.cache_data.clear()
                st.success("Database reset completed. All test data has been removed.")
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
