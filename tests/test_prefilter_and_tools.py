from radar.config import Config
from radar.models import Job
from radar.prefilter import has_fresher_signal, is_senior, location_ok, role_ok
from tools.discover_ats import slug_candidates, to_yaml


def _job(**kw):
    base = dict(source="t", source_job_id="1", company="c", title="Software Engineer", url="u")
    base.update(kw)
    return Job(**base)


def test_is_senior():
    assert is_senior("Senior Software Engineer")
    assert is_senior("SDE-2 Backend")
    assert is_senior("Engineering Manager")
    assert not is_senior("Software Engineer I")
    assert not is_senior("Associate Software Engineer")


def test_fresher_signal():
    assert has_fresher_signal(_job(title="Graduate Engineer Trainee"))
    assert has_fresher_signal(_job(description="Experience: 0-1 years"))
    assert has_fresher_signal(_job(description="Open to 2025 batch graduates"))
    assert not has_fresher_signal(_job(description="5+ years of Java"))


def test_location_ok():
    cfg = Config()
    assert location_ok(_job(cities=["bengaluru"]), cfg)
    assert not location_ok(_job(cities=["pune"]), cfg)
    assert location_ok(_job(remote=True, location_raw="Remote - India"), cfg)
    assert not location_ok(_job(remote=True, location_raw="Remote - US"), cfg)
    assert not location_ok(_job(remote=True, location_raw="Remote, EMEA"), cfg)
    assert location_ok(_job(remote=True, location_raw="Remote"), cfg)
    assert not location_ok(_job(remote=True, location_raw="Hybrid - San Francisco, CA"), cfg)
    assert location_ok(_job(remote=True, location_raw="Remote - India"), cfg)


def test_role_ok():
    cfg = Config()
    assert role_ok(_job(title="Python Developer"), cfg)
    assert role_ok(_job(title="Graduate Engineer Trainee"), cfg)
    assert role_ok(_job(title="Software Engineer, New Grad"), cfg)
    assert role_ok(_job(title="QA Automation Intern"), cfg)
    assert not role_ok(_job(title="Sales Executive"), cfg)
    assert not role_ok(_job(title="Trainee - Recruitment Coordinator"), cfg)
    assert not role_ok(_job(title="Customer Support Associate"), cfg)


def test_slug_candidates():
    c = slug_candidates("Urban Company Pvt Ltd")
    assert c[:3] == ["urbancompany", "urban-company", "urban"]
    assert "urbancompanyindia" in c


def test_to_yaml():
    out = to_yaml({"Acme": [("lever", "acme", 12)], "Nobody": []})
    assert '  lever:\n    - {slug: acme, name: "Acme"}  # 12 open jobs' in out
    assert "#   Nobody" in out


def test_to_yaml_round_trips_into_config():
    import yaml

    from radar.config import AtsCompanies

    out = to_yaml({"Acme": [("lever", "acme", 12), ("ashby", "acme-hq", 3)], "Nobody": []})
    boards = AtsCompanies.model_validate(yaml.safe_load(out)["companies"])
    assert boards.lever[0].slug == "acme" and boards.lever[0].name == "Acme"
    assert boards.ashby[0].slug == "acme-hq"
    assert boards.greenhouse == []


def test_ensure_boards_uses_cache(tmp_path):
    from tools.spike import ensure_boards

    (tmp_path / "discovered.yaml").write_text("companies:\n  workable:\n    - acmelabs  # Acme\n")
    cfg = ensure_boards(Config(), tmp_path, tmp_path / "unused.txt")
    assert cfg.companies.workable[0].slug == "acmelabs"
    configured = Config.model_validate({"companies": {"lever": ["x"]}})
    mine = ensure_boards(configured, tmp_path, tmp_path / "unused.txt")
    assert [b.slug for b in mine.companies.lever] == ["x"]  # your own list wins
