"""Is this an IT job? Decided from the title, and from the job text when the title cannot tell.

"Analyst", "Associate", "Engineer Trainee" are used for bank operations, factories and software
alike. The old check took every "analyst" and "engineer" as IT (Credit Risk Analyst, Process
Engineering trainee) and missed "Service Desk". Here a title is
  yes     names IT work (software, QA, data, support desk, cloud ...),
  no      names other work (payments, HR, mechanical ...) and no IT work,
  unsure  neither: the job text decides, and without a text it stays unsure.
tests/it_titles.py holds the labelled real titles.
"""

# ruff: noqa: E501  (word lists)
from __future__ import annotations

import functools
import re

_I = re.I

# Other work that wins even next to an IT word ("Technical Recruiter", "Data Entry Operator").
_NEVER = re.compile(
    r"\b(recruit\w*|talent (acquisition|partner)|(?<!pre)(?<!pre[ -])sales (?!force|engineer|ops)|sales$|"
    r"account (executive|manager)|business development|marketing|telecall\w*|tele ?sales|call cent(er|re)|"
    r"data entry|copy ?writ\w*|copy intern|content (writer|moderat\w*)|hr|human resources?|"
    r"teacher|faculty|tutor|lecturer|nurse|pharmac\w*|driver(?! (engineer|develop))|delivery (executive|boy|associate|partner)|"
    r"warehouse|cashier|store associate|housekeep\w*|chef|cook|kitchen|food|restaurant|barista|"
    r"caf[eé]|hotel|beautician|electrician|plumber|security (guard|officer)|janitor|"
    r"non[ -]?voice|voice process|bpo|bps|process (associate|executive)|retails?|brand|selling partner|customer (service|care) (associate|executive|representative)|"
    r"counsel|legal|paralegal|lawyer|medical (coder|coding|representative|officer))\b", _I)
_NEVER_BUT = re.compile(r"\bhr(is|ms| ?tech| (software|systems?|application))|\b(marketing|legal|sales) (cloud|tech|data|software|analytics)|"
                        r"salesforce|\bdevice driver|\bkernel driver", _I)

_IT = re.compile(
    r"\b(software|developer|programm(er|ing)|coder|coding|sde|sde-?\d|swe|sdet|mts|member of technical staff|"
    r"full[- ]?stack|front[- ]?end|back[- ]?end|web|mobile (app|dev|eng)\w*|android|ios|flutter|"
    r"dev ?(sec)?ops|sre|site reliability|cloud|platform engineer\w*|infrastructure|kubernetes|"
    r"qa|quality (assurance )?(analyst|automation)|test (automation|analyst|engineer\w*|lead)|software test\w*|"
    r"(technical|software) quality|tester|automation test\w*|(manual|automation|software) testing|test ?ing|"
    r"data (engineer\w*|analyst|analytics|scien\w*|architect|management|platform|governance|warehouse|"
    r"visuali[sz]ation|modell?er|quality|migration|and reporting|& reporting|operations)|big data|"
    r"business intelligence|bi (developer|analyst|engineer)|power bi|tableau|etl|sql|database|dba|"
    r"machine learning|ml|ai|a\.i\.|artificial intelligence|gen ?ai|nlp|computer vision|deep learning|llm|"
    r"cyber ?\w*|(information|network|cloud|application|it|product|data|endpoint) security|soc analyst|"
    r"security (analyst|engineer|operations|researcher|consultant)|penetration|ethical hack\w*|vapt|forensics|"
    r"network (engineer|admin\w*|support|operations|security|analyst|associate|trainee)|noc|ccna|"
    r"service ?desk|help ?desk|desktop (support|engineer)|(technical|tech|it|application|product|"
    r"production|l1|l2|system|systems|cloud|platform) support|support engineer|vc support|"
    r"systems? (admin\w*|engineer|analyst|associate|programmer)|(?-i:IT)|information technology|"
    r"applications? (engineer|developer|development|analyst|specialist|consultant|packag\w*)|app dev\w*|"
    r"technical (analyst|consultant|architect|trainee|associate|specialist|writer|program|lead|intern)|"
    r"tech (intern|trainee|associate|analyst|consultant)|technology (analyst|associate|trainee|intern|consultant|engineer|graduate)|"
    r"java|javascript|python|react|angular|node(\.?js)?|golang|php|ruby|c\+\+|kotlin|rust|scala|mainframe|"
    r"sap|abap|salesforce|servicenow|workday|oracle (apps|fusion|cloud|dba|erp)|dynamics 365|guidewire|pega|"
    r"rpa|ui ?path|blockchain|"
    r"embedded|firmware|vlsi|asic|fpga|rtl|soc (design|verification)|(design |physical )?verification engineer|"
    r"ux|ui|product (design\w*|engineer|manage\w*|analyst|owner)|business (systems?|technology) analyst|business analyst|"
    r"scrum master|documentation engineer|api|integrations? (engineer|developer|intern|analyst|specialist)|"
    r"implementation (engineer|specialist|consultant|analyst)|solutions? (engineer|architect|consultant|developer)|"
    r"computer|automation (engineer|developer|analyst|intern))\b|(?<!\w)\.net\b", _I)
