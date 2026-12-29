#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用 gh api 抓取主页卡片所需数据，写入 build/。

放在 Python 里而不是 workflow 的 shell 里，是为了让本地和 CI 走同一条路径，
也顺便绕开 PowerShell 传多行 GraphQL 的引号问题。

输出：
  build/user.json   GraphQL user + contributionsCollection
  build/repos.json  自研仓库的语言与 star 数
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

USER_QUERY = """
query($login: String!) {
  user(login: $login) {
    login
    name
    repositories(first: 1, isFork: false) { totalCount }
    followers { totalCount }
    contributionsCollection {
      totalCommitContributions
      totalIssueContributions
      totalPullRequestContributions
      totalRepositoryContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount contributionLevel } }
      }
    }
  }
}
"""

REPOS_QUERY = """
query($login: String!, $n: Int) {
  user(login: $login) {
    repositories(first: $n, isFork: false, orderBy: {field: PUSHED_AT, direction: DESC}) {
      nodes {
        name
        stargazerCount
        forkCount
        pushedAt
        primaryLanguage { name }
        repositoryTopics(first: 6) { nodes { topic { name } } }
        languages(first: 6) { edges { size node { name } } }
      }
    }
  }
}
"""


def gh(*args):
    proc = subprocess.run(
        ["gh"] + list(args), capture_output=True, text=True, encoding="utf-8"
    )
    if proc.returncode != 0:
        sys.exit("gh %s failed: %s" % (" ".join(args[:2]), (proc.stderr or "").strip()))
    return proc.stdout


def main():
    owner = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("GITHUB_REPOSITORY_OWNER", "kaituai")
    base = os.path.dirname(os.path.dirname(HERE))
    build = os.environ.get("CARDS_BUILD", os.path.join(base, "build"))
    os.makedirs(build, exist_ok=True)

    out = gh("api", "graphql", "-F", "login=%s" % owner, "-f", "query=%s" % USER_QUERY)
    with open(os.path.join(build, "user.json"), "w", encoding="utf-8") as f:
        f.write(out)
    print("fetched build/user.json (%d bytes)" % len(out))

    # REST 拿 public_repos / followers / created_at（GraphQL User 类型没有这些标量）
    rest = gh("api", "users/%s" % owner)
    with open(os.path.join(build, "rest.json"), "w", encoding="utf-8") as f:
        f.write(rest)
    r = json.loads(rest)
    print(
        "REST: public_repos=%s followers=%s created=%s"
        % (r.get("public_repos"), r.get("followers"), (r.get("created_at") or "")[:10])
    )

    out = gh("api", "graphql", "-F", "login=%s" % owner, "-F", "n=60", "-f",
             "query=%s" % REPOS_QUERY)
    with open(os.path.join(build, "repos.json"), "w", encoding="utf-8") as f:
        f.write(out)
    print("fetched build/repos.json (%d bytes)" % len(out))

    data = json.loads(out)
    nodes = data["data"]["user"]["repositories"]["nodes"]
    print("non-fork repos scanned: %d" % len(nodes))


if __name__ == "__main__":
    sys.exit(main())
