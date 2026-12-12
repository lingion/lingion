"""Exact rank calculation port from anuraghazra/github-readme-stats.

Source: https://github.com/anuraghazra/github-readme-stats/blob/master/src/calculateRank.js
The caller supplies lifetime, public-only counts and sets all_commits=True.
"""

from __future__ import annotations


def exponential_cdf(value: float) -> float:
    return 1 - 2 ** -value


def log_normal_cdf(value: float) -> float:
    # Same approximation used by GitHub Readme Stats.
    return value / (1 + value)


def calculate_rank(*, commits: int, prs: int, issues: int, reviews: int,
                   stars: int, followers: int, repos: int = 0,
                   all_commits: bool = True) -> dict[str, float | str]:
    # Keep the upstream constants and weights unchanged.
    commits_median, commits_weight = (1000 if all_commits else 250), 2
    prs_median, prs_weight = 50, 3
    issues_median, issues_weight = 25, 1
    reviews_median, reviews_weight = 2, 1
    stars_median, stars_weight = 50, 4
    followers_median, followers_weight = 10, 1

    total_weight = (commits_weight + prs_weight + issues_weight + reviews_weight
                    + stars_weight + followers_weight)
    rank = 1 - (
        commits_weight * exponential_cdf(commits / commits_median)
        + prs_weight * exponential_cdf(prs / prs_median)
        + issues_weight * exponential_cdf(issues / issues_median)
        + reviews_weight * exponential_cdf(reviews / reviews_median)
        + stars_weight * log_normal_cdf(stars / stars_median)
        + followers_weight * log_normal_cdf(followers / followers_median)
    ) / total_weight

    thresholds = [1, 12.5, 25, 37.5, 50, 62.5, 75, 87.5, 100]
    levels = ["S", "A+", "A", "A-", "B+", "B", "B-", "C+", "C"]
    percentile = rank * 100
    level = next((levels[i] for i, threshold in enumerate(thresholds)
                  if percentile <= threshold), "C")
    return {"level": level, "percentile": percentile}
