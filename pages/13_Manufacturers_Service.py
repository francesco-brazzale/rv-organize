# pages/13_Manufacturers_Service.py - RV Manufacturers & Service Tech Support Directory
import re
from pathlib import Path
import streamlit as st
from utils import (
    db,
    enforce_page_access,
    get_active_user,
    get_rows,
    render_active_user_selector,
    save_record,
    save_uploaded_file,
    t,
)

st.set_page_config(
    page_title=f"Manufacturers & Service · {t('title')}",
    page_icon="📞",
    layout="wide",
)

active_user = render_active_user_selector()
enforce_page_access("manufacturers_service")
actor_name = (active_user or get_active_user()).get("full_name") or "Technician"

CATEGORIES = [
    "RV Manufacturer (OEM)",
    "Chassis & Axles",
    "HVAC & Water Heaters",
    "Appliances & Kitchen",
    "Electronics, Solar & Power",
    "Leveling, Slide-Outs & Awnings",
    "Generators",
    "Roof, Vents & Safety",
    "Local / Rep / Shop Contacts",
]

SEED_CONTACTS = [
    # --- RV Manufacturers (OEM) ---
    {"name": "Newmar (New Aire / Dutch Star / Ventana)", "category": "RV Manufacturer (OEM)", "phone": "(866) 290-5371", "ext": "", "email": "", "contact_person": "Tech Support", "notes": "Alternative line: (866) 290-4080. Have Coach # / VIN ready."},
    {"name": "Tiffin Motorhomes", "category": "RV Manufacturer (OEM)", "phone": "(256) 356-8661", "ext": "", "email": "", "contact_person": "Red Bay Service / Tech Support", "notes": "Direct service line: (256) 356-0261."},
    {"name": "Tiffin — Class B / Wayfarer", "category": "RV Manufacturer (OEM)", "phone": "(205) 487-4710", "ext": "6111", "email": "", "contact_person": "Greg Childers / David Miles (ext. 6733)", "notes": "Winfield, AL plant."},
    {"name": "Tiffin — Mobile Eye", "category": "RV Manufacturer (OEM)", "phone": "(256) 356-9005", "ext": "", "email": "", "contact_person": "Mobileye / Camera Systems", "notes": ""},
    {"name": "Entegra Coach", "category": "RV Manufacturer (OEM)", "phone": "(800) 517-9137", "ext": "", "email": "", "contact_person": "Tech Support", "notes": "Shop Dealer # 301694."},
    {"name": "Jayco", "category": "RV Manufacturer (OEM)", "phone": "(574) 825-5861", "ext": "", "email": "", "contact_person": "Customer & Tech Support", "notes": "Shop Dealer # 301694."},
    {"name": "Thor Motor Coach", "category": "RV Manufacturer (OEM)", "phone": "(877) 500-1020", "ext": "", "email": "", "contact_person": "Jimmy Mackin (541) 525-6017", "notes": "Replaces old (877) 855-2867."},
    {"name": "Monaco / Holiday Rambler (HR)", "category": "RV Manufacturer (OEM)", "phone": "(877) 332-9239", "ext": "", "email": "", "contact_person": "REV Recreation Group Tech Support", "notes": ""},
    {"name": "Fleetwood RV", "category": "RV Manufacturer (OEM)", "phone": "(800) 816-9825", "ext": "", "email": "", "contact_person": "REV Recreation Group Tech Support", "notes": ""},
    {"name": "Forest River (Main / Elkhart)", "category": "RV Manufacturer (OEM)", "phone": "(574) 825-7000", "ext": "", "email": "", "contact_person": "Corporate / Service", "notes": ""},
    {"name": "Forest River — Salem Pull Trailers", "category": "RV Manufacturer (OEM)", "phone": "(574) 535-2005", "ext": "", "email": "", "contact_person": "Erica Hosie", "notes": "Riverton/Salem line: (260) 593-2425."},
    {"name": "Coachmen RV", "category": "RV Manufacturer (OEM)", "phone": "(800) 453-6064", "ext": "", "email": "", "contact_person": "Customer / Tech Service", "notes": "Division of Forest River."},
    {"name": "Roadtrek", "category": "RV Manufacturer (OEM)", "phone": "(800) 663-0066", "ext": "", "email": "", "contact_person": "Class B Tech Support", "notes": ""},
    {"name": "Dynamax", "category": "RV Manufacturer (OEM)", "phone": "(574) 262-3474", "ext": "", "email": "", "contact_person": "Tech Support", "notes": "Ref code: 21790."},
    {"name": "Emerald Luxury Coaches", "category": "RV Manufacturer (OEM)", "phone": "(888) 675-8612", "ext": "", "email": "", "contact_person": "Service / Support", "notes": "Ref code: 21790."},
    {"name": "Black Series", "category": "RV Manufacturer (OEM)", "phone": "(833) 822-6737", "ext": "", "email": "", "contact_person": "Off-Road Trailer Support", "notes": ""},
    {"name": "NeXus RV", "category": "RV Manufacturer (OEM)", "phone": "(844) 348-6765", "ext": "", "email": "", "contact_person": "Service & Parts", "notes": ""},
    {"name": "Keystone RV", "category": "RV Manufacturer (OEM)", "phone": "(866) 425-4369", "ext": "", "email": "", "contact_person": "Owner / Dealer Support", "notes": ""},
    {"name": "Winnebago", "category": "RV Manufacturer (OEM)", "phone": "(800) 537-1885", "ext": "", "email": "", "contact_person": "Tech Support", "notes": "Shop Acct # 118627."},

    # --- Chassis & Axles ---
    {"name": "Freightliner Custom Chassis", "category": "Chassis & Axles", "phone": "(800) 385-4357", "ext": "", "email": "", "contact_person": "24/7 Factory Direct Support", "notes": "1-800-FTL-HELP."},
    {"name": "Spartan RV Chassis", "category": "Chassis & Axles", "phone": "(800) 393-8861", "ext": "", "email": "", "contact_person": "Chassis Tech Support", "notes": ""},
    {"name": "Tiffin — PowerGlide Chassis", "category": "Chassis & Axles", "phone": "(256) 356-8661", "ext": "", "email": "", "contact_person": "PowerGlide Chassis Support", "notes": ""},
    {"name": "Dexter Axle", "category": "Chassis & Axles", "phone": "(574) 295-7888", "ext": "", "email": "", "contact_person": "Axles, Brakes & Suspension", "notes": ""},
    {"name": "MORryde", "category": "Chassis & Axles", "phone": "(574) 293-1581", "ext": "", "email": "", "contact_person": "Suspension, Pin Boxes & Steps", "notes": ""},

    # --- HVAC & Water Heaters ---
    {"name": "Aqua-Hot Heating Systems", "category": "HVAC & Water Heaters", "phone": "(800) 685-4298", "ext": "", "email": "", "contact_person": "Hydronic Heating Tech Support", "notes": "Replaces old (303) 659-8221."},
    {"name": "Truma (Water Heater / Combi / Aventa)", "category": "HVAC & Water Heaters", "phone": "(855) 558-7862", "ext": "", "email": "", "contact_person": "Tech Support", "notes": "Elkhart office: (574) 208-6891."},
    {"name": "Coleman-Mach / Airxcel / RVP", "category": "HVAC & Water Heaters", "phone": "(316) 832-4357", "ext": "", "email": "", "contact_person": "HVAC Tech Support", "notes": ""},
    {"name": "Suburban (Airxcel)", "category": "HVAC & Water Heaters", "phone": "(423) 775-2131", "ext": "", "email": "", "contact_person": "Furnaces & Water Heaters", "notes": ""},
    {"name": "Fogatti (Tankless Water Heater)", "category": "HVAC & Water Heaters", "phone": "(877) 216-1818", "ext": "", "email": "", "contact_person": "Customer & Tech Support", "notes": ""},
    {"name": "Girard Water Heater (W/H)", "category": "HVAC & Water Heaters", "phone": "(866) 559-1221", "ext": "", "email": "", "contact_person": "Tankless Water Heater Support", "notes": ""},
    {"name": "Oasis / ITR (International Thermal Research)", "category": "HVAC & Water Heaters", "phone": "(800) 993-4420", "ext": "", "email": "", "contact_person": "Hydronic Heating Support", "notes": ""},
    {"name": "Rixen's Enterprises", "category": "HVAC & Water Heaters", "phone": "(503) 668-6090", "ext": "", "email": "", "contact_person": "Hydronic Heating (Sandy, OR)", "notes": "Local Oregon hydronic specialist."},

    # --- Appliances & Kitchen ---
    {"name": "Dometic (RV & Van General Support)", "category": "Appliances & Kitchen", "phone": "(888) 867-4188", "ext": "", "email": "customersupportcenter@dometic.com", "contact_person": "Tech & Warranty Support", "notes": "Alt: (800) 544-4881 | A/C: (800) 542-2477 | Fridges: (877) 663-8396 | Sanitation: (800) 321-9886."},
    {"name": "Norcold / Thetford", "category": "Appliances & Kitchen", "phone": "(800) 444-7210", "ext": "", "email": "", "contact_person": "Refrigerators & Sanitation", "notes": "Replaces old (800) 543-1219."},
    {"name": "Furrion", "category": "Appliances & Kitchen", "phone": "(800) 789-3341", "ext": "", "email": "", "contact_person": "Appliances & Electronics", "notes": ""},
    {"name": "Splendide / Westland Sales", "category": "Appliances & Kitchen", "phone": "(800) 356-0766", "ext": "", "email": "", "contact_person": "Washer / Dryer Support (Clackamas, OR)", "notes": ""},
    {"name": "Dinosaur Electronics", "category": "Appliances & Kitchen", "phone": "(541) 994-4344", "ext": "", "email": "", "contact_person": "Replacement Control Boards (Lincoln City, OR)", "notes": "Fridge, furnace & water heater boards."},

    # --- Electronics, Solar & Power ---
    {"name": "Intellitec", "category": "Electronics, Solar & Power", "phone": "(419) 965-3014", "ext": "", "email": "", "contact_person": "Multiplex & Power Control", "notes": ""},
    {"name": "Firefly Integrations", "category": "Electronics, Solar & Power", "phone": "(574) 825-4600", "ext": "", "email": "", "contact_person": "Multiplex Touchscreens & Modules", "notes": ""},
    {"name": "SilverLeaf Electronics", "category": "Electronics, Solar & Power", "phone": "(541) 967-8111", "ext": "", "email": "", "contact_person": "Coach Monitoring / Multiplex (Albany, OR)", "notes": ""},
    {"name": "Spyder Controls", "category": "Electronics, Solar & Power", "phone": "(866) 919-9092", "ext": "", "email": "", "contact_person": "Multiplex Systems (Tiffin / Newmar)", "notes": ""},
    {"name": "BMPRO", "category": "Electronics, Solar & Power", "phone": "(574) 333-3579", "ext": "", "email": "", "contact_person": "RV Control & Monitoring Systems", "notes": ""},
    {"name": "Mastervolt", "category": "Electronics, Solar & Power", "phone": "(800) 307-6702", "ext": "", "email": "", "contact_person": "Inverters & Chargers", "notes": "Note: Need authorization # from Thor when applicable."},
    {"name": "Victron Energy (Elkhart Tech/Dist.)", "category": "Electronics, Solar & Power", "phone": "(574) 773-0596", "ext": "", "email": "", "contact_person": "Inverters / Solar / MPPT", "notes": ""},
    {"name": "Battle Born / Dragonfly Energy", "category": "Electronics, Solar & Power", "phone": "(775) 493-4117", "ext": "111", "email": "", "contact_person": "Jesse (Reno, NV)", "notes": "LiFePO4 batteries."},
    {"name": "Renogy Lithium (Rep)", "category": "Electronics, Solar & Power", "phone": "(574) 294-2684", "ext": "", "email": "", "contact_person": "Dustin Moore", "notes": ""},
    {"name": "Magnum Energy (Sensata)", "category": "Electronics, Solar & Power", "phone": "(800) 553-6418", "ext": "", "email": "", "contact_person": "Inverter / Charger Tech Support", "notes": "Replaces old (425) 353-8833."},
    {"name": "Xantrex", "category": "Electronics, Solar & Power", "phone": "(800) 670-0707", "ext": "", "email": "", "contact_person": "Inverters & Solar", "notes": ""},
    {"name": "Progressive Dynamics", "category": "Electronics, Solar & Power", "phone": "(269) 781-4241", "ext": "", "email": "", "contact_person": "Converters & Power Panels", "notes": ""},
    {"name": "RiverPark", "category": "Electronics, Solar & Power", "phone": "(574) 522-7781", "ext": "", "email": "", "contact_person": "OEM Audio / Video / Infotainment", "notes": ""},
    {"name": "Winegard", "category": "Electronics, Solar & Power", "phone": "(319) 754-0738", "ext": "", "email": "", "contact_person": "TV Antennas, Satellite & Wi-Fi", "notes": ""},
    {"name": "SeeLeveL (Garnet Instruments)", "category": "Electronics, Solar & Power", "phone": "(800) 617-7384", "ext": "", "email": "", "contact_person": "Tank Level Monitors", "notes": ""},
    {"name": "Rear View Safety", "category": "Electronics, Solar & Power", "phone": "(800) 764-1028", "ext": "", "email": "", "contact_person": "Backup & Side Cameras", "notes": ""},
    {"name": "Starlink", "category": "Electronics, Solar & Power", "phone": "(888) 467-8275", "ext": "", "email": "", "contact_person": "888-GO-STARLINK", "notes": "Most technical support is handled via ticket in the Starlink app."},

    # --- Leveling, Slide-Outs & Awnings ---
    {"name": "Lippert (LCI) / Power Gear", "category": "Leveling, Slide-Outs & Awnings", "phone": "(574) 537-8900", "ext": "", "email": "customerservice@lci1.com", "contact_person": "Slide-Outs, Leveling & Chassis", "notes": "Power Gear: (866) 574-1688 | Direct: (432) 547-7378."},
    {"name": "Equalizer Systems", "category": "Leveling, Slide-Outs & Awnings", "phone": "(800) 846-9659", "ext": "", "email": "", "contact_person": "Hydraulic Leveling & Slide-Outs", "notes": ""},
    {"name": "HWH Corporation", "category": "Leveling, Slide-Outs & Awnings", "phone": "(563) 724-3396", "ext": "", "email": "", "contact_person": "Hydraulic Leveling & Slide-Outs", "notes": "Shop Cust # 977010200."},
    {"name": "Valid Manufacturing (Valid Levelers)", "category": "Leveling, Slide-Outs & Awnings", "phone": "(888) 632-6477", "ext": "", "email": "", "contact_person": "Air Leveling & Digital Dash", "notes": ""},
    {"name": "Girard Systems (Awnings)", "category": "Leveling, Slide-Outs & Awnings", "phone": "(800) 382-8442", "ext": "4036", "email": "", "contact_person": "Mark", "notes": "Power awnings & shades."},
    {"name": "Carefree of Colorado", "category": "Leveling, Slide-Outs & Awnings", "phone": "(800) 622-3230", "ext": "", "email": "", "contact_person": "Awnings & Slide Toppers", "notes": ""},
    {"name": "MCD Innovations (Shades)", "category": "Leveling, Slide-Outs & Awnings", "phone": "(574) 247-9235", "ext": "", "email": "", "contact_person": "Roller Shades (Airxcel)", "notes": ""},
    {"name": "Villa International", "category": "Leveling, Slide-Outs & Awnings", "phone": "(562) 404-8111", "ext": "", "email": "", "contact_person": "RV Seating & Furniture", "notes": ""},
    {"name": "Velvac", "category": "Leveling, Slide-Outs & Awnings", "phone": "(818) 898-1671", "ext": "", "email": "", "contact_person": "RV Mirrors & Camera Systems", "notes": ""},

    # --- Generators ---
    {"name": "Cummins Onan (RV Generator Support)", "category": "Generators", "phone": "(800) 343-7357", "ext": "", "email": "", "contact_person": "Onan Tech Support", "notes": "Alt: (800) 746-5757 | Cummins Care: (800) 286-6467."},
    {"name": "Honda Generators", "category": "Generators", "phone": "(770) 497-6400", "ext": "", "email": "", "contact_person": "Power Equipment Customer Relations", "notes": ""},

    # --- Roof, Vents & Safety ---
    {"name": "Dicor Products", "category": "Roof, Vents & Safety", "phone": "(800) 837-2059", "ext": "", "email": "", "contact_person": "Roofing Membranes & Sealants", "notes": ""},
    {"name": "Fan-Tastic Vent (Dometic)", "category": "Roof, Vents & Safety", "phone": "(800) 521-0298", "ext": "", "email": "", "contact_person": "Roof Fans & Vents", "notes": ""},
    {"name": "MaxxAir (Airxcel)", "category": "Roof, Vents & Safety", "phone": "(800) 780-9893", "ext": "", "email": "", "contact_person": "Roof Vents & Vent Covers", "notes": ""},
    {"name": "Safe-T-Alert / MTI Industries", "category": "Roof, Vents & Safety", "phone": "(800) 383-0269", "ext": "", "email": "", "contact_person": "LP Gas & CO Detectors", "notes": ""},
    {"name": "Camco Manufacturing", "category": "Roof, Vents & Safety", "phone": "(800) 334-2004", "ext": "", "email": "", "contact_person": "Plumbing, Sanitation & RV Accessories", "notes": ""},

    # --- Local / Rep / Shop Contacts ---
    {"name": "Weisner's Automotive", "category": "Local / Rep / Shop Contacts", "phone": "(541) 388-1616", "ext": "", "email": "", "contact_person": "Bend, OR Local Repair Shop", "notes": ""},
    {"name": "04 27 North — Vlad", "category": "Local / Rep / Shop Contacts", "phone": "(417) 830-0380", "ext": "", "email": "", "contact_person": "Vlad", "notes": "Shop wall contact."},
    {"name": "SDG — Mike Hiles", "category": "Local / Rep / Shop Contacts", "phone": "(574) 294-4646", "ext": "", "email": "", "contact_person": "Mike Hiles", "notes": "Shop sticky-note contact."},
    {"name": "Trillium — Mark", "category": "Local / Rep / Shop Contacts", "phone": "(541) 780-0519", "ext": "", "email": "", "contact_person": "Mark", "notes": "Local Oregon contact."},
    {"name": "Tom (Tiffin Contact)", "category": "Local / Rep / Shop Contacts", "phone": "(503) 332-2296", "ext": "", "email": "", "contact_person": "Tom", "notes": "Listed under Tiffin on shop sheet."},
    {"name": "Shawn & Bryan (Tiffin Area Contacts)", "category": "Local / Rep / Shop Contacts", "phone": "(662) 331-2901", "ext": "", "email": "", "contact_person": "Shawn (662) 331-2901 / Bryan (662) 594-2291", "notes": ""},
]


