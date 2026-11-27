# inspection_checklists.py

INSPECTION_TIERS = {
    "BRONZE": {
        "label": "Motorized — BRONZE (Baseline Safety & Function, unit check)",
        "sections": {
            "LIFE SAFETY": [
                "Fire extinguisher in date",
                "Smoke detector test",
                "CO detector test",
                "LP detector test",
                "Emergency exit windows operate",
            ],
            "EXTERIOR LIGHTING": [
                "HL hi/low/indicator",
                "Turn/Hazard F/R",
                "Marker/DRL",
                "Tail/Brake/Reverse",
                "Docking lights",
                "Tow plug / converter test",
            ],
            "TIRES": [
                "Pressures F ___ / R ___ psi",
                "Tread even / Sidewalls OK",
                "DOT dates recorded",
            ],
            "LP (Quick)": [
                "Bottles/tray secure",
                "Regulator/pigtails visual",
                "Bubble test accessible joints",
            ],
            "ELECTRICAL (Quick)": [
                "Shore power OK / Main breaker / GFCIs all 110v outlets",
                "12V lights OK / Converter output present",
                "Battery V (rest): ___ V",
            ],
            "PLUMBING (Quick)": [
                "City connect; no leaks",
                "Pump primes & shuts off",
                "Water heater: LP ignites",
                "Valves operate / Drains OK",
                "Macerator pump function",
            ],
            "HVAC & APPLIANCES (Cycle once)": [
                "Vent fans function",
                "Furnace heat",
                "A/C cool",
                "Fridge powers up (any mode)",
                "Cooktop ignites",
                "Microwave heats",
            ],
            "SLIDES & LEVELING": [
                "Slides extend / retract; seals visual",
                "Jacks cycle; no leaks",
            ],
            "BODY / ROOF / GLASS": [
                "Roof membrane & seams OK / no soft spots",
                "No apparent delam",
                "Glass free of major cracks",
                "Awning quick test",
            ],
            "CHASSIS (Quick)": [
                "No active MIL at idle",
                "Short road test (if safe). Notes: ___",
                "Check trans level on dash or shifter must be over 140°: ___",
                "Check cruise function,w / s wipers, dash air:  ___",
                "Step closeout and step function including last out: ___",
            ],
        },
    },
    "SILVER": {
        "label": "Motorized — SILVER (Comprehensive Systems)",
        "sections": {
            "ELECTRICAL": [
                "Battery load test ___ CCA / Pass",
                "Parasitic draw ___ A",
                "Alternator output ___ V @ ___ RPM",
                "AC line voltage under load ___ V",
                "Polarity/ground verified",
                "All DC power ports/USB ports etc",
            ],
            "LP": [
                "Set pressure ___ in. WC",
                "Lock-up ___ in. WC",
            ],
            "PLUMBING": [
                "System pressure test ___ psi",
                "Fixture flow samples ___ gpm",
                "WH temp rise on electric ___ °F / WH temp rise on LP ___ °F",
                "T&P valve tested",
            ],
            "HVAC": [
                "A/C heating system hydronic and LP function test",
                "A/C delta-T Front ___ °F / Rear ___ °F",
                "*If delta is out of spec check A/C amp draw vs spec ___",
                "Cycle furnace 3 times",
            ],
            "REFRIGERATION": [
                "Flue/burner inspected",
                "4-hr temp log: Fridge ___ °F / Freezer ___ °F",
            ],
            "GENERATOR": [
                "Oil level OK / Coolant OK",
                "Full load 2 hours: V ___  / Hz ___ ",
                "Hours ___ / Fault history saved",
            ],
            "APPLIANCES": [
                "Washer/dryer function",
                "Dishwasher function",
                "Microwave 5 minutes / Convection 5 minutes",
            ],
            "SLIDES & LEVELING": [
                "Check auto level function and set zero point",
                "Operation/ time normal /sec",
                "Amp draw if notable ___ A",
                "Controller codes none/___",
            ],
            "CHASSIS": [
                "Check all dash gauges and functions",
                "OBD/J1939 scan; codes ___",
                "Brake pad visual ___ mm",
                "Coolant test strips result ___",
                "Belts/hoses inspected",
                "Lug torque F ___ / R ___ ft-lb",
                "Fluids present (oil/coolant/trans/PS/brake/DEF)",
                "Chassis visual inspection",
            ],
            "MOISTURE/ INTRUSION": [
                "(severity/locations)",
            ],
        },
    },
    "GOLD": {
        "label": "Motorized — GOLD (Full Systems & Cosmetic)",
        "sections": {
            "COSMETIC": [
                "Note exterior paint/clear, chips/scratches/dents, glass chips, wheel finish",
                "Note interior upholstery/soft goods/trim/flooring/cabinetry wear locations",
                "Check shades condition and function",
            ],
            "CHASSIS/DRIVING": [
                "Navigation function",
                "Full road test w/ data: shift pts ___, decel ___, alignment pull Y/N",
                "Air system leak-down 1 hour, note loss ___ psi / ___ min (diesel)",
                "Ride heights / Suspension play",
            ],
            "POWERTRAIN": [
                "Fluid samples sent (oil/coolant/trans) (additional cost per component)",
                "DPF/regen history captured (if applicable)",
            ],
            "ELECTRICAL ADVANCED": [
                "Check function floor heat / fireplace / toe kick",
                "Inverter/charger programming saved",
                "Transfer switch inspected",
                "Energy Management System operation verified",
                "House battery capacity test ___ Ah or specific gravity ___",
                "(Optional for AGM and Lithium add + 2 hours)",
            ],
            "HIDRONICS / HIGH-LOAD APPLIANCES": [
                "Aqua-Hot/ Oasis/Truma diagnostics (pressures/temps)",
                "Induction/cooktop performance",
                "Run all roof a/c's/heatpumps for 2 hrs min",
            ],
            "WATER INTRUSION": [
                "(roof/walls/slides,sidewalls )",
            ],
            "SLIDES/LEVELING ADVANCED": [
                "Rail/roller alignment, need adjustment? Y/N",
            ],
            "AV": [
                "Check all functions, note defects",
            ],
            "DOCUMENTATION": [
                "Build sheet/options verified · Recalls/campaigns checked · Keys/remotes/manuals inventory",
            ],
        },
    },
    "AV & ENTERTAINMENT PREP INSPECTION": {
        "label": "OPTIONAL A / V AND ENTERTAINMENT PREP INSPECTION",
        "sections": {
            "AV & ENTERTAINMENT PREP INSPECTION": [
                "ALL TVS ALL SOURCES",
                "HDMI, OTA, CABLE, SAT, SPLITTERS, WIFI",
                "DASH RADIO, NAVIGATION",
                "BACK UP, SIDE VIEW, 360",
                "CAR PLAY",
                "SOUND BARS",
                "SOUND SYSTEMS",
                "SAT DISH FUNCTIONS",
                "REMOTES ALL ACCOUNTED FOR ALL OPERATIONAL",
                "IR REMOTE ALL EYES AND FUNCTIONS",
                "SHORE CABLE",
            ],
        },
    },
}


