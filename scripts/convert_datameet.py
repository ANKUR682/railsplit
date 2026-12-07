"""Convert DataMeet Indian Railways dataset (stations.json, trains.json, schedules.json)
into RailSplit's data/rail_network.json format.

Source repository: https://github.com/datameet/railways (CC0)
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import re

MINUTES_PER_DAY = 1440

# Map legacy 2016 DataMeet station codes to current IRCTC codes
CODE_ALIAS = {
    "MGS": "DDU",
    "ALD": "PRYJ",
    "CSTM": "CSMT",
}

DISPLAY_NAME_OVERRIDES = {
    "DDU": ("Pt. Deen Dayal Upadhyaya Jn", "Mughalsarai"),
    "PRYJ": ("Prayagraj Jn", "Prayagraj"),
    "CSMT": ("Chhatrapati Shivaji Maharaj Terminus", "Mumbai"),
}

# Core 36 junctions to guarantee presence across all major Indian rail corridors
CORE_HUBS = {
    "HWH", "KGP", "TATA", "RNC", "GAYA", "DDU", "PRYJ", "CNB", "NDLS",
    "BSB", "LKO", "PNBE", "BPL", "NGP", "SC", "SBC", "MAS", "CSMT",
    "ADI", "JP", "GHY", "ASN", "DHN", "BBS", "VSKP", "BZA", "JBP",
    "ET", "JHS", "AGC", "PUNE", "ST", "BRC", "KOTA", "NJP", "GKP",
}

KEEP_TRAIN_TYPES = {"Raj", "Drnt", "Shtb", "JShtb", "SKr", "GR", "SF", "Mail", "Exp"}

TYPE_MAP = {
    "Raj": "Rajdhani",
    "Drnt": "Duronto",
    "Shtb": "Shatabdi",
    "JShtb": "Shatabdi",
    "SKr": "Superfast",
    "GR": "Superfast",
    "SF": "Superfast",
    "Mail": "Express",
    "Exp": "Express",
}

TYPE_PRIORITY = {
    "Raj": 0,
    "Drnt": 1,
    "Shtb": 2,
    "JShtb": 2,
    "SKr": 3,
    "GR": 4,
    "SF": 5,
    "Mail": 6,
    "Exp": 7,
}

TYPE_SURCHARGE = {
    "Rajdhani": 1.30,
    "Duronto": 1.25,
    "Shatabdi": 1.25,
    "Superfast": 1.08,
    "Express": 1.00,
}

CLASS_RATE_PER_KM = {
    "SL": 0.55,
    "3A": 1.45,
    "2A": 2.15,
}

# High-demand end-to-end OD corridors where direct long-distance trains show heavy WL
CONGESTED_DIRECT_PAIRS = {
    ("HWH", "CNB"), ("HWH", "NDLS"), ("HWH", "PRYJ"), ("HWH", "SBC"), ("HWH", "CSMT"),
    ("HWH", "MAS"), ("HWH", "SC"), ("HWH", "ADI"), ("KGP", "NDLS"), ("KGP", "SBC"),
    ("KGP", "CNB"), ("BBS", "NDLS"), ("PURI", "NDLS"), ("CSMT", "PNBE"), ("LTT", "PNBE"),
    ("CSMT", "BBS"), ("CSMT", "HWH"), ("PUNE", "HWH"), ("NDLS", "GHY"), ("NDLS", "MAS"),
    ("NDLS", "SBC"), ("NDLS", "HWH"), ("NDLS", "PNBE"), ("PNBE", "SBC"), ("SC", "PNBE"),
}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, l1, p2, l2 = map(math.radians, (lat1, lon1, lat2, lon2))
    dp = p2 - p1
    dl = l2 - l1
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def parse_hhmmss(val: str) -> int | None:
    if not val or val == "None":
        return None
    parts = val.strip().split(":")
    if len(parts) < 2:
        return None
    try:
        hh = int(parts[0])
        mm = int(parts[1])
        return hh * 60 + mm
    except ValueError:
        return None


def clean_station_title(raw_name: str) -> str:
    s = re.sub(r"\s+", " ", raw_name.strip()).title()
    s = s.replace(" Jn", " Jn").replace(" Cst", " CST").replace(" Cantt", " Cantt")
    return s


def infer_city(clean_name: str) -> str:
    city = re.sub(r"\b(Jn|Junction|Central|City|Terminus|Term|Cantt|Town|Road|CST)\b", "", clean_name, flags=re.I)
    city = re.sub(r"\s+", " ", city).strip(" -")
    return city or clean_name


def extract_classes(props: dict, mapped_type: str) -> list[str]:
    if mapped_type in ("Rajdhani", "Duronto", "Shatabdi"):
        return ["3A", "2A"]
    classes: list[str] = []
    if props.get("sleeper"):
        classes.append("SL")
    if props.get("third_ac"):
        classes.append("3A")
    if props.get("second_ac"):
        classes.append("2A")
    if not classes:
        return ["SL", "3A", "2A"]
    # Ensure at least 3A/2A/SL for standard Express/SF so all search classes stay connected
    for req in ("SL", "3A", "2A"):
        if req not in classes:
            classes.append(req)
    return classes


def deterministic_availability(
    train_no: str,
    train_type: str,
    from_stn: str,
    to_stn: str,
    distance_km: float,
    hop_count: int,
    cls: str,
) -> tuple[str, int]:
    """Generate realistic deterministic IRCTC quota states per OD segment."""
    h = int(hashlib.md5(f"{train_no}:{from_stn}:{to_stn}:{cls}".encode()).hexdigest()[:8], 16)
    cls_scale = {"SL": 1.15, "3A": 1.0, "2A": 0.78}[cls]

    is_congested_pair = (from_stn, to_stn) in CONGESTED_DIRECT_PAIRS
    is_long_trunk = distance_km >= 950 and hop_count >= 4

    if is_congested_pair or (is_long_trunk and train_type in ("Rajdhani", "Duronto", "Superfast")):
        base_wl = 82 + (h % 62)
        return "WL", max(18, int(round(base_wl * cls_scale)))

    # Medium-long segments (>= 750 km & >= 3 hops) have mixed RAC / moderate WL on some trains
    if distance_km >= 780 and hop_count >= 3 and (h % 5 == 0):
        return "RAC", 4 + (h % 10)

    # Shorter / split segments carry confirmed AVAILABLE seats
    seats = 12 + (h % 36)
    return "AVAILABLE", seats


def convert_datameet(
    datameet_dir: Path,
    output_path: Path,
    max_stations: int = 40,
    max_trains: int = 72,
) -> dict:
    st_raw = json.loads((datameet_dir / "stations.json").read_text(encoding="utf-8"))["features"]
    tr_raw = json.loads((datameet_dir / "trains.json").read_text(encoding="utf-8"))["features"]
    sc_raw = json.loads((datameet_dir / "schedules.json").read_text(encoding="utf-8"))

    raw_stn_map: dict[str, dict] = {}
    for f in st_raw:
        if not f.get("geometry") or not f["geometry"].get("coordinates"):
            continue
        props = f["properties"]
        code = CODE_ALIAS.get(props["code"], props["code"])
        lon, lat = f["geometry"]["coordinates"][:2]
        raw_stn_map[code] = {
            "code": code,
            "raw_name": props.get("name", code),
            "state": props.get("state") or "",
            "zone": props.get("zone") or "",
            "lat": round(float(lat), 5),
            "lon": round(float(lon), 5),
        }

    train_meta: dict[str, dict] = {}
    for f in tr_raw:
        p = f["properties"]
        tno = str(p.get("number", "")).strip()
        ttype = p.get("type", "")
        if tno and ttype in KEEP_TRAIN_TYPES:
            train_meta[tno] = p

    by_train: dict[str, list[dict]] = defaultdict(list)
    for row in sc_raw:
        tno = str(row.get("train_number", "")).strip()
        if tno in train_meta:
            by_train[tno].append(row)

    # Rank hubs by frequency of Rajdhani/Duronto/SF/SKr/Shatabdi halts
    hub_score: Counter[str] = Counter()
    cleaned_halts_by_train: dict[str, list[tuple[str, int, int]]] = {}

    for tno, rows in by_train.items():
        ttype = train_meta[tno]["type"]
        weight = 3 if ttype in ("Raj", "Drnt", "Shtb", "SKr") else (2 if ttype == "SF" else 1)

        halts: list[tuple[str, int, int]] = []
        last_dep = -1
        for i, r in enumerate(rows):
            day = r.get("day")
            if day is None:
                continue
            try:
                day_int = int(day)
            except (TypeError, ValueError):
                continue
            if day_int < 1:
                continue

            is_endpoint = i == 0 or i == len(rows) - 1
            arr_str = str(r.get("arrival", "None"))
            dep_str = str(r.get("departure", "None"))
            if not (is_endpoint or arr_str == "None" or dep_str == "None" or arr_str != dep_str):
                continue

            code = CODE_ALIAS.get(r.get("station_code", ""), r.get("station_code", ""))
            if code not in raw_stn_map:
                continue

            arr_clock = parse_hhmmss(arr_str)
            dep_clock = parse_hhmmss(dep_str)
            if arr_clock is None and dep_clock is None:
                continue
            if arr_clock is None:
                arr_clock = dep_clock
            if dep_clock is None:
                dep_clock = arr_clock

            arr_abs = (day_int - 1) * MINUTES_PER_DAY + arr_clock
            dep_abs = (day_int - 1) * MINUTES_PER_DAY + dep_clock
            if dep_abs < arr_abs:
                dep_abs += MINUTES_PER_DAY
            # Skip out-of-order malformed rows
            if arr_abs <= last_dep:
                continue

            if halts and halts[-1][0] == code:
                continue
            halts.append((code, arr_abs, dep_abs))
            last_dep = dep_abs
            hub_score[code] += weight

        if len(halts) >= 2:
            cleaned_halts_by_train[tno] = halts

    # Select top stations ensuring all CORE_HUBS are present
    selected_codes = {c for c in CORE_HUBS if c in raw_stn_map}
    for code, _ in hub_score.most_common(max_stations * 3):
        if len(selected_codes) >= max_stations:
            break
        selected_codes.add(code)

    stations_out = []
    for code in sorted(selected_codes):
        info = raw_stn_map[code]
        if code in DISPLAY_NAME_OVERRIDES:
            name, city = DISPLAY_NAME_OVERRIDES[code]
        else:
            name = clean_station_title(info["raw_name"])
            city = infer_city(name)
        tier = "Hub" if (code in CORE_HUBS and hub_score[code] >= 120) or hub_score[code] >= 220 else "Tier 1"
        stations_out.append({
            "code": code,
            "name": name,
            "city": city,
            "state": info["state"],
            "lat": info["lat"],
            "lon": info["lon"],
            "tier": tier,
        })

    stn_lookup = {s["code"]: s for s in stations_out}

    # Build candidate trains restricted to stops inside selected_codes
    candidates = []
    for tno, halts in cleaned_halts_by_train.items():
        sub = [(c, a, d) for (c, a, d) in halts if c in stn_lookup]
        if len(sub) < 2:
            continue

        # Normalize Day 0 relative to first hub stop if first stop was trimmed
        day_shift = (sub[0][2] // MINUTES_PER_DAY) * MINUTES_PER_DAY
        if day_shift > 0:
            sub = [(c, a - day_shift, d - day_shift) for (c, a, d) in sub]

        meta = train_meta[tno]
        ttype_raw = meta["type"]
        mapped_type = TYPE_MAP[ttype_raw]
        classes = extract_classes(meta, mapped_type)

        # Compute realistic cumulative rail distances & validate A* heuristic speed < 109 km/h
        stops_out = []
        cum_dist = 0.0
        valid_train = True
        for idx, (c, a_min, d_min) in enumerate(sub):
            if idx > 0:
                prev_c, _, prev_d = sub[idx - 1]
                sa, sb = stn_lookup[prev_c], stn_lookup[c]
                hav = haversine_km(sa["lat"], sa["lon"], sb["lat"], sb["lon"])
                seg_dur = a_min - prev_d
                if seg_dur <= 0 or hav <= 0:
                    valid_train = False
                    break
                # Ensure Haversine speed < 108 km/h so 110 km/h A* heuristic is strictly admissible
                if (hav / (seg_dur / 60.0)) >= 108.0:
                    valid_train = False
                    break
                cum_dist = round(cum_dist + max(hav * 1.12, 10.0), 1)
            stops_out.append({
                "station": c,
                "arr_min": a_min,
                "dep_min": d_min,
                "distance_km": cum_dist,
            })

        if not valid_train or len(stops_out) < 2:
            continue

        # Validate all i < j segments obey speed admissibility
        segments_out = []
        for i in range(len(stops_out)):
            for j in range(i + 1, len(stops_out)):
                u = stops_out[i]["station"]
                v = stops_out[j]["station"]
                dep_m = stops_out[i]["dep_min"]
                arr_m = stops_out[j]["arr_min"]
                dur_m = arr_m - dep_m
                dist = round(stops_out[j]["distance_km"] - stops_out[i]["distance_km"], 1)
                su, sv = stn_lookup[u], stn_lookup[v]
                hav = haversine_km(su["lat"], su["lon"], sv["lat"], sv["lon"])
                if hav < 35.0 or dur_m <= 0 or dist < hav or (hav / (dur_m / 60.0)) >= 108.0:
                    continue

                hop_count = j - i
                fares = {}
                avail = {}
                for cls in classes:
                    raw_fare = max(120.0, dist * CLASS_RATE_PER_KM[cls] * TYPE_SURCHARGE[mapped_type])
                    fares[cls] = int(round(raw_fare / 5.0) * 5)
                    st_status, st_num = deterministic_availability(
                        tno, mapped_type, u, v, dist, hop_count, cls
                    )
                    avail[cls] = {"status": st_status, "number": st_num}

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

        if not segments_out:
            continue

        # Priority score: favor flagship trains + strong hub coverage
        has_congested_od = any(
            (s["from_stn"], s["to_stn"]) in CONGESTED_DIRECT_PAIRS for s in segments_out
        )
        priority_key = (
            0 if has_congested_od else 1,
            TYPE_PRIORITY.get(ttype_raw, 9),
            -len(stops_out),
            tno,
        )
        candidates.append((
            priority_key,
            {
                "train_no": tno,
                "train_name": re.sub(r"\s+", " ", str(meta.get("name", f"Train {tno}")).strip()),
                "train_type": mapped_type,
                "running_days": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
                "classes": classes,
                "stops": stops_out,
                "segments": segments_out,
            },
        ))

    candidates.sort(key=lambda item: item[0])
    trains_out = [item[1] for item in candidates[:max_trains]]

    payload = {
        "metadata": {
            "name": "RailSplit Indian Railways Network (DataMeet)",
            "source": "https://github.com/datameet/railways",
            "station_count": len(stations_out),
            "train_count": len(trains_out),
            "segment_count": sum(len(t["segments"]) for t in trains_out),
            "classes": ["SL", "3A", "2A"],
        },
        "stations": stations_out,
        "trains": trains_out,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert DataMeet railways data to RailSplit JSON.")
    parser.add_argument(
        "--datameet-dir",
        type=Path,
        default=Path(r"C:\Users\Shiva\.gemini\antigravity\brain\e712a5fa-249f-4e83-9cf3-02565867387a\scratch\datameet_railways"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "data" / "rail_network.json",
    )
    parser.add_argument("--max-stations", type=int, default=40)
    parser.add_argument("--max-trains", type=int, default=72)
    args = parser.parse_args()

    payload = convert_datameet(
        datameet_dir=args.datameet_dir,
        output_path=args.output,
        max_stations=args.max_stations,
        max_trains=args.max_trains,
    )
    meta = payload["metadata"]
    print(
        f"Converted DataMeet dataset -> {args.output}: "
        f"{meta['station_count']} stations, {meta['train_count']} trains, {meta['segment_count']} segments"
    )


if __name__ == "__main__":
    main()
