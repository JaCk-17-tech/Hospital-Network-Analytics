"""Dark-green healthcare SaaS theme matching the reference dashboard layout."""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st


def inject_theme() -> None:
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

        html, body, [data-testid="stAppViewContainer"], .stApp {
            background-color: #080D0B !important;
            color: #F3F4F6 !important;
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
        }
        [data-testid="stHeader"] {
            background: rgba(8, 13, 11, 0.9) !important;
            backdrop-filter: blur(10px);
        }
        #MainMenu, footer { display: none !important; }

        [data-testid="stSidebar"] {
            background: #101915 !important;
            border-right: 1px solid #1E2E27 !important;
            min-width: 250px !important;
            max-width: 275px !important;
        }
        [data-testid="stSidebar"] > div:first-child {
            padding-top: 0.75rem !important;
            padding-left: 0.9rem !important;
            padding-right: 0.9rem !important;
        }
        [data-testid="stSidebar"] [data-testid="stVerticalBlock"] {
            gap: 0.38rem !important;
        }
        [data-testid="stSidebar"] * { color: #F3F4F6; }
        .hn-sb-header {
            display: flex;
            align-items: center;
            gap: 0.55rem;
            padding-bottom: 0.5rem;
            border-bottom: 1px solid #1E2E27;
            margin-bottom: 0.35rem;
        }
        .hn-sb-title {
            font-size: 1rem;
            font-weight: 700;
            color: #FFFFFF;
            line-height: 1.15;
        }
        .hn-sb-sub {
            font-size: 0.7rem;
            color: #9CA3AF;
        }
        .hn-sb-label {
            font-size: 0.72rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            color: #00D6B2;
            display: block;
            line-height: 1.35;
            margin-top: 0.35rem;
            margin-bottom: 0.45rem;
        }
        [data-testid="stSidebar"] [data-testid="stSelectbox"],
        [data-testid="stSidebar"] [data-testid="stRadio"] {
            margin-top: 0.2rem !important;
        }
        .hn-sb-div {
            border: none;
            height: 1px;
            background: #1E2E27;
            margin: 0.35rem 0;
        }

        .hn-topbar-wrap {
            display: flex;
            align-items: center;
            gap: 0.9rem;
        }
        .hn-logo-svg {
            filter: drop-shadow(0 0 8px rgba(0, 230, 118, 0.55));
            flex-shrink: 0;
        }
        .hn-topbar-title {
            font-size: 1.45rem;
            font-weight: 800;
            color: #FFFFFF;
            letter-spacing: -0.02em;
            line-height: 1.15;
            margin: 0;
        }
        .hn-topbar-sub {
            font-size: 0.78rem;
            color: #9CA3AF;
            margin-top: 0.15rem;
        }

        .hn-kpi {
            background: linear-gradient(145deg, rgba(21, 31, 26, 0.92) 0%, rgba(13, 21, 18, 0.95) 100%);
            border: 1px solid #24382F;
            border-radius: 14px;
            padding: 0.85rem 1rem;
            box-shadow: 0 4px 20px rgba(0, 230, 118, 0.05);
            min-height: 92px;
            height: 100%;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
        }
        .hn-sec-head {
            font-size: 0.7rem;
            font-weight: 700;
            color: #00D6B2;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            margin-bottom: 0.25rem;
        }
        .hn-kpi-label {
            font-size: 0.72rem;
            color: #9CA3AF;
            font-weight: 600;
        }
        .hn-kpi-row {
            display: flex;
            align-items: baseline;
            justify-content: space-between;
            margin-top: 0.3rem;
        }
        .hn-kpi-val {
            font-size: 1.65rem;
            font-weight: 800;
            color: #FFFFFF;
            line-height: 1.15;
        }
        .hn-kpi-sub {
            font-size: 0.76rem;
            font-weight: 600;
            color: #00E676;
        }
        .hn-kpi-val-muted {
            font-size: 0.92rem;
            font-weight: 600;
            color: #9CA3AF;
            margin-top: 0.35rem;
        }

        .hn-card {
            background: linear-gradient(160deg, rgba(21, 31, 26, 0.92) 0%, rgba(13, 21, 18, 0.96) 100%);
            border: 1px solid #263B32;
            border-radius: 16px;
            padding: 1.15rem 1.2rem;
            box-shadow: 0 8px 26px rgba(0, 0, 0, 0.35);
            margin-bottom: 0.75rem;
        }
        .hn-pill {
            display: inline-block;
            padding: 0.22rem 0.6rem;
            border-radius: 999px;
            font-size: 0.72rem;
            font-weight: 600;
            background: rgba(16, 25, 21, 0.9);
            border: 1px solid #263B32;
            color: #D1D5DB;
            margin: 0.18rem 0.22rem 0.18rem 0;
        }
        .hn-fac-grid {
            display: grid;
            grid-template-columns: repeat(2, 1fr);
            gap: 0.45rem;
            margin-top: 0.45rem;
        }
        .hn-fac-tile {
            background: rgba(11, 18, 15, 0.85);
            border: 1px solid #24382F;
            border-radius: 10px;
            padding: 0.45rem 0.6rem;
            font-size: 0.75rem;
            color: #E5E7EB;
        }
        .hn-detail-line {
            font-size: 0.82rem;
            color: #D1D5DB;
            margin: 0.35rem 0;
            word-break: break-word;
        }

        /* Top Nav Pill (active = primary, inactive = secondary) */
        .stButton > button[kind="primary"] {
            background: rgba(0, 214, 178, 0.14) !important;
            color: #A7F3D0 !important;
            border: 1.5px solid #00D6B2 !important;
            border-radius: 999px !important;
            box-shadow: 0 0 14px rgba(0, 214, 178, 0.25) !important;
            font-weight: 600 !important;
        }
        .stButton > button[kind="secondary"] {
            background: transparent !important;
            color: #D1D5DB !important;
            border: 1px solid transparent !important;
            border-radius: 999px !important;
            font-weight: 500 !important;
        }
        .stButton > button[kind="secondary"]:hover {
            background: rgba(21, 31, 26, 0.7) !important;
            color: #FFFFFF !important;
            border-color: #263B32 !important;
        }
        [data-testid="stSidebar"] .stButton > button {
            background: linear-gradient(135deg, rgba(0, 230, 118, 0.16) 0%, rgba(0, 214, 178, 0.16) 100%) !important;
            color: #FFFFFF !important;
            border: 1.5px solid #00D6B2 !important;
            border-radius: 999px !important;
            box-shadow: 0 0 12px rgba(0, 230, 118, 0.18) !important;
        }

        @media (max-width: 992px) {
            [data-testid="stSidebar"] { min-width: 220px !important; max-width: 245px !important; }
            .hn-topbar-title { font-size: 1.2rem; }
        }
        @media (max-width: 768px) {
            .hn-kpi-val { font-size: 1.35rem; }
            .hn-card { padding: 0.95rem; }
            .hn-fac-grid { grid-template-columns: 1fr; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_kpi(label: str, value: str, sub: str = "", muted: bool = False) -> None:
    if muted:
        st.markdown(
            f'<div class="hn-kpi"><div class="hn-kpi-label">{label}</div><div class="hn-kpi-val-muted">{value}</div></div>',
            unsafe_allow_html=True,
        )
    else:
        sub_html = f'<span class="hn-kpi-sub">{sub}</span>' if sub else ""
        st.markdown(
            f'<div class="hn-kpi"><div class="hn-kpi-label">{label}</div><div class="hn-kpi-row"><span class="hn-kpi-val">{value}</span>{sub_html}</div></div>',
            unsafe_allow_html=True,
        )


def style_plotly(fig: go.Figure, title: str, height: int = 270) -> go.Figure:
    fig.update_layout(
        title={"text": title, "font": {"color": "#FFFFFF", "size": 13}, "x": 0.02},
        paper_bgcolor="rgba(21, 31, 26, 0.65)",
        plot_bgcolor="rgba(13, 21, 18, 0.55)",
        font={"color": "#D1D5DB", "family": "Inter, sans-serif", "size": 11},
        height=height,
        margin={"l": 14, "r": 14, "t": 38, "b": 14},
        xaxis={"gridcolor": "#1E2E27"},
        yaxis={"gridcolor": "#1E2E27"},
        legend={"bgcolor": "rgba(8, 13, 11, 0.4)"},
    )
    return fig
