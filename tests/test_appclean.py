"""v6.28: saved applications hold clean, useful data (cases from Ravitej's screenshot)."""

from radar import appclean as C
from radar import applications as A

SF = "https://career5.successfactors.eu/portalcareer?_s.crb=Ss03hPi7ttoKg7sDEopyW%252fMGy6yifmQkv"


def test_titles():
    assert C.clean_title(SF, "", SF) == ""
    assert C.clean_title("Career Opportunities: Applications Analyst I (37847)") == \
        "Applications Analyst I"
    assert C.clean_title("We use cookies to measure and improve your experience") == ""
    assert C.clean_title("AI/ML Trainee...") == "AI/ML Trainee"
    assert C.clean_title("Full Stack Software Developer - Apna", "Apna") == \
        "Full Stack Software Developer"
    assert C.clean_title("Software Engineer | LinkedIn") == "Software Engineer"
    assert C.clean_title("Python Developer at Acme Labs", "Acme Labs") == "Python Developer"
    assert C.clean_title("", "", "https://jobs.example.com/123-graduate-software-engineer") == \
        "Graduate Software Engineer"


def test_companies():
    assert C.clean_company("career5", SF) == ""
    assert C.clean_company("career5", SF + "&company=yashtechnoP") == "Yashtechno"
    assert C.clean_company("stryker") == "Stryker"
    assert C.clean_company("IBM") == "IBM"
    assert C.clean_company("", "https://boards.greenhouse.io/razorpay/jobs/1") == "Razorpay"
    assert C.clean_company("", "https://careers.infosys.com/jobs/1") == "Infosys"


def test_locations():
    assert C.clean_location("Location: IndiaBENGALURU, KARNATAKA, India") == \
        "Bengaluru, Karnataka, India"
    assert C.clean_location("Bangalore / Hyderabad") == "Bengaluru, Hyderabad"
    assert C.clean_location("Job Location: Mysore, Karnataka") == "Mysuru, Karnataka"


def test_skills_same_meaning():
    jd = "Strong in ReactJS, Node JS, REST APIs, OOPs and DSA. Knowledge of C, C++ and Java."
    got = C.find_skills(jd)
    for s in ["react", "node.js", "rest api", "oops", "data structures", "c", "c++", "java"]:
        assert s in got, s
    assert "c" not in C.find_skills("Good communication and C-suite exposure")
    assert C.label("node.js") == "Node.js" and C.label("rest api") == "REST APIs"
    matched, missing = C.compare(["python", "sql", "docker"], ["Python", "SQL"])
    assert matched == ["python", "sql"] and missing == ["docker"]


def test_repair_old_rows(tmp_path):
    con = A.connect(tmp_path / "apps.db")
    A.record(con, SF, "applied", title=SF, company="career5", location="Location: India")
    row = A.record(con, "https://careers.acme.com/j/9", "applied", title="AI/ML Trainee...",
                   company="acme", jd="Python, SQL, Docker and machine learning basics.")
    con.execute("INSERT INTO answers (app_id, at, question, answer) VALUES (?, '', ?, ?)",
                (row["id"], "Your skills", "Python, Pandas, SQL"))
    con.commit()
    assert A.repair(con, ["python"], lambda name: []) == 2
    rows = {r["url"]: r for r in A.listing(con)}
    sf = rows[SF]
    assert sf["title"] == "" and sf["company"] == "" and sf["location"] == "India"
    acme = rows["https://careers.acme.com/j/9"]
    assert acme["title"] == "AI/ML Trainee" and acme["company"] == "Acme"
    assert acme["skills_required"] == ["python", "sql", "docker", "machine learning"]
    assert acme["skills_form"] == ["python", "sql", "pandas"]
    assert acme["skills_have"] == ["python", "sql"]
    assert acme["skills_missing"] == ["docker", "machine learning"]
    assert acme["match_pct"] == 50 and acme["skill_labels"]["sql"] == "SQL"
    assert A.repair(con, ["python"], lambda name: []) == 0  # nothing left to fix
