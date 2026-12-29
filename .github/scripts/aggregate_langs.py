#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""聚合 GraphQL 仓库数据 -> build/langs.json + build/extras.json。

GitHub GraphQL 的 User 类型没有“收到的 star 总数”字段，需要按仓库累加，
所以这里顺带把 stars / repos_non_fork 写进 extras.json 供 render_cards 使用。
"""
import json
import os
import sys
from collections import defaultdict


def load(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def main(src, dst):
    data = load(src)
    nodes = data["data"]["user"]["repositories"]["nodes"]
    totals = defaultdict(int)
    for repo in nodes:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            if name:
                totals[name] += int(edge["size"])
    out = dict(sorted(totals.items(), key=lambda kv: -kv[1]))
    with open(dst, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    extras = {
        "stars": sum(int(r.get("stargazerCount", 0)) for r in nodes),
        "forks_received": sum(int(r.get("forkCount", 0)) for r in nodes),
        "non_fork_repos": len(nodes),
    }
    rest_path = os.path.join(os.path.dirname(dst), "rest.json")
    if os.path.exists(rest_path):
        r = load(rest_path)
        extras["public_repos"] = int(r.get("public_repos") or 0)
        extras["followers"] = int(r.get("followers") or 0)
        extras["following"] = int(r.get("following") or 0)
        extras["created_at"] = (r.get("created_at") or "")[:10]
    with open(os.path.join(os.path.dirname(dst), "extras.json"), "w", encoding="utf-8") as f:
        json.dump(extras, f, ensure_ascii=False, indent=2)

    print("languages:", ", ".join(out) or "(none)")
    print("extras:", extras)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
