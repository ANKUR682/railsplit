"""RailSplit: Smart Indian Railways Multi-Leg Route & Seat-Availability Optimizer."""
from __future__ import annotations

from pathlib import Path

import streamlit as st

from src.graph import RailNetworkGraph
from src.router import OPTIMIZATION_MODES, RailRouter
from src.ui_components import (
    build_india_route_map,
    render_hero_html,
    render_itinerary_card_html,
)

DATASET_PATH = Path(__file__).resolve().parent / "data" / "rail_network.json"


@st.cache_resource(max_entries=12)
def get_graph(travel_class: str, festival_rush: bool) -> RailNetworkGraph:
    """Build and cache the time-expanded RailNetworkGraph per class and congestion state."""
    return RailNetworkGraph.from_json(
        DATASET_PATH,
        travel_class=travel_class,
        festival_rush=festival_rush,
    )


def _init_session_state() -> None:
    defaults = {
        "src_stn": "HWH",
        "dst_stn": "CNB",
        "travel_class": "3A",
        "opt_mode": "Balanced",
        "min_layover_min": 45,
        "max_transfers": 2,
        "festival_rush": False,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def _swap_stations() -> None:
    src = st.session_state["src_stn"]
    dst = st.session_state["dst_stn"]
    st.session_state["src_stn"] = dst
    st.session_state["dst_stn"] = src


st.set_page_config(
    page_title="RailSplit",
    page_icon=":material/train:",
    layout="wide",
)

_init_session_state()

graph = get_graph(
    travel_class=st.session_state["travel_class"] or "3A",
    festival_rush=bool(st.session_state["festival_rush"]),
)

station_codes = sorted(graph.stations.keys())
station_labels = {
    code: f"{code} — {graph.stations[code].name} ({graph.stations[code].city})"
    for code in station_codes
}

# Top title: just RailSplit
st.html(render_hero_html())

# Origin to Destination & Routing Controls
with st.container(border=True):
    row1_src, row1_swap, row1_dst, row1_cls, row1_rush = st.columns(
        [3.2, 0.7, 3.2, 2.0, 2.2], vertical_alignment="bottom"
    )
    with row1_src:
        st.selectbox(
            "Origin station",
            options=station_codes,
            format_func=lambda c: station_labels[c],
            key="src_stn",
        )
    with row1_swap:
        st.button(
            "",
            key="swap_stations",
            icon=":material/swap_horiz:",
            help="Swap origin and destination",
            on_click=_swap_stations,
            width="stretch",
        )
    with row1_dst:
        st.selectbox(
            "Destination station",
            options=station_codes,
            format_func=lambda c: station_labels[c],
            key="dst_stn",
        )
    with row1_cls:
        st.segmented_control(
            "Travel class",
            options=["SL", "3A", "2A"],
            key="travel_class",
            width="stretch",
        )
    with row1_rush:
        st.toggle(
            "Simulate Festival Rush / Peak WL",
            key="festival_rush",
            help="Dynamically spikes waitlist depth on long direct trunk corridors",
        )

    row2_mode, row2_layover, row2_xfer = st.columns([4.2, 3.0, 2.2], vertical_alignment="bottom")
    with row2_mode:
        st.segmented_control(
            "Optimization mode",
            options=list(OPTIMIZATION_MODES.keys()),
            key="opt_mode",
            width="stretch",
        )
    with row2_layover:
        st.slider(
            "Minimum safe layover (minutes)",
            min_value=30,
            max_value=180,
            step=15,
            key="min_layover_min",
        )
    with row2_xfer:
        st.segmented_control(
            "Max transfers",
            options=[0, 1, 2],
            format_func=lambda x: "Direct (0)" if x == 0 else f"Up to {x}",
            key="max_transfers",
            width="stretch",
        )

src_code = st.session_state["src_stn"]
dst_code = st.session_state["dst_stn"]
selected_class = st.session_state["travel_class"] or "3A"
selected_mode = st.session_state["opt_mode"] or "Balanced"
min_layover = int(st.session_state["min_layover_min"])
max_transfers = (
    2 if st.session_state["max_transfers"] is None else int(st.session_state["max_transfers"])
)

graph = get_graph(travel_class=selected_class, festival_rush=bool(st.session_state["festival_rush"]))
router = RailRouter(graph)

if src_code == dst_code:
    st.warning("Origin and destination stations must be different.", icon=":material/warning:")
else:
    response = router.search(
        src=src_code,
        dst=dst_code,
        mode=selected_mode,
        min_layover_min=min_layover,
        max_layover_min=480,
        max_transfers=max_transfers,
        top_k=3,
    )

    best = response.best_itinerary
    direct = response.best_direct
    stats = response.stats

    if best is not None and direct is not None:
        boost_pct = (best.confirmation_prob - direct.confirmation_prob) * 100.0
        boost_str = f"+{boost_pct:.1f}%" if boost_pct >= 0 else f"{boost_pct:.1f}%"
        boost_delta = f"vs {direct.confirmation_prob:.0%} direct"
    elif best is not None:
        boost_str = f"{best.confirmation_prob:.0%}"
        boost_delta = "No direct train"
    else:
        boost_str = "N/A"
        boost_delta = "No route found"

    m1, m2, m3, m4 = st.columns(4)
    m1.metric(
        "Search latency",
        f"{stats.runtime_ms:.2f} ms",
        delta="Under 15 ms SLA" if stats.runtime_ms < 15.0 else "High load",
        border=True,
        height="stretch",
    )
    m2.metric(
        "Nodes explored",
        f"{stats.nodes_explored:,}",
        delta=f"{stats.edges_examined:,} edges scanned",
        border=True,
        height="stretch",
    )
    m3.metric(
        "Edges pruned",
        f"{stats.prune_pct:.1f}%",
        delta=f"{stats.edges_pruned:,} pruned (A* + Pareto)",
        border=True,
        height="stretch",
    )
    m4.metric(
        "Confirmation boost",
        boost_str,
        delta=boost_delta,
        border=True,
        height="stretch",
    )

    if best is None:
        st.error(
            f"No feasible route found from {src_code} to {dst_code} in class {selected_class} "
            f"with min layover {min_layover}m and max {max_transfers} transfer(s).",
            icon=":material/error:",
        )
    else:
        st.subheader("Journey comparison", icon=":material/compare_arrows:")
        col_direct, col_split = st.columns(2)

        with col_direct:
            if direct is not None:
                direct_title = f"{src_code} \u2192 {dst_code} ({direct.legs[0].leg.train_no})"
                st.html(
                    render_itinerary_card_html(
                        direct,
                        graph=graph,
                        card_title=direct_title,
                        kicker="Best Direct Train",
                        is_recommended=(best.is_direct and best.train_signature == direct.train_signature),
                    )
                )
            else:
                with st.container(border=True):
                    st.markdown(f"**Best Direct Train: {src_code} \u2192 {dst_code}**")
                    st.info(
                        f"No direct train serves {src_code} \u2192 {dst_code} in class {selected_class}.",
                        icon=":material/info:",
                    )

        with col_split:
            if not best.is_direct:
                junc_str = " \u2192 ".join(best.station_sequence)
                st.html(
                    render_itinerary_card_html(
                        best,
                        graph=graph,
                        card_title=junc_str,
                        kicker="Recommended Smart Split",
                        is_recommended=True,
                    )
                )
            elif response.best_split is not None:
                split_alt = response.best_split
                junc_str = " \u2192 ".join(split_alt.station_sequence)
                st.html(
                    render_itinerary_card_html(
                        split_alt,
                        graph=graph,
                        card_title=junc_str,
                        kicker="Alternative Smart Split (Direct Won)",
                        is_recommended=False,
                    )
                )
            else:
                st.html(
                    render_itinerary_card_html(
                        best,
                        graph=graph,
                        card_title=f"{src_code} \u2192 {dst_code} (Optimal Direct)",
                        kicker="Recommended Optimal Route",
                        is_recommended=True,
                    )
                )

        st.subheader("India railway corridor map", icon=":material/map:")
        map_target = best if not best.is_direct else (response.best_split or best)
        route_desc = " -> ".join(map_target.station_sequence)
        fig_map = build_india_route_map(
            graph=graph,
            src=src_code,
            dst=dst_code,
            best_itinerary=map_target,
            best_direct=direct,
        )
        st.plotly_chart(
            fig_map,
            width="stretch",
            key="india_route_map",
            alt=f"India railway route map comparing direct {src_code} to {dst_code} corridor against split itinerary {route_desc}",
        )
