"""HTML/CSS card renderers and Plotly route map for RailSplit (black, white, and blue theme)."""
from __future__ import annotations

import html

import plotly.graph_objects as go

from src.graph import RailNetworkGraph, format_clock_time, format_duration
from src.router import Itinerary, ItineraryLeg

CARD_STYLES = """
<style>
.rs-hero-simple {
    padding: 0.35rem 0 0.75rem 0;
    border-bottom: 1px solid #1E293B;
    margin-bottom: 0.9rem;
}
.rs-title {
    margin: 0;
    font-size: 1.75rem;
    font-weight: 700;
    color: #FFFFFF;
    letter-spacing: -0.025em;
}
.rs-title-accent {
    color: #3B82F6;
}
.rs-card {
    background: #070B14;
    border: 1px solid #1E293B;
    border-radius: 12px;
    padding: 1.15rem 1.25rem;
    margin-bottom: 0.5rem;
}
.rs-card-recommended {
    border-color: #2563EB;
    box-shadow: 0 0 0 1px rgba(37, 99, 235, 0.25);
}
.rs-card-waitlist {
    border-color: #334155;
    background: #05070C;
}
.rs-card-header {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 0.75rem;
    margin-bottom: 0.9rem;
    flex-wrap: wrap;
}
.rs-card-kicker {
    font-size: 0.72rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: #60A5FA;
    margin-bottom: 0.2rem;
}
.rs-card-heading {
    font-size: 1.08rem;
    font-weight: 700;
    color: #FFFFFF;
    margin: 0;
}
.rs-card-meta {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    flex-wrap: wrap;
}
.rs-fare-chip {
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.95rem;
    font-weight: 700;
    color: #FFFFFF;
    background: #0F172A;
    border: 1px solid #1E293B;
    padding: 0.25rem 0.65rem;
    border-radius: 8px;
}
.rs-badge {
    display: inline-flex;
    align-items: center;
    padding: 0.2rem 0.6rem;
    border-radius: 999px;
    font-size: 0.74rem;
    font-weight: 700;
    letter-spacing: 0.02em;
}
.rs-badge-avl {
    background: rgba(37, 99, 235, 0.18);
    color: #93C5FD;
    border: 1px solid #2563EB;
}
.rs-badge-rac {
    background: rgba(255, 255, 255, 0.08);
    color: #E2E8F0;
    border: 1px solid #64748B;
}
.rs-badge-wl {
    background: rgba(255, 255, 255, 0.04);
    color: #CBD5E1;
    border: 1px dashed #475569;
}
.rs-leg {
    background: #000000;
    border: 1px solid #1E293B;
    border-radius: 10px;
    padding: 0.85rem 1rem;
    margin-bottom: 0.5rem;
}
.rs-leg-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.5rem;
    flex-wrap: wrap;
    margin-bottom: 0.65rem;
}
.rs-train-title {
    font-size: 0.9rem;
    font-weight: 600;
    color: #FFFFFF;
}
.rs-train-no {
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.78rem;
    color: #93C5FD;
    background: rgba(37, 99, 235, 0.16);
    border: 1px solid rgba(59, 130, 246, 0.35);
    padding: 0.1rem 0.45rem;
    border-radius: 6px;
    margin-right: 0.4rem;
}
.rs-train-type {
    font-size: 0.72rem;
    color: #94A3B8;
    margin-left: 0.35rem;
}
.rs-timeline {
    display: grid;
    grid-template-columns: 1fr auto 1fr;
    align-items: center;
    gap: 0.75rem;
}
.rs-stn-block-right {
    text-align: right;
}
.rs-time {
    font-family: 'JetBrains Mono', monospace;
    font-size: 1.05rem;
    font-weight: 700;
    color: #FFFFFF;
}
.rs-day-badge {
    font-size: 0.68rem;
    font-weight: 700;
    color: #93C5FD;
    background: rgba(37, 99, 235, 0.18);
    padding: 0.08rem 0.35rem;
    border-radius: 4px;
    margin-left: 0.25rem;
}
.rs-stn-code {
    font-size: 0.82rem;
    font-weight: 600;
    color: #E2E8F0;
}
.rs-stn-city {
    font-size: 0.74rem;
    color: #94A3B8;
}
.rs-track {
    display: flex;
    flex-direction: column;
    align-items: center;
    min-width: 110px;
}
.rs-dur-text {
    font-size: 0.73rem;
    font-weight: 600;
    color: #CBD5E1;
    margin-bottom: 0.25rem;
}
.rs-track-line {
    width: 100%;
    height: 3px;
    background: linear-gradient(90deg, #2563EB, #60A5FA);
    border-radius: 999px;
}
.rs-track-line-wl {
    background: #475569;
}
.rs-dist-text {
    font-size: 0.7rem;
    color: #94A3B8;
    margin-top: 0.25rem;
}
.rs-layover-row {
    display: flex;
    justify-content: center;
    margin: 0.35rem 0 0.55rem 0;
}
.rs-layover-pill {
    display: inline-flex;
    align-items: center;
    gap: 0.4rem;
    padding: 0.26rem 0.8rem;
    border-radius: 999px;
    font-size: 0.76rem;
    font-weight: 600;
    background: rgba(37, 99, 235, 0.14);
    color: #93C5FD;
    border: 1px dashed rgba(96, 165, 250, 0.55);
}
.rs-gauge-wrap {
    margin-top: 0.75rem;
    padding-top: 0.7rem;
    border-top: 1px solid #1E293B;
}
.rs-gauge-label {
    display: flex;
    justify-content: space-between;
    font-size: 0.8rem;
    color: #E2E8F0;
    margin-bottom: 0.35rem;
}
.rs-gauge-track {
    width: 100%;
    height: 8px;
    background: #111827;
    border-radius: 999px;
    overflow: hidden;
}
.rs-gauge-fill {
    height: 100%;
    border-radius: 999px;
}
</style>
"""


