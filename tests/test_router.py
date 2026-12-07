"""Comprehensive unit test suite for RailSplit time-expanded routing engine."""
from __future__ import annotations

from pathlib import Path
import unittest

from src.graph import RailNetworkGraph, Station, TrainLeg, compute_confirmation_prob
from src.router import RailRouter

DATASET_PATH = Path(__file__).resolve().parent.parent / "data" / "rail_network.json"


def _make_station(code: str, lat: float, lon: float) -> Station:
    return Station(code=code, name=f"{code} Jn", city=code, state="IN", lat=lat, lon=lon, tier="Hub")


def _make_leg(
    train_no: str,
    from_stn: str,
    to_stn: str,
    dep_min: int,
    duration_min: int,
    distance_km: float,
    fare: float,
    status: str = "AVAILABLE",
    wl_number: int = 0,
) -> TrainLeg:
    return TrainLeg(
        train_no=train_no,
        train_name=f"Train {train_no}",
        train_type="Superfast",
        from_stn=from_stn,
        to_stn=to_stn,
        dep_min=dep_min,
        arr_min=dep_min + duration_min,
        duration_min=duration_min,
        distance_km=distance_km,
        fare=fare,
        availability_status=status,
        wl_number=wl_number,
        confirmation_prob=compute_confirmation_prob(status, wl_number),
    )


