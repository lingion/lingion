#!/bin/bash
# Fetch lifetime public GitHub stats and the latest 12-month contribution calendar.
# Requires GitHub CLI authenticated with a token that can read public user data.
set -euo pipefail

OUT_DIR="${OUT_DIR:-out}"
mkdir -p "$OUT_DIR"

python3 - <<'PY' > "$OUT_DIR/zine.json"
import datetime as dt
import json
import subprocess
import urllib.parse

LOGIN = "lingion"
API = "https://api.github.com"
HEADERS = ["-H", "Accept: application/vnd.github+json"]


def gh_json(endpoint, *args):
    p = subprocess.run(["gh", "api", endpoint, *HEADERS, *args],
                       check=True, capture_output=True, text=True)
    return json.loads(p.stdout)


def graphql(query, **variables):
    args = ["-f", "query=" + query]
    for key, value in variables.items():
        args.extend(["-F", f"{key}={value}"])
    return gh_json("graphql", *args)["data"]["user"]


def search_count(resource, query):
    url = API + "/search/" + resource + "?" + urllib.parse.urlencode({"q": query, "per_page": 1})
    data = gh_json(url)
    if data.get("incomplete_results"):
        raise RuntimeError(f"GitHub search returned incomplete results for {query!r}")
    return int(data["total_count"])


# Resolve account creation time, current follower count, and all owned public-repo stars.
base_query = '''query($after: String) {
  user(login: "lingion") {
    createdAt
    followers { totalCount }
    repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC, after: $after) {
      nodes { name stargazers { totalCount } }
      pageInfo { hasNextPage endCursor }
    }
  }
}'''
repo_nodes = []
after = None
created_at = None
followers = None
while True:
    args = ["-f", "query=" + base_query]
    if after:
        args += ["-F", "after=" + after]
    user = gh_json("graphql", *args)["data"]["user"]
    created_at = user["createdAt"]
    followers = user["followers"]["totalCount"]
    connection = user["repositories"]
    repo_nodes.extend(connection["nodes"])
    if not connection["pageInfo"]["hasNextPage"]:
        break
    after = connection["pageInfo"]["endCursor"]

stars = sum(repo["stargazers"]["totalCount"] for repo in repo_nodes)

# GRS's include_all_commits path uses the REST commit search endpoint.
# is:public is added deliberately so an authenticated token cannot leak private activity.
commits = search_count("commits", f"author:{LOGIN} is:public")
prs = search_count("issues", f"author:{LOGIN} type:pr is:public")
issues = search_count("issues", f"author:{LOGIN} type:issue is:public")

# GRS uses totalPullRequestReviewContributions. GraphQL limits each collection to <= 1 year,
# so accumulate contiguous windows from account creation to now. Use the per-repository
# breakdown and explicitly discard private repositories, even when the token can see them.
start = dt.datetime.fromisoformat(created_at.replace("Z", "+00:00"))
now = dt.datetime.now(dt.timezone.utc)
reviews = 0
cursor = start
review_query = '''query($from: DateTime!, $to: DateTime!) {
  user(login: "lingion") {
    contributionsCollection(from: $from, to: $to) {
      pullRequestReviewContributionsByRepository(maxRepositories: 100) {
        repository { isPrivate }
        contributions { totalCount }
      }
    }
  }
}'''
while cursor < now:
    end = min(cursor + dt.timedelta(days=364, hours=23, minutes=59, seconds=59), now)
    user = graphql(review_query,
                   **{"from": cursor.isoformat().replace("+00:00", "Z"),
                      "to": end.isoformat().replace("+00:00", "Z")})
    review_repos = user["contributionsCollection"]["pullRequestReviewContributionsByRepository"]
    reviews += sum(repo["contributions"]["totalCount"] for repo in review_repos
                   if not repo["repository"]["isPrivate"])
    cursor = end + dt.timedelta(seconds=1)

# Current 12-month calendar remains a visual activity snapshot, separate from lifetime grade.
calendar_query = '''query($from: DateTime!, $to: DateTime!) {
  user(login: "lingion") {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount color } }
      }
    }
  }
}'''
calendar_from = now - dt.timedelta(days=364, hours=23, minutes=59, seconds=59)
user = graphql(calendar_query,
               **{"from": calendar_from.isoformat().replace("+00:00", "Z"),
                  "to": now.isoformat().replace("+00:00", "Z")})
calendar = user["contributionsCollection"]["contributionCalendar"]

# Count distinct public repositories contributed to. The connection is paginated independently.
contributed = set()
contrib_query = '''query($after: String) {
  user(login: "lingion") {
    repositoriesContributedTo(first: 100,
      contributionTypes: [COMMIT, ISSUE, PULL_REQUEST, REPOSITORY], after: $after) {
      nodes { nameWithOwner isPrivate }
      pageInfo { hasNextPage endCursor }
    }
  }
}'''
after = None
while True:
    args = ["-f", "query=" + contrib_query]
    if after:
        args += ["-F", "after=" + after]
    user = gh_json("graphql", *args)["data"]["user"]
    connection = user["repositoriesContributedTo"]
    contributed.update(node["nameWithOwner"] for node in connection["nodes"] if not node["isPrivate"])
    if not connection["pageInfo"]["hasNextPage"]:
        break
    after = connection["pageInfo"]["endCursor"]

out = {
    "user": {"createdAt": created_at},
    "calendar": calendar,
    "totals": {
        "commits": commits,
        "prs": prs,
        "issues": issues,
        "reviews": reviews,
        "repos": len(contributed),
    },
    "stars": stars,
    "followers": followers,
    "scope": "public-only",
    "rank_period": "lifetime",
    "calendar_period": "last-12-months",
}
print(json.dumps(out, ensure_ascii=False))
print(f"Fetched lifetime public stats: commits={commits}, prs={prs}, issues={issues}, "
      f"reviews={reviews}, stars={stars}, followers={followers}, repos={len(contributed)}",
      file=__import__("sys").stderr)
PY
