"""Clean, useful application data (v6.28).

Job pages are messy: titles carry the site name or a cookie banner, companies come out as
"career5" (a SuccessFactors server), locations as "Location: IndiaBENGALURU, KARNATAKA, India".
This module turns what the extension (or you) saved into tidy fields, and finds skills:
what the job asks for, what your resume and your form answers show, and what is missing.
"""

from __future__ import annotations

import contextlib
import json
import re
import zipfile
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from radar.me import KNOWN_SKILLS

# ---------------------------------------------------------------- skills

# More skills than the profile list, so fresher JDs (testing, data, ML, CS basics) are covered.
EXTRA_SKILLS = [
    "machine learning", "deep learning", "nlp", "computer vision", "generative ai", "llm",
    "prompt engineering", "hugging face", "matplotlib", "seaborn", "statistics",
    "data analysis", "data visualization", "data structures", "algorithms", "oops", "dbms",
    "operating systems", "computer networks", "rest api", "microservices", "graphql", "jquery",
    "redux", "html5", "css3", "sass", "webpack", "hadoop", "spark", "pyspark", "snowflake",
    "databricks", "etl", "nosql", "dynamodb", "cassandra", "power automate", "sap", "salesforce",
    "servicenow", "manual testing", "automation testing", "api testing", "junit", "testng",
    "pytest", "cypress", "appium", "jmeter", "agile", "scrum", "ci/cd", "terraform", "ansible",
    "networking", "tcp/ip", "unix", "shell scripting", "powershell", "android", "ios",
    "react native", "unity", "embedded c", "matlab", "solidity", "blockchain", "cybersecurity",
    "ethical hacking", "sql queries", "mern", "mean", "maven", "gradle", "hibernate", "jsp",
    "servlets", "spring mvc", "laravel", "wordpress", "ui/ux", "photoshop", "canva",
    "google analytics", "seo", "communication", "problem solving",
]
# Other ways the same skill is written -> the one name it is stored under.
ALIASES = {
    "js": "javascript", "es6": "javascript", "ts": "typescript", "reactjs": "react",
    "react.js": "react", "react js": "react", "nodejs": "node.js", "node js": "node.js",
    "node": "node.js", "expressjs": "express", "express.js": "express", "vuejs": "vue",
    "vue.js": "vue", "angularjs": "angular", "nextjs": "next.js", "golang": "go",
    "postgres": "postgresql", "mongo": "mongodb", "k8s": "kubernetes", "ml": "machine learning",
    "dl": "deep learning", "ai/ml": "machine learning", "natural language processing": "nlp",
    "gen ai": "generative ai", "genai": "generative ai", "large language models": "llm",
    "llms": "llm", "oop": "oops", "object oriented programming": "oops",
    "object-oriented programming": "oops", "dsa": "data structures",
    "data structures and algorithms": "data structures", "restful": "rest api",
    "rest apis": "rest api", "restful apis": "rest api", "rest": "rest api",
    "ms excel": "excel", "microsoft excel": "excel", "advanced excel": "excel",
    "powerbi": "power bi", "sklearn": "scikit-learn", "scikit learn": "scikit-learn",
    "springboot": "spring boot", "c sharp": "c#", "cpp": "c++", "dot net": ".net",
    "asp.net": ".net", "dotnet": ".net", "google cloud platform": "gcp",
    "amazon web services": "aws",
    "microsoft azure": "azure", "github actions": "ci/cd", "continuous integration": "ci/cd",
    "selenium webdriver": "selenium", "shell": "shell scripting", "bash scripting": "bash",
    "html/css": "html", "ux": "ui/ux", "ui design": "ui/ux", "tensorflow2": "tensorflow",
    "mssql": "sql server", "ms sql": "sql server", "t-sql": "sql server", "pl/sql": "oracle",
    "problem-solving": "problem solving", "communication skills": "communication",
    "verbal communication": "communication", "written communication": "communication",
}
LABEL = {
    "python": "Python", "java": "Java", "javascript": "JavaScript", "typescript": "TypeScript",
    "c": "C", "c++": "C++", "c#": "C#", "go": "Go", "kotlin": "Kotlin", "php": "PHP",
    "ruby": "Ruby", "r": "R", "sql": "SQL", "html": "HTML", "css": "CSS", "bash": "Bash",
    "dart": "Dart", "swift": "Swift", "scala": "Scala", "django": "Django", "flask": "Flask",
    "fastapi": "FastAPI", "spring": "Spring", "spring boot": "Spring Boot", "react": "React",
    "angular": "Angular", "vue": "Vue", "next.js": "Next.js", "node.js": "Node.js",
    "express": "Express", "flutter": "Flutter", "pandas": "pandas", "numpy": "NumPy",
    "scikit-learn": "scikit-learn", "tensorflow": "TensorFlow", "pytorch": "PyTorch",
    "keras": "Keras", "opencv": "OpenCV", "bootstrap": "Bootstrap", "tailwind": "Tailwind",
    ".net": ".NET", "langchain": "LangChain", "streamlit": "Streamlit", "selenium": "Selenium",
    "playwright": "Playwright", "mysql": "MySQL", "postgresql": "PostgreSQL",
    "mongodb": "MongoDB", "sqlite": "SQLite", "redis": "Redis", "oracle": "Oracle",
    "sql server": "SQL Server", "firebase": "Firebase", "elasticsearch": "Elasticsearch",
    "git": "Git", "github": "GitHub", "docker": "Docker", "kubernetes": "Kubernetes",
    "linux": "Linux", "jenkins": "Jenkins", "jira": "Jira", "postman": "Postman",
    "power bi": "Power BI", "tableau": "Tableau", "excel": "Excel", "figma": "Figma",
    "vs code": "VS Code", "airflow": "Airflow", "kafka": "Kafka", "aws": "AWS",
    "azure": "Azure", "gcp": "GCP", "google cloud": "Google Cloud", "nlp": "NLP", "llm": "LLMs",
    "oops": "OOP", "dbms": "DBMS", "rest api": "REST APIs", "graphql": "GraphQL",
    "html5": "HTML5", "css3": "CSS3", "etl": "ETL", "nosql": "NoSQL", "dynamodb": "DynamoDB",
    "sap": "SAP", "ci/cd": "CI/CD", "tcp/ip": "TCP/IP", "ios": "iOS", "matlab": "MATLAB",
    "mern": "MERN", "mean": "MEAN", "jsp": "JSP", "ui/ux": "UI/UX", "seo": "SEO",
    "pyspark": "PySpark", "jquery": "jQuery", "junit": "JUnit", "testng": "TestNG",
    "jmeter": "JMeter", "servicenow": "ServiceNow", "powershell": "PowerShell",
}

