"""The profile, private-search and government tabs of the dashboard."""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

from radar import ai
from radar import me as me_mod
from radar.me import (
    CITY_OPTIONS,
    JOB_TYPES,
    QUESTIONS,
    ROLE_FAMILIES,
    WORK_MODES,
    build_profile,
    load_profile,
    save_profile,
)
from radar.report import location_text

ROOT = Path(__file__).resolve().parent.parent


def _run(args: list[str]) -> tuple[int, str]:
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    proc = subprocess.run(
        [sys.executable, *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
        errors="replace", check=False, env=env,
    )
    return proc.returncode, (proc.stdout + "\n" + proc.stderr)[-6000:]


def _load_env() -> None:
    from radar.main import _load_dotenv

    _load_dotenv(ROOT / ".env")


# ---------------------------------------------------------------- 1. profile


def _widget(q, current):  # noqa: ANN001
    key = f"q_{q.id}"
    label = q.label + (" 🔒" if q.private else "")
    if q.kind == "textarea":
        return st.text_area(label, value=str(current or ""), help=q.help or None, key=key)
    if q.kind == "number":
        return st.text_input(label, value=str(current or ""), help=q.help or None, key=key)
    if q.kind == "select":
        opts = list(q.options)
        idx = opts.index(current) if current in opts else 0
        return st.selectbox(label, opts, index=idx, key=key)
    if q.kind == "multiselect":
        cur = [c for c in (current or []) if c in q.options] if isinstance(current, list) else []
        return st.multiselect(label, list(q.options), default=cur, key=key)
    return st.text_input(label, value=str(current or ""), help=q.help or None, key=key)


def profile_tab() -> None:
    _load_env()
    existing = load_profile(ROOT / me_mod.PROFILE_PATH)
    saved = existing.answers if existing else {}
    st.subheader("Tell Job Radar about you")
    st.caption(
        "🔒 = stays on your PC only. Other answers may be sent to the AI (OpenRouter) to build "
        "your profile; your name, email, phone, date of birth and category never are. "
        f"AI: {'on' if ai.is_configured() else 'off (add OPENROUTER_API_KEY to .env)'}."
    )
    answers: dict[str, object] = {}
    with st.form("profile"):
        sections: dict[str, list] = {}
        for q in QUESTIONS:
            sections.setdefault(q.section, []).append(q)
        for name, qs in sections.items():
            with st.expander(name, expanded=name in ("Skills and work", "What you want")):
                for q in qs:
                    answers[q.id] = _widget(q, saved.get(q.id))
        use_ai = st.checkbox("Use AI to understand my answers", value=ai.is_configured())
        done = st.form_submit_button("Save my profile", type="primary")
    if done:
        with st.spinner("Building your profile..."):
            profile, note = build_profile(answers, use_ai=use_ai)
            path = save_profile(profile, ROOT / me_mod.PROFILE_PATH)
        st.success(f"Saved to {path.relative_to(ROOT)}. {note}")
        existing = profile
    if existing:
        car = existing.career
        st.markdown(f"**{car.headline or 'Your profile'}**  \n{car.summary}")
        c1, c2, c3 = st.columns(3)
        c1.markdown("**Skills**  \n" + ", ".join(car.skills.all()[:30]))
        c2.markdown("**Target roles**  \n" + ", ".join(car.target_roles or ["-"]))
        c3.markdown("**Searches**  \n" + "  \n".join(car.search_queries or ["-"]))
        if car.gaps:
            st.info("Worth learning for these roles: " + ", ".join(car.gaps))
        with st.expander("Saved data (data/my_profile.json)"):
            st.json(existing.model_dump(exclude={"answers"}))


# ---------------------------------------------------------------- 2. private jobs

_CITY_KEY = {c: c.lower().replace("delhi ncr", "delhi") for c in CITY_OPTIONS}


def private_tab(db_path: Path) -> None:
    from radar.search import Filters, ai_fit, filters_from_profile, search
    from radar.store import Store

    _load_env()
    profile = load_profile(ROOT / me_mod.PROFILE_PATH)
    if not profile:
        st.info("Save your profile in tab 1 first. The search uses your skills, roles and cities.")
        return
    top = st.columns([1, 3])
    if top[0].button("Fetch new private jobs now"):
        with st.spinner("Fetching from company career sites (1 to 3 minutes)..."):
            code, out = _run(["-m", "radar", "--no-email", "--db", str(db_path)])
        (st.success if code == 0 else st.error)("Done." if code == 0 else "Fetch failed.")
        with st.expander("Run output"):
            st.code(out)
    if not (ROOT / db_path).exists() and not db_path.exists():
        st.info("No jobs yet. Press 'Fetch new private jobs now'.")
        return
    base = filters_from_profile(profile)
    rev = {v: k for k, v in _CITY_KEY.items()}
    with st.expander("Filters", expanded=True):
        a, b, c = st.columns(3)
        cities = a.multiselect("City", list(CITY_OPTIONS),
                               default=[rev[x] for x in base.cities if x in rev])
        remote = a.checkbox("Include remote India", value=base.include_remote)
        levels = b.multiselect("Experience level", ["fresher", "entry", "unclear", "intern",
                                                    "senior"], default=base.levels)
        families = b.multiselect("Role area", list(ROLE_FAMILIES),
                                 default=[f for f in base.families if f in ROLE_FAMILIES])
        jtypes = c.multiselect("Job type", list(JOB_TYPES),
                               default=[j for j in base.job_types if j in JOB_TYPES])
        modes = c.multiselect("Work mode", list(WORK_MODES), default=list(WORK_MODES))
        d, e, f = st.columns(3)
        skills = profile.career.skills.all()
        must = d.multiselect("Must mention these skills", skills, default=[])
        min_match = d.slider("Min % of your skills in the job", 0, 100, 0, 5)
        tiers = e.multiselect("Company tier", ["Tier 1", "Tier 2", "Other"], default=[])
        days = e.selectbox("Posted within", [1, 3, 7, 14, 30, 60], index=3,
                           format_func=lambda x: f"{x} days")
        keyword = f.text_input("Keyword (title, company or text)")
        exclude = f.text_input("Hide companies (comma separated)",
                               value=", ".join(base.exclude_companies))
        g, h = st.columns(2)
        verdicts = g.multiselect("Screen verdict", ["apply", "maybe", "skip"],
                                 default=["apply", "maybe"])
        min_score = h.slider("Min radar score", 0, 100, 0, 5)
    tier_map = {"Tier 1": 1, "Tier 2": 2, "Other": 0}
    flt = Filters(
        cities=[_CITY_KEY[x] for x in cities], include_remote=remote, levels=levels,
        families=families, job_types=jtypes, work_modes=modes, must_skills=must,
        any_skills=skills[:30], company_tiers=[tier_map[t] for t in tiers],
        posted_within_days=days, keyword=keyword,
        exclude_companies=[x.strip() for x in exclude.split(",") if x.strip()],
        exclude_title_words=base.exclude_title_words, verdicts=verdicts, min_score=min_score,
        min_match=min_match,
    )
    with Store(db_path) as store:
        jobs = store.recent(days=max(days, 1), include_skipped="skip" in verdicts)
    hits = search(jobs, flt)
    st.caption(f"{len(hits)} of {len(jobs)} recent jobs match. Best match first.")
    frame = pd.DataFrame([
        {
            "#": h.job.id, "match %": h.match_pct, "score": h.job.score, "level": h.level,
            "title": h.job.title, "company": h.job.company, "where": location_text(h.job),
            "mode": h.work_mode, "type": h.job_type, "your skills found": ", ".join(h.matched),
            "link": h.job.link,
        }
        for h in hits
    ])
    st.dataframe(frame, hide_index=True, width="stretch",
                 column_config={"link": st.column_config.LinkColumn("link", display_text="open")})
    if hits:
        pick = st.selectbox("Look closer", hits,
                            format_func=lambda h: f"#{h.job.id} {h.job.title} - {h.job.company}")
        j = pick.job
        st.markdown(f"**{j.title}** at **{j.company}**, {location_text(j)}  \n"
                    f"[Open job]({j.link}) · apply helper: `uv run python -m assist apply {j.id}`")
        if j.reasons:
            st.markdown("**Radar says:** " + "; ".join(j.reasons))
        if ai.is_configured() and st.button("AI fit check for this job"):
            try:
                fc = ai_fit(j, profile)
                st.metric("AI fit", f"{fc.fit}/100", fc.verdict)
                st.markdown(f"{fc.reason}  \n**Matched:** {', '.join(fc.matched_skills) or '-'}"
                            f"  \n**Missing:** {', '.join(fc.missing_skills) or '-'}")
            except Exception as exc:  # noqa: BLE001
                st.warning(f"AI not available: {str(exc)[:200]}")
        with st.expander("Job description"):
            st.write((j.description or "(no description stored)")[:6000])


# ---------------------------------------------------------------- 3. government


def govt_tab(db_path: Path) -> None:
    from radar.govt import all_notices, check, connect, source_checks

    _load_env()
    profile = load_profile(ROOT / me_mod.PROFILE_PATH)
    st.caption("Every notification you are eligible for is listed, whatever the post. "
               "Eligibility is checked on your PC from your 🔒 answers in tab 1.")
    if st.button("Check government sites now"):
        with st.spinner("Visiting official recruitment pages and reading new notices..."):
            code, out = _run(["-m", "radar.govt", "--db", str(db_path)])
        (st.success if code == 0 else st.error)("Done." if code == 0 else "Check failed.")
        with st.expander("Run output"):
            st.code(out)
    con = connect(db_path)
    rows = all_notices(con)
    checks = source_checks(con)
    if not rows:
        st.info("No notices yet. Press 'Check government sites now'.")
    elif not profile:
        st.warning("Save your profile in tab 1 (with date of birth and category) to see "
                   "eligibility.")
    if rows:
        today = date.today()
        from radar.me import Eligibility

        me = profile.eligibility if profile else Eligibility()
        data = []
        for r in rows:
            n = r.notice
            v = check(n, me, today) if n else None
            last = n.last_date if n else ""
            try:
                left = (date.fromisoformat(last) - today).days if last else None
            except ValueError:
                left = None
            data.append({
                "status": v.status if v else "check",
                "org": r.source, "type": r.org_type, "state": r.state or "All India",
                "title": r.title, "posts": ", ".join(v.posts_ok) if v else "",
                "last date": last, "days left": left,
                "why": "; ".join(v.reasons) if v else "Could not read the notice",
                "read by": r.read_with or "", "link": r.url,
                "kannada": n.kannada_summary if n else "",
            })
        df = pd.DataFrame(data)
        a, b, c, d = st.columns(4)
        status = a.multiselect("Status", ["eligible", "check", "not_eligible", "closed"],
                               default=["eligible", "check"])
        types = b.multiselect("Organisation type", sorted(df["type"].unique()), default=[])
        states = c.multiselect("State", sorted(df["state"].unique()), default=[])
        within = d.selectbox("Closing within", [0, 7, 14, 30, 60],
                             format_func=lambda x: "any time" if x == 0 else f"{x} days")
        kw = st.text_input("Keyword (post, organisation)")
        view = df[df["status"].isin(status)] if status else df
        if types:
            view = view[view["type"].isin(types)]
        if states:
            view = view[view["state"].isin(states)]
        if within:
            view = view[view["days left"].notna() & (view["days left"] <= within)]
        if kw:
            m = view["title"].str.contains(kw, case=False) | view["org"].str.contains(kw,
                                                                                    case=False)
            view = view[m]
        view = view.sort_values("days left", na_position="last")
        st.caption(f"{len(view)} notices shown, {int((df['status'] == 'eligible').sum())} "
                   "eligible, " f"{int((df['status'] == 'check').sum())} to check yourself.")
        st.dataframe(view, hide_index=True, width="stretch",
                     column_config={"link": st.column_config.LinkColumn("link",
                                                                        display_text="open")})
    if checks:
        with st.expander("Site status (fix addresses in govt_sources.yaml)"):
            st.dataframe(pd.DataFrame(checks), hide_index=True, width="stretch")
