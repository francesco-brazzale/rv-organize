# utils.py - Shared central module (Database, Translations, Utilities)
import sqlite3
import json
import uuid
import hashlib
import os
from datetime import datetime
from pathlib import Path
import streamlit as st

APP_DIR = Path(__file__).resolve().parent
DB_PATH = APP_DIR / "rv_shop.db"
LANG_PREF_PATH = APP_DIR / "app_lang_pref.json"
UPLOAD_DIR = APP_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

WAITING_STATUSES = ("waiting_parts", "waiting_warranty", "waiting_approval")

ALL_APP_PAGES = [
    ("dashboard", "menu_dashboard"),
    ("work_orders", "menu_wo"),
    ("my_jobs", "menu_jobs"),
    ("parts_requests", "menu_parts_req"),
    ("inventory", "menu_inventory"),
    ("warranty_claims", "menu_warranty"),
    ("reject_returns", "menu_reject"),
    ("history", "menu_history"),
    ("reports", "menu_reports"),
    ("performance_mechanic", "menu_perf_mech"),
    ("manufacturers_service", "menu_manufacturers"),
    ("lot_map", "menu_lot_map"),
    ("customers", "menu_customers"),
    ("vehicle_sales", "menu_vehicle_sales"),
    ("settings", "menu_setting"),
    ("team_access", "menu_team"),
]

DEFAULT_ROLE_PAGES = {
    "technician": ["work_orders", "my_jobs", "manufacturers_service", "lot_map", "reports", "history", "settings"],
    "manager": [k for k, _ in ALL_APP_PAGES],
    "office": [k for k, _ in ALL_APP_PAGES if k != "vehicle_sales"],
    "warehouse": ["parts_requests", "inventory", "reject_returns", "lot_map", "settings"],
    "sales": ["vehicle_sales", "customers", "lot_map", "settings"],
    "admin": [k for k, _ in ALL_APP_PAGES],
}

OWNER_ADMIN_NAME = "Francesco Brazzale"
OWNER_ADMIN_RID = "owner-admin-francesco-brazzale"
_OWNER_DEFAULT_PASS = os.environ.get("RV_OWNER_PASSWORD", "BeaverAdmin2026!")
_OWNER_SALT = b"rv_shop_francesco_salt_v1"
_OWNER_PASS_HASH = hashlib.pbkdf2_hmac(
    "sha256",
    _OWNER_DEFAULT_PASS.encode("utf-8"),
    _OWNER_SALT,
    120_000,
).hex()

_EN_TRANSLATIONS = {
    "title": "RV Service Central",
    "subtitle": "Shop floor overview · reception & live status",
    "menu_dashboard": "Dashboard",
    "menu_wo": "Work Orders",
    "menu_jobs": "My Jobs",
    "menu_parts_req": "Parts Requests",
    "menu_inventory": "Inventory",
    "menu_warranty": "Warranty Claims",
    "menu_reject": "Reject & Core Returns",
    "menu_history": "History",
    "menu_reports": "Reports",
    "menu_perf_mech": "Performance Mechanic",
    "menu_manufacturers": "Manufacturers & Service",
    "menu_lot_map": "Lot Map",
    "menu_customers": "Customers",
    "menu_vehicle_sales": "Vehicle Sales",
    "menu_team": "Team & Access",
    "menu_setting": "Settings",
    "new_wo": "+ New work order",
    "new_work_order": "+ New work order",
    "metric_open_wo": "OPEN WORK ORDERS",
    "metric_jobs_prog": "JOBS IN PROGRESS",
    "metric_parts_pend": "PARTS PENDING",
    "metric_warr_pend": "WARRANTY PENDING",
    "metric_reject": "REJECT / RETURNS ACTIVE",
    "metric_staff": "STAFF ON SHIFT",
    "notif_title": "Notification Center",
    "notif_empty": "No new notifications.",
    "notif_mark_read": "Mark all as read",
    "notif_button": "Notifications",
    "notif_shop_button": "Shop Notifications",
    "shop_overview": "Shop floor overview",
    "reception_caption": "Reception · live status across every department",
    "open_wo": "OPEN WORK ORDERS",
    "jobs_prog": "JOBS IN PROGRESS",
    "parts_pend": "PARTS PENDING",
    "warr_pend": "WARRANTY PENDING",
    "reject_returns": "REJECT / RETURNS",
    "total_wo": "TOTAL WORK ORDERS",
    "active_wo": "Active work orders",
    "inspect_mgr": "🔍 Inspect & Manage Repair Order",
    "inspect_caption": "First select a specific vehicle/RO from the menu, then click open to manage its job points.",
    "select_ro": "Select RO / Vehicle to inspect",
    "open_mgr_btn": "📂 Open Selected RO Manager",
    "close_mgr": "❌ Close Manager",
    "add_job_btn": "+ Add job point to this RO",
    "save_changes": "💾 Save RO Changes",
    "saved_success": "Work Order jobs successfully updated!",
    "cancel": "Cancel",
    "save": "Save",
    "vehicle_customer": "Vehicle & Customer",
    "ro_number": "RO Number (5 digits) *",
    "vehicle_id": "Vehicle ID (4 digits) *",
    "year": "Year",
    "make": "Make",
    "model": "Model",
    "customer_name": "Customer Name",
    "customer_phone": "Phone",
    "customer_email": "Email",
    "work_class": "Work Classification",
    "odometer": "Odometer (miles)",
    "reception_notes": "Notes / Reception Details",
    "existing_damage": "Existing Damage - Scratches & Cracks",
    "damage_area": "Area",
    "damage_type": "Type",
    "damage_severity": "Severity",
    "damage_notes": "Damage Notes",
    "damage_photo": "Damage Photo",
    "add_damage": "+ Add damage",
    "jobs_list": "Jobs List",
    "job_description": "Job Description",
    "payment_option": "Payment Option",
    "department": "Department",
    "specialty": "Specialty",
    "job_notes": "Job Notes",
    "assigned_mechanic": "Assigned Mechanic",
    "add_job_point": "+ Add job point",
    "wo_saved_success": "Work Order successfully saved!",
    "wo_error_required": "RO Number and Vehicle ID are required!",
    "no_active_wo": "No active work orders.",
    "delete": "Delete",
    "reports_title": "Reports & Statistics",
    "reports_caption": "Labor efficiency, waiting time analysis, parts reorders, and reject returns",
    "efficiency_by_mech": "Efficiency by Mechanic (%)",
    "history_title": "History",
    "history_caption": "Closed work orders, completed jobs, inspection records, parts history, rejects, and closed warranty claims",
    "settings_title": "Settings",
    "settings_caption": "Application language, session preferences, and database diagnostics",
    "select_language": "Display Language",
    "save_preferences": "Save Preferences",
    "settings_saved": "Settings saved.",
    "current_user": "Current User",
}

