"""Healthcare discovery & hospital network intelligence analytics."""

from __future__ import annotations

from collections import Counter
import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard.styles import style_plotly

_SPEC_NORMALIZE = {
    "opthalmology": "Ophthalmology",
    "opthalmalogy": "Ophthalmology",
    "gynaecology.": "Gynaecology",
    "general medicine - medical care": "General Medicine",
    "ent": "ENT",
}


def render_analytics(df: pd.DataFrame, city_comparison_only: bool = False) -> None:
    if len(df) == 0:
        st.warning("No hospital records match the current filters.")
        return

    work = df.copy()

    # Row 1: Hospital Distribution & Government vs Private
    r1c1, r1c2 = st.columns(2)

    with r1c1:
        city_counts = work.groupby("city").size().reset_index(name="Hospitals")
        fig1 = px.pie(
            city_counts,
            names="city",
            values="Hospitals",
            hole=0.58,
            color="city",
            color_discrete_map={
                "Thiruvananthapuram": "#00E676",
                "Tirunelveli": "#00D6B2",
                "Nagercoil": "#3B82F6",
            },
        )
        fig1.update_traces(
            textposition="inside",
            textinfo="value+percent",
            hovertemplate="%{label}: %{value} (%{percent})<extra></extra>",
        )
        fig1.add_annotation(
            text=f"<b>{len(work)}</b><br>Hospitals",
            x=0.5,
            y=0.5,
            showarrow=False,
            font={"size": 13, "color": "#FFFFFF"},
        )
        st.plotly_chart(style_plotly(fig1, "Hospital Distribution", height=285), use_container_width=True)

    with r1c2:
        cat_df = work.groupby(["city", "hospital_type"]).size().reset_index(name="Hospitals")
        fig2 = px.bar(
            cat_df,
            x="city",
            y="Hospitals",
            color="hospital_type",
            barmode="group",
            text="Hospitals",
            color_discrete_map={"Government": "#00E676", "Private": "#00D6B2"},
        )
        fig2.update_traces(textposition="outside", cliponaxis=False)
        fig2.update_xaxes(title_text="")
        fig2.update_yaxes(title_text="")
        fig2.update_layout(legend_title_text="")
        st.plotly_chart(style_plotly(fig2, "Government vs Private", height=285), use_container_width=True)

    # Row 2: Top Medical Specialties & Healthcare Accessibility by Locality
    r2c1, r2c2 = st.columns(2)

    with r2c1:
        spec_counter: Counter[str] = Counter()
        for raw_specs in work["specialties"].dropna().tolist():
            seen_in_row: set[str] = set()
            for sp in str(raw_specs).split(","):
                cleaned = sp.strip()
                if not cleaned:
                    continue
                norm = _SPEC_NORMALIZE.get(cleaned.lower(), cleaned)
                if norm.lower() in {"general", "general medicine"}:
                    continue
                if norm not in seen_in_row:
                    seen_in_row.add(norm)
                    spec_counter[norm] += 1

        if spec_counter:
            top_specs = pd.DataFrame(spec_counter.most_common(10), columns=["Specialty", "Hospitals"]).iloc[::-1]
            fig3 = px.bar(
                top_specs,
                x="Hospitals",
                y="Specialty",
                orientation="h",
                text="Hospitals",
                color_discrete_sequence=["#00D6B2"],
            )
            fig3.update_traces(textposition="outside", cliponaxis=False)
            fig3.update_xaxes(title_text="")
            fig3.update_yaxes(title_text="")
            st.plotly_chart(style_plotly(fig3, "Top Medical Specialties", height=295), use_container_width=True)
        else:
            st.info("No specialized care tags available for the current selection.")

    with r2c2:
        pins = work[work["pincode"].notna() & (work["pincode"].astype(str).str.strip() != "")].copy()
        if len(pins) > 0:
            pins["Locality Zone"] = pins["city"].astype(str) + " • " + pins["pincode"].astype(str).str.strip()
            hub_df = (
                pins.groupby("Locality Zone")
                .size()
                .reset_index(name="Hospitals")
                .sort_values("Hospitals", ascending=False)
                .head(10)
                .iloc[::-1]
            )
            fig4 = px.bar(
                hub_df,
                x="Hospitals",
                y="Locality Zone",
                orientation="h",
                text="Hospitals",
                color_discrete_sequence=["#00E676"],
            )
            fig4.update_traces(textposition="outside", cliponaxis=False)
            fig4.update_xaxes(title_text="")
            fig4.update_yaxes(title_text="")
            st.plotly_chart(style_plotly(fig4, "Healthcare Accessibility by Locality", height=295), use_container_width=True)

    # Hospital Rating Analysis & Top-Rated Hospitals (rendered only when valid ratings exist)
    rated = work.dropna(subset=["rating"]).copy()
    if len(rated) >= 5:
        r3c1, r3c2 = st.columns(2)
        with r3c1:
            fig5 = px.histogram(rated, x="rating", nbins=10, color_discrete_sequence=["#00E676"])
            fig5.update_xaxes(title_text="Rating")
            fig5.update_yaxes(title_text="Hospitals")
            st.plotly_chart(style_plotly(fig5, "Hospital Rating Distribution", height=265), use_container_width=True)
        with r3c2:
            avg_city = rated.groupby("city")["rating"].mean().reset_index()
            fig6 = px.bar(
                avg_city,
                x="rating",
                y="city",
                orientation="h",
                text=avg_city["rating"].map(lambda v: f"{v:.2f}"),
                color_discrete_sequence=["#00D6B2"],
            )
            fig6.update_traces(textposition="outside", cliponaxis=False)
            fig6.update_xaxes(title_text="Average Rating", range=[0, 5.2])
            fig6.update_yaxes(title_text="")
            st.plotly_chart(style_plotly(fig6, "Average Rating by City", height=265), use_container_width=True)

        st.markdown("#### Top-Rated Hospitals")
        top_rated = rated.sort_values(by=["rating", "review_count"], ascending=[False, False]).head(15)
        disp = top_rated[["hospital_name", "city", "hospital_type", "rating", "contact_number"]].rename(
            columns={
                "hospital_name": "Hospital Name",
                "city": "City",
                "hospital_type": "Category",
                "rating": "Rating",
                "contact_number": "Contact",
            }
        )
        disp["Contact"] = disp["Contact"].fillna("Not available")
        st.dataframe(disp, use_container_width=True, hide_index=True)