_ORDER: list[str] = []
for _words in KNOWN_SKILLS.values():
    for _w in _words:
        _w = ALIASES.get(_w, _w)
        if _w not in _ORDER:
            _ORDER.append(_w)
for _w in EXTRA_SKILLS:
    if _w not in _ORDER:
        _ORDER.append(_w)
_FORMS: dict[str, list[str]] = {k: [k] for k in _ORDER}
for _a, _k in ALIASES.items():
    _FORMS.setdefault(_k, [_k]).append(_a)
_SHORT = {"c", "r", "go", "ts", "js", "ml", "dl", "rest", "node", "shell", "ux"}


def label(skill: str) -> str:
    s = canonical(skill)
    return LABEL.get(s) or (s[:1].upper() + s[1:] if s else s)


def canonical(skill: str) -> str:
    s = re.sub(r"\s+", " ", str(skill or "").strip().lower())
    return ALIASES.get(s, s)


def find_skills(text: str) -> list[str]:
    """Skills named in any text (JD, resume, form answers), each once, in a stable order."""
    low = f" {(text or '').lower()} "
    out: list[str] = []
    for key in _ORDER:
        for w in _FORMS[key]:
            if w in _SHORT:
                # one-letter / very short names only as a list item ("C, C++ and R")
                pat = rf"(?<![\w+#.\-/]){re.escape(w)}(?=\s*(?:[,/;|)]|and\b|or\b|\.(?:\s|$)|$))"
            else:
                pat = r"(?<![\w+#.\-])" + re.escape(w) + r"(?![\w+#]|\.\w)"
            if re.search(pat, low):
                out.append(key)
                break
    return out


def compare(required: list[str], mine: list[str]) -> tuple[list[str], list[str]]:
    """(matched, missing) between what the job needs and what you have."""
    have = {canonical(s) for s in mine}
    need = [canonical(s) for s in required]
    return [s for s in need if s in have], [s for s in need if s not in have]


# ---------------------------------------------------------------- resume text


def file_text(path: Path, max_pages: int = 6) -> str:
    """Plain text of a PDF or DOCX resume ('' when it cannot be read)."""
    ext = path.suffix.lower()
    with contextlib.suppress(Exception):
        if ext == ".pdf":
            from pypdf import PdfReader

            reader = PdfReader(str(path))
            return "\n".join((pg.extract_text() or "") for pg in reader.pages[:max_pages])
        if ext == ".docx":
            with zipfile.ZipFile(path) as z:
                xml = z.read("word/document.xml").decode("utf-8", "ignore")
            return re.sub(r"<[^>]+>", " ", xml.replace("</w:p>", "\n"))
    return ""