_IT_TRANSLATIONS = {
    **_EN_TRANSLATIONS,
    "title": "RV Service Central",
    "subtitle": "Panoramica officina · accettazione e stato in tempo reale",
    "menu_dashboard": "Dashboard",
    "menu_wo": "Ordini di Lavoro",
    "menu_jobs": "I Miei Lavori",
    "menu_parts_req": "Richieste Ricambi",
    "menu_inventory": "Magazzino",
    "menu_warranty": "Garanzie",
    "menu_reject": "Resi e Scarti",
    "menu_history": "Storico",
    "menu_reports": "Report",
    "menu_perf_mech": "Performance Mechanic",
    "menu_manufacturers": "Produttori e Service",
    "menu_lot_map": "Lot Map",
    "menu_customers": "Clienti",
    "menu_vehicle_sales": "Vendita Veicoli",
    "menu_team": "Team e Accessi",
    "menu_setting": "Impostazioni",
    "new_wo": "+ Nuovo ordine di lavoro",
    "new_work_order": "+ Nuovo ordine di lavoro",
    "metric_open_wo": "ORDINI APERTI",
    "metric_jobs_prog": "LAVORI IN CORSO",
    "metric_parts_pend": "RICAMBI IN ATTESA",
    "metric_warr_pend": "GARANZIE IN ATTESA",
    "metric_reject": "RESI / SCARTI ATTIVI",
    "metric_staff": "PERSONALE IN TURNO",
    "notif_title": "Centro Notifiche",
    "notif_empty": "Nessuna nuova notifica.",
    "notif_mark_read": "Segna tutte come lette",
    "notif_button": "Notifiche",
    "notif_shop_button": "Notifiche Officina",
    "shop_overview": "Panoramica officina",
    "reception_caption": "Accettazione · stato in tempo reale in ogni reparto",
    "open_wo": "ORDINI APERTI",
    "jobs_prog": "LAVORI IN CORSO",
    "parts_pend": "RICAMBI IN ATTESA",
    "warr_pend": "GARANZIE IN ATTESA",
    "reject_returns": "RESI / SCARTI",
    "total_wo": "TOTALE ORDINI",
    "active_wo": "Ordini di lavoro attivi",
    "inspect_mgr": "🔍 Ispeziona e Gestisci Ordine di Riparazione",
    "inspect_caption": "Seleziona prima un veicolo/RO dal menu, poi clicca apri per gestire i punti lavoro.",
    "select_ro": "Seleziona RO / Veicolo da ispezionare",
    "open_mgr_btn": "📂 Apri Gestore RO Selezionato",
    "close_mgr": "❌ Chiudi Gestore",
    "add_job_btn": "+ Aggiungi punto lavoro a questo RO",
    "save_changes": "💾 Salva Modifiche RO",
    "saved_success": "Lavori dell'Ordine aggiornati con successo!",
    "cancel": "Annulla",
    "save": "Salva",
    "vehicle_customer": "Veicolo e Cliente",
    "ro_number": "Numero RO (5 cifre) *",
    "vehicle_id": "ID Veicolo (4 cifre) *",
    "year": "Anno",
    "make": "Marca",
    "model": "Modello",
    "customer_name": "Nome Cliente",
    "customer_phone": "Telefono",
    "customer_email": "Email",
    "work_class": "Classificazione Lavoro",
    "odometer": "Chilometraggio / Miglia",
    "reception_notes": "Note / Dettagli Accettazione",
    "existing_damage": "Danni Esistenti - Graffi e Crepe",
    "damage_area": "Zona",
    "damage_type": "Tipo",
    "damage_severity": "Gravità",
    "damage_notes": "Note Danno",
    "damage_photo": "Foto Danno",
    "add_damage": "+ Aggiungi danno",
    "jobs_list": "Elenco Lavori",
    "job_description": "Descrizione Lavoro",
    "payment_option": "Opzione Pagamento",
    "department": "Reparto",
    "specialty": "Specialità",
    "job_notes": "Note Lavoro",
    "assigned_mechanic": "Meccanico Assegnato",
    "add_job_point": "+ Aggiungi punto lavoro",
    "wo_saved_success": "Ordine di lavoro salvato con successo!",
    "wo_error_required": "Numero RO e ID Veicolo sono obbligatori!",
    "no_active_wo": "Nessun ordine di lavoro attivo.",
    "delete": "Elimina",
    "reports_title": "Report e Statistiche",
    "reports_caption": "Efficienza manodopera, analisi attese, riordini ricambi e resi",
    "efficiency_by_mech": "Efficienza per Meccanico (%)",
    "history_title": "Storico",
    "history_caption": "Ordini chiusi, lavori completati, ispezioni, storico ricambi, resi e garanzie",
    "settings_title": "Impostazioni",
    "settings_caption": "Lingua applicazione, preferenze sessione e diagnostica database",
    "select_language": "Lingua di visualizzazione",
    "save_preferences": "Salva Preferenze",
    "settings_saved": "Impostazioni salvate.",
    "current_user": "Utente Attuale",
}

