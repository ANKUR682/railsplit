"""Time-dependent multi-criteria A* routing engine for Indian Railways split journeys."""
from __future__ import annotations

import heapq
import math
import time
from dataclasses import dataclass

from src.graph import RailNetworkGraph, TrainLeg, next_departure_time

MAX_EXPRESS_SPEED_KMH = 110.0
DETOUR_RATIO_LIMIT = 1.45


@dataclass(frozen=True)
class CostWeights:
    """Multi-criteria optimization weights for composite route scoring."""

    time_weight: float = 1.0
    risk_weight: float = 900.0
    fare_weight: float = 0.12
    transfer_penalty: float = 45.0


OPTIMIZATION_MODES: dict[str, CostWeights] = {
    "Balanced": CostWeights(time_weight=1.0, risk_weight=900.0, fare_weight=0.12, transfer_penalty=45.0),
    "Max Seat Confirmation": CostWeights(
        time_weight=0.4, risk_weight=2400.0, fare_weight=0.04, transfer_penalty=25.0
    ),
    "Fastest Arrival": CostWeights(
        time_weight=1.8, risk_weight=350.0, fare_weight=0.03, transfer_penalty=30.0
    ),
    "Lowest Fare": CostWeights(
        time_weight=0.3, risk_weight=600.0, fare_weight=0.85, transfer_penalty=20.0
    ),
}


@dataclass(frozen=True, order=True)
class ItineraryLeg:
    """Scheduled leg instantiated with concrete trip-relative timestamps."""

    leg: TrainLeg
    board_time_min: int
    arrive_time_min: int
    layover_before_min: int = 0


@dataclass(frozen=True)
class Itinerary:
    """Complete direct or multi-leg split-journey itinerary."""

    legs: tuple[ItineraryLeg, ...]
    total_duration_min: int
    travel_time_min: int
    total_layover_min: int
    total_fare: float
    total_distance_km: float
    confirmation_prob: float
    composite_cost: float

    @property
    def transfers(self) -> int:
        return max(0, len(self.legs) - 1)

    @property
    def is_direct(self) -> bool:
        return len(self.legs) == 1

    @property
    def junctions(self) -> tuple[str, ...]:
        return tuple(item.leg.to_stn for item in self.legs[:-1])

    @property
    def train_signature(self) -> tuple[str, ...]:
        return tuple(item.leg.train_no for item in self.legs)

    @property
    def station_sequence(self) -> list[str]:
        if not self.legs:
            return []
        seq = [self.legs[0].leg.from_stn]
        seq.extend(item.leg.to_stn for item in self.legs)
        return seq


@dataclass(frozen=True)
class SearchStats:
    """Telemetry captured during a single graph search execution."""

    runtime_ms: float
    nodes_explored: int
    edges_examined: int
    edges_pruned: int
    detour_pruned: int
    constraint_pruned: int
    pareto_pruned: int
    prune_pct: float


@dataclass(frozen=True)
class RouteSearchResponse:
    """Structured search outcome containing optimal, direct, split, and alternative options."""

    best_itinerary: Itinerary | None
    best_direct: Itinerary | None
    best_split: Itinerary | None
    alternatives: list[Itinerary]
    stats: SearchStats


def leg_composite_cost(leg: TrainLeg, layover_min: int, weights: CostWeights, is_transfer: bool) -> float:
    """Compute exact additive cost contribution of traversing a TrainLeg after layover_min."""
    prob = max(0.01, min(1.0, leg.confirmation_prob))
    risk_cost = weights.risk_weight * (-math.log(prob))
    time_cost = weights.time_weight * (leg.duration_min + layover_min)
    fare_cost = weights.fare_weight * leg.fare
    xfer_cost = weights.transfer_penalty if is_transfer else 0.0
    return time_cost + risk_cost + fare_cost + xfer_cost


