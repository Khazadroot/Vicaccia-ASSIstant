from __future__ import annotations

import streamlit as st

from src.tools.geo import parse_coordinates


def render_geo_tab() -> None:
    raw = st.text_input(
        "Coordinate (DMS o decimali)",
        placeholder="Es. 40°39'45\"N 14°25'36\"E oppure 40.6625, 14.4267",
        key="geo_input",
    )

    if not raw.strip():
        st.caption(
            "Supporta formati DMS (`40°39'45\"N 14°25'36\"E`), gradi e minuti decimali "
            "(`40° 39.75' N, 14° 25.60' E`) e decimali (`40.6625, 14.4267`)."
        )
        return

    try:
        point = parse_coordinates(raw)
    except ValueError as exc:
        st.warning(str(exc))
        return

    col_dec, col_dms = st.columns(2)
    with col_dec:
        st.markdown("**Gradi decimali**")
        st.code(point.to_decimal_str(), language=None)
    with col_dms:
        st.markdown("**DMS**")
        st.code(point.to_dms_str(), language=None)

    c1, c2, c3 = st.columns(3)
    with c1:
        st.link_button("Apri su Google Maps", point.google_maps_url)
    with c2:
        st.link_button("Apri Street View", point.street_view_url)
    with c3:
        st.link_button("Apri su OpenStreetMap", point.openstreetmap_url)

    st.map({"lat": [point.lat], "lon": [point.lon]}, zoom=15)