def _seed_missing_contacts(actor: str, existing_rows: list[dict] | None = None) -> int:
    existing = existing_rows if existing_rows is not None else get_rows("ManufacturerContact")
    existing_names = {str(r.get("name") or "").strip().lower() for r in existing}
    added = 0
    for item in SEED_CONTACTS:
        if item["name"].strip().lower() not in existing_names:
            save_record(
                "ManufacturerContact",
                {
                    **item,
                    "attachments": [],
                },
                actor=actor,
            )
            added += 1
    return added


def _tel_uri(phone_str: str) -> str:
    digits = re.sub(r"[^0-9+]", "", str(phone_str or ""))
    if len(digits) == 10 and not digits.startswith("+"):
        digits = f"+1{digits}"
    return f"tel:{digits}" if digits else ""


def _cleanup_unreferenced_attachments(attachments: list[dict], remaining_contacts: list[dict]) -> None:
    referenced_paths = set()
    for c in remaining_contacts:
        for att in c.get("attachments") or []:
            p_str = str(att.get("path") or "").strip()
            if p_str:
                try:
                    referenced_paths.add(str(Path(p_str).resolve()))
                except Exception:
                    referenced_paths.add(p_str)

    for att in attachments or []:
        p_str = str(att.get("path") or "").strip()
        if not p_str:
            continue
        try:
            p_obj = Path(p_str).resolve()
            if str(p_obj) not in referenced_paths and p_obj.exists() and p_obj.is_file():
                p_obj.unlink()
        except Exception:
            pass


