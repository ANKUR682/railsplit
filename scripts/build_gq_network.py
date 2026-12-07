"""Build data/rail_network.json with 60 authentic Indian Railways trains (Up & Down)
across the 3 Golden Quadrilateral trunk corridors + hub stations.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

MINUTES_PER_DAY = 1440
ALL_CLASSES = ["1A", "2A", "3A", "SL", "CC", "EC"]
ALL_QUOTAS = ["GN", "TQ", "PT", "LD", "SS", "HP"]

# Complete Golden Quadrilateral station catalog with exact coordinates & tiers
STATIONS: list[dict] = [
    # Corridor 1: Howrah / Sealdah <-> New Delhi / Anand Vihar (+ Patna / Varanasi / Guwahati / Bhubaneswar links)
    {"code": "HWH", "name": "Howrah Jn", "city": "Kolkata", "state": "West Bengal", "lat": 22.5839, "lon": 88.3426, "tier": "Hub"},
    {"code": "SDAH", "name": "Sealdah", "city": "Kolkata", "state": "West Bengal", "lat": 22.5674, "lon": 88.3704, "tier": "Hub"},
    {"code": "DGR", "name": "Durgapur", "city": "Durgapur", "state": "West Bengal", "lat": 23.4950, "lon": 87.3095, "tier": "Tier 1"},
    {"code": "ASN", "name": "Asansol Jn", "city": "Asansol", "state": "West Bengal", "lat": 23.6914, "lon": 86.9752, "tier": "Tier 1"},
    {"code": "DHN", "name": "Dhanbad Jn", "city": "Dhanbad", "state": "Jharkhand", "lat": 23.7924, "lon": 86.4288, "tier": "Tier 1"},
    {"code": "GAYA", "name": "Gaya Jn", "city": "Gaya", "state": "Bihar", "lat": 24.8034, "lon": 84.9994, "tier": "Tier 1"},
    {"code": "PNBE", "name": "Patna Jn", "city": "Patna", "state": "Bihar", "lat": 25.6033, "lon": 85.1376, "tier": "Hub"},
    {"code": "BSB", "name": "Varanasi Jn", "city": "Varanasi", "state": "Uttar Pradesh", "lat": 25.3273, "lon": 82.9865, "tier": "Tier 1"},
    {"code": "DDU", "name": "Pt. Deen Dayal Upadhyaya Jn", "city": "Mughalsarai", "state": "Uttar Pradesh", "lat": 25.2782, "lon": 83.1193, "tier": "Hub"},
    {"code": "PRYJ", "name": "Prayagraj Jn", "city": "Prayagraj", "state": "Uttar Pradesh", "lat": 25.4468, "lon": 81.8257, "tier": "Hub"},
    {"code": "CNB", "name": "Kanpur Central", "city": "Kanpur", "state": "Uttar Pradesh", "lat": 26.4542, "lon": 80.3510, "tier": "Hub"},
    {"code": "TDL", "name": "Tundla Jn", "city": "Tundla", "state": "Uttar Pradesh", "lat": 27.2072, "lon": 78.2348, "tier": "Tier 2"},
    {"code": "GZB", "name": "Ghaziabad Jn", "city": "Ghaziabad", "state": "Uttar Pradesh", "lat": 28.6512, "lon": 77.4292, "tier": "Tier 1"},
    {"code": "ANVT", "name": "Anand Vihar Terminal", "city": "New Delhi", "state": "Delhi", "lat": 28.6476, "lon": 77.3156, "tier": "Tier 1"},
    {"code": "NDLS", "name": "New Delhi", "city": "New Delhi", "state": "Delhi", "lat": 28.6429, "lon": 77.2191, "tier": "Hub"},
    {"code": "TATA", "name": "Tatanagar Jn", "city": "Jamshedpur", "state": "Jharkhand", "lat": 22.7689, "lon": 86.2003, "tier": "Tier 1"},
    {"code": "NJP", "name": "New Jalpaiguri Jn", "city": "Siliguri", "state": "West Bengal", "lat": 26.6838, "lon": 88.4426, "tier": "Tier 1"},
    {"code": "GHY", "name": "Guwahati", "city": "Guwahati", "state": "Assam", "lat": 26.1816, "lon": 91.7503, "tier": "Hub"},

    # Corridor 2: Mumbai (MMCT/BDTS/CSMT/LTT) <-> New Delhi (NDLS/NZM)
    {"code": "MMCT", "name": "Mumbai Central", "city": "Mumbai", "state": "Maharashtra", "lat": 18.9696, "lon": 72.8193, "tier": "Hub"},
    {"code": "BDTS", "name": "Bandra Terminus", "city": "Mumbai", "state": "Maharashtra", "lat": 19.0626, "lon": 72.8409, "tier": "Tier 1"},
    {"code": "BVI", "name": "Borivali", "city": "Mumbai", "state": "Maharashtra", "lat": 19.2290, "lon": 72.8573, "tier": "Tier 2"},
    {"code": "ST", "name": "Surat", "city": "Surat", "state": "Gujarat", "lat": 21.2049, "lon": 72.8411, "tier": "Tier 1"},
    {"code": "BRC", "name": "Vadodara Jn", "city": "Vadodara", "state": "Gujarat", "lat": 22.3108, "lon": 73.1811, "tier": "Hub"},
    {"code": "RTM", "name": "Ratlam Jn", "city": "Ratlam", "state": "Madhya Pradesh", "lat": 23.3374, "lon": 75.0497, "tier": "Tier 1"},
    {"code": "KOTA", "name": "Kota Jn", "city": "Kota", "state": "Rajasthan", "lat": 25.2233, "lon": 75.8805, "tier": "Hub"},
    {"code": "SWM", "name": "Sawai Madhopur Jn", "city": "Sawai Madhopur", "state": "Rajasthan", "lat": 26.0173, "lon": 76.3516, "tier": "Tier 2"},
    {"code": "MTJ", "name": "Mathura Jn", "city": "Mathura", "state": "Uttar Pradesh", "lat": 27.4765, "lon": 77.6740, "tier": "Tier 1"},
    {"code": "NZM", "name": "Hazrat Nizamuddin", "city": "New Delhi", "state": "Delhi", "lat": 28.5880, "lon": 77.2535, "tier": "Hub"},
    {"code": "CSMT", "name": "Chhatrapati Shivaji Maharaj Terminus", "city": "Mumbai", "state": "Maharashtra", "lat": 18.9398, "lon": 72.8355, "tier": "Hub"},
    {"code": "LTT", "name": "Lokmanya Tilak Terminus", "city": "Mumbai", "state": "Maharashtra", "lat": 19.0699, "lon": 72.8919, "tier": "Tier 1"},
    {"code": "KYN", "name": "Kalyan Jn", "city": "Kalyan", "state": "Maharashtra", "lat": 19.2351, "lon": 73.1306, "tier": "Tier 1"},
    {"code": "NK", "name": "Nashik Road", "city": "Nashik", "state": "Maharashtra", "lat": 19.9488, "lon": 73.8414, "tier": "Tier 2"},
    {"code": "BSL", "name": "Bhusaval Jn", "city": "Bhusaval", "state": "Maharashtra", "lat": 21.0473, "lon": 75.7887, "tier": "Tier 1"},
    {"code": "ET", "name": "Itarsi Jn", "city": "Itarsi", "state": "Madhya Pradesh", "lat": 22.6075, "lon": 77.7647, "tier": "Tier 1"},
    {"code": "BPL", "name": "Bhopal Jn", "city": "Bhopal", "state": "Madhya Pradesh", "lat": 23.2669, "lon": 77.4131, "tier": "Hub"},
    {"code": "VGLJ", "name": "Virangana Lakshmibai Jhansi Jn", "city": "Jhansi", "state": "Uttar Pradesh", "lat": 25.4426, "lon": 78.5542, "tier": "Tier 1"},
    {"code": "GWL", "name": "Gwalior Jn", "city": "Gwalior", "state": "Madhya Pradesh", "lat": 26.2165, "lon": 78.1823, "tier": "Tier 1"},
    {"code": "AGC", "name": "Agra Cantt", "city": "Agra", "state": "Uttar Pradesh", "lat": 27.1580, "lon": 77.9902, "tier": "Hub"},

    # Corridor 3: Howrah <-> Chennai / Bengaluru
    {"code": "KGP", "name": "Kharagpur Jn", "city": "Kharagpur", "state": "West Bengal", "lat": 22.3391, "lon": 87.3250, "tier": "Hub"},
    {"code": "BLS", "name": "Balasore", "city": "Balasore", "state": "Odisha", "lat": 21.4942, "lon": 86.9242, "tier": "Tier 2"},
    {"code": "CTC", "name": "Cuttack Jn", "city": "Cuttack", "state": "Odisha", "lat": 20.4648, "lon": 85.8998, "tier": "Tier 1"},
    {"code": "BBS", "name": "Bhubaneswar", "city": "Bhubaneswar", "state": "Odisha", "lat": 20.2654, "lon": 85.8426, "tier": "Hub"},
    {"code": "KUR", "name": "Khurda Road Jn", "city": "Khordha", "state": "Odisha", "lat": 20.1570, "lon": 85.7069, "tier": "Tier 1"},
    {"code": "BAM", "name": "Brahmapur", "city": "Berhampur", "state": "Odisha", "lat": 19.3016, "lon": 84.7995, "tier": "Tier 2"},
    {"code": "VZM", "name": "Vizianagaram Jn", "city": "Vizianagaram", "state": "Andhra Pradesh", "lat": 18.1173, "lon": 83.3976, "tier": "Tier 2"},
    {"code": "VSKP", "name": "Visakhapatnam", "city": "Visakhapatnam", "state": "Andhra Pradesh", "lat": 17.7219, "lon": 83.2896, "tier": "Hub"},
    {"code": "RJY", "name": "Rajahmundry", "city": "Rajahmundry", "state": "Andhra Pradesh", "lat": 16.9844, "lon": 81.7841, "tier": "Tier 2"},
    {"code": "BZA", "name": "Vijayawada Jn", "city": "Vijayawada", "state": "Andhra Pradesh", "lat": 16.5183, "lon": 80.6187, "tier": "Hub"},
    {"code": "NLR", "name": "Nellore", "city": "Nellore", "state": "Andhra Pradesh", "lat": 14.4487, "lon": 79.9830, "tier": "Tier 2"},
    {"code": "GDR", "name": "Gudur Jn", "city": "Gudur", "state": "Andhra Pradesh", "lat": 14.1489, "lon": 79.8453, "tier": "Tier 2"},
    {"code": "MAS", "name": "Puratchi Thalaivar Dr. MGR Chennai Central", "city": "Chennai", "state": "Tamil Nadu", "lat": 13.0827, "lon": 80.2755, "tier": "Hub"},
    {"code": "KPD", "name": "Katpadi Jn", "city": "Vellore", "state": "Tamil Nadu", "lat": 12.9718, "lon": 79.1381, "tier": "Tier 1"},
    {"code": "JTJ", "name": "Jolarpettai Jn", "city": "Jolarpettai", "state": "Tamil Nadu", "lat": 12.5666, "lon": 78.5734, "tier": "Tier 2"},
    {"code": "BWT", "name": "Bangarapet Jn", "city": "Bangarapet", "state": "Karnataka", "lat": 12.9912, "lon": 78.1806, "tier": "Tier 2"},
    {"code": "SMVB", "name": "Sir M. Visvesvaraya Terminal Bengaluru", "city": "Bengaluru", "state": "Karnataka", "lat": 13.0005, "lon": 77.6528, "tier": "Hub"},
    {"code": "SBC", "name": "KSR Bengaluru City", "city": "Bengaluru", "state": "Karnataka", "lat": 12.9784, "lon": 77.5712, "tier": "Hub"},
]

STN_MAP = {s["code"]: s for s in STATIONS}

TYPE_SPEED = {
    "Rajdhani": 82.0,
    "Duronto": 80.0,
    "Sampark Kranti": 68.0,
    "Humsafar": 68.0,
    "Superfast": 65.0,
    "Express": 56.0,
}

TYPE_SURCHARGE = {
    "Rajdhani": 1.32,
    "Duronto": 1.26,
    "Sampark Kranti": 1.12,
    "Humsafar": 1.15,
    "Superfast": 1.08,
    "Express": 1.00,
}

CLASS_RATE_PER_KM = {
    "1A": 3.55,
    "2A": 2.15,
    "3A": 1.45,
    "SL": 0.55,
    "CC": 1.35,
    "EC": 2.45,
}

# Congested end-to-end OD pairs that yield WL on direct long-distance trains,
# while shorter junction-split segments retain AVAILABLE / RAC seats.
CONGESTED_ENDPOINTS = {
    # Corridor 1
    ("HWH", "NDLS"), ("NDLS", "HWH"),
    ("SDAH", "NDLS"), ("NDLS", "SDAH"),
    ("SDAH", "ANVT"), ("ANVT", "SDAH"),
    ("HWH", "ANVT"), ("ANVT", "HWH"),
    ("HWH", "CNB"), ("CNB", "HWH"),
    ("KGP", "NDLS"), ("NDLS", "KGP"),
    ("BBS", "NDLS"), ("NDLS", "BBS"),
    ("GHY", "NDLS"), ("NDLS", "GHY"),
    ("GHY", "ANVT"), ("ANVT", "GHY"),
    # Corridor 2
    ("MMCT", "NDLS"), ("NDLS", "MMCT"),
    ("MMCT", "NZM"), ("NZM", "MMCT"),
    ("BDTS", "NZM"), ("NZM", "BDTS"),
    ("CSMT", "NZM"), ("NZM", "CSMT"),
    ("CSMT", "NDLS"), ("NDLS", "CSMT"),
    ("LTT", "NZM"), ("NZM", "LTT"),
    ("CSMT", "PNBE"), ("PNBE", "CSMT"),
    ("CSMT", "ASN"), ("ASN", "CSMT"),
    # Corridor 3
    ("HWH", "MAS"), ("MAS", "HWH"),
    ("HWH", "SMVB"), ("SMVB", "HWH"),
    ("HWH", "SBC"), ("SBC", "HWH"),
    ("KGP", "SBC"), ("SBC", "KGP"),
    ("KGP", "SMVB"), ("SMVB", "KGP"),
    ("BBS", "SMVB"), ("SMVB", "BBS"),
    ("GHY", "SBC"), ("SBC", "GHY"),
    ("GHY", "SMVB"), ("SMVB", "GHY"),
}


def haversine_km(c1: str, c2: str) -> float:
    s1, s2 = STN_MAP[c1], STN_MAP[c2]
    r = 6371.0
    p1, l1, p2, l2 = map(math.radians, (s1["lat"], s1["lon"], s2["lat"], s2["lon"]))
    dp = p2 - p1
    dl = l2 - l1
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def segment_availability(
    train_no: str,
    train_type: str,
    u: str,
    v: str,
    dist_km: float,
    hop_count: int,
    cls: str,
    is_full_route: bool,
) -> tuple[str, int]:
    """Produce realistic seat availability across stops for split-ticketing scenarios."""
    digest = int(hashlib.md5(f"{train_no}:{u}:{v}:{cls}".encode()).hexdigest()[:8], 16)
    cls_factor = {"1A": 0.65, "2A": 0.80, "3A": 1.0, "SL": 1.15, "CC": 0.95, "EC": 0.75}[cls]

    if (u, v) in CONGESTED_ENDPOINTS or (is_full_route and dist_km >= 850) or (dist_km >= 1150 and hop_count >= 5):
        wl_num = max(24, int(round((88 + (digest % 64)) * cls_factor)))
        return "WL", wl_num

    # Occasional RAC on long-ish intermediate Rajdhani/Duronto hops (> 800 km)
    if dist_km >= 800 and hop_count >= 4 and train_type in ("Rajdhani", "Duronto") and (digest % 4 == 0):
        return "RAC", 4 + (digest % 9)

    # Split legs & medium segments have confirmed AVAILABLE berths
    seats = 10 + (digest % 38)
    return "AVAILABLE", seats


def make_train_pair(
    up_no: str,
    dn_no: str,
    up_name: str,
    dn_name: str,
    train_type: str,
    stops: list[str],
    up_dep_hhmm: str,
    dn_dep_hhmm: str,
    classes: list[str],
    running_days: list[str] | None = None,
    speed_override: float | None = None,
) -> list[dict]:
    """Generate authentic Up and Down direction trains along a stop sequence."""
    if running_days is None:
        running_days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

    def build_one(tno: str, tname: str, stop_seq: list[str], dep_hhmm: str) -> dict:
        hh, mm = map(int, dep_hhmm.split(":"))
        cur_min = hh * 60 + mm
        speed = speed_override or TYPE_SPEED[train_type]
        cum_dist = 0.0
        stops_out = []

        for idx, code in enumerate(stop_seq):
            if idx == 0:
                arr_min = cur_min
                dep_min = cur_min
            else:
                prev = stop_seq[idx - 1]
                hav = haversine_km(prev, code)
                seg_dist = round(max(12.0, hav * 1.14), 1)
                cum_dist = round(cum_dist + seg_dist, 1)
                run_min = max(18, int(round((seg_dist / speed) * 60.0)))
                arr_min = cur_min + run_min
                halt = 0 if idx == len(stop_seq) - 1 else (10 if STN_MAP[code]["tier"] == "Hub" else 4)
                dep_min = arr_min + halt
                cur_min = dep_min

            stops_out.append({
                "station": code,
                "arr_min": arr_min,
                "dep_min": dep_min,
                "day": (dep_min // MINUTES_PER_DAY) + 1,
                "distance_km": cum_dist,
            })

        segments_out = []
        n_stops = len(stops_out)
        for i in range(n_stops):
            for j in range(i + 1, n_stops):
                u = stops_out[i]["station"]
                v = stops_out[j]["station"]
                hav = haversine_km(u, v)
                # Exclude short intra-metro terminal hops (< 25 km) so splits occur at true junctions
                if hav < 25.0:
                    continue
                dep_m = stops_out[i]["dep_min"]
                arr_m = stops_out[j]["arr_min"]
                dur_m = arr_m - dep_m
                dist = round(stops_out[j]["distance_km"] - stops_out[i]["distance_km"], 1)
                hop_count = j - i
                is_full_route = (i == 0 and j == n_stops - 1)

                fares = {}
                avail = {}
                for cls in classes:
                    raw_fare = max(120.0, dist * CLASS_RATE_PER_KM[cls] * TYPE_SURCHARGE[train_type])
                    fares[cls] = int(round(raw_fare / 5.0) * 5)
                    st_status, st_num = segment_availability(
                        tno, train_type, u, v, dist, hop_count, cls, is_full_route
                    )
                    avail[cls] = {"status": st_status, "number": st_num, "quota": "GN"}

                segments_out.append({
                    "from_stn": u,
                    "to_stn": v,
                    "dep_min": dep_m,
                    "arr_min": arr_m,
                    "duration_min": dur_m,
                    "distance_km": dist,
                    "fares": fares,
                    "availability": avail,
                })

        return {
            "train_no": tno,
            "train_name": tname,
            "train_type": train_type,
            "running_days": running_days,
            "classes": classes,
            "quotas": ALL_QUOTAS,
            "stops": stops_out,
            "segments": segments_out,
        }

    return [
        build_one(up_no, up_name, stops, up_dep_hhmm),
        build_one(dn_no, dn_name, list(reversed(stops)), dn_dep_hhmm),
    ]


TRAINS: list[dict] = []

# =========================================================================
# CORRIDOR 1: Howrah (HWH/SDAH) <-> New Delhi (NDLS/ANVT) — 20 trains (10 pairs)
# =========================================================================
TRAINS += make_train_pair(
    "12301", "12302",
    "Howrah - New Delhi Rajdhani Express", "New Delhi - Howrah Rajdhani Express",
    "Rajdhani",
    ["HWH", "DGR", "ASN", "DHN", "GAYA", "DDU", "PRYJ", "CNB", "NDLS"],
    "16:50", "16:55", ["1A", "2A", "3A"],
)
TRAINS += make_train_pair(
    "12305", "12306",
    "Howrah - New Delhi Rajdhani Express (via Patna)", "New Delhi - Howrah Rajdhani Express (via Patna)",
    "Rajdhani",
    ["HWH", "DGR", "ASN", "PNBE", "DDU", "PRYJ", "CNB", "NDLS"],
    "14:05", "16:55", ["1A", "2A", "3A"], running_days=["Sun", "Fri"],
)
TRAINS += make_train_pair(
    "12313", "12314",
    "Sealdah - New Delhi Rajdhani Express", "New Delhi - Sealdah Rajdhani Express",
    "Rajdhani",
    ["SDAH", "DGR", "ASN", "DHN", "GAYA", "DDU", "CNB", "NDLS"],
    "16:50", "16:30", ["1A", "2A", "3A"],
)
TRAINS += make_train_pair(
    "12273", "12274",
    "Howrah - New Delhi Duronto Express", "New Delhi - Howrah Duronto Express",
    "Duronto",
    ["HWH", "ASN", "DHN", "GAYA", "DDU", "PRYJ", "CNB", "NDLS"],
    "08:25", "12:40", ["1A", "2A", "3A"], running_days=["Mon", "Fri"],
)
TRAINS += make_train_pair(
    "12329", "12330",
    "West Bengal Sampark Kranti Express", "Delhi - Sealdah Sampark Kranti Express",
    "Sampark Kranti",
    ["SDAH", "DGR", "ASN", "DHN", "GAYA", "DDU", "CNB", "ANVT"],
    "13:10", "20:20", ["1A", "2A", "3A", "SL"], running_days=["Tue", "Wed"],
)
TRAINS += make_train_pair(
    "12303", "12304",
    "Poorva Express (via Patna)", "New Delhi - Howrah Poorva Express (via Patna)",
    "Superfast",
    ["HWH", "DGR", "ASN", "PNBE", "DDU", "PRYJ", "CNB", "TDL", "NDLS"],
    "08:00", "17:40", ["1A", "2A", "3A", "SL"],
)
TRAINS += make_train_pair(
    "12381", "12382",
    "Poorva Express (via Gaya & Varanasi)", "New Delhi - Howrah Poorva Express (via Varanasi)",
    "Superfast",
    ["HWH", "DGR", "ASN", "DHN", "GAYA", "DDU", "BSB", "PRYJ", "CNB", "TDL", "NDLS"],
    "08:15", "17:40", ["1A", "2A", "3A", "SL"],
)
TRAINS += make_train_pair(
    "12397", "12398",
    "Mahabodhi Superfast Express", "New Delhi - Gaya Mahabodhi Superfast Express",
    "Superfast",
    ["GAYA", "DDU", "PRYJ", "CNB", "TDL", "GZB", "NDLS"],
    "14:00", "12:50", ["1A", "2A", "3A", "SL"],
)
TRAINS += make_train_pair(
    "12311", "12312",
    "Netaji Express (Kalka Mail)", "Kalka - Howrah Netaji Express (Kalka Mail)",
    "Superfast",
    ["HWH", "DGR", "ASN", "DHN", "GAYA", "DDU", "PRYJ", "CNB", "TDL", "GZB", "NDLS"],
    "21:55", "06:00", ["1A", "2A", "3A", "SL"],
)
TRAINS += make_train_pair(
    "12801", "12802",
    "Purushottam Superfast Express", "New Delhi - Puri Purushottam Superfast",
    "Superfast",
    ["BBS", "KGP", "TATA", "GAYA", "DDU", "PRYJ", "CNB", "TDL", "GZB", "NDLS"],
    "23:25", "22:40", ["1A", "2A", "3A", "SL"],
)

# =========================================================================
# CORRIDOR 2: Mumbai (MMCT/BDTS/CSMT/LTT) <-> New Delhi (NDLS/NZM) — 20 trains (10 pairs)
# =========================================================================
TRAINS += make_train_pair(
    "12951", "12952",
    "Mumbai Central - New Delhi Tejas Rajdhani", "New Delhi - Mumbai Central Tejas Rajdhani",
    "Rajdhani",
    ["MMCT", "BVI", "ST", "BRC", "RTM", "KOTA", "NDLS"],
    "17:00", "16:55", ["1A", "2A", "3A"],
)
TRAINS += make_train_pair(
    "12953", "12954",
    "August Kranti Tejas Rajdhani Express", "Hazrat Nizamuddin - Mumbai Central August Kranti",
    "Rajdhani",
    ["MMCT", "BVI", "ST", "BRC", "RTM", "KOTA", "SWM", "MTJ", "NZM"],
    "17:10", "17:15", ["1A", "2A", "3A"],
)
TRAINS += make_train_pair(
    "12925", "12926",
    "Paschim Superfast Express", "Amritsar - Mumbai Bandra Paschim Express",
    "Superfast",
    ["MMCT", "BVI", "ST", "BRC", "RTM", "KOTA", "SWM", "MTJ", "NZM", "NDLS"],
    "11:30", "16:35", ["1A", "2A", "3A", "SL"],
)
TRAINS += make_train_pair(
    "12903", "12904",
    "Golden Temple Mail", "Amritsar - Mumbai Central Golden Temple Mail",
    "Superfast",
    ["MMCT", "BVI", "ST", "BRC", "RTM", "KOTA", "SWM", "MTJ", "NZM"],
    "18:45", "04:00", ["1A", "2A", "3A", "SL"],
)
TRAINS += make_train_pair(
    "12909", "12910",
    "Bandra Terminus - Hazrat Nizamuddin Garib Rath", "Hazrat Nizamuddin - Bandra Garib Rath",
    "Superfast",
    ["BDTS", "BVI", "ST", "BRC", "RTM", "KOTA", "MTJ", "NZM"],
    "17:30", "16:30", ["3A", "2A", "SL", "CC"],
)
TRAINS += make_train_pair(
    "22221", "22222",
    "Mumbai CSMT - Hazrat Nizamuddin Rajdhani", "Hazrat Nizamuddin - Mumbai CSMT Rajdhani",
    "Rajdhani",
    ["CSMT", "KYN", "NK", "BSL", "BPL", "VGLJ", "GWL", "AGC", "NZM"],
    "16:00", "16:55", ["1A", "2A", "3A"],
)
TRAINS += make_train_pair(
    "12137", "12138",
    "Punjab Mail", "Firozpur - Mumbai CSMT Punjab Mail",
    "Superfast",
    ["CSMT", "KYN", "NK", "BSL", "ET", "BPL", "VGLJ", "GWL", "AGC", "MTJ", "NDLS"],
    "19:35", "05:15", ["1A", "2A", "3A", "SL"],
)
TRAINS += make_train_pair(
    "12617", "12618",
    "Mangala Lakshadweep Superfast Express", "Hazrat Nizamuddin - Ernakulam Mangala Lakshadweep",
    "Superfast",
    ["KYN", "NK", "BSL", "ET", "BPL", "VGLJ", "GWL", "AGC", "MTJ", "NZM"],
    "13:20", "05:40", ["2A", "3A", "SL"],
)
TRAINS += make_train_pair(
    "12171", "12172",
    "Mumbai LTT - Haridwar AC Superfast", "Haridwar - Mumbai LTT AC Superfast",
    "Sampark Kranti",
    ["LTT", "KYN", "BSL", "ET", "BPL", "VGLJ", "GWL", "AGC", "NZM"],
    "07:55", "23:55", ["1A", "2A", "3A", "SL"],
)
TRAINS += make_train_pair(
    "12361", "12362",
    "Asansol - Mumbai CSMT Superfast Express", "Mumbai CSMT - Asansol Superfast Express",
    "Superfast",
    ["ASN", "PNBE", "DDU", "PRYJ", "ET", "BSL", "NK", "KYN", "CSMT"],
    "19:45", "11:05", ["1A", "2A", "3A", "SL"],
)

# =========================================================================
# CORRIDOR 3: Howrah (HWH) <-> Chennai (MAS) / Bengaluru (SMVB/SBC) — 20 trains (10 pairs)
# =========================================================================
TRAINS += make_train_pair(
    "12841", "12842",
    "Coromandel Superfast Express", "MGR Chennai Central - Howrah Coromandel Express",
    "Superfast",
    ["HWH", "KGP", "BLS", "CTC", "BBS", "KUR", "BAM", "VSKP", "RJY", "BZA", "MAS"],
    "15:20", "07:00", ["1A", "2A", "3A", "SL"],
)
TRAINS += make_train_pair(
    "12839", "12840",
    "Howrah - MGR Chennai Central Mail", "MGR Chennai Central - Howrah Mail",
    "Superfast",
    ["HWH", "KGP", "BLS", "CTC", "BBS", "KUR", "BAM", "VZM", "VSKP", "RJY", "BZA", "NLR", "GDR", "MAS"],
    "23:55", "19:15", ["1A", "2A", "3A", "SL"],
)
TRAINS += make_train_pair(
    "12245", "12246",
    "Howrah - SMVT Bengaluru Duronto Express", "SMVT Bengaluru - Howrah Duronto Express",
    "Duronto",
    ["HWH", "BBS", "VSKP", "BZA", "SMVB"],
    "10:50", "11:15", ["1A", "2A", "3A"],
)
TRAINS += make_train_pair(
    "12863", "12864",
    "Howrah - SMVT Bengaluru Superfast Express", "SMVT Bengaluru - Howrah Superfast Express",
    "Superfast",
    ["HWH", "KGP", "BLS", "CTC", "BBS", "KUR", "BAM", "VZM", "VSKP", "RJY", "BZA", "NLR", "GDR", "KPD", "JTJ", "BWT", "SMVB", "SBC"],
    "23:00", "10:35", ["2A", "3A", "SL"],
)
TRAINS += make_train_pair(
    "18045", "18046",
    "East Coast Express", "Hyderabad - Howrah East Coast Express",
    "Express",
    ["HWH", "KGP", "BLS", "CTC", "BBS", "KUR", "BAM", "VZM", "VSKP", "RJY", "BZA"],
    "11:25", "16:40", ["2A", "3A", "SL"],
)
TRAINS += make_train_pair(
    "22887", "22888",
    "Howrah - SMVT Bengaluru Humsafar Express", "SMVT Bengaluru - Howrah Humsafar Express",
    "Humsafar",
    ["HWH", "KGP", "BBS", "VSKP", "BZA", "KPD", "SMVB"],
    "12:40", "10:15", ["3A", "2A", "SL"],
)
TRAINS += make_train_pair(
    "12509", "12510",
    "SMVT Bengaluru - Guwahati Kaziranga Express", "Guwahati - SMVT Bengaluru Kaziranga Express",
    "Superfast",
    ["SBC", "SMVB", "BWT", "JTJ", "KPD", "MAS", "GDR", "NLR", "BZA", "RJY", "VSKP", "KUR", "BBS", "CTC", "BLS", "KGP", "HWH", "NJP", "GHY"],
    "23:40", "06:15", ["2A", "3A", "SL"],
)
TRAINS += make_train_pair(
    "12505", "12506",
    "North East Superfast Express", "Anand Vihar - Kamakhya North East Superfast",
    "Superfast",
    ["GHY", "NJP", "PNBE", "DDU", "PRYJ", "CNB", "TDL", "GZB", "ANVT", "NDLS"],
    "12:40", "07:40", ["1A", "2A", "3A", "SL"],
)
TRAINS += make_train_pair(
    "12253", "12254",
    "Bhagalpur - SMVT Bengaluru Anga Express", "SMVT Bengaluru - Bhagalpur Anga Express",
    "Superfast",
    ["ASN", "DGR", "HWH", "KGP", "BLS", "CTC", "BBS", "KUR", "VSKP", "RJY", "BZA", "KPD", "JTJ", "BWT", "SMVB", "SBC"],
    "13:45", "13:50", ["2A", "3A", "SL"],
)
TRAINS += make_train_pair(
    "12639", "12640",
    "Brindavan Superfast Express", "KSR Bengaluru - MGR Chennai Central Brindavan SF",
    "Superfast",
    ["MAS", "KPD", "JTJ", "BWT", "SBC"],
    "07:40", "15:10", ["CC", "EC", "SL", "3A", "2A"],
)

# Validate dataset invariants
assert len(TRAINS) == 60, f"Expected 60 trains, got {len(TRAINS)}"
train_nos = [t["train_no"] for t in TRAINS]
assert len(set(train_nos)) == 60, "Duplicate train_no found"

for t in TRAINS:
    for st in t["stops"]:
        assert st["station"] in STN_MAP, f"Missing station {st['station']} in STATIONS"
    for seg in t["segments"]:
        u, v = seg["from_stn"], seg["to_stn"]
        hav = haversine_km(u, v)
        assert seg["distance_km"] >= hav, f"{t['train_no']} {u}->{v} dist < haversine"
        spd = hav / (seg["duration_min"] / 60.0)
        assert spd < 109.0, f"{t['train_no']} {u}->{v} speed {spd:.1f} >= 109"

out_path = Path(__file__).resolve().parent.parent / "data" / "rail_network.json"
payload = {
    "metadata": {
        "name": "RailSplit Golden Quadrilateral Indian Railways Network",
        "corridors": [
            "Corridor 1: Howrah (HWH/SDAH) <-> New Delhi (NDLS/ANVT)",
            "Corridor 2: Mumbai (MMCT/BDTS/CSMT/LTT) <-> New Delhi (NDLS/NZM)",
            "Corridor 3: Howrah (HWH) <-> Chennai (MAS) / Bengaluru (SMVB/SBC)",
        ],
        "station_count": len(STATIONS),
        "train_count": len(TRAINS),
        "segment_count": sum(len(t["segments"]) for t in TRAINS),
        "classes": ALL_CLASSES,
        "quotas": ALL_QUOTAS,
    },
    "stations": STATIONS,
    "trains": TRAINS,
}
out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
print(
    f"Wrote {len(STATIONS)} stations, {len(TRAINS)} trains, "
    f"{payload['metadata']['segment_count']} segments -> {out_path}"
)
