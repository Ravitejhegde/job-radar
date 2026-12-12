"""Apply assistant: URL routing, field planning, and real browser runs on saved sample forms.

The browser tests use headless Chrome on local HTML copies of Greenhouse, Lever and Ashby
style forms. They prove fields are filled correctly and that Submit is never pressed by us.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from assist.ats import resolve
from assist.fields import Field, plan_field
from assist.jobs import resolve_job, sync_db
from assist.profile import Answer, Profile, Resume
from radar.config import Config
from radar.main import process
from radar.models import Job
from radar.sources.base import SourceResult
from radar.store import Store
from radar.tracking import read_status

FORMS = Path(__file__).parent / "fixtures" / "forms"


@pytest.fixture
def profile(tmp_path) -> Profile:
    resume = tmp_path / "Ravitej_Backend.pdf"
    resume.write_bytes(b"%PDF-1.4 test resume")
    return Profile(
        first_name="Ravitej",
        last_name="Hegde",
        email="ravitej@example.com",
        phone="+91 90000 00000",
        linkedin="https://www.linkedin.com/in/ravitej",
        github="https://github.com/Ravitejhegde",
        portfolio="https://ravitejhegde.github.io",
        college="KLE Institute of Technology",
        graduation_year=2026,
        resumes={"backend": Resume(path=str(resume), keywords=["python"])},
        answers=[
            Answer(match=["sponsorship", "visa"], answer="No"),
            Answer(match=["authorized to work"], answer="Yes"),
            Answer(match=["work from office"], answer="Yes"),
            Answer(match=["why do you want"], answer="I like {company}'s work on {title}."),
            Answer(match=["expected ctc"], answer=""),
        ],
    )


# ------------------------------------------------------------------ routing and planning


def test_resolve_form_urls():
    assert resolve("https://jobs.lever.co/acme/123-abc").form_url == (
        "https://jobs.lever.co/acme/123-abc/apply"
    )
    assert resolve("https://jobs.lever.co/acme/123/apply").form_url.endswith("/123/apply")
    assert resolve("https://jobs.ashbyhq.com/acme/9f/").form_url == (
        "https://jobs.ashbyhq.com/acme/9f/application"
    )
    assert resolve("https://apply.workable.com/acme/j/AB12CD/").form_url == (
        "https://apply.workable.com/acme/j/AB12CD/apply/"
    )
    assert resolve("https://job-boards.greenhouse.io/acme/jobs/1").ats == "greenhouse"
    assert resolve("https://acme.com/careers?gh_jid=55").ats == "greenhouse"
    assert resolve("https://www.linkedin.com/jobs/view/1/").ats == "manual"
    assert resolve("https://www.naukri.com/job-listings-x-1").ats == "manual"


def test_plan_never_fills_personal_or_consent(profile):
    gender = Field(0, "select", "select-one", "Gender", options=["Male", "Female"])
    consent = Field(1, "input", "checkbox", "I agree to the privacy policy")
    assert plan_field(gender, profile, None).action == "review"
    assert plan_field(consent, profile, None).action == "review"


def test_plan_radio_select_and_template(profile):
    visa = Field(0, "radio", "radio", "Do you require visa sponsorship?", options=["Yes", "No"])
    assert (plan_field(visa, profile, None).action, plan_field(visa, profile, None).value) == (
        "check",
        "No",
    )
    notice = Field(1, "select", "select-one", "Notice period", options=["Select...", "Immediate"])
    assert plan_field(notice, profile, None).value == "Immediate"
    why = Field(2, "textarea", "textarea", "Why do you want to join us?")
    p = plan_field(why, profile, None, {"company": "Acme", "title": "SDE"})
    assert p.value == "I like Acme's work on SDE."
    ctc = Field(3, "input", "text", "Expected CTC (LPA)")
    assert plan_field(ctc, profile, None).action == "review"  # empty answer: you type it


def test_placeholder_options_never_match(profile):
    f = Field(0, "select", "select-one", "Notice period", options=["Select...", "30 days"])
    assert plan_field(f, profile, None).action == "review"


# ------------------------------------------------------------------ job lookup


def _job(**kw):
    base = dict(
        source="lever",
        source_job_id="a1",
        company="Example Labs",
        title="Backend Developer",
        url="https://jobs.lever.co/example/a1",
        cities=["bengaluru"],
        description="Freshers welcome. Python and SQL." * 30,
    )
    base.update(kw)
    return Job(**base)


def test_resolve_job_by_id_and_url(tmp_path):
    db = tmp_path / "jobs.db"
    with Store(db) as st:
        from datetime import UTC, datetime

        process(Config(), [SourceResult("lever", "example", jobs=[_job()])], st, datetime.now(UTC))
    ref = resolve_job("#1", str(db), auto_sync=False)
    assert (ref.id, ref.company, ref.resume_variant) == (1, "Example Labs", "backend")
    by_url = resolve_job("https://jobs.lever.co/example/a1/?lever-source=x", str(db), False)
    assert by_url.title == "Backend Developer"
    unknown = resolve_job("https://acme.com/jobs/9", str(db), False)
    assert unknown.company == "acme.com"
    with pytest.raises(LookupError):
        resolve_job("not a link", str(db), False)


def test_sync_db_from_data_branch(tmp_path, monkeypatch):
    def git(*args, cwd):
        subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)

    origin = tmp_path / "origin.git"
    git("init", "--bare", "-q", str(origin), cwd=tmp_path)
    data = tmp_path / "datadir"
    data.mkdir()
    (data / "jobs.db").write_bytes(b"SQLite format 3\x00fake")
    git("init", "-q", "-b", "data", cwd=data)
    git("-c", "user.email=a@b", "-c", "user.name=a", "add", "-A", cwd=data)
    git("-c", "user.email=a@b", "-c", "user.name=a", "commit", "-qm", "d", cwd=data)
    git("push", "-q", str(origin), "data", cwd=data)
    work = tmp_path / "work"
    work.mkdir()
    git("init", "-q", cwd=work)
    git("remote", "add", "origin", str(origin), cwd=work)
    monkeypatch.chdir(work)
    out = sync_db(Path("data/jobs.db"))
    assert out.read_bytes().startswith(b"SQLite format 3")


# ------------------------------------------------------------------ real browser runs

playwright = pytest.importorskip("playwright.sync_api")


@pytest.fixture(scope="module")
def browser():
    from assist.browser import launch

    with playwright.sync_playwright() as pw:
        try:
            b = launch(pw, headless=True)
        except RuntimeError as exc:
            pytest.skip(f"no browser: {exc}")
        yield b
        b.close()


def _open(browser, name):
    from assist.browser import SubmitWatch, open_form

    page = browser.new_context().new_page()
    watch = SubmitWatch()
    watch.attach(page)
    open_form(page, (FORMS / name).as_uri())
    return page, watch


def test_greenhouse_form_filled_and_not_submitted(browser, profile):
    from assist.browser import fill_form, wait_for_outcome

    page, watch = _open(browser, "greenhouse.html")
    resume = str(next(iter(profile.resumes.values())).path)
    report = fill_form(page, profile, resume, {"company": "Example Corp", "title": "SE"})
    val = lambda sel: page.locator(sel).input_value()  # noqa: E731
    assert val("#first_name") == "Ravitej" and val("#last_name") == "Hegde"
    assert val("#email") == "ravitej@example.com" and val("#phone") == "+91 90000 00000"
    assert val("input[name$='[0][text_value]']") == "https://www.linkedin.com/in/ravitej"
    assert val("input[name$='[1][text_value]']") == "https://ravitejhegde.github.io"
    assert page.locator("#wfo option:checked").inner_text() == "Yes"
    assert val("#why") == "I like Example Corp's work on SE."
    assert page.evaluate("document.querySelector('#resume').files[0].name") == (
        "Ravitej_Backend.pdf"
    )
    you = {p.field.label for p in report.for_you}
    assert {"Gender", "I agree to the privacy policy", "HackerRank profile link"} <= you
    assert "Cover Letter" in you
    assert page.locator("#gender").input_value() == ""
    assert not page.locator("#consent").is_checked()
    assert page.locator("#jr-panel").is_visible()
    assert "Search jobs" not in {p.field.label for p in report.plans}
    # Nothing was submitted by the assistant.
    assert page.locator("#application_form").count() == 1 and not watch.clicked.is_set()
    # You press Submit: the thank-you page is noticed.
    page.click("#submit_app")
    assert wait_for_outcome(page, watch, timeout_s=10) == "confirmed"


def test_lever_form_radio_select_and_required(browser, profile):
    from assist.browser import fill_form, wait_for_outcome

    page, watch = _open(browser, "lever.html")
    report = fill_form(page, profile, None, {"company": "Example Labs", "title": "Backend"})
    assert page.locator("input[name=name]").input_value() == "Ravitej Hegde"
    assert page.locator("input[name=location]").input_value() == "Bengaluru"
    assert page.locator("input[name='urls[GitHub]']").input_value() == (
        "https://github.com/Ravitejhegde"
    )
    assert page.locator("input[value=No]").is_checked()
    assert not page.locator("input[value=Yes]").is_checked()
    assert page.locator("select").input_value() == "Immediate"
    by_label = {p.field.label: p for p in report.plans}
    assert by_label["Resume/CV"].action == "review"  # no resume file given
    assert by_label["Resume/CV"].field.required
    assert by_label["Expected CTC (LPA)"].action == "review"
    assert page.locator("input[name=org]").input_value() == ""  # fresher: left empty
    page.click("button[type=submit]")
    assert wait_for_outcome(page, watch, timeout_s=10) == "confirmed"


def test_form_inside_iframe(browser, profile):
    from assist.browser import fill_form

    page, _ = _open(browser, "embed.html")
    fill_form(page, profile, None, {"company": "Example Corp", "title": "SE"})
    frame = page.frame_locator("#grnhse_iframe")
    assert frame.locator("#first_name").input_value() == "Ravitej"
    assert frame.locator("#wfo option:checked").inner_text() == "Yes"


def test_ashby_combobox_and_fieldset_radio(browser, profile):
    from assist.browser import fill_form

    page, watch = _open(browser, "ashby.html")
    report = fill_form(page, profile, None)
    assert page.locator("#name").input_value() == "Ravitej Hegde"
    assert page.locator("input[type=email]").input_value() == "ravitej@example.com"
    assert page.locator("#city-value").input_value() == "Bengaluru, Karnataka, India"
    assert page.locator("#auth-y").is_checked()
    assert [p.field.tag for p in report.plans if p.field.label == "Where are you located?"] == [
        "combobox"
    ]
    assert not watch.clicked.is_set()


def test_closing_without_submit(browser, profile):
    from assist.browser import fill_form, wait_for_outcome

    page, watch = _open(browser, "lever.html")
    fill_form(page, profile, None)
    page.close()
    assert wait_for_outcome(page, watch, timeout_s=5) == "closed"


def test_cli_headless_and_manual_site(tmp_path, monkeypatch, profile):
    import yaml

    from assist import cli

    prof = tmp_path / "profile.yaml"
    prof.write_text(yaml.safe_dump(profile.model_dump()))
    status = tmp_path / "status.csv"
    # A real `python -m assist apply ... --headless` run (own process: Playwright's sync API
    # cannot nest inside the browser fixture above).
    run = subprocess.run(
        [
            sys.executable,
            "-m",
            "assist",
            "apply",
            (FORMS / "lever.html").as_uri(),
            "--profile",
            str(prof),
            "--status",
            str(status),
            "--db",
            str(tmp_path / "none.db"),
            "--headless",
        ],
        capture_output=True,
        text=True,
        timeout=120,
        cwd=Path(__file__).parent.parent,
    )
    assert run.returncode == 0, run.stderr
    assert "Filled 9 fields" in run.stdout and "ok   Resume/CV" in run.stdout
    assert not status.exists()  # a check run never logs anything

    opened = []
    monkeypatch.setattr(cli.webbrowser, "open", lambda u: opened.append(u))
    monkeypatch.setattr("builtins.input", lambda _q: "y")
    rc = cli.main(
        [
            "apply",
            "https://www.linkedin.com/jobs/view/4123/",
            "--profile",
            str(prof),
            "--status",
            str(status),
            "--db",
            str(tmp_path / "none.db"),
        ]
    )
    assert rc == 0 and opened == ["https://www.linkedin.com/jobs/view/4123/"]
    assert read_status(status)["https://www.linkedin.com/jobs/view/4123"].status == "applied"


def test_cli_status_and_stats(tmp_path, capsys):
    from assist import cli

    status = tmp_path / "status.csv"
    cli.main(["status", "https://jobs.lever.co/x/1", "interview", "--file", str(status)])
    cli.main(["stats", "--file", str(status)])
    out = capsys.readouterr().out
    assert "interview" in out and "1 interviews" in out