def detect_inspection_tiers(title: str):
    """
    Ritorna la lista ordinata dei livelli rilevati nel titolo (es. ['BRONZE', 'SILVER']).
    Se viene rilevato almeno un livello tra BRONZE, SILVER o GOLD (oppure parole chiave A/V),
    allega automaticamente anche 'AV & ENTERTAINMENT PREP INSPECTION'.
    """
    text = (title or "").upper()
    found = []
    for tier in ("BRONZE", "SILVER", "GOLD"):
        if tier in text:
            found.append(tier)

    has_av_keyword = any(k in text for k in ("AV & ENTERTAINMENT", "A/V", "ENTERTAINMENT"))
    if found or has_av_keyword:
        found.append("AV & ENTERTAINMENT PREP INSPECTION")

    return found


def calculate_inspection_minutes(tiers: list) -> int:
    """
    Calcola lo Standard Target in minuti secondo le regole d'officina:
    - Solo Bronze: 4h (240 min) + 1.5h A/V = 330 min
    - Solo Silver: 6h (360 min) + 1.5h A/V = 450 min
    - Solo Gold: 8h (480 min) + 1.5h A/V = 570 min
    - Bronze + Silver: 6h (360 min) + 1.5h A/V = 450 min
    - Silver + Gold: 8h (480 min) + 1.5h A/V = 570 min
    - Bronze + Silver + Gold: 12h (720 min) + 1.5h A/V = 810 min
    """
    tier_set = set(tiers)
    if not tier_set:
        return 60

    base_tiers = tier_set & {"BRONZE", "SILVER", "GOLD"}
    if not base_tiers:
        mins = 60
    elif base_tiers == {"BRONZE", "SILVER", "GOLD"}:
        mins = 720  # 12 ore
    elif "GOLD" in base_tiers:
        mins = 480  # 8 ore (Solo Gold o Silver + Gold)
    elif "SILVER" in base_tiers:
        mins = 360  # 6 ore (Solo Silver o Bronze + Silver)
    else:
        mins = 240  # 4 ore (Solo Bronze)

    if "AV & ENTERTAINMENT PREP INSPECTION" in tier_set:
        mins += 90  # +1.5 ore

    return mins


def build_checklist_state(tiers: list):
    """
    Costruisce la checklist mantenendo tutte le sezioni distinte per livello,
    senza unire o saltare voci tra Bronze, Silver, Gold e AV & Entertainment.
    """
    if not tiers:
        return None
    sections_state = {}
    multi = len(tiers) > 1
    for tier in tiers:
        tier_cfg = INSPECTION_TIERS.get(tier)
        if not tier_cfg:
            continue
        for sec_name, items in tier_cfg["sections"].items():
            full_sec_title = f"[{tier}] {sec_name}" if multi else sec_name
            sections_state[full_sec_title] = [
                {
                    "label": item,
                    "done": False,
                    "reading": "",
                    "needs_input": ("___" in item),
                }
                for item in items
            ]
    return {
        "tiers": tiers,
        "tier_label": " + ".join(tiers) + " Inspection",
        "sections": sections_state,
    }