def _status_badge_html(leg_item: ItineraryLeg) -> str:
    leg = leg_item.leg
    status = leg.availability_status.upper()
    if status == "AVAILABLE":
        seats = f" ({leg.available_seats} seats)" if leg.available_seats > 0 else ""
        return f'<span class="rs-badge rs-badge-avl">AVAILABLE{html.escape(seats)}</span>'
    if status == "RAC":
        num = f" / {leg.rac_number}" if leg.rac_number > 0 else ""
        return f'<span class="rs-badge rs-badge-rac">RAC{html.escape(num)}</span>'
    num = f" / {leg.wl_number}" if leg.wl_number > 0 else ""
    return f'<span class="rs-badge rs-badge-wl">WL{html.escape(num)}</span>'


def _split_day_badge(abs_min: int) -> tuple[str, str]:
    day = abs_min // 1440
    clock = format_clock_time(abs_min, show_day_badge=False)
    badge = f'<span class="rs-day-badge">+{day}d</span>' if day > 0 else ""
    return clock, badge


def _prob_color(prob: float) -> str:
    if prob >= 0.85:
        return "#3B82F6"
    if prob >= 0.55:
        return "#94A3B8"
    return "#475569"


def render_hero_html() -> str:
    """Render minimal RailSplit top title."""
    return (
        f"{CARD_STYLES}"
        '<div class="rs-hero-simple">'
        '  <h1 class="rs-title">Rail<span class="rs-title-accent">Split</span></h1>'
        "</div>"
    )


