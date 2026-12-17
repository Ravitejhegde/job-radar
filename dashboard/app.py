"""Job Radar dashboard (runs on your PC):

    uv run --extra dashboard streamlit run dashboard/app.py

Tabs: My profile (questions -> AI -> data/my_profile.json), Private jobs (search with filters,
ranked by your profile), Government jobs (every notification you are eligible for), the apply
queue, your applications and weekly numbers.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from dashboard.views import govt_tab, private_tab, profile_tab  # noqa: E402
from radar.main import split_tracked  # noqa: E402
from radar.report import location_text  # noqa: E402
from radar.store import Store  # noqa: E402
from radar.tracking import (  # noqa: E402
    STATUSES,
    append_status,
    follow_ups,
    read_entries,
    read_status,
    week_stats,
    weekly_counts,
)

st.set_page_config(page_title="Job Radar", layout="wide")

with st.sidebar:
    st.header("Job Radar")
    db_path = Path(st.text_input("jobs.db", "data/jobs.db"))
    govt_db = Path(st.text_input("govt.db", "data/govt.db"))
    status_path = Path(st.text_input("status.csv", "status.csv"))
    days = st.slider("Jobs first seen in the last N days", 1, 60, 7)
    if st.button("Download latest jobs.db"):
        from assist.jobs import sync_db

        try:
            sync_db(db_path)
            st.success("Downloaded.")
        except RuntimeError as exc:
            st.error(str(exc))
    if st.button("Push status.csv to GitHub"):
        from assist.cli import push_status

        if push_status(status_path, "Update status.csv from dashboard"):
            st.success("Pushed.")
        else:
            st.error("Push failed: see the terminal.")

entries = read_entries(status_path)
latest = read_status(status_path)
today = date.today()

(tab_me, tab_private, tab_govt, tab_queue, tab_apps, tab_numbers) = st.tabs(
    ["1. My profile", "2. Private jobs", "3. Government jobs", "Apply queue",
     "My applications", "Numbers"]
)

with tab_me:
    profile_tab()

with tab_private:
    private_tab(db_path)

with tab_govt:
    govt_tab(govt_db)


with tab_queue:
    if not db_path.exists():
        st.info("No jobs.db yet. Press 'Download latest jobs.db' in the sidebar.")
    else:
        with Store(db_path) as store:
            jobs = store.recent(days=days)
        todo, _ = split_tracked(jobs, latest)
        c1, c2, c3 = st.columns([1, 1, 2])
        verdicts = c1.multiselect("Verdict", ["apply", "maybe"], default=["apply", "maybe"])
        min_score = c2.slider("Min score", 0, 100, 0)
        query = c3.text_input("Search title or company")
        rows = [
            j
            for j in todo
            if j.verdict in verdicts
            and j.score >= min_score
            and (not query or query.lower() in f"{j.title} {j.company}".lower())
        ]
        st.caption(f"{len(rows)} open jobs you have not acted on")
        frame = pd.DataFrame(
            [
                {
                    "#": j.id,
                    "verdict": j.verdict,
                    "score": j.score,
                    "title": j.title,
                    "company": j.company,
                    "where": location_text(j),
                    "flags": ", ".join(j.flags),
                    "resume": j.resume_variant or "",
                    "link": j.link,
                }
                for j in rows
            ]
        )
        st.dataframe(
            frame,
            hide_index=True,
            use_container_width=True,
            column_config={"link": st.column_config.LinkColumn("link", display_text="open")},
        )
        if rows:
            pick = st.selectbox(
                "Job", rows, format_func=lambda j: f"#{j.id} {j.title} - {j.company}"
            )
            st.markdown(f"**Why:** {'; '.join(pick.reasons) or '-'}")
            for k, v in pick.evidence.items():
                st.markdown(f"- *{k}:* {v}")
            st.code(f"uv run python -m assist apply {pick.id}", language="bash")
            b1, b2 = st.columns(2)
            if b1.button("Mark applied"):
                append_status(pick.link, pick.company, pick.title, "applied", status_path)
                st.rerun()
            if b2.button("Not interested"):
                append_status(pick.link, pick.company, pick.title, "not_interested", status_path)
                st.rerun()

with tab_apps:
    if not latest:
        st.info("No applications in status.csv yet.")
    else:
        apps = sorted(latest.values(), key=lambda e: e.date, reverse=True)
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "date": e.date,
                        "status": e.status,
                        "title": e.title,
                        "company": e.company,
                        "link": e.url,
                    }
                    for e in apps
                ]
            ),
            hide_index=True,
            use_container_width=True,
            column_config={"link": st.column_config.LinkColumn("link", display_text="open")},
        )
        st.subheader("Change a status")
        e = st.selectbox("Application", apps, format_func=lambda e: f"{e.title} - {e.company}")
        new = st.selectbox("New status", STATUSES, index=STATUSES.index(e.status))
        note = st.text_input("Note (optional)")
        if st.button("Save status"):
            append_status(e.url, e.company, e.title, new, status_path, notes=note)
            st.rerun()
        due = follow_ups(latest, today)
        if due:
            st.subheader(f"Follow-ups due ({len(due)})")
            for f in due:
                st.markdown(f"- [{f.title or f.url}]({f.url}) - {f.company}, applied {f.date}")

with tab_numbers:
    w = week_stats(entries, today)
    m = st.columns(5)
    m[0].metric("Applied (7 days)", w.applied)
    m[1].metric("Replies", w.replies)
    m[2].metric("Interviews", w.interviews)
    m[3].metric("Offers", w.offers)
    m[4].metric("Still open", w.open_applications)
    weekly = pd.DataFrame(weekly_counts(entries, today)).set_index("week")
    st.bar_chart(weekly)
    st.caption(f"All time: {w.total_applied} applications.")
