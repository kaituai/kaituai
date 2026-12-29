#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成主页所需的 projects.json（精选项目）与 contact.json（联系胶囊）。

项目数据直接读 build/repos.json（GraphQL 自研仓库），精选顺序固定，
缺失字段用 GitHub REST 兜底；这样 Actions 每日刷新时项目卡片数据也自动跟着变。
"""
import json
import os
import subprocess
import sys

PINNED = ["zteplus-plugin-mihomo", "zteplus", "opai"]

# 文案里对这几个项目的一句话定位（避免把仓库原始长描述直接塞进卡片）
CURATED = {
    "zteplus-plugin-mihomo": "基于 mihomo (Clash.Meta) 内核的智能分流代理插件，内网直连并完整保留原厂 FFE 硬件加速；支持全协议节点与多格式订阅、落地 IP 与带宽测速、按设备/场景/MRS 规则精细分流、实时连接透视与内核日志、离线告警及在线热升级。",
    "zteplus": "原厂固件无损增强：中兴路由器开源开 SSH 工具箱与免刷机插件面板，支持全程手机安装，内置 AI（MCP）直接管路由、调无线与适配新机型。",
    "opai": "配合 AI 使用的产品经理工具集。",
}


def gh(*args):
    proc = subprocess.run(["gh"] + list(args), capture_output=True, text=True, encoding="utf-8")
    if proc.returncode != 0:
        return None
    return proc.stdout


def load(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def main():
    owner = sys.argv[1] if len(sys.argv) > 1 else "kaituai"
    base = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    build = os.environ.get("CARDS_BUILD", os.path.join(base, "build"))
    os.makedirs(build, exist_ok=True)

    # GraphQL 自研仓库里能拿到 star / 语言；fork 的 zteplus 需要单独 REST
    nodes = {}
    repos_path = os.path.join(build, "repos.json")
    if os.path.exists(repos_path):
        try:
            for n in load(repos_path)["data"]["user"]["repositories"]["nodes"]:
                nodes[n.get("name")] = n
        except Exception:
            pass

    projects = []
    for name in PINNED:
        info = nodes.get(name) or {}
        meta = {}
        raw = gh("api", "repos/%s/%s" % (owner, name))
        if raw:
            try:
                meta = json.loads(raw)
            except Exception:
                meta = {}
        topics = meta.get("topics") or []
        if not topics:
            for tn in (info.get("repositoryTopics") or {}).get("nodes") or []:
                nm = (tn.get("topic") or {}).get("name")
                if nm:
                    topics.append(nm)
        projects.append({
            "name": name,
            "description": CURATED.get(name) or meta.get("description") or "暂无描述",
            "language": meta.get("language") or (info.get("primaryLanguage") or {}).get("name") or "—",
            "stars": int(meta.get("stargazers_count") or info.get("stargazerCount") or 0),
            "forks": int(meta.get("forks_count") or info.get("forkCount") or 0),
            "pushed_at": ((meta.get("pushed_at") or info.get("pushedAt") or "")[:10]),
            "topics": topics[:3],
        })

    with open(os.path.join(build, "projects.json"), "w", encoding="utf-8") as f:
        json.dump(projects, f, ensure_ascii=False, indent=2)

    contact = [
        {"label": "GitHub", "value": "@" + owner, "color": "#58a6ff"},
        {"label": "Email", "value": "GitHub 转发邮箱", "color": "#3fb950"},
        {"label": "Status", "value": "欢迎合作与拍砖", "color": "#bc8cff"},
    ]
    with open(os.path.join(build, "contact.json"), "w", encoding="utf-8") as f:
        json.dump(contact, f, ensure_ascii=False, indent=2)

    print("projects:", [p["name"] for p in projects])
    print("contact:", [c["label"] for c in contact])


if __name__ == "__main__":
    sys.exit(main())