def render_itinerary_card_html(
    itinerary: Itinerary,
    graph: RailNetworkGraph,
    card_title: str,
    kicker: str,
    is_recommended: bool = True,
) -> str:
    """Build a black, white, and blue HTML card for a direct or multi-leg itinerary."""
    prob_pct = round(itinerary.confirmation_prob * 100.0, 1)
    prob_color = _prob_color(itinerary.confirmation_prob)
    is_wl_heavy = itinerary.confirmation_prob < 0.55

    card_cls = "rs-card"
    if is_recommended and not is_wl_heavy:
        card_cls += " rs-card-recommended"
    elif is_wl_heavy:
        card_cls += " rs-card-waitlist"

    stops_label = "Direct Train" if itinerary.is_direct else f"{itinerary.transfers}-Stop Split"
    overall_badge_cls = (
        "rs-badge-avl"
        if itinerary.confirmation_prob >= 0.85
        else ("rs-badge-rac" if itinerary.confirmation_prob >= 0.55 else "rs-badge-wl")
    )
    overall_status_text = (
        "Confirmed Odds"
        if itinerary.confirmation_prob >= 0.85
        else ("Moderate / RAC" if itinerary.confirmation_prob >= 0.55 else "Waitlist Risk")
    )

    legs_html: list[str] = []
    for idx, item in enumerate(itinerary.legs):
        leg = item.leg
        from_stn = graph.stations.get(leg.from_stn)
        to_stn = graph.stations.get(leg.to_stn)
        from_city = html.escape(from_stn.city if from_stn else leg.from_stn)
        to_city = html.escape(to_stn.city if to_stn else leg.to_stn)

        if idx > 0:
            junc_name = html.escape(from_stn.name if from_stn else leg.from_stn)
            legs_html.append(
                '<div class="rs-layover-row">'
                f'  <span class="rs-layover-pill">&#9201; {format_duration(item.layover_before_min)} layover at {html.escape(leg.from_stn)} ({junc_name})</span>'
                "</div>"
            )

        dep_clock, dep_day = _split_day_badge(item.board_time_min)
        arr_clock, arr_day = _split_day_badge(item.arrive_time_min)
        track_cls = "rs-track-line rs-track-line-wl" if leg.availability_status == "WL" else "rs-track-line"

        legs_html.append(
            '<div class="rs-leg">'
            '  <div class="rs-leg-top">'
            '    <div>'
            f'      <span class="rs-train-no">{html.escape(leg.train_no)}</span>'
            f'      <span class="rs-train-title">{html.escape(leg.train_name)}</span>'
            f'      <span class="rs-train-type">&bull; {html.escape(leg.train_type)} &bull; {html.escape(leg.travel_class)}</span>'
            "    </div>"
            f'    <div class="rs-card-meta">{_status_badge_html(item)} <span style="font-family:JetBrains Mono,monospace;font-size:0.8rem;color:#FFFFFF;">&#8377;{int(leg.fare):,}</span></div>'
            "  </div>"
            '  <div class="rs-timeline">'
            '    <div>'
            f'      <div class="rs-time">{dep_clock}{dep_day}</div>'
            f'      <div class="rs-stn-code">{html.escape(leg.from_stn)}</div>'
            f'      <div class="rs-stn-city">{from_city}</div>'
            "    </div>"
            '    <div class="rs-track">'
            f'      <div class="rs-dur-text">{format_duration(leg.duration_min)}</div>'
            f'      <div class="{track_cls}"></div>'
            f'      <div class="rs-dist-text">{int(round(leg.distance_km))} km</div>'
            "    </div>"
            '    <div class="rs-stn-block-right">'
            f'      <div class="rs-time">{arr_clock}{arr_day}</div>'
            f'      <div class="rs-stn-code">{html.escape(leg.to_stn)}</div>'
            f'      <div class="rs-stn-city">{to_city}</div>'
            "    </div>"
            "  </div>"
            "</div>"
        )

    return (
        f'<div class="{card_cls}">'
        '  <div class="rs-card-header">'
        '    <div>'
        f'      <div class="rs-card-kicker">{html.escape(kicker)} &bull; {html.escape(stops_label)}</div>'
        f'      <h3 class="rs-card-heading">{html.escape(card_title)}</h3>'
        "    </div>"
        '    <div class="rs-card-meta">'
        f'      <span class="rs-badge {overall_badge_cls}">{overall_status_text}</span>'
        f'      <span class="rs-fare-chip">&#8377;{int(round(itinerary.total_fare)):,}</span>'
        "    </div>"
        "  </div>"
        + "".join(legs_html)
        + '<div class="rs-gauge-wrap">'
        '  <div class="rs-gauge-label">'
        f'    <span>Total Duration: <strong>{format_duration(itinerary.total_duration_min)}</strong> ({int(round(itinerary.total_distance_km))} km)</span>'
        f'    <span>Confirmation Odds: <strong style="color:#60A5FA;">{prob_pct:.1f}%</strong></span>'
        "  </div>"
        '  <div class="rs-gauge-track">'
        f'    <div class="rs-gauge-fill" style="width:{max(3.0, prob_pct):.1f}%;background:{prob_color};"></div>'
        "  </div>"
        "</div>"
        "</div>"
    )