if not st.session_state.get("_mfg_auto_seeded_once"):
    current_initial_rows = get_rows("ManufacturerContact")
    if not current_initial_rows:
        _seed_missing_contacts(actor_name, existing_rows=current_initial_rows)
    st.session_state["_mfg_auto_seeded_once"] = True

st.title("📞 Manufacturers & Service Tech Support")
st.caption("Workshop directory of RV manufacturers, component tech support, phone lines, emails, and attached service emails/bulletins.")

top_c1, top_c2 = st.columns([3, 1.3])
with top_c1:
    search_q = st.text_input(
        "🔍 Search manufacturer, brand, phone, or notes (e.g., New Aire, Newmar, Dometic, Aqua-Hot...)",
        placeholder="Type brand name or phone...",
    ).strip().lower()
with top_c2:
    cat_filter = st.selectbox("Category", ["All Categories"] + CATEGORIES)

if "mfg_edit_id" not in st.session_state:
    st.session_state["mfg_edit_id"] = None

all_contacts_raw = get_rows("ManufacturerContact")
edit_rec = None
if st.session_state["mfg_edit_id"]:
    for r in all_contacts_raw:
        if r.get("id") == st.session_state["mfg_edit_id"]:
            edit_rec = r
            break

with st.expander("➕ Add / Edit Manufacturer or Service Contact", expanded=bool(edit_rec)):
    with st.form("mfg_contact_form", clear_on_submit=False):
        f1, f2, f3 = st.columns([2, 1.3, 0.7])
        with f1:
            in_name = st.text_input(
                "Manufacturer / Brand Name *",
                value=(edit_rec or {}).get("name", ""),
                placeholder="e.g. Newmar (New Aire) / Dometic",
            )
        with f2:
            in_phone = st.text_input(
                "Service Phone Number *",
                value=(edit_rec or {}).get("phone", ""),
                placeholder="e.g. (866) 290-5371",
            )
        with f3:
            in_ext = st.text_input(
                "Ext.",
                value=(edit_rec or {}).get("ext", ""),
                placeholder="e.g. 6111",
            )

        f4, f5, f6 = st.columns([1.4, 1.4, 1.2])
        with f4:
            default_cat = (edit_rec or {}).get("category", CATEGORIES[0])
            cat_idx = CATEGORIES.index(default_cat) if default_cat in CATEGORIES else 0
            in_cat = st.selectbox("Category", CATEGORIES, index=cat_idx)
        with f5:
            in_email = st.text_input(
                "Service / Warranty Email",
                value=(edit_rec or {}).get("email", ""),
                placeholder="e.g. techsupport@manufacturer.com",
            )
        with f6:
            in_person = st.text_input(
                "Contact Person / Account #",
                value=(edit_rec or {}).get("contact_person", ""),
                placeholder="e.g. Mark / Dealer #301694",
            )

        in_notes = st.text_area(
            "Service Notes (what info to have ready, warranty steps, etc.)",
            value=(edit_rec or {}).get("notes", ""),
            height=75,
        )

        uploaded_emails = st.file_uploader(
            "📎 Attach Email / Bulletin / PDF / Screenshot (.eml, .msg, .pdf, .png, .jpg, .txt, .docx)",
            accept_multiple_files=True,
            key="mfg_file_uploader",
        )

        b1, b2 = st.columns([1, 1])
        with b1:
            submitted = st.form_submit_button("💾 Save Contact", type="primary", use_container_width=True)
        with b2:
            cancelled = st.form_submit_button("Cancel Edit", use_container_width=True)

        if cancelled:
            st.session_state["mfg_edit_id"] = None
            st.rerun()

        if submitted:
            if not in_name.strip() or not in_phone.strip():
                st.error("Manufacturer Name and Phone Number are required.")
            else:
                existing_atts = list((edit_rec or {}).get("attachments") or [])
                for uf in uploaded_emails or []:
                    saved_path = save_uploaded_file(uf)
                    if saved_path:
                        existing_atts.append({"filename": uf.name, "path": saved_path})

                payload = {
                    "name": in_name.strip(),
                    "category": in_cat,
                    "phone": in_phone.strip(),
                    "ext": in_ext.strip(),
                    "email": in_email.strip(),
                    "contact_person": in_person.strip(),
                    "notes": in_notes.strip(),
                    "attachments": existing_atts,
                }
                save_record(
                    "ManufacturerContact",
                    payload,
                    rid=(edit_rec or {}).get("id"),
                    actor=actor_name,
                )
                st.session_state["mfg_edit_id"] = None
                st.success(f"Saved: **{in_name.strip()}**")
                st.rerun()

