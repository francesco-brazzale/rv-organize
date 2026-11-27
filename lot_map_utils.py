# lot_map_utils.py
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from utils import APP_DIR, DB_PATH, fresh_record, fresh_rows, save_record, safe_int


def _get_db_connection():
    import utils as _u

    for attr in ("connect_db", "_conn", "get_conn", "get_connection", "db_conn", "conn"):
        fn = getattr(_u, attr, None)
        if callable(fn):
            return fn()
        if fn is not None and hasattr(fn, "execute"):
            return fn

    if DB_PATH and Path(DB_PATH).exists():
        return sqlite3.connect(str(DB_PATH), timeout=30.0, check_same_thread=False)

    for db_attr in ("DB_PATH", "SQLITE_PATH", "DATABASE_PATH", "DB_FILE"):
        p = getattr(_u, db_attr, None)
        if p and Path(p).exists():
            return sqlite3.connect(str(p), timeout=30.0, check_same_thread=False)

    for cand in [
        APP_DIR / "rv_shop.db",
        APP_DIR / "rv_organize.db",
        APP_DIR / "app.db",
        APP_DIR / "database.db",
        APP_DIR / "data" / "rv_organize.db",
        APP_DIR / "data" / "app.db",
    ]:
        if cand.exists():
            return sqlite3.connect(str(cand), timeout=30.0, check_same_thread=False)

    raise RuntimeError("Could not obtain a database connection from utils or local .db files.")


