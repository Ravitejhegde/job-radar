"""Location and title normalisation shared by adapters and filters."""

from __future__ import annotations

import re

# Variant spellings -> canonical lower-case city name.
CITY_ALIASES: dict[str, str] = {
    "bangalore": "bengaluru",
    "bengaluru": "bengaluru",
    "bengaluru urban": "bengaluru",
    "blr": "bengaluru",
    "mysore": "mysuru",
    "mysuru": "mysuru",
    "mangalore": "mangaluru",
    "mangaluru": "mangaluru",
    "hubli": "hubballi",
    "hubballi": "hubballi",
    "dharwad": "dharwad",
    "belgaum": "belagavi",
    "belagavi": "belagavi",
    "gurgaon": "gurugram",
    "gurugram": "gurugram",
    "bombay": "mumbai",
    "mumbai": "mumbai",
    "navi mumbai": "mumbai",
    "madras": "chennai",
    "chennai": "chennai",
    "hyderabad": "hyderabad",
    "secunderabad": "hyderabad",
    "pune": "pune",
    "noida": "noida",
    "delhi": "delhi",
    "new delhi": "delhi",
    "kolkata": "kolkata",
    "calcutta": "kolkata",
    "kochi": "kochi",
    "cochin": "kochi",
    "trivandrum": "thiruvananthapuram",
    "thiruvananthapuram": "thiruvananthapuram",
    "coimbatore": "coimbatore",
    "ahmedabad": "ahmedabad",
    "jaipur": "jaipur",
    "chandigarh": "chandigarh",
    "indore": "indore",
}

KARNATAKA_CITIES = {"bengaluru", "mysuru", "mangaluru", "hubballi", "dharwad", "belagavi"}

_REMOTE_RE = re.compile(r"\b(remote|work from home|wfh|anywhere)\b", re.I)
_INDIA_RE = re.compile(r"\b(india|karnataka|ind)\b", re.I)


def find_cities(location: str) -> list[str]:
    """Return canonical city names found in a free-text location string, in order."""
    if not location:
        return []
    found: list[str] = []
    lowered = location.lower()
    # Multi-word aliases first so "navi mumbai" wins over "mumbai".
    for alias in sorted(CITY_ALIASES, key=len, reverse=True):
        if re.search(rf"\b{re.escape(alias)}\b", lowered):
            city = CITY_ALIASES[alias]
            if city not in found:
                found.append(city)
            lowered = re.sub(rf"\b{re.escape(alias)}\b", " ", lowered)
    return found


def is_remote(location: str) -> bool:
    return bool(_REMOTE_RE.search(location or ""))


_FOREIGN_RE = re.compile(
    r"\b(us|usa|united states|u\.s\.|uk|united kingdom|europe|eu|emea|canada|latam|"
    r"americas|germany|singapore|australia|philippines|brazil|mexico|ireland|"
    r"netherlands|france|spain|poland|japan|israel|uae|dubai)\b",
    re.I,
)


def mentions_foreign(location: str) -> bool:
    return bool(_FOREIGN_RE.search(location or ""))


def mentions_india(location: str) -> bool:
    return bool(_INDIA_RE.search(location or "")) or bool(find_cities(location))


def norm_title(title: str) -> str:
    """Lower-case, strip requisition codes and punctuation, collapse spaces."""
    t = title.lower()
    t = re.sub(r"\(.*?\)|\[.*?\]", " ", t)  # (Req 1234), [Remote]
    t = re.sub(r"\b(req|jr|job)\s*#?\s*\d+\b", " ", t)
    t = re.sub(r"[^a-z0-9+#. ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


_COMPANY_SUFFIX_RE = re.compile(
    r"\b(private|pvt|limited|ltd|llp|inc|incorporated|corp|corporation|co|company|"
    r"technologies|technology|tech|software|solutions|services|india|labs)\b\.?",
    re.I,
)


def norm_company(name: str) -> str:
    """'Razorpay Software Pvt. Ltd.' -> 'razorpay'."""
    n = name.lower().replace("&", " and ")
    n = _COMPANY_SUFFIX_RE.sub(" ", n)
    n = re.sub(r"[^a-z0-9 ]+", " ", n)
    n = re.sub(r"\s+", " ", n).strip()
    return n or name.lower().strip()