all_contacts = sorted(
    get_rows("ManufacturerContact"),
    key=lambda x: str(x.get("name") or "").lower(),
)

filtered_contacts = []
for c in all_contacts:
    if cat_filter != "All Categories" and c.get("category") != cat_filter:
        continue
    if search_q:
        haystack = " ".join(
            [
                str(c.get("name") or ""),
                str(c.get("phone") or ""),
                str(c.get("email") or ""),
                str(c.get("contact_person") or ""),
                str(c.get("notes") or ""),
                str(c.get("category") or ""),
            ]
        ).lower()
        if search_q not in haystack:
            continue
    filtered_contacts.append(c)

st.markdown(f"**Showing {len(filtered_contacts)} of {len(all_contacts)} contacts**")

if not filtered_contacts:
    st.info("No matching manufacturer or service contact found.")
else:
    for item in filtered_contacts:
        cid = item["id"]
        with st.container(border=True):
            col_main, col_phone, col_actions = st.columns([2.6, 1.5, 1.1])

            with col_main:
                st.markdown(f"### {item.get('name', 'Unnamed')}")
                meta_parts = [f"🏷️ `{item.get('category', 'General')}`"]
                if item.get("contact_person"):
                    meta_parts.append(f"👤 **{item['contact_person']}**")
                if item.get("email"):
                    meta_parts.append(f"✉️ [{item['email']}](mailto:{item['email']})")
                st.markdown(" · ".join(meta_parts))

                if item.get("notes"):
                    st.caption(f"📝 {item['notes']}")

                atts = item.get("attachments") or []
                if atts:
                    att_cols = st.columns(min(len(atts), 3))
                    for idx, att in enumerate(atts):
                        p = Path(str(att.get("path") or ""))
                        fname = att.get("filename") or p.name
                        with att_cols[idx % 3]:
                            if p.exists():
                                st.download_button(
                                    label=f"📎 {fname}",
                                    data=p.read_bytes(),
                                    file_name=fname,
                                    key=f"dl_mfg_{cid}_{idx}",
                                    use_container_width=True,
                                )
                            else:
                                st.caption(f"📎 {fname} (file missing)")

            with col_phone:
                phone_disp = item.get("phone", "")
                if item.get("ext"):
                    phone_disp = f"{phone_disp} ext. {item['ext']}"
                tel_link = _tel_uri(item.get("phone", ""))
                st.markdown("**Service Phone**")
                if tel_link:
                    st.markdown(f"#### 📞 [{phone_disp}]({tel_link})")
                else:
                    st.markdown(f"#### 📞 {phone_disp}")

            with col_actions:
                st.write("")
                if st.button("✏️ Edit / Attach Email", key=f"edit_mfg_{cid}", use_container_width=True):
                    st.session_state["mfg_edit_id"] = cid
                    st.rerun()
                if st.button("🗑️ Delete", key=f"del_mfg_{cid}", use_container_width=True):
                    removed_atts = list(item.get("attachments") or [])
                    db.execute("DELETE FROM records WHERE id=? AND entity='ManufacturerContact'", (cid,))
                    if st.session_state.get("mfg_edit_id") == cid:
                        st.session_state["mfg_edit_id"] = None
                    st.cache_data.clear()
                    remaining = get_rows("ManufacturerContact")
                    _cleanup_unreferenced_attachments(removed_atts, remaining)
                    st.rerun()

st.divider()
with st.expander("⚙️ Directory Maintenance"):
    if st.button("📥 Restore / Add Missing Default RV Manufacturers", use_container_width=False):
        n_added = _seed_missing_contacts(actor_name)
        st.success(f"Added {n_added} missing manufacturer contacts.")
        st.rerun()

_BASE_DIR = Path(__file__).resolve().parent.parent
logo_path = _BASE_DIR / "beaver coach logo.webp"
if logo_path.exists():
    st.sidebar.image(str(logo_path), use_container_width=True)
else:
    logo_path_alt = _BASE_DIR / "beaver coach logo.webp.webp"
    if logo_path_alt.exists():
        st.sidebar.image(str(logo_path_alt), use_container_width=True)
    else:
        st.sidebar.markdown("### 🔧 Beaver Coach Sales")