def _resolve_lotslot_table(conn: Any) -> str:
    """
    Finds the central `records` table (entity='LotSlot'), an existing LotSlot table,
    or creates a compatible fallback table if none exists yet.
    """
    all_tables = [str(r[0]) for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
    if "records" in all_tables:
        cols = [str(c[1]).lower() for c in conn.execute("PRAGMA table_info(records)").fetchall()]
        if "entity" in cols and "id" in cols:
            return "__ENTITY_RECORDS__:records"

    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND LOWER(name) LIKE '%lotslot%'"
    ).fetchall()
    if rows:
        return str(rows[0][0])

    for tbl in all_tables:
        cols = [str(c[1]).lower() for c in conn.execute(f"PRAGMA table_info({tbl})").fetchall()]
        if "model" in cols and "id" in cols:
            return f"__GENERIC__:{tbl}"

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS lot_slots (
            id TEXT PRIMARY KEY,
            slot_code TEXT,
            zone TEXT,
            lane TEXT,
            depth INTEGER DEFAULT 1,
            x_pct REAL DEFAULT 50.0,
            y_pct REAL DEFAULT 50.0,
            vehicle_id TEXT,
            vehicle_model TEXT,
            vehicle_specs TEXT,
            ro_number TEXT,
            lot_status TEXT DEFAULT 'empty',
            notes TEXT,
            updated_by TEXT,
            updated_at TEXT
        )
        """
    )
    conn.commit()
    return "lot_slots"


def _delete_slot_from_conn(conn: Any, slot_id: Any | None = None) -> int:
    import utils as _u

    if slot_id is not None:
        for del_fn_name in ("delete_record", "remove_record", "soft_delete_record"):
            del_fn = getattr(_u, del_fn_name, None)
            if callable(del_fn):
                try:
                    del_fn("LotSlot", slot_id)
                except Exception:
                    pass

    tbl = _resolve_lotslot_table(conn)
    if tbl.startswith("__ENTITY_RECORDS__:"):
        real_tbl = tbl.split(":", 1)[1]
        if slot_id is None:
            cur = conn.execute(f"DELETE FROM {real_tbl} WHERE LOWER(CAST(entity AS TEXT)) = 'lotslot'")
        else:
            cur = conn.execute(
                f"DELETE FROM {real_tbl} WHERE LOWER(CAST(entity AS TEXT)) = 'lotslot' AND CAST(id AS TEXT) = ?",
                (str(slot_id),),
            )
        conn.commit()
        return int(cur.rowcount or 0)

    if tbl.startswith("__GENERIC__:"):
        real_tbl = tbl.split(":", 1)[1]
        cols = [str(c[1]).lower() for c in conn.execute(f"PRAGMA table_info({real_tbl})").fetchall()]
        model_col = "model" if "model" in cols else ("entity_type" if "entity_type" in cols else "model")
        if slot_id is None:
            cur = conn.execute(f"DELETE FROM {real_tbl} WHERE LOWER(CAST({model_col} AS TEXT)) = 'lotslot'")
        else:
            cur = conn.execute(
                f"DELETE FROM {real_tbl} WHERE LOWER(CAST({model_col} AS TEXT)) = 'lotslot' AND CAST(id AS TEXT) = ?",
                (str(slot_id),),
            )
        conn.commit()
        return int(cur.rowcount or 0)

    if slot_id is None:
        cur = conn.execute(f"DELETE FROM {tbl}")
    else:
        cur = conn.execute(f"DELETE FROM {tbl} WHERE CAST(id AS TEXT) = ?", (str(slot_id),))
    conn.commit()
    return int(cur.rowcount or 0)


def _persist_slot_record(slot_data: dict[str, Any], actor_name: str) -> dict[str, Any]:
    rid = slot_data.get("id")
    saved_id = save_record("LotSlot", slot_data, rid=rid, actor=actor_name)
    effective_id = saved_id or rid
    return fresh_record("LotSlot", effective_id) or {**slot_data, "id": effective_id}


LOT_MAP_IMAGE_CANDIDATES = [
    APP_DIR / "lot_map_clean.jpeg",
    APP_DIR / "lot_map_clean.jpg",
    APP_DIR / "lot_map_clean.png",
    APP_DIR / "lot_map_clean.webp",
    APP_DIR / "assets" / "lot_map_clean.jpeg",
    APP_DIR / "assets" / "lot_map_clean.jpg",
    APP_DIR / "assets" / "lot_map_clean.png",
    APP_DIR / "assets" / "lot_map_clean.webp",
]

DEFAULT_LOT_SLOTS: list[dict[str, Any]] = []


def get_lot_map_image_path() -> Path | None:
    for p in LOT_MAP_IMAGE_CANDIDATES:
        if p.exists():
            return p
    return None


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def normalize_vehicle_id(raw: Any) -> str:
    digits = "".join(ch for ch in str(raw or "").strip() if ch.isdigit())
    return digits[:4] if digits else str(raw or "").strip().upper()


def ensure_lot_slots_initialized() -> list[dict[str, Any]]:
    """Returns existing LotSlot rows from database without seeding default markers."""
    return fresh_rows("LotSlot")


def _cleanup_slot_photo_folders(slots_to_clean: list[dict[str, Any]] | None = None, slot_id: Any | None = None) -> None:
    """Removes local photo folders for deleted slots when no longer referenced."""
    if not LOT_PHOTOS_DIR.exists():
        return
    try:
        if slot_id is None:
            for sub in LOT_PHOTOS_DIR.iterdir():
                if sub.is_dir():
                    for f in sub.iterdir():
                        if f.is_file():
                            try:
                                f.unlink()
                            except Exception:
                                pass
                    try:
                        sub.rmdir()
                    except Exception:
                        pass
            return

        targets = [s for s in (slots_to_clean or []) if str(s.get("id")) == str(slot_id)]
        for t_slot in targets:
            sid = str(t_slot.get("id") or "").strip()
            vid = str(t_slot.get("vehicle_id") or "").strip()
            for folder_key in ([f"slot_{sid}"] if sid else []) + ([f"veh_{vid}"] if vid else []):
                folder = LOT_PHOTOS_DIR / _sanitize_photo_key(folder_key)
                if folder.exists() and folder.is_dir():
                    for f in folder.iterdir():
                        if f.is_file():
                            try:
                                f.unlink()
                            except Exception:
                                pass
                    try:
                        folder.rmdir()
                    except Exception:
                        pass
    except Exception:
        pass


def _purge_from_all_local_stores(slot_id: Any | None = None) -> int:
    """
    Deletes LotSlot records across all discovered SQLite DBs and JSON stores
    under APP_DIR so stale records in any store cannot reappear.
    """
    removed = 0

    db_files: list[Path] = []
    try:
        for pat in ("*.db", "*.sqlite", "*.sqlite3"):
            for p in APP_DIR.rglob(pat):
                if p.is_file() and p not in db_files:
                    db_files.append(p)
    except Exception:
        pass

    for db_p in db_files:
        try:
            with sqlite3.connect(str(db_p), timeout=30.0) as conn:
                tables = [
                    str(r[0])
                    for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
                ]
                for tbl in tables:
                    t_low = tbl.lower()
                    cols_info = conn.execute(f"PRAGMA table_info({tbl})").fetchall()
                    cols = [str(c[1]).lower() for c in cols_info]
                    if "lotslot" in t_low:
                        if slot_id is None:
                            cur = conn.execute(f"DELETE FROM {tbl}")
                        else:
                            cur = conn.execute(f"DELETE FROM {tbl} WHERE CAST(id AS TEXT) = ?", (str(slot_id),))
                        removed += int(cur.rowcount or 0)
                    elif "entity" in cols and "id" in cols:
                        if slot_id is None:
                            cur = conn.execute(f"DELETE FROM {tbl} WHERE LOWER(CAST(entity AS TEXT)) = 'lotslot'")
                        else:
                            cur = conn.execute(
                                f"DELETE FROM {tbl} WHERE LOWER(CAST(entity AS TEXT)) = 'lotslot' AND CAST(id AS TEXT) = ?",
                                (str(slot_id),),
                            )
                        removed += int(cur.rowcount or 0)
                    elif "model" in cols and "id" in cols:
                        if slot_id is None:
                            cur = conn.execute(f"DELETE FROM {tbl} WHERE LOWER(CAST(model AS TEXT)) = 'lotslot'")
                        else:
                            cur = conn.execute(
                                f"DELETE FROM {tbl} WHERE LOWER(CAST(model AS TEXT)) = 'lotslot' AND CAST(id AS TEXT) = ?",
                                (str(slot_id),),
                            )
                        removed += int(cur.rowcount or 0)
                    elif "entity_type" in cols and "id" in cols:
                        if slot_id is None:
                            cur = conn.execute(f"DELETE FROM {tbl} WHERE LOWER(CAST(entity_type AS TEXT)) = 'lotslot'")
                        else:
                            cur = conn.execute(
                                f"DELETE FROM {tbl} WHERE LOWER(CAST(entity_type AS TEXT)) = 'lotslot' AND CAST(id AS TEXT) = ?",
                                (str(slot_id),),
                            )
                        removed += int(cur.rowcount or 0)
                conn.commit()
        except Exception:
            pass

    try:
        for jp in APP_DIR.rglob("*.json"):
            if not jp.is_file() or "lot_photos" in str(jp):
                continue
            try:
                raw = json.loads(jp.read_text(encoding="utf-8"))
            except Exception:
                continue
            changed = False
            if isinstance(raw, dict):
                for k, v in list(raw.items()):
                    if str(k).lower() in ("lotslot", "lot_slots", "lotslots") and isinstance(v, list):
                        before = len(v)
                        if slot_id is None:
                            raw[k] = []
                        else:
                            raw[k] = [item for item in v if not (isinstance(item, dict) and str(item.get("id")) == str(slot_id))]
                        if len(raw[k]) != before:
                            removed += (before - len(raw[k]))
                            changed = True
                for mk in ("LotSlot", "lotslot", "LOTSLOT"):
                    if mk in raw and isinstance(raw[mk], list):
                        before = len(raw[mk])
                        if slot_id is None:
                            raw[mk] = []
                        else:
                            raw[mk] = [item for item in raw[mk] if not (isinstance(item, dict) and str(item.get("id")) == str(slot_id))]
                        if len(raw[mk]) != before:
                            removed += (before - len(raw[mk]))
                            changed = True
            if changed:
                jp.write_text(json.dumps(raw, indent=2, default=str), encoding="utf-8")
    except Exception:
        pass

    return removed


def _clear_streamlit_caches():
    try:
        import streamlit as st
        st.cache_data.clear()
    except Exception:
        pass


def clear_all_lot_slots() -> int:
    """Removes all LotSlot records from the database so the map starts completely clean."""
    import utils as _u

    helper_deleted = 0
    for helper_name in ("clear_records", "delete_all_records", "clear_table"):
        helper_fn = getattr(_u, helper_name, None)
        if callable(helper_fn):
            try:
                res = helper_fn("LotSlot")
                if isinstance(res, int) and res > 0:
                    helper_deleted = max(helper_deleted, res)
            except Exception:
                pass

    try:
        existing_slots = fresh_rows("LotSlot")
    except Exception:
        existing_slots = []

    for s in existing_slots:
        sid = s.get("id") if isinstance(s, dict) else None
        if sid is not None:
            for del_fn_name in ("delete_record", "remove_record", "soft_delete_record"):
                del_fn = getattr(_u, del_fn_name, None)
                if callable(del_fn):
                    try:
                        del_fn("LotSlot", sid)
                    except Exception:
                        pass

    db_deleted = 0
    try:
        conn_obj = _get_db_connection()
        if hasattr(conn_obj, "__enter__") and hasattr(conn_obj, "__exit__"):
            with conn_obj as conn:
                db_deleted = _delete_slot_from_conn(conn, slot_id=None)
        else:
            db_deleted = _delete_slot_from_conn(conn_obj, slot_id=None)
            if hasattr(conn_obj, "close"):
                conn_obj.close()
    except Exception:
        pass

    purged_deleted = _purge_from_all_local_stores(slot_id=None)
    _cleanup_slot_photo_folders(slots_to_clean=existing_slots, slot_id=None)
    _clear_streamlit_caches()
    return max(helper_deleted, db_deleted, purged_deleted, len(existing_slots))


def get_blocking_vehicles_in_lane(slots: list[dict[str, Any]], target_slot: dict[str, Any]) -> list[dict[str, Any]]:
    zone = str(target_slot.get("zone") or "").strip()
    lane = str(target_slot.get("lane") or "").strip()
    depth = safe_int(target_slot.get("depth"), 1)
    if not zone or not lane or depth <= 1:
        return []

    blockers = []
    for s in slots:
        if str(s.get("zone") or "").strip() != zone:
            continue
        if str(s.get("lane") or "").strip() != lane:
            continue
        s_depth = safe_int(s.get("depth"), 1)
        if 1 <= s_depth < depth and str(s.get("lot_status") or "").lower() == "parked" and str(s.get("vehicle_id") or "").strip():
            blockers.append(s)

    return sorted(blockers, key=lambda x: safe_int(x.get("depth"), 1))


def search_lot_vehicles(slots: list[dict[str, Any]], query: str) -> list[dict[str, Any]]:
    q = " ".join(str(query or "").strip().lower().split())
    if not q:
        return []
    matches = []
    for s in slots:
        vid = str(s.get("vehicle_id") or "").strip().lower()
        model = str(s.get("vehicle_model") or "").strip().lower()
        specs = str(s.get("vehicle_specs") or "").strip().lower()
        ro = str(s.get("ro_number") or "").strip().lower()
        code = str(s.get("slot_code") or "").strip().lower()
        status = str(s.get("lot_status") or "").strip().lower()
        if status == "empty" and not vid:
            continue
        haystack = " ".join([vid, model, specs, ro, code, status])
        if q in haystack:
            matches.append(s)
    return matches


def assign_vehicle_to_slot(
    slot_id: Any,
    vehicle_id: str,
    vehicle_model: str,
    vehicle_specs: str,
    ro_number: str,
    notes: str,
    actor_name: str,
    lot_status: str = "parked",
) -> dict[str, Any]:
    vid = normalize_vehicle_id(vehicle_id)
    if len(vid) != 4 or not vid.isdigit():
        raise ValueError("Vehicle ID must be a 4-digit number (e.g. 7891).")

    slots = fresh_rows("LotSlot")
    target = next((s for s in slots if str(s.get("id")) == str(slot_id)), None)
    if not target:
        raise ValueError("Selected lot slot not found.")

    for other in slots:
        if str(other.get("id")) != str(slot_id) and str(other.get("vehicle_id") or "").strip() == vid:
            other_code = other.get("slot_code") or "another slot"
            raise ValueError(f"Vehicle #{vid} is already active in {other_code}.")

    updated = dict(target)
    updated.update({
        "vehicle_id": vid,
        "vehicle_model": str(vehicle_model or "").strip(),
        "vehicle_specs": str(vehicle_specs or "").strip(),
        "ro_number": str(ro_number or "").strip(),
        "lot_status": lot_status if lot_status in ("parked", "in_shop") else "parked",
        "notes": str(notes or "").strip(),
        "updated_by": actor_name,
        "updated_at": _now_iso(),
    })
    return _persist_slot_record(updated, actor_name)


def move_vehicle_between_slots(
    from_slot_id: Any,
    to_slot_id: Any,
    actor_name: str,
    notes: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    if str(from_slot_id) == str(to_slot_id):
        raise ValueError("Source and destination slots are identical.")

    slots = fresh_rows("LotSlot")
    src = next((s for s in slots if str(s.get("id")) == str(from_slot_id)), None)
    dst = next((s for s in slots if str(s.get("id")) == str(to_slot_id)), None)
    if not src or not dst:
        raise ValueError("Source or destination slot not found.")

    if not str(src.get("vehicle_id") or "").strip():
        raise ValueError("Source slot has no vehicle to move.")

    if str(dst.get("vehicle_id") or "").strip():
        raise ValueError(f"Destination slot {dst.get('slot_code')} already has Vehicle #{dst.get('vehicle_id')}.")

    now_ts = _now_iso()
    dst_updated = dict(dst)
    dst_updated.update({
        "vehicle_id": src.get("vehicle_id"),
        "vehicle_model": src.get("vehicle_model") or "",
        "vehicle_specs": src.get("vehicle_specs") or "",
        "ro_number": src.get("ro_number") or "",
        "lot_status": "parked",
        "notes": str(notes if notes is not None else (src.get("notes") or "")).strip(),
        "updated_by": actor_name,
        "updated_at": now_ts,
    })

    src_updated = dict(src)
    src_updated.update({
        "vehicle_id": "",
        "vehicle_model": "",
        "vehicle_specs": "",
        "ro_number": "",
        "lot_status": "empty",
        "notes": "",
        "updated_by": actor_name,
        "updated_at": now_ts,
    })

    saved_dst = _persist_slot_record(dst_updated, actor_name)
    saved_src = _persist_slot_record(src_updated, actor_name)
    return saved_src, saved_dst


def mark_vehicle_in_shop(slot_id: Any, actor_name: str, notes: str | None = None) -> dict[str, Any]:
    slots = fresh_rows("LotSlot")
    target = next((s for s in slots if str(s.get("id")) == str(slot_id)), None)
    if not target:
        raise ValueError("Slot not found.")
    if not str(target.get("vehicle_id") or "").strip():
        raise ValueError("No vehicle in this slot.")

    updated = dict(target)
    updated.update({
        "lot_status": "in_shop",
        "notes": str(notes if notes is not None else (target.get("notes") or "")).strip(),
        "updated_by": actor_name,
        "updated_at": _now_iso(),
    })
    return _persist_slot_record(updated, actor_name)


def return_vehicle_to_lot(slot_id: Any, actor_name: str, notes: str | None = None) -> dict[str, Any]:
    slots = fresh_rows("LotSlot")
    target = next((s for s in slots if str(s.get("id")) == str(slot_id)), None)
    if not target:
        raise ValueError("Slot not found.")
    if not str(target.get("vehicle_id") or "").strip():
        raise ValueError("No vehicle in this slot.")

    updated = dict(target)
    updated.update({
        "lot_status": "parked",
        "notes": str(notes if notes is not None else (target.get("notes") or "")).strip(),
        "updated_by": actor_name,
        "updated_at": _now_iso(),
    })
    return _persist_slot_record(updated, actor_name)


def deliver_and_clear_slot(slot_id: Any, actor_name: str) -> dict[str, Any]:
    slots = fresh_rows("LotSlot")
    target = next((s for s in slots if str(s.get("id")) == str(slot_id)), None)
    if not target:
        raise ValueError("Slot not found.")

    updated = dict(target)
    updated.update({
        "vehicle_id": "",
        "vehicle_model": "",
        "vehicle_specs": "",
        "ro_number": "",
        "lot_status": "empty",
        "notes": "",
        "updated_by": actor_name,
        "updated_at": _now_iso(),
    })
    return _persist_slot_record(updated, actor_name)


def update_slot_coordinates(slot_id: Any, x_pct: float, y_pct: float, actor_name: str) -> dict[str, Any]:
    slots = fresh_rows("LotSlot")
    target = next((s for s in slots if str(s.get("id")) == str(slot_id)), None)
    if not target:
        raise ValueError("Slot not found.")

    updated = dict(target)
    updated.update({
        "x_pct": max(1.0, min(99.0, float(x_pct))),
        "y_pct": max(1.0, min(99.0, float(y_pct))),
        "updated_by": actor_name,
        "updated_at": _now_iso(),
    })
    return _persist_slot_record(updated, actor_name)


def create_custom_lot_slot(
    slot_code: str,
    zone: str,
    lane: str,
    depth: int,
    x_pct: float,
    y_pct: float,
    actor_name: str,
) -> dict[str, Any]:
    code = str(slot_code or "").strip().upper()
    if not code:
        raise ValueError("Slot Code is required (e.g. N-H1 or BAY-2).")

    existing = fresh_rows("LotSlot")
    if any(str(s.get("slot_code") or "").strip().upper() == code for s in existing):
        raise ValueError(f"Slot code '{code}' already exists.")

    rec = {
        "slot_code": code,
        "zone": str(zone or "Custom Yard").strip() or "Custom Yard",
        "lane": str(lane or "Main Lane").strip() or "Main Lane",
        "depth": max(1, safe_int(depth, 1)),
        "x_pct": max(1.0, min(99.0, float(x_pct))),
        "y_pct": max(1.0, min(99.0, float(y_pct))),
        "vehicle_id": "",
        "vehicle_model": "",
        "vehicle_specs": "",
        "ro_number": "",
        "lot_status": "empty",
        "notes": "",
        "updated_by": actor_name,
        "updated_at": _now_iso(),
    }
    return _persist_slot_record(rec, actor_name)


def delete_empty_lot_slot(slot_id: Any) -> bool:
    slots = fresh_rows("LotSlot")
    target = next((s for s in slots if str(s.get("id")) == str(slot_id)), None)
    if target and str(target.get("vehicle_id") or "").strip():
        raise ValueError("Cannot delete a slot that currently has a vehicle assigned.")

    try:
        conn_obj = _get_db_connection()
        if hasattr(conn_obj, "__enter__") and hasattr(conn_obj, "__exit__"):
            with conn_obj as conn:
                _delete_slot_from_conn(conn, slot_id=slot_id)
        else:
            _delete_slot_from_conn(conn_obj, slot_id=slot_id)
            if hasattr(conn_obj, "close"):
                conn_obj.close()
    except Exception:
        pass

    _purge_from_all_local_stores(slot_id=slot_id)
    _cleanup_slot_photo_folders(slots_to_clean=slots, slot_id=slot_id)
    _clear_streamlit_caches()
    return True


def remove_vehicle_from_slot(slot_id: Any, actor_name: str) -> dict[str, Any]:
    """Removes the assigned vehicle from a slot and marks the slot as empty."""
    return deliver_and_clear_slot(slot_id=slot_id, actor_name=actor_name)


LOT_PHOTOS_DIR = APP_DIR / "data" / "lot_photos"


def _sanitize_photo_key(raw_key: Any) -> str:
    cleaned = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in str(raw_key or "").strip())
    return cleaned.strip("_") or "slot"


def get_slot_photos(slot: dict[str, Any] | None) -> list[str]:
    """Returns existing image file paths associated with a slot/vehicle."""
    if not isinstance(slot, dict):
        return []
    raw_list = slot.get("photos")
    paths: list[str] = []
    if isinstance(raw_list, list):
        for item in raw_list:
            p_str = str(item or "").strip()
            if not p_str:
                continue
            p = Path(p_str)
            if not p.is_absolute():
                p = APP_DIR / p
            if p.exists() and p.is_file():
                paths.append(str(p.resolve()))
    vid = str(slot.get("vehicle_id") or "").strip()
    sid = str(slot.get("id") or "").strip()
    for folder_key in ([f"veh_{vid}"] if vid else []) + ([f"slot_{sid}"] if sid else []):
        folder = LOT_PHOTOS_DIR / _sanitize_photo_key(folder_key)
        if folder.exists() and folder.is_dir():
            for f in sorted(folder.iterdir()):
                if f.is_file() and f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
                    rp = str(f.resolve())
                    if rp not in paths:
                        paths.append(rp)
    return paths


def add_photos_to_slot(
    slot_id: Any,
    uploaded_files: list[Any],
    actor_name: str,
) -> dict[str, Any]:
    """Saves uploaded photos for the vehicle/slot and updates the LotSlot record."""
    if not uploaded_files:
        raise ValueError("Please select at least one photo to upload.")

    slots = fresh_rows("LotSlot")
    target = next((s for s in slots if str(s.get("id")) == str(slot_id)), None)
    if not target:
        raise ValueError("Slot not found.")

    vid = str(target.get("vehicle_id") or "").strip()
    folder_name = f"veh_{vid}" if vid else f"slot_{slot_id}"
    dest_dir = LOT_PHOTOS_DIR / _sanitize_photo_key(folder_name)
    dest_dir.mkdir(parents=True, exist_ok=True)

    existing_paths = get_slot_photos(target)
    saved_rel_paths: list[str] = []
    for ep in existing_paths:
        try:
            rel = str(Path(ep).resolve().relative_to(APP_DIR.resolve()))
        except Exception:
            rel = ep
        if rel not in saved_rel_paths:
            saved_rel_paths.append(rel)

    ts_prefix = datetime.now().strftime("%Y%m%d_%H%M%S")
    for idx, up in enumerate(uploaded_files):
        raw_bytes = up.getvalue() if hasattr(up, "getvalue") else up.read()
        if not raw_bytes:
            continue
        orig_name = getattr(up, "name", f"photo_{idx + 1}.jpg")
        ext = Path(orig_name).suffix.lower()
        if ext not in (".jpg", ".jpeg", ".png", ".webp"):
            ext = ".jpg"
        out_file = dest_dir / f"{ts_prefix}_{idx + 1}{ext}"
        out_file.write_bytes(raw_bytes)
        try:
            rel = str(out_file.resolve().relative_to(APP_DIR.resolve()))
        except Exception:
            rel = str(out_file.resolve())
        if rel not in saved_rel_paths:
            saved_rel_paths.append(rel)

    updated = dict(target)
    updated.update({
        "photos": saved_rel_paths,
        "updated_by": actor_name,
        "updated_at": _now_iso(),
    })
    return _persist_slot_record(updated, actor_name)


def remove_slot_photo(slot_id: Any, photo_path: str, actor_name: str) -> dict[str, Any]:
    """Removes a single photo from a slot/vehicle record and deletes the file if inside lot_photos."""
    slots = fresh_rows("LotSlot")
    target = next((s for s in slots if str(s.get("id")) == str(slot_id)), None)
    if not target:
        raise ValueError("Slot not found.")

    target_resolved = str(Path(photo_path).resolve()) if photo_path else ""
    current_paths = get_slot_photos(target)
    kept_rel: list[str] = []
    for p_str in current_paths:
        if str(Path(p_str).resolve()) == target_resolved:
            try:
                p_obj = Path(p_str).resolve()
                if LOT_PHOTOS_DIR.resolve() in p_obj.parents and p_obj.exists():
                    p_obj.unlink()
            except Exception:
                pass
            continue
        try:
            rel = str(Path(p_str).resolve().relative_to(APP_DIR.resolve()))
        except Exception:
            rel = p_str
        kept_rel.append(rel)

    updated = dict(target)
    updated.update({
        "photos": kept_rel,
        "updated_by": actor_name,
        "updated_at": _now_iso(),
    })
    return _persist_slot_record(updated, actor_name)


def delete_lot_slot(slot_id: Any) -> bool:
    """Deletes a LotSlot record by ID regardless of whether a vehicle was assigned."""
    if slot_id is None:
        return False
    try:
        existing_slots = fresh_rows("LotSlot")
    except Exception:
        existing_slots = []

    try:
        conn_obj = _get_db_connection()
        if hasattr(conn_obj, "__enter__") and hasattr(conn_obj, "__exit__"):
            with conn_obj as conn:
                _delete_slot_from_conn(conn, slot_id=slot_id)
        else:
            _delete_slot_from_conn(conn_obj, slot_id=slot_id)
            if hasattr(conn_obj, "close"):
                conn_obj.close()
    except Exception:
        pass

    _purge_from_all_local_stores(slot_id=slot_id)
    _cleanup_slot_photo_folders(slots_to_clean=existing_slots, slot_id=slot_id)
    _clear_streamlit_caches()
    return True