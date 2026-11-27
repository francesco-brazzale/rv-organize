# pages/10_Settings.py
from pathlib import Path
import streamlit as st
from utils import (
    APP_DIR,
    db,
    get_rows,
    save_record,
    t,
    set_app_language,
    render_active_user_selector,
    enforce_page_access,
)

st.set_page_config(
    page_title=f"{t('menu_settings')} · {t('title')}",
    page_icon="⚙️",
    layout="wide",
)

active_user = render_active_user_selector()
enforce_page_access("settings")
current_actor_name = (active_user or {}).get("full_name") or "Francesco Brazzale"


def _load_persisted_settings() -> dict:
    try:
        rows = get_rows("AppSettings")
        if rows and isinstance(rows[0], dict):
            return rows[0]
    except Exception:
        pass
    return {}


persisted_cfg = _load_persisted_settings()

if "app_lang" not in st.session_state:
    st.session_state.app_lang = persisted_cfg.get("app_lang") or "en"
if "compact_notifications" not in st.session_state:
    st.session_state.compact_notifications = bool(
        persisted_cfg.get("compact_notifications", True)
    )
if "default_show_closed_returns" not in st.session_state:
    st.session_state.default_show_closed_returns = bool(
        persisted_cfg.get("default_show_closed_returns", False)
    )

st.markdown("## Settings")
st.caption("Application language, session preferences, and database diagnostics")

col_left, col_right = st.columns([2, 1.3])

with col_left:
    with st.container(border=True):
        st.markdown("### Language & Session Preferences")
        st.write(f"**Current Operator:** {current_actor_name}")

        langs = {
            "en": "English",
            "it": "Italiano",
            "es": "Español",
            "fr": "Français",
            "de": "Deutsch",
        }

        curr_lang = st.session_state.app_lang if st.session_state.app_lang in langs else "en"
        lang_keys = list(langs.keys())
        curr_index = lang_keys.index(curr_lang) if curr_lang in lang_keys else 0

        sel_label = st.selectbox(
            "Display Language",
            list(langs.values()),
            index=curr_index,
            key="settings_lang_select",
        )
        new_lang = next((k for k, v in langs.items() if v == sel_label), "en")

        compact_notif = st.checkbox(
            "Use compact notification view on Dashboard",
            value=bool(st.session_state.compact_notifications),
            key="settings_compact_notif",
        )
        show_closed_ret = st.checkbox(
            "Show closed / credited returns by default in Reject Returns",
            value=bool(st.session_state.default_show_closed_returns),
            key="settings_closed_returns",
        )

        if st.button("Save Preferences", type="primary", key="btn_save_settings", use_container_width=True):
            set_app_language(new_lang)
            st.session_state.app_lang = new_lang
            st.session_state.compact_notifications = bool(compact_notif)
            st.session_state.default_show_closed_returns = bool(show_closed_ret)

            existing_cfg_id = persisted_cfg.get("id") if isinstance(persisted_cfg, dict) else None
            save_record(
                "AppSettings",
                {
                    **({k: v for k, v in persisted_cfg.items() if k != "id"} if isinstance(persisted_cfg, dict) else {}),
                    "app_lang": new_lang,
                    "compact_notifications": bool(compact_notif),
                    "default_show_closed_returns": bool(show_closed_ret),
                },
                rid=existing_cfg_id,
                actor=current_actor_name,
            )
            st.success("Settings saved.")
            st.rerun()

    with st.container(border=True):
        st.markdown("### Cache & Maintenance")
        st.caption("Clear cached queries if data looks out of sync after external or multi-tab updates.")
        if st.button("🔄 Clear Cache & Refresh App", key="btn_clear_cache_settings", use_container_width=True):
            if hasattr(st, "cache_data"):
                st.cache_data.clear()
            if hasattr(st, "cache_resource"):
                st.cache_resource.clear()
            st.success("Cache cleared.")
            st.rerun()

with col_right:
    with st.container(border=True):
        st.markdown("### System & Database Status")
        st.write(f"**Active Language:** `{str(st.session_state.app_lang).upper()}`")
        st.write(f"**Project Directory:** `{APP_DIR.name}`")

        db_path_str = "Connected (SQLite)"
        try:
            row = db.execute("PRAGMA database_list").fetchone()
            if row and len(row) >= 3 and row[2]:
                db_path_str = Path(str(row[2])).name
        except Exception:
            pass
        st.write(f"**Database File:** `{db_path_str}`")

        st.divider()
        m1, m2 = st.columns(2)
        m1.metric("Work Orders", len(get_rows("WorkOrder")))
        m2.metric("Jobs", len(get_rows("Job")))

        m3, m4 = st.columns(2)
        m3.metric("Parts Requests", len(get_rows("PartsRequest")))
        m4.metric("Reject Returns", len(get_rows("RejectRecord")))

logo_path = APP_DIR / "beaver coach logo.webp"
if logo_path.exists():
    st.sidebar.image(str(logo_path), use_container_width=True)
else:
    logo_path_alt = APP_DIR / "beaver coach logo.webp.webp"
    if logo_path_alt.exists():
        st.sidebar.image(str(logo_path_alt), use_container_width=True)
    else:
        st.sidebar.markdown("### 🔧 Beaver Coach Sales")