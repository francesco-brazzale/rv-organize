# pages/14_Lot_Map.py
import base64
import json
import sys
from pathlib import Path
from typing import Any
import pandas as pd
import streamlit as st

_ROOT_DIR = Path(__file__).resolve().parent.parent
if str(_ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(_ROOT_DIR))

from utils import (
    APP_DIR,
    live_polling_fragment,
    safe_int,
    t,
    render_active_user_selector,
    enforce_page_access,
)
from lot_map_utils import (
    get_lot_map_image_path,
    ensure_lot_slots_initialized,
    clear_all_lot_slots,
    get_blocking_vehicles_in_lane,
    search_lot_vehicles,
    assign_vehicle_to_slot,
    move_vehicle_between_slots,
    mark_vehicle_in_shop,
    return_vehicle_to_lot,
    deliver_and_clear_slot,
    create_custom_lot_slot,
    delete_empty_lot_slot,
    delete_lot_slot,
    update_slot_coordinates,
    get_slot_photos,
    add_photos_to_slot,
    remove_slot_photo,
)

st.set_page_config(
    page_title=f"Lot Map · {t('title')}",
    page_icon="🅿️",
    layout="wide",
)

active_user = render_active_user_selector()
enforce_page_access("lot_map")
current_actor_name = (active_user or {}).get("full_name") or "Francesco Brazzale"

st.markdown("## 🅿️ Lot Map")
st.caption("Click any spot on the map to place `+` and sync coordinates, or click a vehicle badge to select it.")