_ES_TRANSLATIONS = {
    **_EN_TRANSLATIONS,
    "menu_dashboard": "Panel",
    "menu_wo": "Órdenes de Trabajo",
    "menu_jobs": "Mis Trabajos",
    "menu_parts_req": "Solicitudes de Piezas",
    "menu_inventory": "Inventario",
    "menu_warranty": "Garantías",
    "menu_reject": "Devoluciones y Rechazos",
    "menu_history": "Historial",
    "menu_reports": "Reportes",
    "menu_perf_mech": "Performance Mechanic",
    "menu_manufacturers": "Fabricantes y Servicio",
    "menu_lot_map": "Lot Map",
    "menu_customers": "Clientes",
    "menu_vehicle_sales": "Venta de Vehículos",
    "menu_team": "Equipo y Acceso",
    "menu_setting": "Configuración",
    "current_user": "Usuario Actual",
}

_FR_TRANSLATIONS = {
    **_EN_TRANSLATIONS,
    "menu_dashboard": "Tableau de bord",
    "menu_wo": "Ordres de réparation",
    "menu_jobs": "Mes tâches",
    "menu_parts_req": "Demandes de pièces",
    "menu_inventory": "Inventaire",
    "menu_warranty": "Garanties",
    "menu_reject": "Retours et rebuts",
    "menu_history": "Historique",
    "menu_reports": "Rapports",
    "menu_perf_mech": "Performance Mechanic",
    "menu_manufacturers": "Fabricants et Service",
    "menu_lot_map": "Lot Map",
    "menu_customers": "Clients",
    "menu_vehicle_sales": "Vente de Véhicules",
    "menu_team": "Équipe et accès",
    "menu_setting": "Paramètres",
    "current_user": "Utilisateur actuel",
}

_DE_TRANSLATIONS = {
    **_EN_TRANSLATIONS,
    "menu_dashboard": "Dashboard",
    "menu_wo": "Arbeitsaufträge",
    "menu_jobs": "Meine Aufgaben",
    "menu_parts_req": "Teileanfragen",
    "menu_inventory": "Lagerbestand",
    "menu_warranty": "Garantiefälle",
    "menu_reject": "Retouren & Ausschuss",
    "menu_history": "Verlauf",
    "menu_reports": "Berichte",
    "menu_perf_mech": "Performance Mechanic",
    "menu_manufacturers": "Hersteller & Service",
    "menu_lot_map": "Lot Map",
    "menu_customers": "Kunden",
    "menu_vehicle_sales": "Fahrzeugverkauf",
    "menu_team": "Team & Zugriff",
    "menu_setting": "Einstellungen",
    "current_user": "Aktueller Benutzer",
}

TRANSLATIONS = {
    "en": _EN_TRANSLATIONS,
    "it": _IT_TRANSLATIONS,
    "es": _ES_TRANSLATIONS,
    "fr": _FR_TRANSLATIONS,
    "de": _DE_TRANSLATIONS,
}


def _load_saved_lang() -> str:
    if LANG_PREF_PATH.exists():
        try:
            data = json.loads(LANG_PREF_PATH.read_text(encoding="utf-8"))
            lang = str(data.get("app_lang") or "en").lower()
            if lang in TRANSLATIONS:
                return lang
        except Exception:
            pass
    return "en"


def set_app_language(lang_code: str) -> str:
    code = str(lang_code or "en").lower()
    if code not in TRANSLATIONS:
        code = "en"
    st.session_state["app_lang"] = code
    try:
        LANG_PREF_PATH.write_text(json.dumps({"app_lang": code}), encoding="utf-8")
    except Exception:
        pass
    return code


if "app_lang" not in st.session_state or st.session_state["app_lang"] not in TRANSLATIONS:
    st.session_state["app_lang"] = _load_saved_lang()


def t(key: str) -> str:
    lang = st.session_state.get("app_lang", "en")
    if lang not in TRANSLATIONS:
        lang = "en"
    lang_dict = TRANSLATIONS[lang]
    if key in lang_dict:
        return lang_dict[key]
    return _EN_TRANSLATIONS.get(key, key)


def connect_db():
    con = sqlite3.connect(DB_PATH, timeout=30.0, check_same_thread=False)
    con.execute("PRAGMA journal_mode=WAL;")
    con.execute("PRAGMA busy_timeout=30000;")
    con.execute(
        """CREATE TABLE IF NOT EXISTS records(
            id TEXT PRIMARY KEY,
            entity TEXT NOT NULL,
            payload TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )"""
    )
    con.execute("CREATE INDEX IF NOT EXISTS idx_entity ON records(entity)")
    con.commit()
    return con


