# 03_dashboard.py — Streamlit Dashboard
# Streamlit dashboard for viewing and exploring job market metrics.

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from pymongo import MongoClient
from wordcloud import WordCloud
import matplotlib.pyplot as plt
from collections import Counter

# Configuration
MONGO_URI = "mongodb://localhost:27017"
DB_NAME = "abd"

# Page Config
st.set_page_config(
    page_title="Job Market Analytics — ABD Final Project",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom CSS
from pathlib import Path
CSS_PATH = Path(__file__).parent / "styles.css"
if CSS_PATH.exists():
    with open(CSS_PATH) as f:
        st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)


# Data Loading
def load_data():
    # Load processed data from MongoDB.
    client = MongoClient(MONGO_URI)
    db = client[DB_NAME]

    # Load processed jobs
    jobs_cursor = db["jobs_processed"].find({}, {"_id": 0})
    df_jobs = pd.DataFrame(list(jobs_cursor))

    # Load aggregations
    agg_data = {}
    agg_collections = [
        "agg_by_location", "agg_by_type", "agg_by_experience",
        "agg_by_skill", "agg_by_company", "agg_by_month",
        "agg_salary_detail",
    ]
    for coll_name in agg_collections:
        cursor = db[coll_name].find({}, {"_id": 0})
        agg_data[coll_name] = pd.DataFrame(list(cursor))

    client.close()
    return df_jobs, agg_data


# Plotly Theme
PLOTLY_LAYOUT = dict(
    template="plotly_dark",
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family="Inter, sans-serif", color="#cbd5e0"),
    margin=dict(l=40, r=40, t=50, b=40),
)

COLOR_PALETTE = [
    "#667eea", "#764ba2", "#f093fb", "#4facfe",
    "#43e97b", "#fa709a", "#fee140", "#a18cd1",
    "#fbc2eb", "#84fab0", "#fccb90", "#d4fc79",
]


