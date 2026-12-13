"""Hospital Network Analytics & Interactive Map Dashboard (Streamlit)."""

from __future__ import annotations

from pathlib import Path
import sys

from dotenv import load_dotenv
import pandas as pd
import streamlit as st

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

load_dotenv(BASE_DIR / ".env")

st.set_page_config(
    page_title="Hospital Analytics Dashboard",
    page_icon="🏥",
    layout="wide",
    initial_sidebar_state="expanded",
)

from dashboard.analytics import render_analytics
from dashboard.hospital_directory import render_directory
from dashboard.map_view import render_map_section
from dashboard.overview import render_overview
from dashboard.styles import inject_theme
from database.queries import (
    fetch_hospitals,
    filter_valid_coordinates,
    search_hospital_suggestions,
)


@st.cache_data(ttl=120, show_spinner=False)
def load_all_non_archived() -> pd.DataFrame:
    """Load all non-archived hospitals from MySQL for accurate dataset analytics."""
    return fetch_hospitals(valid_coords_only=False)


def _apply_filters(
    source_df: pd.DataFrame,
    selected_cities: list[str],
    selected_type: str,
    selected_spec: str,
    selected_rating: str,
    search_q: str,
) -> pd.DataFrame:
    df = source_df[source_df["city"].isin(selected_cities)].copy() if selected_cities else source_df.iloc[0:0].copy()

    if selected_type.startswith("Government"):
        df = df[df["hospital_type"] == "Government"]
    elif selected_type.startswith("Private"):
        df = df[df["hospital_type"] == "Private"]

    if selected_spec != "All Specialities":
        df = df[df["specialties"].fillna("").str.contains(selected_spec, case=False, na=False)]

    if selected_rating == "4.5 and above":
        df = df[df["rating"].notna() & (df["rating"] >= 4.5)]
    elif selected_rating == "4.0–4.4":
        df = df[df["rating"].notna() & (df["rating"] >= 4.0) & (df["rating"] < 4.5)]
    elif selected_rating == "Below 4.0":
        df = df[df["rating"].notna() & (df["rating"] < 4.0)]
    elif selected_rating == "Not rated":
        df = df[df["rating"].isna()]

    if search_q.strip():
        q = search_q.strip().lower()
        df = df[
            df["hospital_name"].str.lower().str.contains(q, na=False)
            | df["address"].fillna("").str.lower().str.contains(q, na=False)
            | df["city"].str.lower().str.contains(q, na=False)
            | df["specialties"].fillna("").str.lower().str.contains(q, na=False)
            | df["hospital_type"].str.lower().str.contains(q, na=False)
        ]
    return df


def _format_suggestion(row: pd.Series) -> str:
    name = str(row["hospital_name"])
    city = str(row["city"])
    htype = str(row["hospital_type"])
    rating = row.get("rating")
    reviews = row.get("review_count")
    if pd.notna(rating):
        rev_txt = f" ({int(reviews):,} reviews)" if pd.notna(reviews) and int(reviews) > 0 else ""
        rate_txt = f"★ {float(rating):.1f}{rev_txt}"
    else:
        rate_txt = "Not rated"
    return f"{name}  —  {city} • {htype} • {rate_txt}"


def _reset_all_filters() -> None:
    st.session_state["flt_nag"] = True
    st.session_state["flt_tir"] = True
    st.session_state["flt_tvm"] = True
    st.session_state["flt_type"] = "All Types"
    st.session_state["flt_spec"] = "All Specialities"
    st.session_state["flt_rating"] = "All Ratings"
    st.session_state["smart_search_q"] = ""
    st.session_state.pop("selected_hospital_id", None)


