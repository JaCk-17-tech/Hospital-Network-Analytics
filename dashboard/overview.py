"""Overview dashboard page: 5 Healthcare Intelligence KPIs + Interactive Map + Analytics."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.analytics import render_analytics
from dashboard.map_view import render_map_section
from dashboard.styles import render_kpi


def render_overview(df_map: pd.DataFrame, df_all: pd.DataFrame | None = None) -> None:
    stats_df = df_all if df_all is not None else df_map
    total = len(stats_df)

    gov = int((stats_df["hospital_type"] == "Government").sum()) if total else 0
    priv = int((stats_df["hospital_type"] == "Private").sum()) if total else 0
    gov_pct = f"{(gov / total * 100):.1f}%" if total else "0%"
    priv_pct = f"{(priv / total * 100):.1f}%" if total else "0%"

    specs_set = {
        sp.strip()
        for s in stats_df["specialties"].dropna().tolist()
        for sp in str(s).split(",")
        if sp.strip()
    } if total else set()
    cities_cnt = int(stats_df["city"].nunique()) if total else 0

    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        render_kpi("🏥 Total Hospitals", f"{total:,}")
    with k2:
        render_kpi("🏛️ Government Hospitals", f"{gov:,}", sub=gov_pct)
    with k3:
        render_kpi("🏨 Private Hospitals", f"{priv:,}", sub=priv_pct)
    with k4:
        render_kpi("🩺 Medical Specialties", f"{len(specs_set):,}")
    with k5:
        render_kpi("📍 Cities Covered", f"{cities_cnt}")

    st.markdown("<div style='height:0.65rem'></div>", unsafe_allow_html=True)
    render_map_section(df_map)
    st.markdown("<div style='height:0.75rem'></div>", unsafe_allow_html=True)
    render_analytics(stats_df)