@st.cache_data(show_spinner=False)
def _load_image_data_uri(img_path_str: str, mtime_ns: int) -> str:
    p = Path(img_path_str)
    ext = p.suffix.lower().lstrip(".")
    mime_map = {
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "png": "image/png",
        "webp": "image/webp",
    }
    mime = mime_map.get(ext, "image/jpeg")
    b64 = base64.b64encode(p.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _get_cached_map_uri(img_path: Path | None) -> str | None:
    if img_path is None or not img_path.exists():
        return None
    stat = img_path.stat()
    return _load_image_data_uri(str(img_path.resolve()), stat.st_mtime_ns)


def _parse_xy_text(raw_val: Any) -> dict[str, float] | None:
    txt = str(raw_val or "").strip()
    if not txt:
        return None
    try:
        data = json.loads(txt)
        if isinstance(data, dict) and "x" in data and "y" in data:
            return {
                "x": max(1.0, min(99.0, round(float(data["x"]), 1))),
                "y": max(1.0, min(99.0, round(float(data["y"]), 1))),
            }
    except Exception:
        pass
    cleaned = txt.replace(";", ",").replace(" ", ",")
    parts = [p for p in cleaned.split(",") if p]
    if len(parts) >= 2:
        try:
            return {
                "x": max(1.0, min(99.0, round(float(parts[0]), 1))),
                "y": max(1.0, min(99.0, round(float(parts[1]), 1))),
            }
        except Exception:
            pass
    return None


def _reset_relocate_state() -> None:
    st.session_state["lot_relocate_active"] = False
    st.session_state.pop("lot_relocate_slot_id", None)
    st.session_state.pop("lot_relocate_pending_xy", None)


def _sync_picked_xy():
    parsed = _parse_xy_text(st.session_state.get("lot_picked_xy_input"))
    if parsed:
        prev_xy = st.session_state.get("lot_pin_xy")
        st.session_state["lot_pin_xy"] = parsed
        st.session_state["lot_pin_active"] = True
        if st.session_state.get("lot_relocate_active"):
            st.session_state["lot_add_spot_open"] = False
            if prev_xy != parsed:
                st.session_state["lot_relocate_pending_xy"] = parsed
        else:
            if prev_xy != parsed:
                st.session_state["lot_add_spot_open"] = True


def _sync_clicked_slot_id():
    qp_val = ""
    try:
        qp_val = str(st.query_params.get("lot_click_slot") or "").strip()
    except Exception:
        qp_val = ""
    bridge_val = str(st.session_state.get("lot_quick_slot_id_bridge") or "").strip()
    target_id = bridge_val or qp_val
    if not target_id:
        return
    slots = ensure_lot_slots_initialized()
    matched = next((s for s in slots if str(s.get("id") or "").strip() == target_id), None)
    if not matched:
        matched = next(
            (
                s for s in slots
                if str(s.get("slot_code") or "").strip().lower() == target_id.lower()
                or str(s.get("vehicle_id") or "").strip() == target_id
            ),
            None,
        )
    if matched:
        m_id = matched.get("id")
        st.session_state["lot_preferred_slot_id"] = m_id
        st.session_state["lot_selected_slot_id"] = m_id
        st.session_state["lot_dropdown_nonce"] = safe_int(st.session_state.get("lot_dropdown_nonce"), 0) + 1
        st.session_state["lot_quick_slot_id_bridge"] = ""
        st.session_state["lot_add_spot_open"] = False
        st.session_state["lot_pin_active"] = False
        if str(st.session_state.get("lot_relocate_slot_id") or "") != str(m_id):
            _reset_relocate_state()
        try:
            if "lot_click_slot" in st.query_params:
                del st.query_params["lot_click_slot"]
        except Exception:
            pass
    elif qp_val and not bridge_val:
        try:
            if "lot_click_slot" in st.query_params:
                del st.query_params["lot_click_slot"]
        except Exception:
            pass


def _compute_layout(
    slots: list[dict],
    cluster_enabled: bool,
    cluster_radius_pct: float = 2.5,
) -> tuple[list[dict], list[dict]]:
    items: list[dict] = []
    for idx, s in enumerate(slots):
        bx = max(1.0, min(99.0, float(s.get("x_pct") or 50.0)))
        by = max(1.0, min(99.0, float(s.get("y_pct") or 50.0)))
        items.append({
            "slot": s,
            "idx": idx,
            "base_x": bx,
            "base_y": by,
            "vis_x": bx,
            "vis_y": by,
            "cluster_id": None,
        })

    offsets = [(2.0, -1.1), (-2.0, -1.1), (2.0, 1.3), (-2.0, 1.3)]
    for i in range(len(items)):
        for j in range(i):
            dx = items[i]["vis_x"] - items[j]["vis_x"]
            dy = items[i]["vis_y"] - items[j]["vis_y"]
            if (dx * dx + dy * dy) ** 0.5 < 2.1:
                ox, oy = offsets[i % 4]
                items[i]["vis_x"] = max(1.5, min(98.5, round(items[i]["base_x"] + ox, 1)))
                items[i]["vis_y"] = max(1.5, min(98.5, round(items[i]["base_y"] + oy, 1)))

    if not cluster_enabled:
        return items, []

    visited = [False] * len(items)
    clusters: list[dict] = []
    r2 = cluster_radius_pct * cluster_radius_pct

    for i in range(len(items)):
        if visited[i]:
            continue
        group = [i]
        visited[i] = True
        for j in range(i + 1, len(items)):
            if visited[j]:
                continue
            dx = items[i]["base_x"] - items[j]["base_x"]
            dy = items[i]["base_y"] - items[j]["base_y"]
            if (dx * dx + dy * dy) <= r2:
                group.append(j)
                visited[j] = True

        if len(group) >= 2:
            cid = f"cl-{len(clusters) + 1}"
            members = [items[k]["slot"] for k in group]
            vids = [str(m.get("vehicle_id") or "").strip() for m in members if str(m.get("vehicle_id") or "").strip()]
            for k in group:
                items[k]["cluster_id"] = cid
            clusters.append({
                "id": cid,
                "x_pct": round(sum(items[k]["base_x"] for k in group) / len(group), 1),
                "y_pct": round(sum(items[k]["base_y"] for k in group) / len(group), 1),
                "count": len(members),
                "label": f"{len(vids)} RV" if vids else f"{len(members)}+",
                "members": members,
            })

    return items, clusters


def _render_visual_map(
    img_path: Path | None,
    slots: list[dict],
    highlight_ids: set,
    selected_id: Any,
    zoom_pct: int = 100,
    pan_x: float = 50.0,
    pan_y: float = 50.0,
    show_empty_plus: bool = True,
    cluster_enabled: bool = True,
):
    data_uri = _get_cached_map_uri(img_path)
    if not data_uri:
        st.warning(
            "Clean lot map JPEG image (`lot_map_clean.jpeg` or `lot_map_clean.jpg`) was not found in `rv-organize`."
        )
        return

    visible_slots = [
        s for s in slots
        if str(s.get("vehicle_id") or "").strip()
        or show_empty_plus
        or (s.get("id") in highlight_ids or s.get("id") == selected_id)
    ]

    effective_cluster = cluster_enabled and (zoom_pct < 150)
    items, clusters = _compute_layout(visible_slots, cluster_enabled=effective_cluster)

    markers_html = []
    for item in items:
        s = item["slot"]
        sid = s.get("id")
        code = str(s.get("slot_code") or "SLOT")
        vid = str(s.get("vehicle_id") or "").strip()
        status = str(s.get("lot_status") or "empty").lower()
        depth = safe_int(s.get("depth"), 1)
        x_pct = item["vis_x"]
        y_pct = item["vis_y"]
        is_hi = (sid in highlight_ids) or (sid == selected_id)

        if item["cluster_id"] and not is_hi:
            continue

        if status == "empty" or not vid:
            bg, border, fg = "rgba(30, 41, 59, 0.90)", ("#38bdf8" if is_hi else "#94a3b8"), "#f8fafc"
            label = "+"
            title = f"{code} (D{depth}) — Empty +"
            z_base = 10
        elif status == "in_shop":
            bg, border, fg = "rgba(217, 119, 6, 0.95)", ("#fef08a" if is_hi else "#fde047"), "#ffffff"
            label = f"🔧{vid}"
            title = f"{code} (D{depth}) — #{vid} IN SHOP ({s.get('vehicle_model') or ''})"
            z_base = 16
        else:
            bg, border, fg = "rgba(22, 163, 74, 0.95)", ("#ffffff" if is_hi else "#bbf7d0"), "#ffffff"
            label = f"{vid}·D{depth}" if depth > 1 else vid
            title = f"{code} (D{depth}) — #{vid} ({s.get('vehicle_model') or ''})"
            z_base = 15

        transform_css = "translate(-50%, -50%) scale(1.16)" if is_hi else "translate(-50%, -50%)"
        shadow_css = "0 0 0 3px #facc15, 0 4px 12px rgba(0,0,0,0.7)" if is_hi else "0 2px 5px rgba(0,0,0,0.55)"
        z_idx = 28 if is_hi else z_base
        sid_attr = str(sid or "").replace('"', "&quot;")

        markers_html.append(
            f'<div class="lot-slot-marker" data-slot-id="{sid_attr}" title="{title}" style="'
            f"position:absolute;left:{x_pct}%;top:{y_pct}%;transform:{transform_css};"
            f"box-shadow:{shadow_css};z-index:{z_idx};background:{bg};color:{fg};"
            f"border:2px solid {border};border-radius:6px;padding:1px 5px;font-size:10.5px;"
            f'font-weight:700;line-height:1.2;white-space:nowrap;cursor:pointer;user-select:none;">{label}</div>'
        )

    for cl in clusters:
        has_hi = any((m.get("id") in highlight_ids) or (m.get("id") == selected_id) for m in cl["members"])
        summary = ", ".join(
            f"#{m.get('vehicle_id')} ({m.get('slot_code')} D{safe_int(m.get('depth'), 1)})"
            if str(m.get("vehicle_id") or "").strip()
            else f"+ ({m.get('slot_code')} D{safe_int(m.get('depth'), 1)})"
            for m in cl["members"]
        )
        first_id = str(cl["members"][0].get("id") or "").replace('"', "&quot;")
        cl_border = "#facc15" if has_hi else "#e2e8f0"
        cl_z = 26 if has_hi else 18
        cl_cnt = cl["count"]
        cl_lbl = cl["label"]
        cl_x = cl["x_pct"]
        cl_y = cl["y_pct"]

        markers_html.append(
            f'<div class="lot-cluster-marker" data-first-slot-id="{first_id}" '
            f'title="Cluster ({cl_cnt}): {summary}" style="'
            f"position:absolute;left:{cl_x}%;top:{cl_y}%;transform:translate(-50%,-50%);"
            f"background:rgba(15,23,42,0.95);color:#fde047;border:2px solid {cl_border};"
            f"border-radius:8px;padding:2px 6px;font-size:10.5px;font-weight:800;line-height:1.2;"
            f'white-space:nowrap;box-shadow:0 2px 8px rgba(0,0,0,0.65);z-index:{cl_z};cursor:pointer;user-select:none;">'
            f"{cl_lbl}</div>"
        )

    pin_active = bool(st.session_state.get("lot_pin_active"))
    pin = st.session_state.get("lot_pin_xy") if pin_active else None
    pin_html = ""
    if pin_active and isinstance(pin, dict) and "x" in pin and "y" in pin:
        px, py = float(pin["x"]), float(pin["y"])
        pin_html = (
            f'<div id="lot-live-plus-pin" title="Selected spot ({px}%, {py}%)" style="'
            f"position:absolute;left:{px}%;top:{py}%;transform:translate(-50%,-50%) scale(1.15);"
            f"background:rgba(2,132,199,0.96);color:#ffffff;border:2px solid #facc15;"
            f"border-radius:8px;padding:2px 7px;font-size:12px;font-weight:800;"
            f'box-shadow:0 0 0 3px rgba(250,204,21,0.45),0 4px 12px rgba(0,0,0,0.65);z-index:32;pointer-events:none;display:block;">+</div>'
        )

    scale = max(1.0, min(3.0, float(zoom_pct) / 100.0))
    max_pan = 50.0 * (scale - 1.0) / scale if scale > 1.0 else 0.0
    c_pan_x = max(50.0 - max_pan, min(50.0 + max_pan, float(pan_x)))
    c_pan_y = max(50.0 - max_pan, min(50.0 + max_pan, float(pan_y)))
    tx = (50.0 - c_pan_x) * (scale - 1.0)
    ty = (50.0 - c_pan_y) * (scale - 1.0)

    html_block = f"""
    <div id="lot-map-viewport" style="
        position:relative;width:100%;max-width:980px;margin:0 auto;
        border-radius:12px;overflow:hidden;border:1px solid rgba(148,163,184,0.35);background:#0f172a;
    ">
        <div id="lot-map-canvas" style="
            position:relative;width:100%;
            transform:translate3d({tx:.2f}%, {ty:.2f}%, 0) scale({scale:.3f});
            transform-origin:50% 50%;
            transition:transform 0.14s ease-out;
            cursor:crosshair;
            will-change:transform;
        ">
            <img id="lot-map-img" src="{data_uri}" style="display:block;width:100%;height:auto;" alt="Lot Map" />
            {pin_html}
            {''.join(markers_html)}
        </div>
    </div>
    <script>
    (function() {{
        const img = document.getElementById("lot-map-img");
        const canvas = document.getElementById("lot-map-canvas");
        if (!img || !canvas) return;

        let pin = document.getElementById("lot-live-plus-pin");
        if (!pin) {{
            pin = document.createElement("div");
            pin.id = "lot-live-plus-pin";
            pin.textContent = "+";
            pin.style.cssText = "position:absolute;left:50%;top:50%;transform:translate(-50%,-50%) scale(1.15);background:rgba(2,132,199,0.96);color:#fff;border:2px solid #facc15;border-radius:8px;padding:2px 7px;font-size:12px;font-weight:800;box-shadow:0 0 0 3px rgba(250,204,21,0.45),0 4px 12px rgba(0,0,0,0.65);z-index:32;pointer-events:none;display:none;";
            canvas.appendChild(pin);
        }}
        if (!{str(pin_active).lower()}) {{
            pin.style.display = "none";
        }}

        function setInputValue(inputEl, val) {{
            const nativeSetter = Object.getOwnPropertyDescriptor(window.parent.HTMLInputElement.prototype, "value").set;
            nativeSetter.call(inputEl, val);
            inputEl.dispatchEvent(new Event("input", {{ bubbles: true }}));
            inputEl.dispatchEvent(new Event("change", {{ bubbles: true }}));
            inputEl.dispatchEvent(new KeyboardEvent("keydown", {{ key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true }}));
            inputEl.dispatchEvent(new Event("blur", {{ bubbles: true }}));
        }}

        function findParentInputByLabel(targetSubstr) {{
            const pDoc = window.parent.document;
            const inputs = Array.from(pDoc.querySelectorAll('input[type="text"]'));
            const byAria = inputs.find(el => ((el.getAttribute("aria-label") || "").toLowerCase().includes(targetSubstr)));
            if (byAria) return byAria;

            const labels = Array.from(pDoc.querySelectorAll("label"));
            const matchLabel = labels.find(lbl => ((lbl.textContent || "").toLowerCase().includes(targetSubstr)));
            if (matchLabel) {{
                const forId = matchLabel.getAttribute("for");
                if (forId) {{
                    const linked = pDoc.getElementById(forId);
                    if (linked && linked.tagName === "INPUT") return linked;
                }}
                const container = matchLabel.closest('[data-testid="stTextInput"]') || matchLabel.parentElement;
                if (container) {{
                    const inner = container.querySelector('input[type="text"]');
                    if (inner) return inner;
                }}
            }}
            return null;
        }}

        function pushCoordsToStreamlit(xyStr) {{
            try {{
                const target = findParentInputByLabel("clicked spot") || findParentInputByLabel("x%, y%");
                if (target) {{
                    setInputValue(target, xyStr);
                    return true;
                }}
            }} catch (err) {{}}
            return false;
        }}

        function pushSelectedSlotToStreamlit(slotId) {{
            if (!slotId) return false;
            try {{
                const url = new URL(window.parent.location.href);
                url.searchParams.set("lot_click_slot", String(slotId));
                window.parent.history.replaceState({{}}, "", url.toString());
            }} catch (e) {{}}
            try {{
                const slotInput = findParentInputByLabel("quick-select slot id");
                if (slotInput) {{
                    setInputValue(slotInput, String(slotId));
                    return true;
                }}
            }} catch (err) {{}}
            return false;
        }}

        canvas.querySelectorAll(".lot-slot-marker").forEach(marker => {{
            marker.addEventListener("click", function(ev) {{
                ev.stopPropagation();
                if (pin) pin.style.display = "none";
                const sid = marker.getAttribute("data-slot-id") || "";
                const synced = pushSelectedSlotToStreamlit(sid);
                const statusEl = document.getElementById("lot-click-status");
                if (statusEl) {{
                    statusEl.textContent = synced
                        ? "Selected: " + marker.textContent.trim()
                        : "Clicked: " + marker.textContent.trim();
                }}
            }});
        }});

        canvas.querySelectorAll(".lot-cluster-marker").forEach(clMarker => {{
            clMarker.addEventListener("click", function(ev) {{
                ev.stopPropagation();
                if (pin) pin.style.display = "none";
                const firstId = clMarker.getAttribute("data-first-slot-id") || "";
                pushSelectedSlotToStreamlit(firstId);
                const statusEl = document.getElementById("lot-click-status");
                if (statusEl) {{
                    statusEl.textContent = clMarker.getAttribute("title") || "";
                }}
            }});
        }});

        img.addEventListener("click", function(ev) {{
            const rect = img.getBoundingClientRect();
            if (!rect.width || !rect.height) return;
            const xPct = Math.max(1.0, Math.min(99.0, Math.round(((ev.clientX - rect.left) / rect.width) * 1000) / 10));
            const yPct = Math.max(1.0, Math.min(99.0, Math.round(((ev.clientY - rect.top) / rect.height) * 1000) / 10));

            pin.style.display = "block";
            pin.style.left = xPct + "%";
            pin.style.top = yPct + "%";
            pin.title = "Spot (" + xPct + "%, " + yPct + "%)";

            const xyStr = xPct + ", " + yPct;
            const synced = pushCoordsToStreamlit(xyStr);
            try {{ window.parent.navigator.clipboard.writeText(xyStr); }} catch (e) {{}}

            const statusEl = document.getElementById("lot-click-status");
            if (statusEl) {{
                statusEl.textContent = synced
                    ? "Spot: " + xyStr + " (synced)"
                    : "Spot: " + xyStr + " (copied — Ctrl+V)";
            }}
        }});
    }})();
    </script>
    <div id="lot-click-status" style="
        max-width:980px;margin:6px auto 0 auto;font-size:12px;color:#94a3b8;text-align:center;
    ">Click any spot to place `+`, or click a badge to select it.</div>
    """
    st.components.v1.html(html_block, height=850, scrolling=False)


@live_polling_fragment(run_every=30)
def _render_live_lot_map(actor_name: str):
    _sync_picked_xy()
    _sync_clicked_slot_id()
    slots = ensure_lot_slots_initialized()
    img_path = get_lot_map_image_path()

    s_col1, s_col2, z_col, c_col, e_col = st.columns([2.2, 1.3, 1.1, 1.2, 1.2])
    with s_col1:
        search_q = st.text_input(
            "🔍 Search Vehicle ID, Model, Specs, or RO #",
            placeholder="e.g. 7891, Jayco, RO-1042...",
            key="lot_map_search_input",
        )
    with s_col2:
        status_filter = st.selectbox(
            "Filter",
            ["All Slots", "Parked Only", "In Shop Only", "Empty (+) Only"],
            key="lot_map_status_filter",
        )
    with z_col:
        zoom_pct = st.selectbox("Zoom", [100, 125, 150, 200], index=0, format_func=lambda z: f"{z}%", key="lot_map_zoom_sel")
    with c_col:
        cluster_enabled = st.toggle("Cluster", value=True, key="lot_map_cluster_toggle")
    with e_col:
        show_empty_plus = st.toggle("Empty (+)", value=True, key="lot_map_show_empty_toggle")

    matches = search_lot_vehicles(slots, search_q)
    highlight_ids = {m.get("id") for m in matches}

    filtered_slots = []
    for s in slots:
        vid = str(s.get("vehicle_id") or "").strip()
        st_val = str(s.get("lot_status") or "empty").lower()
        if status_filter == "Parked Only" and not (vid and st_val == "parked"):
            continue
        if status_filter == "In Shop Only" and not (vid and st_val == "in_shop"):
            continue
        if status_filter == "Empty (+) Only" and vid:
            continue
        filtered_slots.append(s)

    selected_slot = None
    sel_id = None
    if filtered_slots:
        def _fmt_slot_option(slot_rec: dict) -> str:
            code = slot_rec.get("slot_code") or "SLOT"
            depth = safe_int(slot_rec.get("depth"), 1)
            vid = str(slot_rec.get("vehicle_id") or "").strip()
            st_val = str(slot_rec.get("lot_status") or "empty").lower()
            if not vid:
                return f"[+] {code} (D{depth}) — {slot_rec.get('zone')}"
            icon = "🔧" if st_val == "in_shop" else "🚐"
            model_short = f" · {slot_rec.get('vehicle_model')}" if slot_rec.get("vehicle_model") else ""
            return f"{icon} {code} (D{depth}) — #{vid}{model_short}"

        preferred_id = st.session_state.pop("lot_preferred_slot_id", None)
        if preferred_id is None and matches:
            preferred_id = matches[0].get("id")
        if preferred_id is None and st.session_state.get("lot_selected_slot_id") is not None:
            preferred_id = st.session_state.get("lot_selected_slot_id")

        default_slot_idx = 0
        if preferred_id is not None:
            for idx, fs in enumerate(filtered_slots):
                if str(fs.get("id") or "").strip() == str(preferred_id).strip():
                    default_slot_idx = idx
                    break

        dropdown_nonce = safe_int(st.session_state.get("lot_dropdown_nonce"), 0)
        with st.expander("📍 Selected Slot & Quick Actions", expanded=True):
            selected_slot = st.selectbox(
                "Slot / Vehicle",
                filtered_slots,
                index=default_slot_idx,
                format_func=_fmt_slot_option,
                key=f"lot_map_selected_slot_{dropdown_nonce}",
            )
            sel_id = selected_slot.get("id")
            st.session_state["lot_selected_slot_id"] = sel_id
            st.session_state["lot_map_selected_slot"] = selected_slot

    parsed_input_xy = _parse_xy_text(st.session_state.get("lot_picked_xy_input"))
    if "lot_pin_active" not in st.session_state:
        st.session_state["lot_pin_active"] = False
    pin_xy = parsed_input_xy or st.session_state.get("lot_pin_xy") or {"x": 50.0, "y": 50.0}
    st.session_state["lot_pin_xy"] = pin_xy

    if matches:
        pan_x = float(matches[0].get("x_pct") or 50.0)
        pan_y = float(matches[0].get("y_pct") or 50.0)
    elif selected_slot is not None:
        pan_x = float(selected_slot.get("x_pct") or 50.0)
        pan_y = float(selected_slot.get("y_pct") or 50.0)
    else:
        pan_x = float(pin_xy.get("x") or 50.0)
        pan_y = float(pin_xy.get("y") or 50.0)

    if search_q.strip():
        if matches:
            for m in matches:
                blockers = get_blocking_vehicles_in_lane(slots, m)
                blocker_txt = ""
                if blockers:
                    b_list = ", ".join(f"#{b.get('vehicle_id')} ({b.get('slot_code')} D{b.get('depth')})" for b in blockers)
                    blocker_txt = f" · ⚠️ **Blocked by:** {b_list}"
                st.success(
                    f"**#{m.get('vehicle_id')}** — {m.get('vehicle_model') or 'N/A'} · "
                    f"**Slot:** `{m.get('slot_code')}` ({m.get('zone')} · {m.get('lane')} · D{m.get('depth')}) · "
                    f"**Status:** `{str(m.get('lot_status') or '').upper()}`{blocker_txt}"
                )
                m_photos = get_slot_photos(m)
                if m_photos:
                    with st.expander(f"📸 Photos for #{m.get('vehicle_id')} ({len(m_photos)})", expanded=True):
                        p_cols = st.columns(min(4, len(m_photos)))
                        for p_idx, p_file in enumerate(m_photos):
                            with p_cols[p_idx % len(p_cols)]:
                                st.image(p_file, caption=f"#{m.get('vehicle_id')} · Photo {p_idx + 1}", use_container_width=True)
        else:
            st.warning(f"No vehicle found matching `{search_q.strip()}`.")

    parked_n = sum(1 for s in slots if str(s.get("lot_status") or "").lower() == "parked" and str(s.get("vehicle_id") or "").strip())
    in_shop_n = sum(1 for s in slots if str(s.get("lot_status") or "").lower() == "in_shop" and str(s.get("vehicle_id") or "").strip())
    empty_n = sum(1 for s in slots if not str(s.get("vehicle_id") or "").strip())

    clear_msg = st.session_state.pop("lot_clear_feedback", None)
    if clear_msg:
        st.success(clear_msg)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("🅿️ Parked", str(parked_n))
    m2.metric("🔧 In Shop", str(in_shop_n))
    m3.metric("➕ Open (+)", str(empty_n))
    m4.metric("📍 Slots", str(len(slots)))

    left_col, right_col = st.columns([1.38, 1.0], gap="large")

    with left_col:
        _render_visual_map(
            img_path=img_path,
            slots=slots,
            highlight_ids=highlight_ids,
            selected_id=sel_id,
            zoom_pct=zoom_pct,
            pan_x=pan_x,
            pan_y=pan_y,
            show_empty_plus=show_empty_plus,
            cluster_enabled=cluster_enabled,
        )

    with right_col:
        if "lot_picked_xy_pending" in st.session_state:
            st.session_state["lot_picked_xy_input"] = st.session_state.pop("lot_picked_xy_pending")
        elif "lot_picked_xy_input" not in st.session_state:
            st.session_state["lot_picked_xy_input"] = f"{pin_xy['x']}, {pin_xy['y']}"

        xy_col1, xy_col2 = st.columns([3.4, 1.0])
        with xy_col1:
            st.text_input(
                "Clicked Spot (X%, Y%)",
                key="lot_picked_xy_input",
                on_change=_sync_picked_xy,
            )
        with xy_col2:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            if st.button("🧹 Pin", key="lot_clear_pin_btn", help="Hide temporary '+' pin", use_container_width=True):
                st.session_state["lot_pin_active"] = False
                st.session_state["lot_add_spot_open"] = False
                _reset_relocate_state()
                st.rerun()
        st.text_input(
            "Quick-Select Slot ID",
            key="lot_quick_slot_id_bridge",
            on_change=_sync_clicked_slot_id,
            label_visibility="collapsed",
        )

        add_spot_open = bool(st.session_state.get("lot_add_spot_open", False))
        if not add_spot_open:
            if st.button("➕ Add Vehicle at Clicked Spot", key="lot_open_add_spot_btn", use_container_width=True):
                st.session_state["lot_add_spot_open"] = True
                st.rerun()
        else:
            hdr_c1, hdr_c2 = st.columns([4.0, 1.0])
            with hdr_c1:
                st.markdown("#### ➕ Add Vehicle at Clicked Spot")
            with hdr_c2:
                if st.button("✖️", key="lot_close_add_spot_btn", help="Hide form"):
                    st.session_state["lot_add_spot_open"] = False
                    st.rerun()

            with st.form("lot_add_at_clicked_spot_form", clear_on_submit=True):
                c_code, c_depth = st.columns([2.2, 1.0])
                with c_code:
                    new_slot_code = st.text_input("Spot Label", placeholder="e.g. SPOT-1")
                with c_depth:
                    new_depth = st.number_input("Depth", min_value=1, max_value=10, value=1, step=1)

                c_zone, c_lane = st.columns(2)
                with c_zone:
                    new_zone = st.text_input("Zone", value="Yard")
                with c_lane:
                    new_lane = st.text_input("Lane", value="Lane 1")

                new_vid = st.text_input("Vehicle ID (4 digits)", max_chars=4, placeholder="e.g. 7891")
                new_model = st.text_input("Make / Model", placeholder="e.g. 2022 Jayco Redhawk 26M")
                new_specs = st.text_input("Specs", placeholder="e.g. Class C, 28ft, slide-out")
                c_ro, c_notes = st.columns(2)
                with c_ro:
                    new_ro = st.text_input("RO #", placeholder="optional")
                with c_notes:
                    new_notes = st.text_input("Notes", placeholder="e.g. lockbox #4")

                add_veh_btn = st.form_submit_button("➕ Add Here", type="primary", use_container_width=True)

            if add_veh_btn:
                try:
                    latest_xy = _parse_xy_text(st.session_state.get("lot_picked_xy_input")) or pin_xy
                    auto_code = str(new_slot_code or "").strip().upper() or f"SPOT-{len(slots) + 1:02d}"
                    created_slot = create_custom_lot_slot(
                        slot_code=auto_code,
                        zone=new_zone,
                        lane=new_lane,
                        depth=int(new_depth),
                        x_pct=float(latest_xy["x"]),
                        y_pct=float(latest_xy["y"]),
                        actor_name=actor_name,
                    )
                    if str(new_vid or "").strip():
                        assign_vehicle_to_slot(
                            slot_id=created_slot.get("id"),
                            vehicle_id=new_vid,
                            vehicle_model=new_model,
                            vehicle_specs=new_specs,
                            ro_number=new_ro,
                            notes=new_notes,
                            actor_name=actor_name,
                            lot_status="parked",
                        )
                    st.session_state["lot_add_spot_open"] = False
                    st.session_state["lot_preferred_slot_id"] = created_slot.get("id")
                    st.session_state["lot_dropdown_nonce"] = safe_int(st.session_state.get("lot_dropdown_nonce"), 0) + 1
                    st.success(f"Added `{auto_code}` at ({latest_xy['x']}%, {latest_xy['y']}%).")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

        if selected_slot is not None:
            sel_vid = str(selected_slot.get("vehicle_id") or "").strip()
            sel_status = str(selected_slot.get("lot_status") or "empty").lower()
            blockers = get_blocking_vehicles_in_lane(slots, selected_slot)

            st.divider()
            st.markdown(
                f"**`{selected_slot.get('slot_code')}`** · {selected_slot.get('zone')} · "
                f"{selected_slot.get('lane')} · D{safe_int(selected_slot.get('depth'), 1)}"
            )
            if blockers:
                b_str = ", ".join(f"#{b.get('vehicle_id')} ({b.get('slot_code')})" for b in blockers)
                st.warning(f"⚠️ Blocked by: **{b_str}**")

            if not sel_vid:
                with st.form("lot_create_vehicle_existing_slot_form", clear_on_submit=True):
                    ex_vid = st.text_input("Vehicle ID (4 digits)", max_chars=4)
                    ex_model = st.text_input("Make / Model")
                    ex_specs = st.text_input("Specs")
                    c_ero, c_enotes = st.columns(2)
                    with c_ero:
                        ex_ro = st.text_input("RO #")
                    with c_enotes:
                        ex_notes = st.text_input("Notes")
                    ex_sub = st.form_submit_button("💾 Assign to `+`", use_container_width=True)
                if ex_sub:
                    try:
                        assign_vehicle_to_slot(
                            slot_id=sel_id,
                            vehicle_id=ex_vid,
                            vehicle_model=ex_model,
                            vehicle_specs=ex_specs,
                            ro_number=ex_ro,
                            notes=ex_notes,
                            actor_name=actor_name,
                            lot_status="parked",
                        )
                        st.success(f"#{ex_vid.strip()} assigned to `{selected_slot.get('slot_code')}`.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

                if st.button("🗑️ Delete Empty `+`", key="lot_del_empty_slot_btn", type="primary", use_container_width=True):
                    try:
                        try:
                            delete_empty_lot_slot(sel_id)
                        except Exception:
                            delete_lot_slot(sel_id)
                        st.session_state.pop("lot_preferred_slot_id", None)
                        st.session_state.pop("lot_selected_slot_id", None)
                        st.session_state["lot_dropdown_nonce"] = safe_int(st.session_state.get("lot_dropdown_nonce"), 0) + 1
                        st.session_state["lot_pin_active"] = False
                        st.session_state["lot_clear_feedback"] = f"Deleted `{selected_slot.get('slot_code')}`."
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))
            else:
                st.markdown(f"**🚐 `#{sel_vid}`** · `{sel_status.upper()}`")
                a1, a2, a3 = st.columns(3)
                with a1:
                    if sel_status != "in_shop":
                        if st.button("🔧 In Shop", key="lot_in_shop_btn", use_container_width=True):
                            try:
                                mark_vehicle_in_shop(sel_id, actor_name=actor_name)
                                st.rerun()
                            except Exception as exc:
                                st.error(str(exc))
                    else:
                        if st.button("🅿️ To Lot", key="lot_back_to_lot_btn", use_container_width=True):
                            try:
                                return_vehicle_to_lot(sel_id, actor_name=actor_name)
                                st.rerun()
                            except Exception as exc:
                                st.error(str(exc))
                with a2:
                    if st.button("✅ Delivered", key="lot_deliver_btn", use_container_width=True):
                        try:
                            deliver_and_clear_slot(sel_id, actor_name=actor_name)
                            delete_lot_slot(sel_id)
                            st.session_state.pop("lot_preferred_slot_id", None)
                            st.session_state.pop("lot_selected_slot_id", None)
                            st.session_state["lot_dropdown_nonce"] = safe_int(st.session_state.get("lot_dropdown_nonce"), 0) + 1
                            st.session_state["lot_add_spot_open"] = False
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))
                with a3:
                    st.caption(f"{selected_slot.get('updated_by') or '-'}")

                is_relocating_this = (
                    bool(st.session_state.get("lot_relocate_active"))
                    and str(st.session_state.get("lot_relocate_slot_id") or "") == str(sel_id)
                )

                if not is_relocating_this:
                    if st.button("📍 Move RV on Map", key="lot_start_relocate_btn", type="primary", use_container_width=True):
                        st.session_state["lot_relocate_active"] = True
                        st.session_state["lot_relocate_slot_id"] = sel_id
                        st.session_state["lot_add_spot_open"] = False
                        st.session_state["lot_pin_active"] = True
                        cur_xy = {
                            "x": round(float(selected_slot.get("x_pct") or 50.0), 1),
                            "y": round(float(selected_slot.get("y_pct") or 50.0), 1),
                        }
                        st.session_state["lot_pin_xy"] = cur_xy
                        st.session_state["lot_picked_xy_pending"] = f"{cur_xy['x']}, {cur_xy['y']}"
                        st.rerun()
                else:
                    pending_rel_xy = st.session_state.get("lot_relocate_pending_xy")
                    if pending_rel_xy:
                        try:
                            new_x = float(pending_rel_xy["x"])
                            new_y = float(pending_rel_xy["y"])
                            updated_s = update_slot_coordinates(sel_id, new_x, new_y, actor_name=actor_name)
                            _reset_relocate_state()
                            if updated_s:
                                st.session_state["lot_preferred_slot_id"] = updated_s.get("id")
                                st.session_state["lot_selected_slot_id"] = updated_s.get("id")
                                st.session_state["lot_dropdown_nonce"] = safe_int(st.session_state.get("lot_dropdown_nonce"), 0) + 1
                            st.success(f"Moved `#{sel_vid}` to ({new_x}%, {new_y}%).")
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))

                    rel_xy = _parse_xy_text(st.session_state.get("lot_picked_xy_input")) or pin_xy
                    st.info(
                        f"🎯 Click where you want to place **`#{sel_vid}`** on the map "
                        f"(current pin: `{rel_xy['x']}%, {rel_xy['y']}%`)."
                    )
                    rc1, rc2 = st.columns([2.0, 1.0])
                    with rc1:
                        if st.button("📌 Place at Coordinates", key="lot_confirm_relocate_btn", type="primary", use_container_width=True):
                            try:
                                target_xy = _parse_xy_text(st.session_state.get("lot_picked_xy_input")) or rel_xy
                                updated_s = update_slot_coordinates(sel_id, float(target_xy["x"]), float(target_xy["y"]), actor_name=actor_name)
                                _reset_relocate_state()
                                if updated_s:
                                    st.session_state["lot_preferred_slot_id"] = updated_s.get("id")
                                    st.session_state["lot_selected_slot_id"] = updated_s.get("id")
                                    st.session_state["lot_dropdown_nonce"] = safe_int(st.session_state.get("lot_dropdown_nonce"), 0) + 1
                                st.success(f"Moved `#{sel_vid}` to ({target_xy['x']}%, {target_xy['y']}%).")
                                st.rerun()
                            except Exception as exc:
                                st.error(str(exc))
                    with rc2:
                        if st.button("✖️ Cancel", key="lot_cancel_relocate_btn", use_container_width=True):
                            _reset_relocate_state()
                            st.rerun()

                open_targets = [s for s in slots if s.get("id") != sel_id and not str(s.get("vehicle_id") or "").strip()]
                if open_targets:
                    m_col1, m_col2 = st.columns([2.3, 1.0])
                    with m_col1:
                        dest_slot = st.selectbox(
                            "Move to Open Slot",
                            open_targets,
                            format_func=lambda x: f"{x.get('slot_code')} (D{safe_int(x.get('depth'), 1)}) · {x.get('lane')}",
                            key="lot_move_dest_select",
                            label_visibility="collapsed",
                        )
                    with m_col2:
                        if st.button("↔️ Move", key="lot_move_btn", use_container_width=True):
                            try:
                                move_vehicle_between_slots(from_slot_id=sel_id, to_slot_id=dest_slot.get("id"), actor_name=actor_name)
                                st.session_state["lot_preferred_slot_id"] = dest_slot.get("id")
                                st.session_state["lot_selected_slot_id"] = dest_slot.get("id")
                                st.session_state["lot_dropdown_nonce"] = safe_int(st.session_state.get("lot_dropdown_nonce"), 0) + 1
                                st.rerun()
                            except Exception as exc:
                                st.error(str(exc))

                slot_photos = get_slot_photos(selected_slot)
                with st.expander(f"📸 Vehicle Photos ({len(slot_photos)})", expanded=bool(slot_photos)):
                    if slot_photos:
                        cols = st.columns(min(3, len(slot_photos)))
                        for idx, p_path in enumerate(slot_photos):
                            with cols[idx % len(cols)]:
                                st.image(p_path, caption=f"Photo {idx + 1}", use_container_width=True)
                                if st.button("🗑️", key=f"del_photo_{sel_id}_{idx}", help="Remove this photo"):
                                    try:
                                        remove_slot_photo(sel_id, p_path, actor_name=actor_name)
                                        st.rerun()
                                    except Exception as exc:
                                        st.error(str(exc))

                    uploaded_imgs = st.file_uploader(
                        "Add photos (JPG, PNG, WEBP)",
                        type=["jpg", "jpeg", "png", "webp"],
                        accept_multiple_files=True,
                        key=f"lot_photo_uploader_{sel_id}",
                    )
                    if uploaded_imgs and st.button("📤 Save Photos", key=f"lot_save_photos_{sel_id}", use_container_width=True):
                        try:
                            add_photos_to_slot(sel_id, uploaded_imgs, actor_name=actor_name)
                            st.success("Photos saved to vehicle gallery.")
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))

                with st.expander("✏️ Edit Vehicle Details", expanded=False):
                    with st.form("lot_edit_vehicle_form"):
                        ed_vid = st.text_input("Vehicle ID (4 digits)", value=sel_vid, max_chars=4)
                        ed_model = st.text_input("Make / Model", value=selected_slot.get("vehicle_model") or "")
                        ed_specs = st.text_input("Specs", value=selected_slot.get("vehicle_specs") or "")
                        ed_ro = st.text_input("RO #", value=selected_slot.get("ro_number") or "")
                        ed_notes = st.text_input("Notes", value=selected_slot.get("notes") or "")
                        if st.form_submit_button("💾 Save", use_container_width=True):
                            try:
                                assign_vehicle_to_slot(
                                    slot_id=sel_id,
                                    vehicle_id=ed_vid,
                                    vehicle_model=ed_model,
                                    vehicle_specs=ed_specs,
                                    ro_number=ed_ro,
                                    notes=ed_notes,
                                    actor_name=actor_name,
                                    lot_status=sel_status if sel_status in ("parked", "in_shop") else "parked",
                                )
                                st.rerun()
                            except Exception as exc:
                                st.error(str(exc))

        with st.expander("🧹 Clear All Markers", expanded=False):
            if st.button("🗑️ Remove All Markers", key="lot_clear_all_btn", type="primary", use_container_width=True):
                try:
                    deleted_count = clear_all_lot_slots()
                    st.session_state.pop("lot_pin_xy", None)
                    st.session_state["lot_pin_active"] = False
                    st.session_state.pop("lot_preferred_slot_id", None)
                    st.session_state.pop("lot_selected_slot_id", None)
                    st.session_state.pop("lot_map_selected_slot", None)
                    st.session_state.pop("lot_quick_slot_id_bridge", None)
                    _reset_relocate_state()
                    st.session_state["lot_picked_xy_pending"] = "50.0, 50.0"
                    st.session_state["lot_dropdown_nonce"] = safe_int(st.session_state.get("lot_dropdown_nonce"), 0) + 1
                    try:
                        st.cache_data.clear()
                    except Exception:
                        pass
                    st.session_state["lot_clear_feedback"] = f"Removed {deleted_count} marker(s)."
                    try:
                        st.rerun(scope="app")
                    except TypeError:
                        st.rerun()
                except Exception as exc:
                    st.error(str(exc))

    active_rows = []
    for s in slots:
        vid = str(s.get("vehicle_id") or "").strip()
        if not vid:
            continue
        blockers = get_blocking_vehicles_in_lane(slots, s)
        blocked_by = ", ".join(f"#{b.get('vehicle_id')} ({b.get('slot_code')})" for b in blockers) or "-"
        active_rows.append({
            "Vehicle ID": vid,
            "Slot": s.get("slot_code") or "",
            "Zone": s.get("zone") or "",
            "Lane": s.get("lane") or "",
            "Depth": safe_int(s.get("depth"), 1),
            "Status": str(s.get("lot_status") or "parked").upper(),
            "Model": s.get("vehicle_model") or "",
            "Specs": s.get("vehicle_specs") or "",
            "RO #": s.get("ro_number") or "",
            "Blocked By": blocked_by,
            "Notes": s.get("notes") or "",
        })

    if active_rows:
        with st.expander(f"📋 Active Vehicles ({len(active_rows)})", expanded=False):
            st.dataframe(pd.DataFrame(active_rows), use_container_width=True, hide_index=True)


_render_live_lot_map(current_actor_name)

logo_path = APP_DIR / "beaver coach logo.webp"
if logo_path.exists():
    st.sidebar.image(str(logo_path), use_container_width=True)
else:
    logo_path_alt = APP_DIR / "beaver coach logo.webp.webp"
    if logo_path_alt.exists():
        st.sidebar.image(str(logo_path_alt), use_container_width=True)
    else:
        st.sidebar.markdown("### 🔧 Beaver Coach Sales")