class _DBProxy:
    """Thread-safe wrapper exposing a .execute() / .commit() interface."""

    def execute(self, sql, params=()):
        con = connect_db()
        try:
            cur = con.execute(sql, params)
            if sql.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE", "CREATE", "DROP", "ALTER")):
                con.commit()
            return cur
        finally:
            con.close()

    def commit(self):
        con = connect_db()
        try:
            con.commit()
        finally:
            con.close()


db = _DBProxy()


def _ensure_schema_initialized():
    if st.session_state.get("_rv_db_schema_ready"):
        return
    con = connect_db()
    try:
        pass
    finally:
        con.close()
    st.session_state["_rv_db_schema_ready"] = True


def clear_data_cache():
    if hasattr(st, "cache_data"):
        st.cache_data.clear()


def get_rows(entity, filters=None):
    _ensure_schema_initialized()
    con = connect_db()
    try:
        cur = con.execute(
            "SELECT id, payload, created_at, updated_at FROM records WHERE entity=? ORDER BY created_at DESC",
            (entity,),
        )
        rows = cur.fetchall()
    finally:
        con.close()

    result = []
    for rid, p, created, updated in rows:
        try:
            d = json.loads(p)
            if not isinstance(d, dict):
                d = {}
        except Exception:
            d = {}
        d.update({"id": rid, "created_at": created, "updated_at": updated})
        if all(str(d.get(k, "")) == str(v) for k, v in (filters or {}).items()):
            result.append(d)
    return result


def get_record(entity, rid):
    if not rid:
        return None
    _ensure_schema_initialized()
    con = connect_db()
    try:
        cur = con.execute(
            "SELECT payload, created_at, updated_at FROM records WHERE entity=? AND id=?",
            (entity, rid),
        ).fetchone()
    finally:
        con.close()
    if not cur:
        return None
    try:
        d = json.loads(cur[0])
        if not isinstance(d, dict):
            d = {}
    except Exception:
        d = {}
    d.update({"id": rid, "created_at": cur[1], "updated_at": cur[2]})
    return d


def fresh_rows(entity, filters=None):
    return get_rows(entity, filters=filters)


def fresh_record(entity, rid):
    return get_record(entity, rid)


def live_polling_fragment(run_every: float | int | None = 5):
    """Decorator wrapper around @st.fragment for live timers & notifications."""
    def _decorator(func):
        if hasattr(st, "fragment"):
            return st.fragment(run_every=run_every)(func)
        return func
    return _decorator


def format_live_duration(minutes: int | float, seconds: int = 0, show_seconds: bool = True) -> str:
    m_int = max(0, int(minutes))
    s_int = max(0, int(seconds))
    if show_seconds:
        return f"`{m_int}m {s_int:02d}s`"
    return f"`{m_int} mins`"


def save_record(entity, data, rid=None, actor="System"):
    _ensure_schema_initialized()
    now = datetime.now().isoformat(timespec="seconds")
    rid = rid or str(uuid.uuid4())
    clean = {k: v for k, v in data.items() if k not in ("id", "created_at", "updated_at")}
    con = connect_db()
    try:
        old = con.execute("SELECT created_at FROM records WHERE id=?", (rid,)).fetchone()
        created = old[0] if old else now
        con.execute(
            """INSERT INTO records(id, entity, payload, created_at, updated_at)
               VALUES(?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET
                   entity=excluded.entity,
                   payload=excluded.payload,
                   updated_at=excluded.updated_at""",
            (rid, entity, json.dumps(clean, ensure_ascii=False, default=str), created, now),
        )
        con.commit()
    finally:
        con.close()
    return rid


def save_uploaded_file(uploaded_file):
    if uploaded_file is not None:
        safe_name = Path(uploaded_file.name).name
        file_path = UPLOAD_DIR / f"{uuid.uuid4().hex}_{safe_name}"
        with open(file_path, "wb") as f:
            f.write(uploaded_file.getbuffer())
        return str(file_path)
    return None


def safe_int(val, default=0):
    try:
        if val is None or val == "":
            return default
        return int(float(val))
    except (ValueError, TypeError):
        return default


def safe_float(val, default=0.0):
    try:
        if val is None or val == "":
            return default
        return float(val)
    except (ValueError, TypeError):
        return default


def _normalize_min_sec(minutes_val, seconds_val) -> tuple[int, int]:
    total_s = max(0, safe_int(minutes_val, 0) * 60 + safe_int(seconds_val, 0))
    return total_s // 60, total_s % 60


def calculate_live_times(job: dict) -> tuple[int, int, int]:
    status = job.get("status", "not_started")
    net_m, net_s = _normalize_min_sec(job.get("net_minutes"), job.get("net_seconds"))
    wait_m, wait_s = _normalize_min_sec(job.get("waiting_minutes"), job.get("waiting_seconds"))

    if status == "in_progress" and job.get("active_since"):
        try:
            start_dt = datetime.fromisoformat(str(job["active_since"]))
            elapsed_s = max(0, int((datetime.now() - start_dt).total_seconds()))
            total_net_s = (net_m * 60 + net_s) + elapsed_s
            net_m, net_s = total_net_s // 60, total_net_s % 60
            return net_m, wait_m, net_s
        except Exception:
            pass
    elif status in WAITING_STATUSES and job.get("waiting_since"):
        try:
            wait_dt = datetime.fromisoformat(str(job["waiting_since"]))
            elapsed_s = max(0, int((datetime.now() - wait_dt).total_seconds()))
            total_wait_s = (wait_m * 60 + wait_s) + elapsed_s
            wait_m, wait_s = total_wait_s // 60, total_wait_s % 60
            return net_m, wait_m, wait_s
        except Exception:
            pass

    if status == "in_progress":
        return net_m, wait_m, net_s
    if status in WAITING_STATUSES:
        return net_m, wait_m, wait_s
    return net_m, wait_m, net_s


