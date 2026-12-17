"""Find which ATS (if any) each company uses, by trying likely board slugs.

    python -m tools.discover_ats --companies tools/companies.txt > out/discovered.yaml

Prints a `companies:` YAML block to paste into config.yaml, plus a list of misses.
Only public, unauthenticated job-board endpoints are called.
"""

from __future__ import annotations

import argparse
import asyncio
import re
import sys
from pathlib import Path

import httpx

from radar.sources import ATS_ADAPTERS, DISCOVERABLE
from radar.sources.base import NotFound, SourceError


def slug_candidates(name: str) -> list[str]:
    """'Swiggy India Pvt Ltd' -> ['swiggy', 'swiggyindia', 'swiggy-india', ...]."""
    base = name.lower().strip()
    base = re.sub(r"\b(private|pvt|limited|ltd|inc|llp|technologies|technology)\b\.?", " ", base)
    words = re.findall(r"[a-z0-9]+", base)
    if not words:
        return []
    cands = [
        "".join(words),
        "-".join(words),
        words[0],
        "".join(words) + "india",
        "-".join(words) + "-india",
        "".join(words) + "in",
    ]
    out: list[str] = []
    for c in cands:
        if c and c not in out:
            out.append(c)
    return out


async def probe(
    client: httpx.AsyncClient, sem: asyncio.Semaphore, ats: str, slug: str
) -> tuple[str, str, int] | None:
    async with sem:
        try:
            jobs = await ATS_ADAPTERS[ats].fetch(client, slug, retries=1)
        except (NotFound, SourceError):
            return None
        except Exception:  # noqa: BLE001 - odd payload means "not a usable board"
            return None
    return (ats, slug, len(jobs)) if jobs else None


async def discover(names: list[str], concurrency: int = 8) -> dict[str, list[tuple[str, str, int]]]:
    sem = asyncio.Semaphore(concurrency)
    found: dict[str, list[tuple[str, str, int]]] = {n: [] for n in names}
    async with httpx.AsyncClient(
        timeout=20,
        follow_redirects=True,
        headers={"User-Agent": "job-radar/0.1 (personal job search tool)"},
    ) as client:

        async def company(name: str) -> None:
            for ats in DISCOVERABLE:
                for slug in slug_candidates(name):
                    hit = await probe(client, sem, ats, slug)
                    if hit:
                        found[name].append(hit)
                        break  # first working slug per ATS is enough

        await asyncio.gather(*(company(n) for n in names))
    return found


def to_yaml(found: dict[str, list[tuple[str, str, int]]]) -> str:
    per_ats: dict[str, list[str]] = {a: [] for a in DISCOVERABLE}
    for name, hits in found.items():
        for ats, slug, n in hits:
            safe = name.replace('"', "'")
            per_ats[ats].append(f'    - {{slug: {slug}, name: "{safe}"}}  # {n} open jobs')
    lines = ["companies:"]
    for ats, entries in per_ats.items():
        lines.append(f"  {ats}:" + ("" if entries else " []"))
        lines.extend(entries)
    misses = [n for n, hits in found.items() if not hits]
    if misses:
        lines += ["", "# Not found on any supported ATS:"] + [f"#   {m}" for m in misses]
    return "\n".join(lines)


def read_names(path: Path) -> list[str]:
    names = [ln.split("#", 1)[0].strip() for ln in path.read_text(encoding="utf-8").splitlines()]
    return [n for n in names if n]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--companies", default="tools/companies.txt")
    args = ap.parse_args(argv)
    names = read_names(Path(args.companies))
    found = asyncio.run(discover(names))
    print(to_yaml(found))
    hits = sum(1 for h in found.values() if h)
    print(f"\n# {hits}/{len(names)} companies found on a supported ATS", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