# "systems engineer", "test engineer", "automation" in a trade of its own.
_OTHER_ENGINEERING = re.compile(
    r"\b(rf|mechanical|electrical|civil|chemical|structural|piping|hvac|automotive|aerospace|avionics|"
    r"instrumentation|industrial|manufacturing|production (?!support)|process engineer\w*|plant|tooling|cnc|"
    r"quality control|qc|maintenance|welding|metallurg\w*|mining|petroleum|geotech\w*|geolog\w*|"
    r"bim|autocad|cad|quantity survey\w*|highway|bridge|power (systems|electronics|plant)|"
    r"substation|transmission|thermal|hydraulic\w*|packaging|safety|environment\w*|air quality|"
    r"vehicle|powertrain|chassis|site engineer|field service|service engineer|service technician|technician)\b", _I)
_OTHER_OFFICE = re.compile(
    r"\b(credit|underwrit\w*|payments?|collections?|financ\w*|f ?& ?a|fund|treasury|cost|fx|forex|"
    r"money market|tax\w*|audit\w*|account(s|ing|ant|ants)?|payable|receivable|p2p|i2c|o2c|r2r|invoic\w*|billing|payroll|"
    r"compliance|kyc|aml|anti money|sanctions|fraud (?!data)|claims?|actuar\w*|insurance|mortgage|loan\w*|lending|"
    r"trade (support|finance|settle\w*)|settlements?|reconcil\w*|equity|equities|capital markets|investment|portfolio|"
    r"wealth|valuation|procure\w*|purchas\w*|sourcing|supply chain|logistics|inventory|shipping|"
    r"planning|forecast\w*|demand|merchandis\w*|category|pricing|sales|sales ops|"
    r"clinical|pharma\w*|biolog\w*|biotech\w*|laborator\w*|lab|drug|regulatory|patient|health ?care|"
    r"content|editor\w*|journalis\w*|video|graphic|photograph\w*|social media|seo|event|"
    r"hospitality|travel|admin(istrative)? (assistant|executive|officer)|office (assistant|admin\w*)|"
    r"receptionist|executive assistant|customer (success|support|experience|service)|"
    r"real estate|facilit\w*|corporate|policy|economist|psycholog\w*|design intern)\b", _I)