def main() -> None:
    inject_theme()
    df_all_db = load_all_non_archived()
    df_active = filter_valid_coordinates(df_all_db)

    if "active_nav" not in st.session_state:
        st.session_state["active_nav"] = "Overview"

    # Top Header: Glowing ECG SVG Logo + Title + Pill Navigation
    t_col, n1, n2, n3, n4 = st.columns([2.5, 0.85, 0.85, 0.85, 1.1])
    with t_col:
        st.markdown(
            """
            <div class="hn-topbar-wrap">
                <svg class="hn-logo-svg" width="40" height="32" viewBox="0 0 44 34" fill="none" xmlns="http://www.w3.org/2000/svg">
                    <path d="M2 18H11L15 7L21 29L27 12L31 18H42" stroke="#00E676" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>
                </svg>
                <div>
                    <div class="hn-topbar-title">Hospital Analytics Dashboard</div>
                    <div class="hn-topbar-sub">Nagercoil • Tirunelveli • Thiruvananthapuram</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    nav_items = [
        (n1, "Overview", "🏠 Overview"),
        (n2, "Map View", "📍 Map View"),
        (n3, "Analytics", "📊 Analytics"),
        (n4, "Hospital Directory", "📋 Hospital Directory"),
    ]
    for col, key, label in nav_items:
        btn_type = "primary" if st.session_state["active_nav"] == key else "secondary"
        if col.button(label, key=f"nav_{key}", type=btn_type, use_container_width=True):
            st.session_state["active_nav"] = key
            st.rerun()

    st.markdown(
        "<hr style='border:none;height:1px;background:linear-gradient(90deg,#00E67655,#00D6B233,transparent);margin:0.45rem 0 0.65rem 0;'/>",
        unsafe_allow_html=True,
    )

    if st.session_state.pop("_clear_search", False):
        st.session_state["smart_search_q"] = ""

    # Smart Hospital Search with Dynamic Autocomplete
    search_q = st.text_input(
        "Smart Hospital Search",
        key="smart_search_q",
        placeholder="🔍 Search hospitals by name, locality, city, or specialty (e.g. aga, apollo, car)...",
        label_visibility="collapsed",
    )

    if len(search_q.strip()) >= 2:
        suggestions = search_hospital_suggestions(df_active, search_q, limit=8)
        if len(suggestions) > 0:
            st.caption(f"Suggestions ({len(suggestions)}):")
            for _, srow in suggestions.iterrows():
                hid = int(srow["hospital_id"])
                if st.button(
                    _format_suggestion(srow),
                    key=f"sugg_{hid}",
                    type="secondary",
                    use_container_width=True,
                ):
                    st.session_state["selected_hospital_id"] = hid
                    city_key_map = {
                        "Nagercoil": "flt_nag",
                        "Tirunelveli": "flt_tir",
                        "Thiruvananthapuram": "flt_tvm",
                    }
                    ck = city_key_map.get(str(srow["city"]))
                    if ck:
                        st.session_state[ck] = True
                    if st.session_state["active_nav"] not in ("Overview", "Map View"):
                        st.session_state["active_nav"] = "Map View"
                    st.session_state["_clear_search"] = True
                    st.rerun()
        else:
            st.caption("No matching hospitals found with verified map coordinates.")

    # Compact Left Sidebar (Active Coordinate-Validated Dataset Counts)
    city_counts = df_active["city"].value_counts().to_dict()
    gov_cnt = int((df_active["hospital_type"] == "Government").sum())
    priv_cnt = int((df_active["hospital_type"] == "Private").sum())
    all_specs = sorted(
        {sp.strip() for s in df_active["specialties"].dropna().tolist() for sp in str(s).split(",") if sp.strip()}
    )

    with st.sidebar:
        st.markdown(
            """
            <div class="hn-sb-header">
                <svg width="26" height="22" viewBox="0 0 44 34" fill="none" xmlns="http://www.w3.org/2000/svg">
                    <path d="M2 18H11L15 7L21 29L27 12L31 18H42" stroke="#00E676" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
                </svg>
                <div>
                    <div class="hn-sb-title">Hospital Network</div>
                    <div class="hn-sb-sub">Hospital Discovery &amp; Analytics</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown('<div class="hn-sb-label">City</div>', unsafe_allow_html=True)
        c_nag = st.checkbox(f"Nagercoil ({city_counts.get('Nagercoil', 0)})", value=True, key="flt_nag")
        c_tir = st.checkbox(f"Tirunelveli ({city_counts.get('Tirunelveli', 0)})", value=True, key="flt_tir")
        c_tvm = st.checkbox(f"Thiruvananthapuram ({city_counts.get('Thiruvananthapuram', 0)})", value=True, key="flt_tvm")

        st.markdown('<hr class="hn-sb-div"/>', unsafe_allow_html=True)
        st.markdown('<div class="hn-sb-label">Hospital Type</div>', unsafe_allow_html=True)
        selected_type = st.radio(
            "Hospital Type",
            options=["All Types", f"Government ({gov_cnt})", f"Private ({priv_cnt})"],
            key="flt_type",
            label_visibility="collapsed",
        )

        st.markdown('<hr class="hn-sb-div"/>', unsafe_allow_html=True)
        st.markdown('<div class="hn-sb-label">Specialty</div>', unsafe_allow_html=True)
        selected_spec = st.selectbox(
            "Specialty",
            options=["All Specialities"] + all_specs,
            key="flt_spec",
            label_visibility="collapsed",
        )

        has_verified_ratings = bool(df_active["rating"].notna().any())
        selected_rating = "All Ratings"
        if has_verified_ratings:
            st.markdown('<hr class="hn-sb-div"/>', unsafe_allow_html=True)
            st.markdown('<div class="hn-sb-label">Rating</div>', unsafe_allow_html=True)
            selected_rating = st.radio(
                "Rating",
                options=["All Ratings", "4.5 and above", "4.0–4.4", "Below 4.0", "Not rated"],
                key="flt_rating",
                label_visibility="collapsed",
            )

        st.markdown('<hr class="hn-sb-div"/>', unsafe_allow_html=True)
        st.button("Reset Filters", on_click=_reset_all_filters, use_container_width=True)

    # Apply Filters uniformly to the active dataset
    selected_cities = []
    if c_nag:
        selected_cities.append("Nagercoil")
    if c_tir:
        selected_cities.append("Tirunelveli")
    if c_tvm:
        selected_cities.append("Thiruvananthapuram")

    df = _apply_filters(df_active, selected_cities, selected_type, selected_spec, selected_rating, search_q)
    df_db_filtered = _apply_filters(df_all_db, selected_cities, selected_type, selected_spec, selected_rating, search_q)

    nav = st.session_state["active_nav"]
    if nav == "Overview":
        render_overview(df, df_all=df_db_filtered)
    elif nav == "Map View":
        render_map_section(df)
    elif nav == "Analytics":
        render_analytics(df_db_filtered)
    else:
        render_directory(df)


if __name__ == "__main__":
    main()