def consolidate_job_timers(job: dict) -> tuple[int, int, int, int]:
    status = job.get("status", "not_started")
    net_m, net_s = _normalize_min_sec(job.get("net_minutes"), job.get("net_seconds"))
    wait_m, wait_s = _normalize_min_sec(job.get("waiting_minutes"), job.get("waiting_seconds"))

    if status == "in_progress" and job.get("active_since"):
        try:
            start_dt = datetime.fromisoformat(str(job["active_since"]))
            elapsed_s = max(0, int((datetime.now() - start_dt).total_seconds()))
            total_net_s = (net_m * 60 + net_s) + elapsed_s
            net_m, net_s = total_net_s // 60, total_net_s % 60
        except Exception:
            pass
    elif status in WAITING_STATUSES and job.get("waiting_since"):
        try:
            wait_dt = datetime.fromisoformat(str(job["waiting_since"]))
            elapsed_s = max(0, int((datetime.now() - wait_dt).total_seconds()))
            total_wait_s = (wait_m * 60 + wait_s) + elapsed_s
            wait_m, wait_s = total_wait_s // 60, total_wait_s % 60
        except Exception:
            pass

    return net_m, net_s, wait_m, wait_s


def get_consolidated_job_timer_payload(job: dict) -> dict:
    net_m, net_s, wait_m, wait_s = consolidate_job_timers(job)
    return {
        "net_minutes": net_m,
        "net_seconds": net_s,
        "waiting_minutes": wait_m,
        "waiting_seconds": wait_s,
    }


def calculate_efficiency(total_std, total_net):
    std_val = safe_float(total_std, 0.0)
    net_val = safe_float(total_net, 0.0)
    if net_val <= 0:
        return 0
    return int((std_val / net_val) * 100)


# --- Peer Help / Assist Helpers ---

def is_technician_user(user: dict | None) -> bool:
    u = user or {}
    role = str(u.get("role") or "").lower()
    dept = str(u.get("department") or "").lower()
    return role == "technician" or dept in ("technician", "details")


def get_help_session_live_minutes(hr: dict, now_dt: datetime | None = None) -> float:
    now = now_dt or datetime.now()
    mins = safe_float(hr.get("minutes_logged"), 0.0)
    if str(hr.get("status") or "").lower() == "accepted" and hr.get("accepted_at"):
        try:
            start_dt = datetime.fromisoformat(str(hr["accepted_at"]))
            mins += max(0.0, (now - start_dt).total_seconds() / 60.0)
        except Exception:
            pass
    return round(mins, 2)


def get_technician_help_records(
    technician_name: str,
    month_ym: str | None = None,
    help_rows: list[dict] | None = None,
) -> list[dict]:
    rows = help_rows if help_rows is not None else get_rows("HelpRequest")
    tech_lower = str(technician_name or "").strip().lower()
    matched = []
    for hr in rows:
        helper = str(hr.get("helper_technician_name") or "").strip().lower()
        if not helper or helper != tech_lower:
            continue
        status = str(hr.get("status") or "").lower()
        if status not in ("accepted", "completed"):
            continue
        ts = str(hr.get("completed_at") or hr.get("accepted_at") or hr.get("updated_at") or hr.get("created_at") or "")
        if month_ym and ts[:7] != month_ym:
            continue
        matched.append(hr)
    return matched


def compute_technician_help_stats(
    technician_name: str,
    month_ym: str | None = None,
    help_rows: list[dict] | None = None,
    job_rows: list[dict] | None = None,
) -> dict:
    h_rows = get_technician_help_records(technician_name, month_ym=month_ym, help_rows=help_rows)
    j_list = job_rows if job_rows is not None else get_rows("Job")
    jobs_by_id = {j.get("id"): j for j in j_list if j.get("id")}
    now = datetime.now()

    total_help_mins = 0.0
    credited_std_mins = 0.0
    for hr in h_rows:
        h_mins = get_help_session_live_minutes(hr, now)
        total_help_mins += h_mins
        parent_job = jobs_by_id.get(hr.get("job_id")) or {}
        parent_std = safe_float(parent_job.get("standard_minutes"), 0.0)
        parent_net = max(safe_float(parent_job.get("net_minutes"), 0.0), h_mins, 1.0)
        if parent_std > 0:
            credited_std_mins += min(parent_std, (parent_std * (h_mins / parent_net)))
        else:
            credited_std_mins += h_mins

    return {
        "help_sessions_count": len(h_rows),
        "help_minutes": round(total_help_mins, 1),
        "help_hours": round(total_help_mins / 60.0, 2),
        "credited_standard_minutes": round(credited_std_mins, 1),
    }


def reset_shop_database():
    _ensure_schema_initialized()
    con = connect_db()
    try:
        con.execute("DELETE FROM records")
        con.commit()
    finally:
        con.close()
    clear_data_cache()
    ensure_owner_admin_exists()


