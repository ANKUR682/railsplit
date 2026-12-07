"""Benchmarking & invariant verification suite for RailSplit routing engine."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import statistics

from src.graph import RailNetworkGraph, format_duration
from src.router import RailRouter

DEFAULT_DATASET = Path(__file__).resolve().parent.parent / "data" / "rail_network.json"

BENCHMARK_CORRIDORS: list[tuple[str, str, str]] = [
    ("HWH", "CNB", "Howrah -> Kanpur Central"),
    ("KGP", "NDLS", "Kharagpur -> New Delhi"),
    ("HWH", "SBC", "Howrah -> KSR Bengaluru"),
    ("CSMT", "PNBE", "Mumbai CSMT -> Patna Jn"),
    ("NDLS", "GHY", "New Delhi -> Guwahati"),
    ("HWH", "CSMT", "Howrah -> Mumbai CSMT"),
    ("NDLS", "MAS", "New Delhi -> Chennai Central"),
    ("NDLS", "SBC", "New Delhi -> KSR Bengaluru"),
    ("PUNE", "HWH", "Pune -> Howrah"),
    ("CSMT", "BBS", "Mumbai CSMT -> Bhubaneswar"),
]


@dataclass(frozen=True)
class CorridorBenchmark:
    """Comparison between Unpruned Dijkstra and A* + Detour + Pareto Pruned search."""

    src: str
    dst: str
    label: str
    unpruned_ms: float
    pruned_ms: float
    speedup: float
    unpruned_nodes: int
    pruned_nodes: int
    edges_pruned_pct: float
    direct_prob: float
    best_prob: float
    confirmation_boost_pct: float
    optimal_cost_match: bool
    recommended_summary: str


def run_corridor_benchmarks(
    dataset_path: str | Path = DEFAULT_DATASET,
    travel_class: str = "3A",
    festival_rush: bool = False,
    repeats: int = 3,
) -> list[CorridorBenchmark]:
    """Run latency, pruning, and confirmation-odds benchmarks across key corridors."""
    graph = RailNetworkGraph.from_json(dataset_path, travel_class=travel_class, festival_rush=festival_rush)
    router = RailRouter(graph)

    # Warmup JIT/cache structures
    router.search("HWH", "CNB", top_k=1)

    results: list[CorridorBenchmark] = []
    for src, dst, label in BENCHMARK_CORRIDORS:
        unpruned_times = []
        pruned_times = []
        unpruned_resp = None
        pruned_resp = None

        for _ in range(repeats):
            u_res = router.search(
                src, dst, use_astar=False, use_detour_pruning=False, use_pareto_pruning=False, top_k=1
            )
            p_res = router.search(
                src, dst, use_astar=True, use_detour_pruning=True, use_pareto_pruning=True, top_k=1
            )
            unpruned_times.append(u_res.stats.runtime_ms)
            pruned_times.append(p_res.stats.runtime_ms)
            unpruned_resp = u_res
            pruned_resp = p_res

        assert unpruned_resp is not None and pruned_resp is not None
        u_ms = statistics.median(unpruned_times)
        p_ms = statistics.median(pruned_times)
        speedup = (u_ms / p_ms) if p_ms > 0 else 1.0

        d_prob = pruned_resp.best_direct.confirmation_prob if pruned_resp.best_direct else 0.0
        b_prob = pruned_resp.best_itinerary.confirmation_prob if pruned_resp.best_itinerary else 0.0
        boost = (b_prob - d_prob) * 100.0

        u_cost = unpruned_resp.best_itinerary.composite_cost if unpruned_resp.best_itinerary else float("inf")
        p_cost = pruned_resp.best_itinerary.composite_cost if pruned_resp.best_itinerary else float("inf")
        cost_match = abs(u_cost - p_cost) <= 1e-3

        if pruned_resp.best_itinerary:
            itin = pruned_resp.best_itinerary
            route_str = " -> ".join(itin.station_sequence)
            rec = f"{route_str} ({itin.transfers} stop{'s' if itin.transfers != 1 else ''}, {format_duration(itin.total_duration_min)})"
        else:
            rec = "No route"

        results.append(
            CorridorBenchmark(
                src=src,
                dst=dst,
                label=label,
                unpruned_ms=round(u_ms, 2),
                pruned_ms=round(p_ms, 2),
                speedup=round(speedup, 2),
                unpruned_nodes=unpruned_resp.stats.nodes_explored,
                pruned_nodes=pruned_resp.stats.nodes_explored,
                edges_pruned_pct=pruned_resp.stats.prune_pct,
                direct_prob=round(d_prob * 100.0, 1),
                best_prob=round(b_prob * 100.0, 1),
                confirmation_boost_pct=round(boost, 1),
                optimal_cost_match=cost_match,
                recommended_summary=rec,
            )
        )

    return results


def verify_invariants(
    dataset_path: str | Path = DEFAULT_DATASET,
    travel_class: str = "3A",
    min_layover_min: int = 45,
    max_layover_min: int = 480,
    max_transfers: int = 2,
) -> list[str]:
    """Verify transfer buffers, max-legs cap, and admissibility invariants across corridors."""
    graph = RailNetworkGraph.from_json(dataset_path, travel_class=travel_class)
    router = RailRouter(graph)
    violations: list[str] = []

    for src, dst, _ in BENCHMARK_CORRIDORS:
        res = router.search(
            src,
            dst,
            min_layover_min=min_layover_min,
            max_layover_min=max_layover_min,
            max_transfers=max_transfers,
            top_k=3,
        )
        for itin in res.alternatives:
            if itin.transfers > max_transfers:
                violations.append(f"{src}->{dst}: exceeded max_transfers ({itin.transfers} > {max_transfers})")
            for idx, item in enumerate(itin.legs):
                if idx > 0:
                    if not (min_layover_min <= item.layover_before_min <= max_layover_min):
                        violations.append(
                            f"{src}->{dst}: invalid layover {item.layover_before_min}m at {item.leg.from_stn}"
                        )
                    if item.leg.train_no == itin.legs[idx - 1].leg.train_no:
                        violations.append(f"{src}->{dst}: same-train transfer on {item.leg.train_no}")
    return violations


def main() -> None:
    print("RailSplit Routing Engine — Benchmark & Invariant Report")
    print("=" * 108)
    rows = run_corridor_benchmarks()
    header = (
        f"{'Corridor':<28} {'Dijkstra':>9} {'A*+Prune':>9} {'Speedup':>8} "
        f"{'Nodes(U->P)':>13} {'Direct%':>8} {'Split%':>8} {'OptMatch':>9}"
    )
    print(header)
    print("-" * 108)
    max_pruned_ms = 0.0
    for row in rows:
        max_pruned_ms = max(max_pruned_ms, row.pruned_ms)
        nodes_col = f"{row.unpruned_nodes}->{row.pruned_nodes}"
        print(
            f"{row.label:<28} {row.unpruned_ms:>7.2f}ms {row.pruned_ms:>7.2f}ms {row.speedup:>7.2f}x "
            f"{nodes_col:>13} {row.direct_prob:>7.1f}% {row.best_prob:>7.1f}% "
            f"{'YES' if row.optimal_cost_match else 'NO':>9}"
        )
    print("-" * 108)
    violations = verify_invariants()
    print(f"Max pruned A* latency: {max_pruned_ms:.2f} ms (target < 15.00 ms)")
    print(f"Constraint invariant violations: {len(violations)}")
    if violations:
        for v in violations:
            print("  VIOLATION:", v)


if __name__ == "__main__":
    main()