def build_india_route_map(
    graph: RailNetworkGraph,
    src: str,
    dst: str,
    best_itinerary: Itinerary | None,
    best_direct: Itinerary | None,
) -> go.Figure:
    """Create a black, white, and blue Plotly Scattergeo map of India."""
    fig = go.Figure()

    all_stns = list(graph.stations.values())
    fig.add_trace(
        go.Scattergeo(
            lat=[s.lat for s in all_stns],
            lon=[s.lon for s in all_stns],
            mode="markers",
            marker=dict(size=5, color="#475569", opacity=0.65),
            text=[f"{s.code} &mdash; {s.name} ({s.city})" for s in all_stns],
            hoverinfo="text",
            name="Railway Hubs",
            showlegend=True,
        )
    )

    s_src = graph.stations[src]
    s_dst = graph.stations[dst]
    if best_direct is not None:
        d_leg = best_direct.legs[0].leg
        d_status = (
            f"{d_leg.availability_status}/{d_leg.wl_number}"
            if d_leg.availability_status == "WL"
            else d_leg.availability_status
        )
        direct_hover = (
            f"<b>Direct: {d_leg.train_no} {d_leg.train_name}</b><br>"
            f"{src} &rarr; {dst} | {d_status} ({best_direct.confirmation_prob:.0%} odds)<br>"
            f"Duration: {format_duration(best_direct.total_duration_min)} | Fare: &#8377;{int(best_direct.total_fare):,}"
        )
    else:
        direct_hover = f"Direct corridor: {src} &rarr; {dst}"

    fig.add_trace(
        go.Scattergeo(
            lat=[s_src.lat, s_dst.lat],
            lon=[s_src.lon, s_dst.lon],
            mode="lines",
            line=dict(width=2.2, color="#94A3B8", dash="dash"),
            text=[direct_hover, direct_hover],
            hoverinfo="text",
            name="Direct Corridor",
        )
    )

    if best_itinerary is not None:
        seg_colors = ["#2563EB", "#60A5FA", "#93C5FD"]
        for idx, item in enumerate(best_itinerary.legs):
            leg = item.leg
            u = graph.stations[leg.from_stn]
            v = graph.stations[leg.to_stn]
            color = seg_colors[idx % len(seg_colors)]
            st_lbl = (
                f"{leg.availability_status}/{leg.wl_number}"
                if leg.availability_status == "WL"
                else leg.availability_status
            )
            hover_txt = (
                f"<b>Leg {idx + 1}: {leg.train_no} {leg.train_name}</b><br>"
                f"{leg.from_stn} ({format_clock_time(item.board_time_min)}) &rarr; "
                f"{leg.to_stn} ({format_clock_time(item.arrive_time_min)})<br>"
                f"Status: {st_lbl} ({leg.confirmation_prob:.0%}) | Fare: &#8377;{int(leg.fare):,}"
            )
            mid_lat = (u.lat + v.lat) / 2.0
            mid_lon = (u.lon + v.lon) / 2.0
            fig.add_trace(
                go.Scattergeo(
                    lat=[u.lat, mid_lat, v.lat],
                    lon=[u.lon, mid_lon, v.lon],
                    mode="lines",
                    line=dict(width=4.2, color=color),
                    text=[hover_txt, hover_txt, hover_txt],
                    hoverinfo="text",
                    name=f"Leg {idx + 1}: {leg.from_stn} \u2192 {leg.to_stn} ({leg.train_no})",
                )
            )

        if best_itinerary.junctions:
            j_stns = [graph.stations[c] for c in best_itinerary.junctions]
            j_hovers = []
            for item in best_itinerary.legs[1:]:
                c = item.leg.from_stn
                st = graph.stations[c]
                j_hovers.append(
                    f"<b>Transfer Junction: {c} ({st.name})</b><br>"
                    f"Layover: {format_duration(item.layover_before_min)}<br>"
                    f"Board {item.leg.train_no} at {format_clock_time(item.board_time_min)}"
                )
            fig.add_trace(
                go.Scattergeo(
                    lat=[s.lat for s in j_stns],
                    lon=[s.lon for s in j_stns],
                    mode="markers",
                    marker=dict(size=22, color="#3B82F6", opacity=0.3),
                    hoverinfo="skip",
                    showlegend=False,
                )
            )
            fig.add_trace(
                go.Scattergeo(
                    lat=[s.lat for s in j_stns],
                    lon=[s.lon for s in j_stns],
                    mode="markers+text",
                    marker=dict(
                        size=12,
                        color="#60A5FA",
                        line=dict(width=2.5, color="#FFFFFF"),
                    ),
                    text=[s.code for s in j_stns],
                    textposition="top center",
                    textfont=dict(color="#FFFFFF", size=12, family="Inter, sans-serif"),
                    hovertext=j_hovers,
                    hoverinfo="text",
                    name="Transfer Junction",
                )
            )

    fig.add_trace(
        go.Scattergeo(
            lat=[s_src.lat, s_dst.lat],
            lon=[s_src.lon, s_dst.lon],
            mode="markers+text",
            marker=dict(
                size=[13, 13],
                color=["#FFFFFF", "#2563EB"],
                line=dict(width=2.2, color="#FFFFFF"),
            ),
            text=[f"Origin: {s_src.code}", f"Dest: {s_dst.code}"],
            textposition=["bottom center", "top center"],
            textfont=dict(color="#FFFFFF", size=12, family="Inter, sans-serif"),
            hovertext=[
                f"<b>Origin: {s_src.code}</b><br>{s_src.name}, {s_src.city}",
                f"<b>Destination: {s_dst.code}</b><br>{s_dst.name}, {s_dst.city}",
            ],
            hoverinfo="text",
            name="Origin / Destination",
        )
    )

    fig.update_layout(
        height=480,
        margin=dict(l=0, r=0, t=10, b=0),
        paper_bgcolor="#000000",
        plot_bgcolor="#000000",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=0.01,
            xanchor="left",
            x=0.01,
            bgcolor="rgba(0, 0, 0, 0.85)",
            bordercolor="#1E293B",
            borderwidth=1,
            font=dict(color="#FFFFFF", size=11),
        ),
        geo=dict(
            scope="asia",
            projection_type="mercator",
            lonaxis=dict(range=[67.5, 97.5]),
            lataxis=dict(range=[7.5, 35.5]),
            showland=True,
            landcolor="#0B111E",
            showocean=True,
            oceancolor="#000000",
            showlakes=True,
            lakecolor="#000000",
            showcountries=True,
            countrycolor="#334155",
            countrywidth=1.0,
            showsubunits=True,
            subunitcolor="#1E293B",
            subunitwidth=0.7,
            bgcolor="#000000",
        ),
    )
    return fig