# What an IT job's text talks about, and what other work's text talks about.
_TEXT_IT = [re.compile(p, _I) for p in (
    r"\bsoftware\b", r"\b(programming|coding|write code|codebase|source code|debug\w*)\b",
    r"\b(java|python|javascript|typescript|c\+\+|c#|\.net|php|golang|node\.?js)\b",
    r"\b(html5?|css3?|react|angular|django|flask|spring boot)\b", r"\b(sql|mysql|postgres\w*|oracle db|mongodb|databases?)\b",
    r"\b(rest(ful)?|apis?|micro ?services?|web services)\b", r"\b(aws|azure|gcp|cloud (computing|platform|infra\w*|services))\b",
    r"\b(git|github|jenkins|ci/cd|docker|kubernetes|devops)\b", r"\b(linux|unix|windows server|shell script\w*|active directory)\b",
    r"\b(sdlc|agile|scrum|test cases?|test automation|selenium|bug (fix|track)\w*)\b",
    r"\b(data structures?|algorithms?|object[- ]oriented|oops?)\b", r"\b(web|mobile) (applications?|apps?|development)\b",
    r"\b(tcp/ip|dns|vpn|firewalls?|routers?|lan|network (devices|troubleshoot\w*))\b",
    r"\b(ticketing|service ?now|itil|incident management|service desk|help ?desk)\b",
    r"\b(machine learning|data (pipelines?|warehous\w*|engineering|science)|etl|power bi|tableau)\b",
    r"\b(computer science|information technology|mca|bca)\b")]
_TEXT_OTHER = [re.compile(p, _I) for p in (
    r"\b(mechanical|electrical|civil|chemical|automobile|production) (engineering|engineer|branch)\b",
    r"\b(manufacturing|shop ?floor|assembly line|machining|cnc|plant operations|factory)\b",
    r"\b(autocad|solidworks|catia|creo|ansys|hvac|plc|scada)\b",
    r"\b(b\.?com|m\.?com|chartered accountant|cpa|acca|finance or accounting|accounting degree)\b",
    r"\b(accounts (payable|receivable)|general ledger|journal entries|month[- ]end|invoices?|reconciliations?)\b",
    r"\b(kyc|aml|sanctions|credit risk|underwriting|claims processing|trade settlement|nav)\b",
    r"\b(inbound|outbound) calls\b", r"\b(rotational voice|voice process|bpo|customer calls)\b",
    r"\b(recruitment|sourcing candidates|onboarding of employees|payroll)\b",
    r"\b(sales targets?|lead generation|cold call\w*|campaigns?)\b",
    r"\b(clinical|patients?|pharmacovigilance|gmp|life sciences degree)\b",
    r"\b(procurement|purchase orders?|vendors? management|inventory|logistics|freight)\b")]


@functools.lru_cache(maxsize=20000)
def by_title(title: str) -> str:
    """yes | no | unsure"""
    t = re.sub(r"[\u2010-\u2015_/|]", " - ", title or "")
    if _NEVER.search(t) and not _NEVER_BUT.search(t):
        return "no"
    if _OTHER_ENGINEERING.search(t):
        # "Automotive Software Engineer" is IT, "RF Systems Engineer" is not
        return "yes" if _IT_STRONG.search(t) else "no"
    if _IT.search(t):
        return "yes"
    return "no" if _OTHER_OFFICE.search(t) else "unsure"


_IT_STRONG = re.compile(r"\b(software|developer|programmer|embedded|firmware|full[- ]?stack|web|cloud|data (engineer|analyst|scien\w*)|"
                        r"machine learning|ml|ai|(?-i:IT)|java|python|cyber ?\w*|sap|salesforce|plc software|"
                        r"it support|(technical|desktop|application|it) support|service ?desk|network engineer)\b", _I)


@functools.lru_cache(maxsize=20000)
def by_text(text: str) -> str:
    """yes | no | unsure, from how many different IT and other subjects the text names."""
    if len((text or "").strip()) < 300:
        return "unsure"
    it = sum(bool(p.search(text)) for p in _TEXT_IT)
    other = sum(bool(p.search(text)) for p in _TEXT_OTHER)
    if it >= 3 and it > other:
        return "yes"
    if other >= 2 and other >= it or it == 0:
        return "no"
    return "unsure"


def verdict(title: str, text: str = "") -> str:
    v = by_title(title)
    return by_text(text) if v == "unsure" else v
