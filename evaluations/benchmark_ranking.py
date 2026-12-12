"""Compare discovery ranking paths with identical, prebuilt fixture inputs."""

import argparse
import json
from datetime import UTC, datetime
from random import Random
from statistics import median, quantiles
from time import perf_counter
from uuid import UUID

from sdk.career import match, rank_opportunities
from sdk.core.models.jobs import JobPosting, JobRequirements
from sdk.core.models.profiles import (
    CandidateExperience,
    CandidateProfile,
    CandidateSkill,
)

NOW = datetime(2026, 12, 1, tzinfo=UTC)


def baseline(jobs: list[JobPosting], candidate: CandidateProfile) -> tuple[UUID, ...]:
    def rank(job: JobPosting) -> tuple[int, UUID]:
        score = match(job, candidate).score
        return (1 if score is None else -score, job.id)

    return tuple(job.id for job in sorted(jobs, key=rank))


def compare(size: int, repeats: int) -> dict[str, object]:
    random = Random(5154)
    skills = tuple(f"skill-{index}" for index in range(64))
    candidate = CandidateProfile(
        skills=tuple(CandidateSkill(name=name) for name in skills[:24]),
        experience=tuple(
            CandidateExperience.model_validate(
                {
                    "title": "Synthetic role",
                    "started_on": f"{year}-01-01",
                    "ended_on": f"{year}-12-31",
                }
            )
            for year in range(2018, 2022)
        ),
    )
    jobs = [
        JobPosting(
            id=UUID(int=index + 1),
            title="Synthetic opportunity",
            first_observed_at=NOW,
            requirements=JobRequirements(
                skills=tuple(random.sample(skills, index % 13))
            ),
        )
        for index in range(size)
    ]
    expected = baseline(jobs, candidate)
    assert expected == rank_opportunities(jobs, candidate)
    samples: dict[str, list[float]] = {"baseline": [], "optimized": []}
    for trial in range(repeats):
        pair = [("baseline", baseline), ("optimized", rank_opportunities)]
        for label, function in pair if trial % 2 == 0 else reversed(pair):
            start = perf_counter()
            assert function(jobs, candidate) == expected
            samples[label].append((perf_counter() - start) * 1000)
    return {
        "listings": size,
        "trials": repeats,
        "same_ranking": True,
        "latency_ms": {
            label: {
                "p50": round(median(values), 4),
                "p95": round(quantiles(values, n=20)[18], 4),
            }
            for label, values in samples.items()
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=41)
    args = parser.parse_args()
    if not 2 <= args.trials <= 500:
        parser.error("Choose 2 to 500 trials.")
    print(
        json.dumps([compare(size, args.trials) for size in (20, 100, 5000)], indent=2)
    )
