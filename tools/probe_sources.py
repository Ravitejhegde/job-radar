"""Probe candidate official career-site APIs (Workday, Eightfold, Oracle HCM, Amazon) and print
what each returns, so adapters are built from real responses. Run in GitHub Actions:
the dev container cannot reach these hosts.

    uv run python -m tools.probe_sources --out out/probe
"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

import httpx

UA = "job-radar/0.1 (personal job alert; low volume)"

WORKDAY = [
    # (label, host, tenant, site)
    ("NVIDIA", "nvidia.wd5", "nvidia", "NVIDIAExternalCareerSite"),
    ("Salesforce", "salesforce.wd12", "salesforce", "External_Career_Site"),
    ("Adobe", "adobe.wd5", "adobe", "external_experienced"),
    ("Adobe university", "adobe.wd5", "adobe", "external_university"),
    ("Walmart", "walmart.wd5", "walmart", "WalmartExternal"),
    ("Intel", "intel.wd1", "intel", "External"),
    ("PayPal", "paypal.wd1", "paypal", "jobs"),
    ("Mastercard", "mastercard.wd1", "mastercard", "CorporateCareers"),
    ("Target", "target.wd5", "target", "targetcareers"),
    ("Dell", "dell.wd1", "dell", "External"),
    ("HP", "hp.wd5", "hp", "ExternalCareerSite"),
    ("Accenture", "accenture.wd103", "accenture", "AccentureCareers"),
    ("Autodesk", "autodesk.wd1", "autodesk", "Ext"),
    ("Workday", "workday.wd5", "workday", "Workday"),
    ("Broadcom", "broadcom.wd1", "broadcom", "External_Career"),
    ("Analog Devices", "analogdevices.wd1", "analogdevices", "External"),
    ("Thomson Reuters", "thomsonreuters.wd5", "thomsonreuters", "External_Career_Site"),
    ("Micron", "micron.wd1", "micron", "External"),
    ("KLA", "kla.wd1", "kla", "Search"),
    ("Philips", "philips.wd3", "philips", "jobs-and-careers"),
    ("Fidelity", "fmr.wd1", "fmr", "FidelityCareers"),
    ("Wells Fargo", "wf.wd1", "wf", "WellsFargoJobs"),
    ("Morgan Stanley", "ms.wd5", "ms", "External"),
    ("Sprinklr", "sprinklr.wd1", "sprinklr", "careers"),
    ("Cisco", "cisco.wd5", "cisco", "Cisco_Careers"),
    ("Juniper", "juniper.wd1", "juniper", "JuniperCareers"),
    ("Synopsys", "synopsys.wd1", "synopsys", "careers"),
    ("Cadence", "cadence.wd1", "cadence", "External_Careers"),
    ("Nutanix", "nutanix.wd1", "nutanix", "Nutanix_Careers"),
    ("Western Digital", "wdc.wd1", "wdc", "WD_External"),
    ("Siemens Healthineers", "healthineers.wd3", "healthineers", "careers"),
    ("Capgemini", "capgemini.wd3", "capgemini", "External"),
]

EIGHTFOLD = [
    # (label, host, domain)
    ("Microsoft", "apply.careers.microsoft.com", "microsoft.com"),
    ("Qualcomm", "careers.qualcomm.com", "qualcomm.com"),
    ("American Express", "aexp.eightfold.ai", "aexp.com"),
    ("Nutanix", "nutanix.eightfold.ai", "nutanix.com"),
]

ORACLE = [
    # (label, host, siteNumber)
    ("Oracle", "eeho.fa.us2.oraclecloud.com", "CX_45001"),
    ("JPMorgan Chase", "jpmc.fa.oraclecloud.com", "CX_1001"),
    ("Texas Instruments", "edbz.fa.us2.oraclecloud.com", "CX"),
]

CITY = "Bengaluru"


def short(obj, n=1500) -> str:
    s = json.dumps(obj, default=str)[:n]
    return s


async def probe_workday(c: httpx.AsyncClient, label, host, tenant, site, out: Path):
    url = f"https://{host}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs"
    body = {"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": ""}
    try:
        r = await c.post(url, json=body, headers={"Accept-Language": "en-US"})
    except Exception as exc:  # noqa: BLE001
        return f"workday {label}: ERROR {exc.__class__.__name__}"
    if r.status_code != 200:
        return f"workday {label}: HTTP {r.status_code}"
    d = r.json()
    facets = d.get("facets") or []
    fsum = []
    for f in facets:
        vals = f.get("values") or []
        # nested facets (Workday groups) have values with their own values
        flat = []
        for v in vals:
            if "values" in v:
                flat.extend(v["values"])
            else:
                flat.append(v)
        hits = [
            f"{v.get('descriptor')}={v.get('id')}({v.get('count')})"
            for v in flat
            if any(k in str(v.get("descriptor", "")).lower()
                   for k in ("bengal", "bangal", "hyderab", "india"))
        ]
        fsum.append(f"{f.get('facetParameter')}[{len(flat)}] {hits[:6]}")
    (out / f"workday_{tenant}_{site}.json").write_text(json.dumps(d, indent=1)[:200000])
    line = f"workday {label}: OK total={d.get('total')} facets: " + " | ".join(fsum)
    posts = d.get("jobPostings") or []
    if posts:
        line += f"\n    first={short(posts[0], 400)}"
        # detail
        try:
            dr = await c.get(
                f"https://{host}.myworkdayjobs.com/wday/cxs/{tenant}/{site}{posts[0]['externalPath']}"
            )
            dd = dr.json()
            (out / f"workday_{tenant}_detail.json").write_text(json.dumps(dd, indent=1)[:50000])
            line += f"\n    detail keys={list((dd.get('jobPostingInfo') or dd).keys())}"
        except Exception as exc:  # noqa: BLE001
            line += f"\n    detail ERROR {exc}"
    return line


async def probe_eightfold(c, label, host, domain, out: Path):
    lines = []
    for path, params in [
        ("/api/apply/v2/jobs", {"domain": domain, "start": 0, "num": 10, "location": CITY,
                                "sort_by": "timestamp"}),
        ("/api/pcsx/search", {"domain": domain, "query": "", "location": CITY, "start": 0,
                              "sort_by": "timestamp"}),
    ]:
        try:
            r = await c.get(f"https://{host}{path}", params=params)
        except Exception as exc:  # noqa: BLE001
            lines.append(f"eightfold {label} {path}: ERROR {exc.__class__.__name__}")
            continue
        ok = r.status_code == 200 and r.headers.get("content-type", "").startswith(
            "application/json")
        if not ok:
            lines.append(f"eightfold {label} {path}: HTTP {r.status_code} "
                         f"{r.headers.get('content-type')}")
            continue
        d = r.json()
        name = path.strip("/").replace("/", "_")
        (out / f"eightfold_{domain}_{name}.json").write_text(json.dumps(d, indent=1)[:200000])
        inner = d.get("data") if isinstance(d.get("data"), dict) else d
        lines.append(f"eightfold {label} {path}: OK keys={list(d.keys())} "
                     f"inner={list(inner.keys())[:20]} count={inner.get('count')}")
        pos = inner.get("positions") or []
        if pos:
            lines.append(f"    first={short(pos[0], 600)}")
    return "\n".join(lines)


async def probe_oracle(c, label, host, site, out: Path):
    finder = (f"findReqs;siteNumber={site},facetsList=LOCATIONS,limit=25,offset=0,"
              f"sortBy=POSTING_DATES_DESC,keyword=\"\",location=India")
    url = f"https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions"
    try:
        r = await c.get(url, params={"onlyData": "true",
                                     "expand": "requisitionList.secondaryLocations",
                                     "finder": finder})
    except Exception as exc:  # noqa: BLE001
        return f"oracle {label}: ERROR {exc.__class__.__name__}"
    if r.status_code != 200:
        return f"oracle {label}: HTTP {r.status_code} {r.text[:200]}"
    d = r.json()
    (out / f"oracle_{site}.json").write_text(json.dumps(d, indent=1)[:200000])
    item = (d.get("items") or [{}])[0]
    reqs = item.get("requisitionList") or []
    return (f"oracle {label}: OK total={item.get('TotalJobsCount')} n={len(reqs)} "
            f"keys={list(item.keys())}\n    first={short(reqs[0] if reqs else {}, 600)}")


async def probe_amazon(c, out: Path):
    lines = []
    variants = {
        "country": {"country": "IND", "city": CITY},
        "normalized": {"normalized_country_code[]": "IND", "normalized_city_name[]": CITY},
        "loc_query": {"loc_query": "Bengaluru, Karnataka, India"},
    }
    for name, extra in variants.items():
        params = {"base_query": "", "offset": 0, "result_limit": 20, "sort": "recent", **extra}
        try:
            r = await c.get("https://www.amazon.jobs/en/search.json", params=params)
        except Exception as exc:  # noqa: BLE001
            lines.append(f"amazon {name}: ERROR {exc.__class__.__name__}")
            continue
        if r.status_code != 200:
            lines.append(f"amazon {name}: HTTP {r.status_code}")
            continue
        d = r.json()
        (out / f"amazon_{name}.json").write_text(json.dumps(d, indent=1)[:200000])
        jobs = d.get("jobs") or []
        cities = sorted({j.get("city") for j in jobs})[:10]
        lines.append(f"amazon {name}: OK hits={d.get('hits')} n={len(jobs)} cities={cities}")
        if jobs and name == "country":
            lines.append(f"    keys={list(jobs[0].keys())}")
            lines.append(f"    first={short({k: jobs[0][k] for k in list(jobs[0])[:18]}, 700)}")
    return "\n".join(lines)


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out/probe")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    async with httpx.AsyncClient(
        timeout=25, follow_redirects=True,
        headers={"User-Agent": UA, "Accept": "application/json"},
    ) as c:
        tasks = [probe_workday(c, *w, out) for w in WORKDAY]
        tasks += [probe_eightfold(c, *e, out) for e in EIGHTFOLD]
        tasks += [probe_oracle(c, *o, out) for o in ORACLE]
        tasks += [probe_amazon(c, out)]
        sem = asyncio.Semaphore(6)

        async def run(t):
            async with sem:
                return await t

        for line in await asyncio.gather(*(run(t) for t in tasks)):
            print(line, flush=True)


if __name__ == "__main__":
    asyncio.run(main())