def ensure_owner_admin_exists() -> dict:
    """Ensures the owner admin account exists and has admin privileges."""
    existing_owner = get_record("User", OWNER_ADMIN_RID)
    if existing_owner:
        needs_fix = (
            str(existing_owner.get("role") or "").strip().lower() != "admin"
            or existing_owner.get("active") is False
            or not existing_owner.get("full_name")
        )
        if needs_fix:
            updated_payload = {
                **existing_owner,
                "full_name": existing_owner.get("full_name") or OWNER_ADMIN_NAME,
                "role": "admin",
                "department": existing_owner.get("department") or "management",
                "active": True,
                "allowed_pages": list(DEFAULT_ROLE_PAGES["admin"]),
            }
            save_record("User", updated_payload, rid=OWNER_ADMIN_RID, actor="System")
            return get_record("User", OWNER_ADMIN_RID) or {**updated_payload, "id": OWNER_ADMIN_RID}
        return existing_owner

    users = get_rows("User")
    for u in users:
        if str(u.get("full_name") or "").strip().lower() == OWNER_ADMIN_NAME.lower():
            updated_u = {
                **u,
                "role": "admin",
                "active": True,
                "allowed_pages": list(DEFAULT_ROLE_PAGES["admin"]),
            }
            save_record("User", updated_u, rid=u.get("id"), actor="System")
            return get_record("User", u.get("id")) or updated_u

    owner_payload = {
        "full_name": OWNER_ADMIN_NAME,
        "role": "admin",
        "department": "management",
        "active": True,
        "allowed_pages": list(DEFAULT_ROLE_PAGES["admin"]),
    }
    rid = save_record("User", owner_payload, rid=OWNER_ADMIN_RID, actor="System")
    return get_record("User", rid) or {**owner_payload, "id": rid}


def get_active_user() -> dict:
    owner_u = ensure_owner_admin_exists()
    users = get_rows("User")
    if not users:
        return owner_u

    active_id = st.session_state.get("active_user_id")
    if active_id:
        for u in users:
            if u.get("id") == active_id:
                if str(u.get("full_name") or "").strip().lower() == OWNER_ADMIN_NAME.lower():
                    if st.session_state.get("was_francesco_session"):
                        st.session_state["francesco_auth_ok"] = True
                return u

    if owner_u and owner_u.get("id"):
        st.session_state["active_user_id"] = owner_u.get("id")
        return owner_u

    for u in users:
        if str(u.get("role") or "").lower() in ("admin", "administrator") and u.get("active", True) is not False:
            st.session_state["active_user_id"] = u.get("id")
            return u

    first_u = users[0]
    st.session_state["active_user_id"] = first_u.get("id")
    return first_u


def get_user_allowed_pages(user: dict | None = None) -> list[str]:
    u = user or get_active_user()
    role = str(u.get("role") or "technician").lower()
    if role in ("admin", "administrator"):
        return list(DEFAULT_ROLE_PAGES["admin"])
    pages = u.get("allowed_pages")
    if isinstance(pages, list) and pages:
        allowed_list = [str(p) for p in pages]
    else:
        allowed_list = list(DEFAULT_ROLE_PAGES.get(role, DEFAULT_ROLE_PAGES["technician"]))
    if role not in ("admin", "administrator", "manager", "sales"):
        allowed_list = [p for p in allowed_list if p != "vehicle_sales"]
    return allowed_list


def is_francesco_user(user: dict | None = None) -> bool:
    u = user or get_active_user()
    return str((u or {}).get("full_name") or "").strip().lower() == OWNER_ADMIN_NAME.lower()


def is_francesco_authenticated() -> bool:
    return bool(st.session_state.get("francesco_auth_ok", False))


def verify_owner_password(plain_password: str) -> bool:
    if not plain_password:
        return False
    candidate_hash = hashlib.pbkdf2_hmac(
        "sha256",
        str(plain_password).encode("utf-8"),
        _OWNER_SALT,
        120_000,
    ).hex()
    if candidate_hash == _OWNER_PASS_HASH:
        st.session_state["francesco_auth_ok"] = True
        st.session_state["was_francesco_session"] = True
        return True
    return False


def enforce_page_access(page_key: str) -> bool:
    user = get_active_user()
    if user.get("active", True) is False:
        st.error(f"Account **{user.get('full_name', 'User')}** is inactive. Contact an administrator.")
        st.stop()
        return False

    if is_francesco_user(user) and not is_francesco_authenticated():
        st.warning(f"🔒 **{OWNER_ADMIN_NAME}** account requires password verification.")
        with st.form(f"gate_owner_pass_{page_key}"):
            pwd_in = st.text_input("Admin Password", type="password")
            if st.form_submit_button("Unlock Admin Session", type="primary"):
                if verify_owner_password(pwd_in):
                    st.success("Access granted.")
                    st.rerun()
                else:
                    st.error("Invalid password.")
        st.stop()
        return False

    role = str(user.get("role") or "technician").lower()
    if page_key == "vehicle_sales" and role not in ("admin", "administrator", "manager", "sales"):
        st.warning(
            f"Access restricted for **{user.get('full_name', 'User')}** ({role}). "
            "Vehicle Sales is restricted to Admin, Manager, and Sales."
        )
        st.stop()
        return False

    allowed = get_user_allowed_pages(user)
    if page_key not in allowed:
        st.warning(
            f"Access restricted for **{user.get('full_name', 'User')}** ({user.get('role', 'technician')}). "
            "This page is not enabled in Team & Access for this account."
        )
        st.stop()
        return False
    return True


