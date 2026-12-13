"""Bidirectional Google Maps JavaScript API component for Streamlit."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

FRONTEND_DIR = Path(__file__).resolve().parent / "frontend"
_google_map_component = components.declare_component(
    "hospital_google_map",
    path=str(FRONTEND_DIR),
)


def render_google_map(
    df: pd.DataFrame,
    selected_id: int | None = None,
    height: int = 460,
) -> int | None:
    """Render Google Maps JS API with clickable markers; returns clicked hospital_id."""
    valid_mask = (
        df["latitude"].notna()
        & df["longitude"].notna()
        & (df["latitude"].astype(float).between(-90.0, 90.0))
        & (df["longitude"].astype(float).between(-180.0, 180.0))
    )
    mapped = df[valid_mask].copy()
    excluded = df[~valid_mask]

    st.caption(f"Showing **{len(mapped)}** hospitals with verified locations")

    api_key = os.getenv("GOOGLE_MAPS_API_KEY", "").strip()
    if not api_key:
        st.info(
            "**Google Maps API key not configured.** Add `GOOGLE_MAPS_API_KEY` to `hospital_network/.env` "
            "(with **Maps JavaScript API** enabled in Google Cloud Console) to render the interactive map."
        )
        if len(excluded) > 0:
            with st.expander(f"{len(excluded)} hospital(s) missing coordinates"):
                st.dataframe(
                    excluded[["hospital_name", "city", "hospital_type"]].rename(
                        columns={"hospital_name": "Hospital", "city": "City", "hospital_type": "Type"}
                    ),
                    use_container_width=True,
                    hide_index=True,
                )
        return None

    if len(mapped) == 0:
        st.warning(
            f"None of the {len(df)} filtered hospitals have verified coordinates in MySQL yet. "
            "Run `python -m processing.geocode_hospitals` with a valid Geocoding API key."
        )
        return None

    def _clean_opt(val: Any) -> str | None:
        if val is None or (isinstance(val, float) and pd.isna(val)) or pd.isna(val):
            return None
        s = str(val).strip()
        return s if s else None

    markers: list[dict[str, Any]] = [
        {
            "id": int(r["hospital_id"]),
            "name": str(r["hospital_name"]),
            "type": str(r["hospital_type"]),
            "city": str(r["city"]),
            "locality": _clean_opt(r.get("locality")),
            "address": _clean_opt(r.get("address")),
            "phone": _clean_opt(r.get("contact_number")),
            "website": _clean_opt(r.get("website")),
            "rating": float(r["rating"]) if pd.notna(r.get("rating")) else None,
            "review_count": int(r["review_count"]) if pd.notna(r.get("review_count")) else None,
            "image_url": _clean_opt(r.get("image_url")),
            "lat": float(r["latitude"]),
            "lng": float(r["longitude"]),
        }
        for _, r in mapped.iterrows()
    ]

    clicked_id = _google_map_component(
        api_key=api_key,
        markers=markers,
        center_lat=float(mapped["latitude"].mean()),
        center_lng=float(mapped["longitude"].mean()),
        selected_id=selected_id,
        height=height,
        key="hospital_google_map_widget",
    )

    if len(excluded) > 0:
        with st.expander(f"{len(excluded)} hospital(s) excluded from map (missing coordinates)"):
            st.dataframe(
                excluded[["hospital_name", "city", "hospital_type"]].rename(
                    columns={"hospital_name": "Hospital", "city": "City", "hospital_type": "Type"}
                ),
                use_container_width=True,
                hide_index=True,
            )

    return int(clicked_id) if clicked_id is not None else None
