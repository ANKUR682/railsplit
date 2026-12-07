"""Time-expanded directed multigraph representation for Indian Railways routing."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MINUTES_PER_DAY = 1440


@dataclass(frozen=True)
class Station:
    """Represents a railway station node with geospatial metadata."""

    code: str
    name: str
    city: str
    state: str
    lat: float
    lon: float
    tier: str = "Tier 1"


@dataclass(frozen=True, order=True)
class TrainLeg:
    """Scheduled directed edge between two stations on a single train."""

    train_no: str
    train_name: str
    train_type: str
    from_stn: str
    to_stn: str
    dep_min: int
    arr_min: int
    duration_min: int
    distance_km: float
    fare: float
    availability_status: str
    wl_number: int
    confirmation_prob: float
    travel_class: str = "3A"
    available_seats: int = 0
    rac_number: int = 0
    hop_count: int = 1
    running_days: tuple[str, ...] = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

    @property
    def dep_clock_min(self) -> int:
        """Departure time within the 24-hour clock [0, 1440)."""
        return self.dep_min % MINUTES_PER_DAY


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in kilometers between two coordinates."""
    earth_radius_km = 6371.0
    phi1, lam1, phi2, lam2 = map(math.radians, (lat1, lon1, lat2, lon2))
    dphi = phi2 - phi1
    dlam = lam2 - lam1
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2.0) ** 2
    return 2.0 * earth_radius_km * math.asin(min(1.0, math.sqrt(a)))


def compute_confirmation_prob(status: str, number: int = 0) -> float:
    """Return probability [0.02, 1.0] of holding a confirmed berth at chart preparation."""
    norm = status.strip().upper()
    if norm == "AVAILABLE":
        return 1.0
    if norm == "RAC":
        return 0.78
    if norm == "WL":
        # Exponential decay with waitlist depth; WL/1 ~0.70, WL/40 ~0.28, WL/120 ~0.04
        return round(max(0.02, 0.72 * math.exp(-0.024 * max(1, number))), 4)
    return 0.5


def format_clock_time(abs_min: int, show_day_badge: bool = True) -> str:
    """Format absolute minutes from Day 0 midnight into HH:MM (+Nd)."""
    day = abs_min // MINUTES_PER_DAY
    rem = abs_min % MINUTES_PER_DAY
    hh, mm = divmod(rem, 60)
    base = f"{hh:02d}:{mm:02d}"
    if show_day_badge and day > 0:
        return f"{base} (+{day}d)"
    return base


def format_duration(minutes: int) -> str:
    """Format duration in minutes into 'Xh Ym'."""
    minutes = max(0, int(minutes))
    hrs, mins = divmod(minutes, 60)
    if hrs == 0:
        return f"{mins}m"
    if mins == 0:
        return f"{hrs}h"
    return f"{hrs}h {mins}m"


def next_departure_time(current_time_min: int, leg_dep_clock_min: int, min_layover_min: int) -> int:
    """Compute the earliest valid absolute boarding time >= current_time_min + min_layover_min.

    Handles overnight / multi-day wrap-around cleanly across midnight boundaries.
    """
    earliest_board = current_time_min + min_layover_min
    days_offset = (earliest_board - leg_dep_clock_min + MINUTES_PER_DAY - 1) // MINUTES_PER_DAY
    return leg_dep_clock_min + max(0, days_offset) * MINUTES_PER_DAY