def render_active_user_selector() -> dict:
    ensure_owner_admin_exists()
    users = get_rows("User")
    current_u = get_active_user()
    if not users:
        st.sidebar.caption(f"{t('current_user')}: **{current_u.get('full_name', OWNER_ADMIN_NAME)}**")
        return current_u

    labels = [
        f"{u.get('full_name') or 'Unnamed'} ({str(u.get('role') or 'technician').title()})"
        for u in users
    ]
    ids = [u.get("id") for u in users]
    curr_id = current_u.get("id")
    default_idx = ids.index(curr_id) if curr_id in ids else 0

    chosen_label = st.sidebar.selectbox(
        t("current_user"),
        labels,
        index=default_idx,
        key="sidebar_active_user_select",
    )
    chosen_u = users[labels.index(chosen_label)]
    if chosen_u.get("id") != st.session_state.get("active_user_id"):
        st.session_state["active_user_id"] = chosen_u.get("id")
        if str(chosen_u.get("full_name") or "").strip().lower() != OWNER_ADMIN_NAME.lower():
            st.session_state["francesco_auth_ok"] = False
        st.rerun()

    return chosen_u


def _attendance_live_minutes(rec: dict, now_dt: datetime | None = None) -> float:
    now = now_dt or datetime.now()
    mins = safe_float(rec.get("accumulated_minutes"), 0.0)
    if str(rec.get("status") or "") == "working" and rec.get("active_since"):
        try:
            start_dt = datetime.fromisoformat(str(rec["active_since"]))
            mins += max(0.0, (now - start_dt).total_seconds() / 60.0)
        except Exception:
            pass
    return mins


def get_or_create_today_attendance(actor_name: str, user_id: str | None = None) -> dict:
    today_str = datetime.now().strftime("%Y-%m-%d")
    month_str = today_str[:7]
    all_att = get_rows("ShopAttendance")

    for rec in all_att:
        if rec.get("date") == today_str and (
            (user_id and rec.get("user_id") == user_id)
            or str(rec.get("technician_name") or "").strip().lower() == str(actor_name).strip().lower()
        ):
            return rec

    new_payload = {
        "user_id": user_id,
        "technician_name": actor_name,
        "date": today_str,
        "month": month_str,
        "status": "off_day",
        "active_since": None,
        "accumulated_minutes": 0.0,
        "events": [],
    }
    rid = save_record("ShopAttendance", new_payload, actor=actor_name)
    return get_record("ShopAttendance", rid) or {**new_payload, "id": rid}


def render_mechanic_clock_bar(active_user: dict | None = None) -> None:
    user = active_user or get_active_user()
    dept = str(user.get("department") or "").lower()
    role = str(user.get("role") or "").lower()
    if dept not in ("technician", "details") and role != "technician":
        return

    actor_name = str(user.get("full_name") or "Technician").strip()
    user_id = user.get("id")
    rec = get_or_create_today_attendance(actor_name, user_id)
    status = str(rec.get("status") or "off_day")
    now = datetime.now()
    total_mins = _attendance_live_minutes(rec, now)
    hours_part = int(total_mins) // 60
    mins_part = int(total_mins) % 60
    hours_dec = total_mins / 60.0

    def _bank_minutes(record_obj: dict, ts: datetime) -> float:
        acc = safe_float(record_obj.get("accumulated_minutes"), 0.0)
        if record_obj.get("status") == "working" and record_obj.get("active_since"):
            try:
                s_dt = datetime.fromisoformat(str(record_obj["active_since"]))
                acc += max(0.0, (ts - s_dt).total_seconds() / 60.0)
            except Exception:
                pass
        return round(acc, 2)

    with st.container(border=True):
        c1, c2, c3, c4 = st.columns([2.2, 1.3, 1.3, 1.4])
        with c1:
            if status == "working":
                st.success(f"🟢 **CLOCKED IN (IN SHOP)** — {actor_name}")
                st.caption("Shop presence timer runs continuously (pauses only for Lunch break or End work day)")
            elif status == "lunch":
                st.warning(f"🍽️ **LUNCH BREAK** — {actor_name}")
                st.caption("Shop timer paused — click Clock in when returning from lunch")
            elif status == "ended":
                st.info(f"🏁 **WORK DAY ENDED** — {actor_name}")
                st.caption("Shift closed for today (saved to monthly payroll history)")
            else:
                st.warning(f"⚪ **NOT CLOCKED IN** — {actor_name}")
                st.caption("Click Clock in when arriving at the shop")

        with c2:
            st.metric("🕒 Today Shop Presence", f"{hours_dec:.2f}h", f"{hours_part}h {mins_part:02d}m")

        with c3:
            st.write("")
            if status in ("off_day", "lunch"):
                btn_txt = "▶️ Clock in" if status == "off_day" else "▶️ Clock in (Back)"
                if st.button(btn_txt, type="primary", use_container_width=True, key=f"shop_clock_in_{rec['id']}"):
                    ts = datetime.now()
                    evs = list(rec.get("events") or [])
                    evs.append({"action": "clock_in", "at": ts.isoformat(timespec="seconds")})
                    save_record(
                        "ShopAttendance",
                        {
                            **rec,
                            "status": "working",
                            "active_since": ts.isoformat(timespec="seconds"),
                            "events": evs,
                        },
                        rid=rec["id"],
                        actor=actor_name,
                    )
                    st.rerun()
            elif status == "working":
                if st.button("🍽️ Lunch break", type="secondary", use_container_width=True, key=f"shop_lunch_{rec['id']}"):
                    ts = datetime.now()
                    new_acc = _bank_minutes(rec, ts)
                    evs = list(rec.get("events") or [])
                    evs.append({"action": "lunch_start", "at": ts.isoformat(timespec="seconds")})
                    save_record(
                        "ShopAttendance",
                        {
                            **rec,
                            "status": "lunch",
                            "active_since": None,
                            "accumulated_minutes": new_acc,
                            "events": evs,
                        },
                        rid=rec["id"],
                        actor=actor_name,
                    )
                    st.rerun()

        with c4:
            st.write("")
            if status in ("working", "lunch"):
                if st.button("⏹️ End work day", type="secondary", use_container_width=True, key=f"shop_end_day_{rec['id']}"):
                    ts = datetime.now()
                    new_acc = _bank_minutes(rec, ts)
                    evs = list(rec.get("events") or [])
                    evs.append({"action": "end_work_day", "at": ts.isoformat(timespec="seconds")})
                    save_record(
                        "ShopAttendance",
                        {
                            **rec,
                            "status": "ended",
                            "active_since": None,
                            "accumulated_minutes": new_acc,
                            "events": evs,
                        },
                        rid=rec["id"],
                        actor=actor_name,
                    )
                    st.rerun()
            elif status == "ended":
                if st.button("↺ Reopen Shift", type="secondary", use_container_width=True, key=f"shop_reopen_{rec['id']}"):
                    ts = datetime.now()
                    evs = list(rec.get("events") or [])
                    evs.append({"action": "reopen_shift", "at": ts.isoformat(timespec="seconds")})
                    save_record(
                        "ShopAttendance",
                        {
                            **rec,
                            "status": "working",
                            "active_since": ts.isoformat(timespec="seconds"),
                            "events": evs,
                        },
                        rid=rec["id"],
                        actor=actor_name,
                    )
                    st.rerun()


