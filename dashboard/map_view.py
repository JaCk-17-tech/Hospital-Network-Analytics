"""Interactive Google Map + Aligned 3-Section Hospital Details Panel."""

from __future__ import annotations

from urllib.parse import quote_plus

import pandas as pd
import streamlit as st

from components.google_map.map_component import render_google_map


def _fmt(val: object, fallback: str = "Not available") -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)) or pd.isna(val):
        return fallback
    s = str(val).strip()
    return s if s else fallback


def _fac_status(val: object) -> str:
    if val == 1:
        return "Available"
    if val == 0:
        return "Not available"
    return "Not specified"


def render_hospital_side_panel(row: pd.Series) -> None:
    """Render aligned 3-section hospital profile (Information, Contact & Location, Facilities)."""
    h_type = str(row["hospital_type"])
    emerg = _fac_status(row.get("emergency_available"))
    icu = _fac_status(row.get("icu_available"))
    pharm = _fac_status(row.get("pharmacy_available"))
    lab = _fac_status(row.get("lab_available"))
    fac_text = str(row.get("facilities") or "").lower()
    ambulance = "Available" if "ambulance" in fac_text else "Not specified"

    website = _fmt(row.get("website"), "Not available")
    lat = row.get("latitude")
    lng = row.get("longitude")
    coords_txt = f"{float(lat):.5f}, {float(lng):.5f}" if pd.notna(lat) and pd.notna(lng) else "Not available"

    specs = [s.strip() for s in _fmt(row.get("specialties"), "Not specified").split(",") if s.strip()]
    spec_pills = "".join(f'<span class="hn-pill">{sp}</span>' for sp in specs[:6])

    st.markdown(
        f"""
        <div class="hn-card">
            <div class="hn-sec-head">Hospital Information</div>
            <h3 style="margin:0.15rem 0 0.45rem 0;color:#FFFFFF;font-size:1.08rem;line-height:1.3;">{row['hospital_name']}</h3>
            <div style="margin-bottom:0.65rem;">
                <span class="hn-pill">{row['city']}</span>
                <span class="hn-pill" style="color:#00E676;">{h_type}</span>
            </div>
            <div class="hn-sec-head" style="margin-top:0.55rem;">Contact &amp; Location</div>
            <div class="hn-detail-line">📍 {_fmt(row.get('address'))}</div>
            <div class="hn-detail-line">📞 {_fmt(row.get('contact_number'))}</div>
            <div class="hn-detail-line">🌐 {website}</div>
            <div class="hn-detail-line">🧭 {coords_txt}</div>
            <div class="hn-sec-head" style="margin-top:0.65rem;">Specialities</div>
            <div style="margin-top:0.2rem;">{spec_pills}</div>
            <div class="hn-sec-head" style="margin-top:0.65rem;">Facilities</div>
            <div class="hn-fac-grid">
                <div class="hn-fac-tile">🚑 Emergency: <strong>{emerg}</strong></div>
                <div class="hn-fac-tile">🛏️ ICU: <strong>{icu}</strong></div>
                <div class="hn-fac-tile">💊 Pharmacy: <strong>{pharm}</strong></div>
                <div class="hn-fac-tile">🧪 Laboratory: <strong>{lab}</strong></div>
                <div class="hn-fac-tile" style="grid-column: span 2;">🚐 Ambulance: <strong>{ambulance}</strong></div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if pd.notna(lat) and pd.notna(lng):
        dir_url = f"https://www.google.com/maps/dir/?api=1&destination={lat},{lng}"
    else:
        dest = quote_plus(f"{row['hospital_name']}, {row['city']}, {row['state']}")
        dir_url = f"https://www.google.com/maps/dir/?api=1&destination={dest}"

    st.link_button("Get Directions", dir_url, use_container_width=True)


def render_map_section(df: pd.DataFrame) -> None:
    """Render Google Map alongside the clickable hospital details side panel."""
    if len(df) == 0:
        st.warning("No hospitals match the current filters.")
        return

    if "selected_hospital_id" not in st.session_state or st.session_state["selected_hospital_id"] not in df["hospital_id"].values:
        st.session_state["selected_hospital_id"] = int(df.iloc[0]["hospital_id"])

    map_col, panel_col = st.columns([1.65, 1])
    with map_col:
        clicked_id = render_google_map(
            df,
            selected_id=st.session_state["selected_hospital_id"],
            height=450,
        )
        if clicked_id is not None and clicked_id in df["hospital_id"].values:
            st.session_state["selected_hospital_id"] = clicked_id

    with panel_col:
        id_to_label = {int(r["hospital_id"]): f"{r['hospital_name']} ({r['city']})" for _, r in df.iterrows()}
        ids = list(id_to_label.keys())
        cur_idx = ids.index(st.session_state["selected_hospital_id"]) if st.session_state["selected_hospital_id"] in ids else 0
        chosen_id = st.selectbox(
            "Select Hospital",
            options=ids,
            index=cur_idx,
            format_func=lambda hid: id_to_label[hid],
            label_visibility="collapsed",
        )
        st.session_state["selected_hospital_id"] = chosen_id
        row = df[df["hospital_id"] == chosen_id].iloc[0]
        render_hospital_side_panel(row)