def resume_skills(path: Path, cache_dir: Path | None = None) -> list[str]:
    """Skills in a resume file, cached by file size and time so PDFs are read once."""
    if not path.exists():
        return []
    st = path.stat()
    stamp = f"{st.st_size}:{int(st.st_mtime)}"
    cache = (cache_dir or path.parent) / "skills-cache.json"
    data: dict[str, dict[str, object]] = {}
    with contextlib.suppress(Exception):
        data = json.loads(cache.read_text(encoding="utf-8"))
    hit = data.get(path.name)
    if hit and hit.get("stamp") == stamp:
        return list(hit.get("skills") or [])  # type: ignore[arg-type]
    skills = find_skills(file_text(path))
    data[path.name] = {"stamp": stamp, "skills": skills}
    with contextlib.suppress(Exception):
        cache.write_text(json.dumps(data), encoding="utf-8")
    return skills


# ---------------------------------------------------------------- titles, companies, places

_JUNK_TITLE = re.compile(
    r"cookie|consent|privacy (policy|settings)|we use|javascript|enable js|sign ?in|log ?in|"
    r"page not found|\b404\b|access denied|just a moment|loading|untitled|^home$|^careers?$|"
    r"^jobs?$|^job (details|description|search)$|^apply( now)?$|^search results?",
    re.I)
_SITE_NAMES = (r"linkedin|indeed(?:\.com)?|naukri(?:\.com)?|glassdoor|foundit|monster(?:india)?|"
               r"internshala|instahyre|wellfound|apna|shine|timesjobs|hirist|iimjobs|cutshort|"
               r"workday|successfactors|greenhouse|lever|smartrecruiters|icims|taleo")
_PREFIX = re.compile(r"^(career opportunities|job opportunities|current openings|job application"
                     r" for|job details|job description|apply for|apply to|job|vacancy|opening)"
                     r"\s*[:\-–|]\s*", re.I)
_HOST_JUNK = re.compile(r"^(www\d*|careers?\d*|jobs?\d*|apply|join|hiring|talent|recruit\w*|"
                        r"hr|portal\w*|wd\d+|ats|en|in|us|eu|app|global|external)$", re.I)
_ATS_HOSTS = re.compile(r"successfactors|myworkdayjobs|myworkdaysite|taleo|icims|oraclecloud|"
                        r"greenhouse|lever\.co|ashbyhq|smartrecruiters|workable|darwinbox|keka|"
                        r"zohorecruit|freshteam|jobvite|brassring|ultipro|bamboohr|recruitee|"
                        r"phenompeople|eightfold")
_CITY_FIX = {"bangalore": "Bengaluru", "bengaluru": "Bengaluru", "mysore": "Mysuru",
             "mangalore": "Mangaluru", "gurgaon": "Gurugram", "bombay": "Mumbai",
             "madras": "Chennai", "calcutta": "Kolkata", "hubli": "Hubballi"}


def _looks_url(s: str) -> bool:
    return bool(re.match(r"^\s*(https?://|www\.)\S+$", s or "")) or (
        len(s or "") > 40 and " " not in (s or "").strip())


def is_junk(value: str) -> bool:
    """A saved title/company that is really a link, cookie text or a server name."""
    v = str(value or "").strip()
    return bool(v) and bool(_looks_url(v) or _JUNK_TITLE.search(v) or re.match(r"^[a-z]+\d+$", v))


def _nice_case(s: str) -> str:
    """'BENGALURU' -> 'Bengaluru', 'stryker' -> 'Stryker'; keeps 'IBM', 'iOS', 'TCS'."""
    words = []
    for w in s.split(" "):
        if (w.isupper() and len(w) > 4) or (w.islower() and len(w) > 3 and w.isalpha()):
            w = w.capitalize()
        words.append(w)
    return " ".join(words)


def company_from_url(url: str) -> str:
    """Company name from the job link when the page did not say it."""
    try:
        p = urlsplit(url)
    except ValueError:
        return ""
    host = p.netloc.lower().split(":")[0]
    q = parse_qs(p.query)
    for k in ("company", "companyName", "org", "client"):
        if q.get(k) and q[k][0].strip():
            name = re.sub(r"(?<=[a-z])(P\d*|T\d+|prod|test|dev|uat)$", "", q[k][0].strip())
            return _nice_case(re.sub(r"[-_]+", " ", name))
    parts = [x for x in host.split(".") if x]
    if _ATS_HOSTS.search(host):
        path = [x for x in p.path.split("/") if x]
        if (re.search(r"greenhouse|lever\.co|ashbyhq|smartrecruiters|workable", host) and path
                and not re.match(r"(?i)^(embed|jobs?|j|o|en(-\w+)?|v\d|careers?)$", path[0])):
            return _nice_case(unquote(path[0]).replace("-", " ").replace("_", " "))
        sub = next((x for x in parts if not _HOST_JUNK.match(x)), "")
        if sub and not _ATS_HOSTS.search(sub) and not re.match(r"^[a-z]*\d+$", sub):
            return _nice_case(sub)
        return ""
    core = [x for x in parts[:-1] if not _HOST_JUNK.match(x) and x not in ("co", "com", "ac")]
    return _nice_case(core[-1]) if core else ""