class RailNetworkGraph:
    """Time-expanded directed multigraph of Indian Railways stations and train legs."""

    def __init__(
        self,
        stations: dict[str, Station],
        adj: dict[str, list[TrainLeg]],
        raw_data: dict[str, Any] | None = None,
    ):
        self.stations: dict[str, Station] = stations
        self.adj: dict[str, list[TrainLeg]] = adj
        self.adj_by_dst: dict[str, tuple[tuple[str, tuple[TrainLeg, ...]], ...]] = {}
        for u, legs in adj.items():
            grouped: dict[str, list[TrainLeg]] = {}
            for leg in legs:
                grouped.setdefault(leg.to_stn, []).append(leg)
            self.adj_by_dst[u] = tuple((v, tuple(v_legs)) for v, v_legs in grouped.items())
        self.raw_data = raw_data
        self._dist_cache: dict[tuple[str, str], float] = {}
        if len(stations) <= 120:
            codes = list(stations.keys())
            for i, ca in enumerate(codes):
                sa = stations[ca]
                for cb in codes[i + 1 :]:
                    sb = stations[cb]
                    key = (ca, cb) if ca < cb else (cb, ca)
                    self._dist_cache[key] = haversine_km(sa.lat, sa.lon, sb.lat, sb.lon)

    @property
    def station_count(self) -> int:
        return len(self.stations)

    @property
    def edge_count(self) -> int:
        return sum(len(legs) for legs in self.adj.values())

    def station_distance_km(self, code_a: str, code_b: str) -> float:
        """Cached Haversine distance in km between two stations."""
        if code_a == code_b:
            return 0.0
        key = (code_a, code_b) if code_a < code_b else (code_b, code_a)
        cached = self._dist_cache.get(key)
        if cached is not None:
            return cached
        sa = self.stations[code_a]
        sb = self.stations[code_b]
        dist = haversine_km(sa.lat, sa.lon, sb.lat, sb.lon)
        self._dist_cache[key] = dist
        return dist

    def outgoing_legs(self, station_code: str) -> list[TrainLeg]:
        """Return all scheduled outgoing TrainLeg edges from station_code."""
        return self.adj.get(station_code, [])

    @classmethod
    def from_json(
        cls,
        json_path: str | Path,
        travel_class: str = "3A",
        festival_rush: bool = False,
    ) -> "RailNetworkGraph":
        """Load dataset from JSON and construct graph for a specific class and demand regime."""
        path = Path(json_path)
        raw = json.loads(path.read_text(encoding="utf-8"))
        return cls.from_dict(raw, travel_class=travel_class, festival_rush=festival_rush)

    @classmethod
    def from_dict(
        cls,
        raw: dict[str, Any],
        travel_class: str = "3A",
        festival_rush: bool = False,
    ) -> "RailNetworkGraph":
        """Construct RailNetworkGraph from parsed JSON dictionary."""
        stations: dict[str, Station] = {}
        for s in raw.get("stations", []):
            stn = Station(
                code=s["code"],
                name=s["name"],
                city=s["city"],
                state=s.get("state", ""),
                lat=float(s["lat"]),
                lon=float(s["lon"]),
                tier=s.get("tier", "Tier 1"),
            )
            stations[stn.code] = stn

        adj: dict[str, list[TrainLeg]] = {code: [] for code in stations}
        for train in raw.get("trains", []):
            if travel_class not in train.get("classes", []):
                continue
            stop_index = {st["station"]: idx for idx, st in enumerate(train.get("stops", []))}
            running_days = tuple(
                train.get("running_days", ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])
            )

            for seg in train.get("segments", []):
                avail_info = seg.get("availability", {}).get(travel_class)
                fare = seg.get("fares", {}).get(travel_class)
                if avail_info is None or fare is None:
                    continue

                u = seg["from_stn"]
                v = seg["to_stn"]
                if u not in stations or v not in stations:
                    continue

                hop_count = max(1, stop_index.get(v, 1) - stop_index.get(u, 0))
                dist_km = float(seg["distance_km"])
                status = avail_info["status"].upper()
                num = int(avail_info.get("number", 0))

                if festival_rush:
                    status, num = _apply_festival_rush(status, num, dist_km, hop_count)

                wl_num = num if status == "WL" else 0
                rac_num = num if status == "RAC" else 0
                avl_seats = num if status == "AVAILABLE" else 0
                conf_prob = compute_confirmation_prob(status, wl_num)

                leg = TrainLeg(
                    train_no=train["train_no"],
                    train_name=train["train_name"],
                    train_type=train["train_type"],
                    from_stn=u,
                    to_stn=v,
                    dep_min=int(seg["dep_min"]),
                    arr_min=int(seg["arr_min"]),
                    duration_min=int(seg["duration_min"]),
                    distance_km=dist_km,
                    fare=float(fare),
                    availability_status=status,
                    wl_number=wl_num,
                    confirmation_prob=conf_prob,
                    travel_class=travel_class,
                    available_seats=avl_seats,
                    rac_number=rac_num,
                    hop_count=hop_count,
                    running_days=running_days,
                )
                adj[u].append(leg)

        for code in adj:
            adj[code].sort(
                key=lambda l: (l.dep_clock_min, -l.confirmation_prob, l.duration_min, l.train_no)
            )

        return cls(stations=stations, adj=adj, raw_data=raw)

    @classmethod
    def from_legs(cls, stations: list[Station], legs: list[TrainLeg]) -> "RailNetworkGraph":
        """Convenience constructor for unit tests using explicit Station and TrainLeg lists."""
        stn_map = {s.code: s for s in stations}
        adj: dict[str, list[TrainLeg]] = {s.code: [] for s in stations}
        for leg in legs:
            adj.setdefault(leg.from_stn, []).append(leg)
        return cls(stations=stn_map, adj=adj)


def _apply_festival_rush(status: str, number: int, distance_km: float, hop_count: int) -> tuple[str, int]:
    """Simulate peak holiday/festival congestion on long direct corridors."""
    if status == "WL":
        return "WL", min(250, int(number * 1.35) + 25)
    if status == "RAC":
        if distance_km >= 650 or hop_count >= 3:
            return "WL", 45 + number * 3
        return "RAC", number + 8
    if distance_km >= 820 or hop_count >= 5:
        spike = 95 + (int(distance_km) % 65)
        return "WL", spike
    if distance_km >= 680 and hop_count >= 4:
        return "RAC", 14
    return "AVAILABLE", max(4, number // 2)
