"""One module per job source. ATS adapters share the fetch(client, slug) signature."""

from radar.sources import amazon, ashby, greenhouse, lever, oracle, smartrecruiters, workable, workday

ATS_ADAPTERS = {
    greenhouse.NAME: greenhouse,
    lever.NAME: lever,
    ashby.NAME: ashby,
    smartrecruiters.NAME: smartrecruiters,
    workable.NAME: workable,
    workday.NAME: workday,
    oracle.NAME: oracle,
    amazon.NAME: amazon,
}
# Boards discover_ats can find by guessing a slug from the company name.
DISCOVERABLE = (greenhouse.NAME, lever.NAME, ashby.NAME, smartrecruiters.NAME, workable.NAME)

__all__ = ["ATS_ADAPTERS", "DISCOVERABLE"]