def clean_company(company: str, url: str = "") -> str:
    c = re.sub(r"\s+", " ", str(company or "")).strip(" -|·,")
    c = re.sub(r"(?i)\s*(careers?|jobs?|job portal|hiring)$", "", c).strip()
    bad = (not c or _looks_url(c) or _HOST_JUNK.match(c) or re.match(r"^[a-z]*\d+$", c, re.I)
           or re.fullmatch(_SITE_NAMES, c, re.I) or _JUNK_TITLE.search(c))
    if bad:
        c = company_from_url(url) or ("" if bad and (not c or _looks_url(c)) else c)
        if c and (re.match(r"^[a-z]*\d+$", c, re.I) or _HOST_JUNK.match(c)):
            c = ""
    return _nice_case(c)[:120]


def clean_title(title: str, company: str = "", url: str = "") -> str:
    t = re.sub(r"\s+", " ", str(title or "")).strip()
    if not t or _looks_url(t) or _JUNK_TITLE.search(t):
        t = ""
    t = re.sub(r"\s*(\.\.\.|…)\s*$", "", t)
    t = _PREFIX.sub("", t)
    t = re.sub(rf"\s*[|\-–—·:@]\s*({_SITE_NAMES})\b.*$", "", t, flags=re.I)
    if company:
        esc = re.escape(company.strip())
        t = re.sub(rf"\s*(\bat\b|@|[|\-–—·,])\s*{esc}\b.*$", "", t, flags=re.I)
        t = re.sub(rf"^{esc}\s*[|\-–—:]\s*", "", t, flags=re.I)
    t = re.sub(r"\s*[|\-–—]\s*(careers?|jobs?|job portal)\s*$", "", t, flags=re.I)
    t = re.sub(r"\s*\((?:job\s*id|req(?:uisition)?\s*id|id)?\s*[:#]?\s*[A-Z]{0,4}[-_]?\d{3,}\)\s*$",
               "", t, flags=re.I)
    t = re.sub(r"\s*(job\s*id|req(?:uisition)?\s*id)\s*[:#]?\s*\S+\s*$", "", t, flags=re.I)
    t = t.strip(" -|·:,")
    if not t and url:  # last resort: words in the link (…/jobs/123-software-engineer-trainee)
        path = unquote(urlsplit(url).path)
        m = re.findall(r"[A-Za-z]+(?:[-_][A-Za-z]+){1,8}", path)
        words = max(m, key=len) if m else ""
        if words and not re.match(r"(?i)^(job|career|apply|portal)", words):
            t = words.replace("-", " ").replace("_", " ").title()
    return t[:200]


def clean_location(loc: str) -> str:
    s = re.sub(r"\s+", " ", str(loc or "")).strip()
    s = re.sub(r"(?i)^(job\s+)?(locations?|work location|based in|place)\s*[:\-]?\s*", "", s)
    s = re.sub(r"([a-z])([A-Z]{2,})", r"\1, \2", s)  # "IndiaBENGALURU" -> "India, BENGALURU"
    s = re.sub(r"(?i)\b(more|\+\s*\d+\s*more|show more)\b.*$", "", s)
    parts: list[str] = []
    seen: set[str] = set()
    for raw in re.split(r"\s*(?:[,|/;•·]|\s-\s)\s*", s):
        p = raw.strip(" .")
        if not p or len(p) > 60:
            continue
        p = _CITY_FIX.get(p.lower(), _nice_case(p))
        k = p.lower()
        if k in ("ind", "in"):
            p, k = "India", "india"
        if k not in seen:
            seen.add(k)
            parts.append(p)
    # country last: "India, Bengaluru, Karnataka" -> "Bengaluru, Karnataka, India"
    if len(parts) > 1 and parts[0].lower() == "india":
        parts = parts[1:] + parts[:1]
    return ", ".join(parts)[:200]


def tidy(d: dict[str, object], url: str = "") -> dict[str, object]:
    """Clean one application's fields in place-safe way (returns a new dict)."""
    out = dict(d)
    if "company" in out or url:
        out["company"] = clean_company(str(out.get("company") or ""), url)
    if "title" in out:
        out["title"] = clean_title(str(out.get("title") or ""), str(out.get("company") or ""), url)
    if out.get("location"):
        out["location"] = clean_location(str(out["location"]))
    for k in ("salary", "experience", "work_mode", "source"):
        if out.get(k):
            out[k] = re.sub(r"\s+", " ", str(out[k])).strip()[:120]
    return out