# Dashboard
def main():
    # Header
    st.title("📊 Job Market Analytics Dashboard")
    st.markdown(
        "*Big Data Analytics Final Project — Indonesian Tech Job Market Insights*"
    )
    st.divider()

    # Load data
    try:
        df_jobs, agg_data = load_data()
    except Exception as e:
        st.error(f"❌ Failed to connect to MongoDB: {e}")
        st.info("Make sure MongoDB is running: `docker compose up -d`")
        st.info("And that you've run `python 01_ingest.py` and `python 02_spark_process.py` first.")
        return

    if df_jobs.empty:
        st.warning("No processed data found. Run the pipeline first.")
        return

    # Sidebar Filters
    st.sidebar.header("🔍 Filters")

    # Location filter
    locations = sorted(df_jobs["location"].dropna().unique())
    selected_locations = st.sidebar.multiselect(
        "Location",
        options=locations,
        default=[],
        placeholder="All locations",
    )

    # Job type filter
    job_types = sorted(df_jobs["job_type"].dropna().unique())
    selected_types = st.sidebar.multiselect(
        "Job Type",
        options=job_types,
        default=[],
        placeholder="All types",
    )

    # Experience filter
    exp_cats = sorted(df_jobs["experience_category"].dropna().unique())
    selected_exp = st.sidebar.multiselect(
        "Experience Level",
        options=exp_cats,
        default=[],
        placeholder="All levels",
    )

    # Apply filters
    df_filtered = df_jobs.copy()
    if selected_locations:
        df_filtered = df_filtered[df_filtered["location"].isin(selected_locations)]
    if selected_types:
        df_filtered = df_filtered[df_filtered["job_type"].isin(selected_types)]
    if selected_exp:
        df_filtered = df_filtered[df_filtered["experience_category"].isin(selected_exp)]

    # Show filter status
    if selected_locations or selected_types or selected_exp:
        st.sidebar.divider()
        st.sidebar.metric("Filtered Jobs", len(df_filtered))

    # KPI Metrics
    col1, col2, col3, col4, col5 = st.columns(5)

    with col1:
        st.metric("Total Jobs", f"{len(df_filtered):,}")
    with col2:
        n_companies = df_filtered["company_name"].nunique()
        st.metric("Companies", f"{n_companies:,}")
    with col3:
        n_locations = df_filtered["location"].nunique()
        st.metric("Locations", f"{n_locations:,}")
    with col4:
        salary_data = df_filtered["salary_mid"].dropna()
        avg_salary = salary_data.mean() if not salary_data.empty else 0
        st.metric("Avg Salary", f"Rp {avg_salary / 1_000_000:.1f}M" if avg_salary else "N/A")
    with col5:
        with_salary = df_filtered["salary_mid"].notna().sum()
        pct_salary = (with_salary / len(df_filtered) * 100) if len(df_filtered) > 0 else 0
        st.metric("Has Salary Info", f"{pct_salary:.0f}%")

    st.divider()

    # Tabs
    tab1, tab2, tab3, tab4 = st.tabs([
        "📍 Location & Type",
        "💰 Salary Analysis",
        "🛠️ Skills & Demand",
        "📋 Job Explorer",
    ])

    # Tab 1: Location & Type
    with tab1:
        col_left, col_right = st.columns(2)

        with col_left:
            st.subheader("Jobs by Location")
            loc_counts = (
                df_filtered["location"]
                .value_counts()
                .head(15)
                .reset_index()
            )
            loc_counts.columns = ["Location", "Count"]

            fig_loc = px.bar(
                loc_counts,
                x="Count",
                y="Location",
                orientation="h",
                color="Count",
                color_continuous_scale=["#667eea", "#764ba2"],
            )
            fig_loc.update_layout(**PLOTLY_LAYOUT, showlegend=False, yaxis=dict(autorange="reversed"))
            fig_loc.update_coloraxes(showscale=False)
            st.plotly_chart(fig_loc, use_container_width=True)

        with col_right:
            st.subheader("Jobs by Type")
            type_counts = (
                df_filtered["job_type"]
                .value_counts()
                .reset_index()
            )
            type_counts.columns = ["Type", "Count"]

            fig_type = px.pie(
                type_counts,
                values="Count",
                names="Type",
                color_discrete_sequence=COLOR_PALETTE,
                hole=0.45,
            )
            fig_type.update_layout(**PLOTLY_LAYOUT)
            fig_type.update_traces(textposition="inside", textinfo="percent+label")
            st.plotly_chart(fig_type, use_container_width=True)

        # Experience distribution
        st.subheader("Jobs by Experience Level")
        exp_counts = (
            df_filtered["experience_category"]
            .value_counts()
            .reset_index()
        )
        exp_counts.columns = ["Experience", "Count"]

        fig_exp = px.bar(
            exp_counts,
            x="Experience",
            y="Count",
            color="Experience",
            color_discrete_sequence=COLOR_PALETTE,
        )
        fig_exp.update_layout(**PLOTLY_LAYOUT, showlegend=False)
        st.plotly_chart(fig_exp, use_container_width=True)

        # Jobs over time
        if "posted_date" in df_filtered.columns:
            st.subheader("Posting Trend Over Time")
            df_time = df_filtered.copy()
            df_time["posted_date_parsed"] = pd.to_datetime(df_time["posted_date"], errors="coerce")
            df_time = df_time.dropna(subset=["posted_date_parsed"])

            if not df_time.empty:
                df_time["month"] = df_time["posted_date_parsed"].dt.to_period("M").astype(str)
                time_counts = df_time["month"].value_counts().sort_index().reset_index()
                time_counts.columns = ["Month", "Count"]

                fig_time = px.area(
                    time_counts,
                    x="Month",
                    y="Count",
                    color_discrete_sequence=["#667eea"],
                )
                fig_time.update_layout(**PLOTLY_LAYOUT)
                fig_time.update_traces(
                    fill="tozeroy",
                    fillcolor="rgba(102, 126, 234, 0.2)",
                    line=dict(width=3),
                )
                st.plotly_chart(fig_time, use_container_width=True)

    # Tab 2: Salary Analysis
    with tab2:
        df_salary = df_filtered.dropna(subset=["salary_mid"])

        if df_salary.empty:
            st.info("No salary data available for the current filter selection.")
        else:
            col_left, col_right = st.columns(2)

            with col_left:
                st.subheader("Salary Distribution")
                fig_hist = px.histogram(
                    df_salary,
                    x="salary_mid",
                    nbins=20,
                    color_discrete_sequence=["#667eea"],
                    labels={"salary_mid": "Salary (IDR)"},
                )
                fig_hist.update_layout(**PLOTLY_LAYOUT)
                st.plotly_chart(fig_hist, use_container_width=True)

            with col_right:
                st.subheader("Salary by Experience Level")
                salary_by_exp = (
                    df_salary.groupby("experience_category")["salary_mid"]
                    .agg(["mean", "min", "max", "count"])
                    .reset_index()
                )
                salary_by_exp.columns = ["Experience", "Avg Salary", "Min", "Max", "Count"]
                salary_by_exp = salary_by_exp.sort_values("Avg Salary", ascending=True)

                fig_sal_exp = px.bar(
                    salary_by_exp,
                    x="Avg Salary",
                    y="Experience",
                    orientation="h",
                    color="Avg Salary",
                    color_continuous_scale=["#43e97b", "#667eea", "#764ba2"],
                    text="Count",
                )
                fig_sal_exp.update_layout(**PLOTLY_LAYOUT, showlegend=False)
                fig_sal_exp.update_coloraxes(showscale=False)
                fig_sal_exp.update_traces(texttemplate="n=%{text}", textposition="inside")
                st.plotly_chart(fig_sal_exp, use_container_width=True)

            # Salary by location
            st.subheader("Average Salary by Location")
            salary_by_loc = (
                df_salary.groupby("location")["salary_mid"]
                .agg(["mean", "count"])
                .reset_index()
            )
            salary_by_loc.columns = ["Location", "Avg Salary", "Count"]
            salary_by_loc = salary_by_loc[salary_by_loc["Count"] >= 2]
            salary_by_loc = salary_by_loc.sort_values("Avg Salary", ascending=False).head(15)

            fig_sal_loc = px.bar(
                salary_by_loc,
                x="Location",
                y="Avg Salary",
                color="Avg Salary",
                color_continuous_scale=["#4facfe", "#667eea", "#764ba2"],
                text="Count",
            )
            fig_sal_loc.update_layout(**PLOTLY_LAYOUT, showlegend=False)
            fig_sal_loc.update_coloraxes(showscale=False)
            fig_sal_loc.update_traces(texttemplate="n=%{text}", textposition="outside")
            st.plotly_chart(fig_sal_loc, use_container_width=True)

            # Top paying jobs table
            st.subheader("💎 Top Paying Jobs")
            top_paying = (
                df_salary[["job_title", "company_name", "location", "salary_range", "salary_mid", "experience_category"]]
                .sort_values("salary_mid", ascending=False)
                .head(15)
            )
            top_paying["salary_mid"] = top_paying["salary_mid"].apply(lambda x: f"Rp {x:,.0f}")
            st.dataframe(
                top_paying.rename(columns={
                    "job_title": "Job Title",
                    "company_name": "Company",
                    "location": "Location",
                    "salary_range": "Salary Range",
                    "salary_mid": "Salary Midpoint",
                    "experience_category": "Experience",
                }),
                use_container_width=True,
                hide_index=True,
            )

    # Tab 3: Skills & Demand
    with tab3:
        # Extract all skills from filtered data
        all_skills = []
        if "skills" in df_filtered.columns:
            for skills_list in df_filtered["skills"].dropna():
                if isinstance(skills_list, list):
                    all_skills.extend(skills_list)

        if not all_skills:
            st.info("No skills data available. The Spark processing may not have extracted skills.")
        else:
            skill_counts = Counter(all_skills)
            df_skills = pd.DataFrame(
                skill_counts.most_common(30),
                columns=["Skill", "Demand"],
            )

            col_left, col_right = st.columns(2)

            with col_left:
                st.subheader("Top Skills in Demand")
                fig_skills = px.bar(
                    df_skills.head(20),
                    x="Demand",
                    y="Skill",
                    orientation="h",
                    color="Demand",
                    color_continuous_scale=["#43e97b", "#667eea", "#764ba2"],
                )
                fig_skills.update_layout(
                    **PLOTLY_LAYOUT,
                    showlegend=False,
                    yaxis=dict(autorange="reversed"),
                )
                fig_skills.update_coloraxes(showscale=False)
                st.plotly_chart(fig_skills, use_container_width=True)

            with col_right:
                st.subheader("Skills Word Cloud")
                wc = WordCloud(
                    width=800,
                    height=500,
                    background_color="#0e1117",
                    colormap="cool",
                    max_words=50,
                    prefer_horizontal=0.8,
                ).generate_from_frequencies(skill_counts)

                fig_wc, ax = plt.subplots(figsize=(10, 6))
                fig_wc.patch.set_facecolor("#0e1117")
                ax.imshow(wc, interpolation="bilinear")
                ax.axis("off")
                st.pyplot(fig_wc)

            # Skills co-occurrence (which skills appear together)
            st.subheader("🔗 Common Skill Combinations")
            skill_pairs = Counter()
            if "skills" in df_filtered.columns:
                for skills_list in df_filtered["skills"].dropna():
                    if isinstance(skills_list, list) and len(skills_list) >= 2:
                        sorted_skills = sorted(skills_list)
                        for i in range(len(sorted_skills)):
                            for j in range(i + 1, len(sorted_skills)):
                                pair = f"{sorted_skills[i]} + {sorted_skills[j]}"
                                skill_pairs[pair] += 1

            if skill_pairs:
                df_pairs = pd.DataFrame(
                    skill_pairs.most_common(15),
                    columns=["Skill Pair", "Co-occurrence"],
                )
                fig_pairs = px.bar(
                    df_pairs,
                    x="Co-occurrence",
                    y="Skill Pair",
                    orientation="h",
                    color="Co-occurrence",
                    color_continuous_scale=["#f093fb", "#667eea"],
                )
                fig_pairs.update_layout(
                    **PLOTLY_LAYOUT,
                    showlegend=False,
                    yaxis=dict(autorange="reversed"),
                )
                fig_pairs.update_coloraxes(showscale=False)
                st.plotly_chart(fig_pairs, use_container_width=True)

        # Top hiring companies
        st.subheader("🏢 Top Hiring Companies")
        company_counts = (
            df_filtered["company_name"]
            .value_counts()
            .head(15)
            .reset_index()
        )
        company_counts.columns = ["Company", "Job Count"]

        fig_comp = px.bar(
            company_counts,
            x="Job Count",
            y="Company",
            orientation="h",
            color="Job Count",
            color_continuous_scale=["#4facfe", "#667eea"],
        )
        fig_comp.update_layout(
            **PLOTLY_LAYOUT,
            showlegend=False,
            yaxis=dict(autorange="reversed"),
        )
        fig_comp.update_coloraxes(showscale=False)
        st.plotly_chart(fig_comp, use_container_width=True)

    # Tab 4: Job Explorer
    with tab4:
        st.subheader("Browse Jobs")

        # Search
        search = st.text_input("🔍 Search jobs by title or company", placeholder="e.g. Data Analyst, Gojek...")

        df_display = df_filtered.copy()
        if search:
            mask = (
                df_display["job_title"].str.contains(search, case=False, na=False)
                | df_display["company_name"].str.contains(search, case=False, na=False)
            )
            df_display = df_display[mask]

        # Select columns to display
        display_cols = [
            "job_title", "company_name", "location", "job_type",
            "experience_category", "salary_range", "posted_date",
        ]
        available_cols = [c for c in display_cols if c in df_display.columns]

        st.dataframe(
            df_display[available_cols].rename(columns={
                "job_title": "Job Title",
                "company_name": "Company",
                "location": "Location",
                "job_type": "Type",
                "experience_category": "Experience",
                "salary_range": "Salary",
                "posted_date": "Posted",
            }),
            use_container_width=True,
            hide_index=True,
            height=600,
        )

        st.caption(f"Showing {len(df_display)} of {len(df_filtered)} jobs")

    # Footer
    st.divider()
    st.markdown(
        """
        <div style="text-align: center; color: #4a5568; font-size: 0.8rem; padding: 10px 0;">
            <p>📊 <strong>Job Market Analytics Dashboard</strong> — Final Project Analisis Big Data</p>
            <p>Pipeline: CSV → MongoDB → PySpark → Streamlit</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    if st.runtime.exists():
        main()
    else:
        import sys
        from streamlit.web import bootstrap
        bootstrap.run(__file__, "streamlit run", sys.argv[1:], flag_options={})