class TestRailRouter(unittest.TestCase):
    """Unit tests covering core split-journey optimization and constraints."""

    def test_split_beats_heavily_waitlisted_direct_train(self) -> None:
        """Select 1-stop AVAILABLE split when direct train is WL/120, and direct when AVAILABLE."""
        stations = [
            _make_station("HWH", 22.5839, 88.3426),
            _make_station("DDU", 25.2809, 83.1201),
            _make_station("CNB", 26.4539, 80.3510),
        ]
        # Direct train is WL/120
        direct_wl = _make_leg("12301", "HWH", "CNB", dep_min=1000, duration_min=780, distance_km=1050, fare=1900, status="WL", wl_number=120)
        # Split legs are AVAILABLE with 75m layover at DDU
        leg1 = _make_leg("12307", "HWH", "DDU", dep_min=600, duration_min=510, distance_km=670, fare=1200, status="AVAILABLE")
        leg2 = _make_leg("12801", "DDU", "CNB", dep_min=1185, duration_min=300, distance_km=390, fare=850, status="AVAILABLE")

        graph = RailNetworkGraph.from_legs(stations, [direct_wl, leg1, leg2])
        router = RailRouter(graph)
        res = router.search("HWH", "CNB", min_layover_min=45, max_transfers=2)

        self.assertIsNotNone(res.best_itinerary)
        self.assertIsNotNone(res.best_direct)
        assert res.best_itinerary is not None
        assert res.best_direct is not None

        self.assertFalse(res.best_itinerary.is_direct)
        self.assertEqual(res.best_itinerary.transfers, 1)
        self.assertEqual(res.best_itinerary.junctions, ("DDU",))
        self.assertEqual(res.best_itinerary.confirmation_prob, 1.0)
        self.assertLess(res.best_direct.confirmation_prob, 0.10)

        # Now verify that when direct train is AVAILABLE, direct wins over split
        direct_avl = _make_leg("12301", "HWH", "CNB", dep_min=1000, duration_min=780, distance_km=1050, fare=1900, status="AVAILABLE")
        graph_avl = RailNetworkGraph.from_legs(stations, [direct_avl, leg1, leg2])
        res_avl = RailRouter(graph_avl).search("HWH", "CNB", min_layover_min=45, max_transfers=2)
        self.assertIsNotNone(res_avl.best_itinerary)
        assert res_avl.best_itinerary is not None
        self.assertTrue(res_avl.best_itinerary.is_direct)
        self.assertEqual(res_avl.best_itinerary.train_signature, ("12301",))

    def test_minimum_transfer_buffer_enforcement(self) -> None:
        """Reject 20-minute risky transfer on Day 0 and accept 50-minute safe transfer."""
        stations = [
            _make_station("A", 22.5, 88.3),
            _make_station("B", 25.2, 83.1),
            _make_station("C", 26.4, 80.3),
        ]
        # Arrives at B at 10:00 (600 min)
        leg1 = _make_leg("10001", "A", "B", dep_min=300, duration_min=300, distance_km=550, fare=900, status="AVAILABLE")
        # Risky connection departs B at 10:20 (620 min -> 20 min layover; next day would be 1460 min > max_layover 480)
        risky_leg2 = _make_leg("10002", "B", "C", dep_min=620, duration_min=240, distance_km=380, fare=700, status="AVAILABLE")
        # Safe connection departs B at 10:50 (650 min -> 50 min layover)
        safe_leg2 = _make_leg("10003", "B", "C", dep_min=650, duration_min=240, distance_km=380, fare=700, status="AVAILABLE")

        # Only risky leg present -> impossible within [45, 480] layover window
        g_risky = RailNetworkGraph.from_legs(stations, [leg1, risky_leg2])
        res_risky = RailRouter(g_risky).search("A", "C", min_layover_min=45, max_layover_min=480)
        self.assertIsNone(res_risky.best_itinerary)

        # With safe leg added -> accepts 50-min transfer on 10003
        g_both = RailNetworkGraph.from_legs(stations, [leg1, risky_leg2, safe_leg2])
        res_both = RailRouter(g_both).search("A", "C", min_layover_min=45, max_layover_min=480)
        self.assertIsNotNone(res_both.best_itinerary)
        assert res_both.best_itinerary is not None
        self.assertEqual(res_both.best_itinerary.train_signature, ("10001", "10003"))
        self.assertEqual(res_both.best_itinerary.total_layover_min, 50)

    def test_overnight_midnight_rollover_transfer(self) -> None:
        """23:30 arrival -> 00:45 next-day departure computes exact 75-minute layover."""
        stations = [
            _make_station("HWH", 22.5839, 88.3426),
            _make_station("DDU", 25.2809, 83.1201),
            _make_station("NDLS", 28.6429, 77.2191),
        ]
        # Departs 10:20 (620), duration 790 min -> arrives 23:30 (1410)
        leg1 = _make_leg("12353", "HWH", "DDU", dep_min=620, duration_min=790, distance_km=670, fare=1100, status="AVAILABLE")
        # Departs 00:45 (45) -> next-day rollover is 1485 min -> layover = 1485 - 1410 = 75 min
        leg2 = _make_leg("14055", "DDU", "NDLS", dep_min=45, duration_min=620, distance_km=780, fare=1400, status="AVAILABLE")

        graph = RailNetworkGraph.from_legs(stations, [leg1, leg2])
        res = RailRouter(graph).search("HWH", "NDLS", min_layover_min=45, max_layover_min=480)

        self.assertIsNotNone(res.best_itinerary)
        assert res.best_itinerary is not None
        self.assertEqual(res.best_itinerary.total_layover_min, 75)
        self.assertEqual(res.best_itinerary.legs[1].layover_before_min, 75)
        self.assertEqual(res.best_itinerary.legs[1].board_time_min, 1485)
        self.assertEqual(res.best_itinerary.total_duration_min, 790 + 75 + 620)

    def test_max_legs_cap_and_disconnected_route(self) -> None:
        """Enforce max_transfers cap and cleanly return None for disconnected graphs."""
        stations = [
            _make_station("S1", 20.0, 75.0),
            _make_station("S2", 21.5, 76.5),
            _make_station("S3", 23.0, 78.0),
            _make_station("S4", 24.5, 79.5),
            _make_station("ISOLATED", 13.0, 80.2),
        ]
        # 3-leg chain (2 transfers): S1 -> S2 -> S3 -> S4
        l1 = _make_leg("20001", "S1", "S2", dep_min=360, duration_min=180, distance_km=250, fare=500)
        l2 = _make_leg("20002", "S2", "S3", dep_min=600, duration_min=180, distance_km=250, fare=500)
        l3 = _make_leg("20003", "S3", "S4", dep_min=840, duration_min=180, distance_km=250, fare=500)

        graph = RailNetworkGraph.from_legs(stations, [l1, l2, l3])
        router = RailRouter(graph)

        # max_transfers=1 (2 legs max) cannot reach S4
        res_cap1 = router.search("S1", "S4", min_layover_min=45, max_transfers=1)
        self.assertIsNone(res_cap1.best_itinerary)

        # max_transfers=2 (3 legs max) succeeds
        res_cap2 = router.search("S1", "S4", min_layover_min=45, max_transfers=2)
        self.assertIsNotNone(res_cap2.best_itinerary)
        assert res_cap2.best_itinerary is not None
        self.assertEqual(res_cap2.best_itinerary.transfers, 2)

        # Disconnected destination returns None
        res_disc = router.search("S1", "ISOLATED", max_transfers=2)
        self.assertIsNone(res_disc.best_itinerary)

        # Unknown station returns None gracefully
        res_unknown = router.search("S1", "UNKNOWN")
        self.assertIsNone(res_unknown.best_itinerary)

    def test_real_dataset_corridors_and_latency(self) -> None:
        """Verify real dataset loads, solves congested corridors < 15 ms, and boosts confirmation."""
        graph = RailNetworkGraph.from_json(DATASET_PATH, travel_class="3A")
        router = RailRouter(graph)
        # Warmup
        router.search("HWH", "CNB", top_k=1)

        for src, dst in [("HWH", "CNB"), ("KGP", "NDLS"), ("HWH", "SBC"), ("CSMT", "PNBE"), ("NDLS", "GHY")]:
            res = router.search(src, dst, min_layover_min=45, max_transfers=2, top_k=1)
            self.assertIsNotNone(res.best_itinerary, f"Missing route for {src}->{dst}")
            assert res.best_itinerary is not None
            self.assertLess(res.stats.runtime_ms, 15.0, f"Slow search {src}->{dst}: {res.stats.runtime_ms}ms")
            self.assertFalse(res.best_itinerary.is_direct, f"Expected split route for congested {src}->{dst}")
            if res.best_direct is not None:
                self.assertGreater(res.best_itinerary.confirmation_prob, res.best_direct.confirmation_prob)


if __name__ == "__main__":
    unittest.main()
