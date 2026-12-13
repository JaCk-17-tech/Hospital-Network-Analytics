"""Searchable, filterable Hospital Discovery & Side-by-Side Comparison Directory."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.map_view import render_hospital_side_panel


def _yes_no(val: object) -> str:
    if val in (1, True, "1", "Yes"):
        return "Available"
    return "Not specified"


def _clean_text(val: object, fallback: str) -> str:
    if val is None or pd.isna(val):
        return fallback
    s = str(val).strip()
    return s if s else fallback


def _render_comparison(df: pd.DataFrame) -> None:
    st.markdown("#### Compare Hospitals Side-by-Side")
    if len(df) < 2:
        st.info("Select filters yielding at least 2 hospitals to compare side-by-side.")
        return

    options = [f"{r['hospital_name']} ({r['city']})" for _, r in df.iterrows()]
    label_to_idx = {lbl: idx for lbl, idx in zip(options, df.index)}
    default_picks = options[: min(3, len(options))]

    picked = st.multiselect(
        "Select 2 to 4 hospitals to compare",
        options=options,
        default=default_picks,
        max_selections=4,
    )
    if len(picked) < 2:
        st.caption("Pick at least 2 hospitals above to view the comparison.")
        return

    comp_rows = [df.loc[label_to_idx[lbl]] for lbl in picked]
    cols = st.columns(len(comp_rows))
    for col, row in zip(cols, comp_rows):
        rating_txt = f"★ {float(row['rating']):.1f}" if pd.notna(row.get("rating")) else "Not rated"
        with col:
            st.markdown(
                f"""
                <div class="hn-kpi-card" style="padding:14px;min-height:300px;">
                    <div style="font-weight:700;font-size:1.02rem;color:#E8FFF5;margin-bottom:4px;">{row['hospital_name']}</div>
                    <div style="font-size:0.82rem;color:#00E676;margin-bottom:10px;">{row['city']} • {row['hospital_type']} • {rating_txt}</div>
                    <div style="font-size:0.82rem;color:#B8C7C0;line-height:1.55;">
                        <b>Contact:</b> {_clean_text(row.get('contact_number'), 'Not available')}<br/>
                        <b>Website:</b> {_clean_text(row.get('website'), 'Not available')}<br/>
                        <b>Address:</b> {_clean_text(row.get('address'), 'Not available')}<br/>
                        <b>Emergency:</b> {_yes_no(row.get('emergency_available'))}<br/>
                        <b>ICU:</b> {_yes_no(row.get('icu_available'))} &nbsp;|&nbsp; <b>Lab:</b> {_yes_no(row.get('lab_available'))}<br/>
                        <b>Pharmacy:</b> {_yes_no(row.get('pharmacy_available'))}<br/>
                        <b>Specialities:</b> {_clean_text(row.get('specialties'), 'Not specified')}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def render_directory(df: pd.DataFrame) -> None:
    st.markdown("### Hospital Discovery & Comparison Directory")
    if len(df) == 0:
        st.warning("No hospitals match the selected filters.")
        return

    work = df.copy()
    work["RatingDisplay"] = work["rating"].apply(
        lambda v: f"★ {float(v):.1f}" if pd.notna(v) else "Not rated"
    )
    work["ContactDisplay"] = work["contact_number"].apply(lambda v: _clean_text(v, "Not available"))
    work["WebsiteDisplay"] = work["website"].apply(lambda v: _clean_text(v, "Not available"))
    work["SpecialtyDisplay"] = work["specialties"].apply(lambda v: _clean_text(v, "Not specified"))

    disp = work[[
        "hospital_name",
        "city",
        "hospital_type",
        "RatingDisplay",
        "ContactDisplay",
        "WebsiteDisplay",
        "SpecialtyDisplay",
        "address",
    ]].rename(columns={
        "hospital_name": "Hospital Name",
        "city": "City",
        "hospital_type": "Type",
        "RatingDisplay": "Rating",
        "ContactDisplay": "Contact",
        "WebsiteDisplay": "Website",
        "SpecialtyDisplay": "Specialities",
        "address": "Address",
    })

    st.dataframe(disp, use_container_width=True, hide_index=True)

    st.divider()
    _render_comparison(work)

    st.divider()
    st.markdown("#### Inspect Hospital Record")
    selected = st.selectbox("Choose a hospital", options=work["hospital_name"].tolist())
    row = work[work["hospital_name"] == selected].iloc[0]
    render_hospital_side_panel(row)