def get_available_performance_months() -> list[str]:
    now = datetime.now()
    curr_m = now.strftime("%Y-%m")
    prev_m = f"{now.year - 1}-12" if now.month == 1 else f"{now.year}-{now.month - 1:02d}"

    months = {curr_m, prev_m}
    for att in get_rows("ShopAttendance"):
        d_str = str(att.get("month") or att.get("date") or "")[:7]
        if len(d_str) == 7 and d_str[4] == "-":
            months.add(d_str)
    for j in get_rows("Job"):
        for fld in ("completed_at", "updated_at", "created_at"):
            d_str = str(j.get(fld) or "")[:7]
            if len(d_str) == 7 and d_str[4] == "-":
                months.add(d_str)
    for hr in get_rows("HelpRequest"):
        for fld in ("completed_at", "accepted_at", "updated_at", "created_at"):
            d_str = str(hr.get(fld) or "")[:7]
            if len(d_str) == 7 and d_str[4] == "-":
                months.add(d_str)
    return sorted(months, reverse=True)


def compute_mechanic_monthly_performance(
    technician_name: str,
    month_ym: str,
    attendance_rows: list[dict] | None = None,
    job_rows: list[dict] | None = None,
    help_rows: list[dict] | None = None,
) -> dict:
    att_list = attendance_rows if attendance_rows is not None else get_rows("ShopAttendance")
    jobs_list = job_rows if job_rows is not None else get_rows("Job")
    h_rows = help_rows if help_rows is not None else get_rows("HelpRequest")
    tech_lower = str(technician_name or "").strip().lower()
    now = datetime.now()

    shop_mins = 0.0
    days_worked = 0
    for rec in att_list:
        rec_month = str(rec.get("month") or rec.get("date") or "")[:7]
        if rec_month != month_ym:
            continue
        if str(rec.get("technician_name") or "").strip().lower() != tech_lower:
            continue
        m_val = _attendance_live_minutes(rec, now)
        if m_val > 0 or rec.get("status") in ("working", "lunch", "ended"):
            days_worked += 1
        shop_mins += m_val

    worked_job_mins = 0.0
    completed_jobs_count = 0
    for j in jobs_list:
        if str(j.get("status") or "").lower() != "completed":
            continue
        comp_ts = str(j.get("completed_at") or j.get("updated_at") or j.get("created_at") or "")
        if comp_ts[:7] != month_ym:
            continue

        tech_owner = str(j.get("assigned_to_name") or j.get("completed_by_name") or j.get("active_technician_name") or "").strip().lower()
        if tech_owner != tech_lower and tech_lower not in tech_owner:
            continue

        worked_job_mins += safe_float(j.get("net_minutes"), 0.0) + (safe_float(j.get("net_seconds"), 0.0) / 60.0)
        completed_jobs_count += 1

    help_stats = compute_technician_help_stats(
        technician_name,
        month_ym=month_ym,
        help_rows=h_rows,
        job_rows=jobs_list,
    )
    help_mins = safe_float(help_stats.get("help_minutes"), 0.0)
    combined_worked_mins = worked_job_mins + help_mins

    shop_hours = round(shop_mins / 60.0, 2)
    worked_job_hours = round(combined_worked_mins / 60.0, 2)
    production_pct = round((combined_worked_mins / shop_mins) * 100.0, 1) if shop_mins > 0 else 0.0

    return {
        "technician_name": technician_name,
        "month": month_ym,
        "days_present": days_worked,
        "shop_minutes": round(shop_mins, 1),
        "shop_hours": shop_hours,
        "completed_jobs": completed_jobs_count,
        "own_worked_job_minutes": round(worked_job_mins, 1),
        "help_minutes": round(help_mins, 1),
        "help_hours": round(help_mins / 60.0, 2),
        "help_sessions_count": help_stats.get("help_sessions_count", 0),
        "credited_standard_minutes": help_stats.get("credited_standard_minutes", 0.0),
        "worked_job_minutes": round(combined_worked_mins, 1),
        "worked_job_hours": worked_job_hours,
        "production_pct": production_pct,
    }