class RailRouter:
    """Time-expanded multi-criteria A* / Dijkstra routing engine."""

    def __init__(self, graph: RailNetworkGraph):
        self.graph = graph
        self._base_cost_cache: dict[CostWeights, dict[int, float]] = {}

    def _get_base_costs(self, weights: CostWeights) -> dict[int, float]:
        cached = self._base_cost_cache.get(weights)
        if cached is not None:
            return cached
        w_t = weights.time_weight
        w_r = weights.risk_weight
        w_f = weights.fare_weight
        log_fn = math.log
        costs: dict[int, float] = {}
        for legs in self.graph.adj.values():
            for leg in legs:
                p = leg.confirmation_prob
                if p < 0.01:
                    p = 0.01
                costs[id(leg)] = w_t * leg.duration_min + w_r * (-log_fn(p)) + w_f * leg.fare
        self._base_cost_cache[weights] = costs
        return costs

    def heuristic_cost(self, station_code: str, dst: str, weights: CostWeights) -> float:
        """Admissible Haversine A* lower bound on remaining cost to destination."""
        if station_code == dst:
            return 0.0
        dist_km = self.graph.station_distance_km(station_code, dst)
        min_time_min = (dist_km / MAX_EXPRESS_SPEED_KMH) * 60.0
        return weights.time_weight * min_time_min

    def _is_within_detour_bound(self, src: str, candidate: str, dst: str, direct_dist_km: float) -> bool:
        """Check whether routing through candidate stays within 1.45x direct Haversine distance."""
        if candidate == src or candidate == dst or direct_dist_km <= 0.0:
            return True
        via_dist = (
            self.graph.station_distance_km(src, candidate)
            + self.graph.station_distance_km(candidate, dst)
        )
        return via_dist <= DETOUR_RATIO_LIMIT * direct_dist_km

    def _build_itinerary(
        self,
        path_edges: tuple[ItineraryLeg, ...],
        composite_cost: float,
    ) -> Itinerary:
        travel_time = sum(item.leg.duration_min for item in path_edges)
        layover_time = sum(item.layover_before_min for item in path_edges)
        total_duration = path_edges[-1].arrive_time_min - path_edges[0].board_time_min
        total_fare = sum(item.leg.fare for item in path_edges)
        total_dist = sum(item.leg.distance_km for item in path_edges)
        conf_prob = 1.0
        for item in path_edges:
            conf_prob *= item.leg.confirmation_prob
        return Itinerary(
            legs=path_edges,
            total_duration_min=total_duration,
            travel_time_min=travel_time,
            total_layover_min=layover_time,
            total_fare=round(total_fare, 2),
            total_distance_km=round(total_dist, 1),
            confirmation_prob=round(conf_prob, 4),
            composite_cost=round(composite_cost, 4),
        )

    def _best_direct_itinerary(self, src: str, dst: str, weights: CostWeights) -> Itinerary | None:
        best: Itinerary | None = None
        for leg in self.graph.outgoing_legs(src):
            if leg.to_stn != dst:
                continue
            cost = leg_composite_cost(leg, layover_min=0, weights=weights, is_transfer=False)
            inst_leg = ItineraryLeg(
                leg=leg,
                board_time_min=leg.dep_clock_min,
                arrive_time_min=leg.dep_clock_min + leg.duration_min,
                layover_before_min=0,
            )
            itin = self._build_itinerary((inst_leg,), cost)
            if best is None or itin.composite_cost < best.composite_cost:
                best = itin
        return best

    def search(
        self,
        src: str,
        dst: str,
        mode: str | CostWeights = "Balanced",
        min_layover_min: int = 45,
        max_layover_min: int = 480,
        max_transfers: int = 2,
        use_astar: bool = True,
        use_detour_pruning: bool = True,
        use_pareto_pruning: bool = True,
        top_k: int = 1,
    ) -> RouteSearchResponse:
        """Execute time-dependent multi-criteria A* / Dijkstra search from src to dst.

        Priority queue state:
            (composite_cost, total_duration_min, current_station, current_time_min, legs_used, path_edges)
        where composite_cost = g_cost + heuristic(current_station, dst).
        """
        t0 = time.perf_counter()

        if src not in self.graph.stations or dst not in self.graph.stations or src == dst:
            empty_stats = SearchStats(0.0, 0, 0, 0, 0, 0, 0, 0.0)
            return RouteSearchResponse(None, None, None, [], empty_stats)

        weights = OPTIMIZATION_MODES.get(mode, OPTIMIZATION_MODES["Balanced"]) if isinstance(mode, str) else mode
        max_legs = max(1, max_transfers + 1)
        direct_dist_km = self.graph.station_distance_km(src, dst)

        # Precompute station bitmasks, heuristic table, and detour-allowed set in O(V)
        station_codes = list(self.graph.stations.keys())
        stn_bit = {code: (1 << idx) for idx, code in enumerate(station_codes)}
        if use_astar:
            h_table = {
                code: (
                    0.0
                    if code == dst
                    else weights.time_weight
                    * (self.graph.station_distance_km(code, dst) / MAX_EXPRESS_SPEED_KMH)
                    * 60.0
                )
                for code in station_codes
            }
        else:
            h_table = {code: 0.0 for code in station_codes}

        if use_detour_pruning and direct_dist_km > 0.0:
            limit_km = DETOUR_RATIO_LIMIT * direct_dist_km
            allowed_stns = {
                code
                for code in station_codes
                if code == src
                or code == dst
                or (
                    self.graph.station_distance_km(src, code)
                    + self.graph.station_distance_km(code, dst)
                )
                <= limit_km
            }
        else:
            allowed_stns = set(station_codes)

        # Priority queue state:
        # (composite_cost, total_duration_min, current_station, current_time_min, legs_used, path_edges, visited_mask)
        # Note: composite_cost = g_cost + h_cost.
        start_h = h_table[src]
        pq: list[tuple[float, int, str, int, int, tuple[ItineraryLeg, ...], int]] = [
            (start_h, 0, src, 0, 0, (), stn_bit[src])
        ]

        # Pareto frontier per (station, legs_used) storing non-dominated (arr_time, g_cost) pairs
        pareto_frontier: dict[tuple[str, int], list[tuple[int, float]]] = {}

        nodes_explored = 0
        edges_examined = 0
        detour_pruned = 0
        constraint_pruned = 0
        pareto_pruned = 0

        goal_results: list[Itinerary] = []
        seen_signatures: set[tuple[str, ...]] = set()
        best_goal_cost: float | None = None

        adj_by_dst = self.graph.adj_by_dst
        base_costs = self._get_base_costs(weights)
        heappop = heapq.heappop
        heappush = heapq.heappush
        w_time = weights.time_weight
        w_xfer = weights.transfer_penalty

        while pq:
            f_cost, total_dur, cur_stn, cur_time, legs_used, path_edges, visited_mask = heappop(pq)
            nodes_explored += 1

            g_cost = f_cost - h_table[cur_stn]

            if best_goal_cost is not None and f_cost > best_goal_cost * 1.85 and len(goal_results) >= top_k:
                break

            if cur_stn == dst and legs_used > 0:
                itin = self._build_itinerary(path_edges, g_cost)
                if best_goal_cost is None:
                    best_goal_cost = itin.composite_cost
                sig = itin.train_signature
                if sig not in seen_signatures:
                    seen_signatures.add(sig)
                    goal_results.append(itin)
                if len(goal_results) >= top_k:
                    break
                continue

            if legs_used >= max_legs:
                continue

            if use_pareto_pruning and legs_used > 0:
                frontier = pareto_frontier.get((cur_stn, legs_used))
                if frontier:
                    dominated = False
                    for p_arr, p_g in frontier:
                        if p_arr <= cur_time and (cur_time - p_arr) <= 45 and (p_g + w_time * (cur_time - p_arr)) < g_cost - 1e-6:
                            dominated = True
                            break
                    if dominated:
                        pareto_pruned += 1
                        continue

            prev_train_no = path_edges[-1].leg.train_no if path_edges else None
            first_board = path_edges[0].board_time_min if path_edges else 0
            is_transfer = legs_used > 0
            new_legs_used = legs_used + 1

            for nxt, legs_group in adj_by_dst.get(cur_stn, ()):
                group_len = len(legs_group)
                if new_legs_used == max_legs and nxt != dst:
                    edges_examined += group_len
                    constraint_pruned += group_len
                    continue
                nxt_bit = stn_bit[nxt]
                if visited_mask & nxt_bit:
                    edges_examined += group_len
                    constraint_pruned += group_len
                    continue
                if nxt not in allowed_stns:
                    edges_examined += group_len
                    detour_pruned += group_len
                    continue

                nxt_h = h_table[nxt]
                nxt_mask = visited_mask | nxt_bit

                for leg in legs_group:
                    edges_examined += 1
                    if prev_train_no is not None and leg.train_no == prev_train_no:
                        constraint_pruned += 1
                        continue

                    dep_clock = leg.dep_min % 1440
                    if legs_used == 0:
                        board_time = dep_clock
                        layover = 0
                        trip_start = board_time
                    else:
                        earliest_board = cur_time + min_layover_min
                        days_offset = (earliest_board - dep_clock + 1439) // 1440
                        board_time = dep_clock + (days_offset if days_offset > 0 else 0) * 1440
                        layover = board_time - cur_time
                        if layover < min_layover_min or layover > max_layover_min:
                            constraint_pruned += 1
                            continue
                        trip_start = first_board

                    arr_time = board_time + leg.duration_min
                    step_cost = base_costs[id(leg)] + w_time * layover + (w_xfer if is_transfer else 0.0)
                    new_g = g_cost + step_cost
                    new_f = new_g + nxt_h
                    new_dur = arr_time - trip_start

                    if use_pareto_pruning and nxt != dst:
                        is_dom = False
                        for prev_k in range(1, new_legs_used + 1):
                            f_list = pareto_frontier.get((nxt, prev_k))
                            if not f_list:
                                continue
                            for p_arr, p_g in f_list:
                                if (
                                    p_arr <= arr_time
                                    and (arr_time - p_arr) <= 45
                                    and (p_g + w_time * (arr_time - p_arr)) <= new_g + 1e-6
                                ):
                                    is_dom = True
                                    break
                            if is_dom:
                                break
                        if is_dom:
                            pareto_pruned += 1
                            continue
                        key = (nxt, new_legs_used)
                        frontier = pareto_frontier.get(key)
                        if frontier is None:
                            pareto_frontier[key] = [(arr_time, new_g)]
                        else:
                            frontier.append((arr_time, new_g))

                    inst_leg = ItineraryLeg(
                        leg=leg,
                        board_time_min=board_time,
                        arrive_time_min=arr_time,
                        layover_before_min=layover,
                    )
                    heappush(
                        pq,
                        (new_f, new_dur, nxt, arr_time, new_legs_used, path_edges + (inst_leg,), nxt_mask),
                    )

        runtime_ms = (time.perf_counter() - t0) * 1000.0
        total_pruned = detour_pruned + constraint_pruned + pareto_pruned
        prune_pct = (total_pruned / edges_examined * 100.0) if edges_examined > 0 else 0.0

        stats = SearchStats(
            runtime_ms=round(runtime_ms, 3),
            nodes_explored=nodes_explored,
            edges_examined=edges_examined,
            edges_pruned=total_pruned,
            detour_pruned=detour_pruned,
            constraint_pruned=constraint_pruned,
            pareto_pruned=pareto_pruned,
            prune_pct=round(prune_pct, 1),
        )

        goal_results.sort(key=lambda r: r.composite_cost)
        best_itinerary = goal_results[0] if goal_results else None
        best_direct = self._best_direct_itinerary(src, dst, weights)

        best_split: Itinerary | None = None
        for r in goal_results:
            if not r.is_direct:
                best_split = r
                break

        if best_split is None and max_transfers >= 1 and best_itinerary is not None and best_itinerary.is_direct:
            # Find best split specifically for side-by-side comparison without altering stats
            split_resp = self._find_best_split_only(
                src, dst, weights, min_layover_min, max_layover_min, max_transfers
            )
            best_split = split_resp

        return RouteSearchResponse(
            best_itinerary=best_itinerary,
            best_direct=best_direct,
            best_split=best_split,
            alternatives=goal_results,
            stats=stats,
        )

    def _find_best_split_only(
        self,
        src: str,
        dst: str,
        weights: CostWeights,
        min_layover_min: int,
        max_layover_min: int,
        max_transfers: int,
    ) -> Itinerary | None:
        """Auxiliary search restricted to >= 1 transfer for side-by-side comparison."""
        direct_dist_km = self.graph.station_distance_km(src, dst)
        max_legs = max(2, max_transfers + 1)
        pq: list[tuple[float, int, str, int, int, tuple[ItineraryLeg, ...]]] = [
            (self.heuristic_cost(src, dst, weights), 0, src, 0, 0, ())
        ]
        best_g: dict[tuple[str, int, int], float] = {}

        while pq:
            f_cost, _, cur_stn, cur_time, legs_used, path_edges = heapq.heappop(pq)
            g_cost = f_cost - self.heuristic_cost(cur_stn, dst, weights)

            if cur_stn == dst and legs_used >= 2:
                return self._build_itinerary(path_edges, g_cost)
            if legs_used >= max_legs:
                continue

            visited = {item.leg.from_stn for item in path_edges}
            if path_edges:
                visited.add(path_edges[-1].leg.to_stn)
            prev_train = path_edges[-1].leg.train_no if path_edges else None

            for leg in self.graph.outgoing_legs(cur_stn):
                nxt = leg.to_stn
                if legs_used == 0 and nxt == dst:
                    continue
                if nxt in visited or (prev_train and leg.train_no == prev_train):
                    continue
                if not self._is_within_detour_bound(src, nxt, dst, direct_dist_km):
                    continue

                if legs_used == 0:
                    board_time = leg.dep_clock_min
                    layover = 0
                else:
                    board_time = next_departure_time(cur_time, leg.dep_clock_min, min_layover_min)
                    layover = board_time - cur_time
                    if layover < min_layover_min or layover > max_layover_min:
                        continue

                arr_time = board_time + leg.duration_min
                new_g = g_cost + leg_composite_cost(leg, layover, weights, is_transfer=(legs_used > 0))
                new_legs = legs_used + 1
                bucket = (nxt, new_legs, arr_time // 30)
                if nxt != dst and best_g.get(bucket, float("inf")) <= new_g:
                    continue
                best_g[bucket] = new_g

                inst = ItineraryLeg(leg=leg, board_time_min=board_time, arrive_time_min=arr_time, layover_before_min=layover)
                new_f = new_g + self.heuristic_cost(nxt, dst, weights)
                new_dur = arr_time - (path_edges[0].board_time_min if path_edges else board_time)
                heapq.heappush(pq, (new_f, new_dur, nxt, arr_time, new_legs, path_edges + (inst,)))
        return None
