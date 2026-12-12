"""One module per job source. ATS adapters share the fetch(client, slug) signature."""

from radar.sources import ashby, greenhouse, lever, smartrecruiters, workable

ATS_ADAPTERS = {
    greenhouse.NAME: greenhouse,
    lever.NAME: lever,
    ashby.NAME: ashby,
    smartrecruiters.NAME: smartrecruiters,
    workable.NAME: workable,
}

__all__ = ["ATS_ADAPTERS"]
