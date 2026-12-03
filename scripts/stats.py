#!/usr/bin/env python3
"""Render the "At a glance" number strip for the profile README.

Writes assets/glance-light.svg and assets/glance-dark.svg with four figures,
all from public GitHub data:
  - total contributions since the account was created
  - public projects (own, non-fork repositories, excluding this profile repo)
  - stars earned on those repositories
  - years on GitHub

Env: GITHUB_TOKEN (any token that can read public data), PROFILE_USER.
Standard library only.
"""
import datetime as dt
import json
import os
import urllib.request
from html import escape
from pathlib import Path

LOGIN = os.environ.get("PROFILE_USER", "qxzg")
TOKEN = os.environ["GITHUB_TOKEN"]
OUT_DIR = Path(__file__).resolve().parent.parent / "assets"

THEMES = {
    "light": {"text": "#1f2328", "muted": "#59636e", "rule": "#d1d9e0"},
    "dark": {"text": "#f0f6fc", "muted": "#9198a1", "rule": "#3d444d"},
}
FONT = ('-apple-system, BlinkMacSystemFont, &quot;Segoe UI&quot;, &quot;Noto Sans&quot;, '
        'Helvetica, Arial, sans-serif')
WIDTH, HEIGHT = 720, 72

REPOS_QUERY = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    createdAt
    repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC,
                 first: 100, after: $cursor) {
      pageInfo { hasNextPage endCursor }
      nodes { name stargazerCount }
    }
  }
}
"""


def graphql(query, variables=None):
    body = json.dumps({"query": query, "variables": variables or {}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql", data=body,
        headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.load(resp)
    if "errors" in payload:
        raise SystemExit(f"GraphQL error: {payload['errors']}")
    return payload["data"]


def fetch_repos():
    repos, cursor = [], None
    while True:
        user = graphql(REPOS_QUERY, {"login": LOGIN, "cursor": cursor})["user"]
        page = user["repositories"]
        repos += page["nodes"]
        if not page["pageInfo"]["hasNextPage"]:
            return dt.datetime.fromisoformat(user["createdAt"].replace("Z", "+00:00")), repos
        cursor = page["pageInfo"]["endCursor"]


def fetch_total_contributions(since, now):
    # contributionsCollection spans at most one year, so ask for each year in one query.
    fields = []
    for year in range(since.year, now.year + 1):
        start = f"{year}-01-01T00:00:00Z"
        end = min(dt.datetime(year, 12, 31, 23, 59, 59, tzinfo=dt.timezone.utc), now)
        fields.append(f'y{year}: contributionsCollection(from: "{start}", '
                      f'to: "{end.strftime("%Y-%m-%dT%H:%M:%SZ")}") '
                      f'{{ contributionCalendar {{ totalContributions }} }}')
    query = f'query($login: String!) {{ user(login: $login) {{ {" ".join(fields)} }} }}'
    years = graphql(query, {"login": LOGIN})["user"]
    return sum(y["contributionCalendar"]["totalContributions"] for y in years.values())


def years_between(start, end):
    return end.year - start.year - ((end.month, end.day) < (start.month, start.day))


def render(figures, theme):
    t = THEMES[theme]
    col = WIDTH / len(figures)
    parts = []
    for i, (value, label) in enumerate(figures):
        x = col * i + (20 if i else 0)
        if i:
            parts.append(f'<line x1="{col * i:.1f}" x2="{col * i:.1f}" y1="6" y2="{HEIGHT - 6}" '
                         f'stroke="{t["rule"]}"/>')
        parts.append(f'<text x="{x:.1f}" y="36" font-size="30" font-weight="600" '
                     f'fill="{t["text"]}">{escape(value)}</text>')
        parts.append(f'<text x="{x:.1f}" y="60" font-size="14" fill="{t["muted"]}">{escape(label)}</text>')
    summary = ", ".join(f"{v} {l}" for v, l in figures)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
            f'viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-label="{escape(summary)}">\n'
            f'<title>{escape(summary)}</title>\n'
            f'<g font-family="{FONT}">{"".join(parts)}</g>\n</svg>\n')


def main():
    now = dt.datetime.now(dt.timezone.utc)
    created, repos = fetch_repos()
    projects = [r for r in repos if r["name"].lower() != LOGIN.lower()]
    figures = [
        (f"{fetch_total_contributions(created, now):,}", f"contributions since {created.year}"),
        (str(len(projects)), "public projects"),
        (f"{sum(r['stargazerCount'] for r in repos):,}", "stars earned"),
        (str(years_between(created, now)), "years on GitHub"),
    ]
    OUT_DIR.mkdir(exist_ok=True)
    for theme in THEMES:
        (OUT_DIR / f"glance-{theme}.svg").write_text(render(figures, theme))
    print(", ".join(f"{v} {l}" for v, l in figures))


if __name__ == "__main__":
    main()
