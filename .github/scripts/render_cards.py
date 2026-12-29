#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
本地渲染 GitHub 统计卡片（不依赖任何第三方图片服务）。

输入（由 fetch_data.py / aggregate_langs.py 准备）：
  build/user.json   GraphQL user + contributionsCollection
  build/langs.json  {"Go": 12345, ...} 自研仓库语言字节数
  build/extras.json public_repos / non_fork_repos / stars / created_at

输出：
  assets/stats.svg      指标卡片
  assets/langs.svg      语言分布卡片
  assets/graph.svg      近期贡献柱状图
  assets/snake.svg      自绘贡献热力小蛇（浅色）
  assets/snake-dark.svg 自绘贡献热力小蛇（深色）

配色沿用 tokyonight，与 streak 卡片视觉统一。
"""
import json
import os
import sys
from datetime import date, datetime, timedelta

BG = "#1A1B26"
FG = "#C0CAF5"
DIM = "#565F89"
GRID = "#292E42"
CARD = "#161821"
ACCENTS = ["#7AA2F7", "#BB9AF7", "#9ECE6A", "#E0AF68", "#F7768E", "#7DCFFF", "#FF9E64"]
LEVELS = {
    "NONE": CARD,
    "FIRST_QUARTILE": "#28345B",
    "SECOND_QUARTILE": "#3D59A7",
    "THIRD_QUARTILE": "#5C82E6",
    "FOURTH_QUARTILE": "#7AA2F7",
}
FONT = (
    "-apple-system,'Segoe UI','PingFang SC','Microsoft YaHei',"
    "'Noto Sans CJK SC',Roboto,Helvetica,Arial,sans-serif"
)


def esc(s):
    return (
        str(s)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def human(n):
    n = int(float(n))
    if n >= 1000:
        return ("%.1fk" % (n / 1000.0)).replace(".0k", "k")
    return str(n)


def svg_doc(w, h, body, title):
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
        'viewBox="0 0 %d %d" role="img" aria-label="%s">'
        "<title>%s</title>"
        '<rect width="%d" height="%d" rx="12" fill="%s"/>'
        '<rect x="0.5" y="0.5" width="%d" height="%d" rx="12" fill="none" stroke="%s"/>'
        '<g font-family="%s">%s</g></svg>'
        % (w, h, w, h, esc(title), esc(title), w, h, BG, w - 1, h - 1, GRID, esc(FONT), body)
    )


def header(w, label, sub):
    return (
        '<text x="20" y="28" font-size="13" font-weight="600" fill="%s">%s</text>'
        '<text x="%d" y="28" text-anchor="end" font-size="11" fill="%s">%s</text>'
        '<line x1="20" y1="40" x2="%d" y2="40" stroke="%s" stroke-width="1"/>'
        % (FG, esc(label), w - 20, DIM, esc(sub), w - 20, GRID)
    )


def count(node, default=0):
    """GraphQL 连接类型返回 {totalCount: N}，extras.json 里是裸整数，两者兼容。"""
    if isinstance(node, dict):
        return int(node.get("totalCount", default) or 0)
    try:
        return int(node if node is not None else default)
    except (TypeError, ValueError):
        return int(default)


def streaks(days):
    """返回 (当前连击, 最长连击, 活跃天数)，连击以自然日连续有贡献计。"""
    active = {}
    for d in days:
        active[d.get("date", "")] = int(d.get("contributionCount", 0))
    dates = sorted(active)
    longest = run = 0
    prev = None
    for ds in dates:
        if active[ds] > 0:
            if prev and (datetime.fromisoformat(ds) - datetime.fromisoformat(prev)).days == 1:
                run += 1
            else:
                run = 1
            longest = max(longest, run)
            prev = ds
        else:
            prev = None
    current = 0
    cur = date.today()
    for _ in range(400):
        iso = cur.isoformat()
        if active.get(iso, 0) > 0:
            current += 1
        elif iso in active:
            break
        cur -= timedelta(days=1)
    return current, longest, sum(1 for v in active.values() if v > 0)


def stats_card(user, extras):
    w, h = 400, 214
    cc = user["contributionsCollection"]
    days = [
        d for week in cc["contributionCalendar"]["weeks"] for d in week["contributionDays"]
    ]
    _, longest, active_days = streaks(days)
    total = cc["contributionCalendar"]["totalContributions"]
    public_repos = extras.get("public_repos") or count(user.get("repositories"))
    self_built = extras.get("non_fork_repos", 0)
    cells = [
        ("Total Contributions", total, ACCENTS[0]),
        ("Active Days", active_days, ACCENTS[1]),
        ("Best Streak", longest, ACCENTS[2]),
        ("Public Repos", public_repos, ACCENTS[3]),
        ("Self-built", self_built, ACCENTS[4]),
        ("Curated Forks", max(public_repos - self_built, 0), ACCENTS[5]),
    ]
    body = [header(w, "@%s  ·  GitHub 数据" % user["login"], "近 365 天")]
    col_w = (w - 40) / 3.0
    row_h = 74
    for i, (label, value, color) in enumerate(cells):
        col, row = i % 3, i // 3
        x = 20 + col * col_w
        y = 56 + row * row_h
        body.append(
            '<rect x="%.0f" y="%.0f" width="%.0f" height="%.0f" rx="9" fill="%s"/>'
            % (x, y, col_w - 12, row_h - 10, CARD)
        )
        body.append(
            '<rect x="%.0f" y="%.0f" width="3" height="%.0f" rx="1.5" fill="%s"/>'
            % (x, y, row_h - 10, color)
        )
        body.append(
            '<text x="%.0f" y="%.0f" font-size="24" font-weight="700" fill="%s">%s</text>'
            % (x + 14, y + 34, FG, human(value))
        )
        body.append(
            '<text x="%.0f" y="%.0f" font-size="10" fill="%s">%s</text>'
            % (x + 14, y + 52, DIM, esc(label))
        )
    joined = extras.get("created_at") or ""
    foot = "加入 GitHub %s" % joined if joined else "统计数据每日自动刷新"
    body.append(
        '<text x="%.0f" y="%d" text-anchor="middle" font-size="10.5" fill="%s">%s</text>'
        % (w / 2.0, h - 10, DIM, esc(foot))
    )
    return svg_doc(w, h, "".join(body), "GitHub stats")


def langs_card(langs):
    total = sum(langs.values()) or 1
    top = sorted(langs.items(), key=lambda kv: -kv[1])[:6] or [("暂无数据", 1)]
    w = 400
    h = 56 + len(top) * 26 + 34
    body = [header(w, "主力语言", "自研仓库")]
    peak = max(v for _, v in top) or 1
    y = 66
    for i, (name, size) in enumerate(top):
        pct = size * 100.0 / total
        color = ACCENTS[i % len(ACCENTS)]
        bar_w = max((w - 190) * size / peak, 4)
        body.append('<text x="20" y="%d" font-size="12" fill="%s">%s</text>' % (y + 11, FG, esc(name)))
        body.append(
            '<rect x="110" y="%d" width="%.0f" height="10" rx="5" fill="%s"/>' % (y + 2, w - 190, CARD)
        )
        body.append(
            '<rect x="110" y="%d" width="%.0f" height="10" rx="5" fill="%s"/>' % (y + 2, bar_w, color)
        )
        body.append(
            '<text x="%d" y="%d" text-anchor="end" font-size="11" fill="%s">%.1f%%</text>'
            % (w - 20, y + 11, DIM, pct)
        )
        y += 26
    body.append(
        '<text x="%.0f" y="%d" text-anchor="middle" font-size="10.5" fill="%s">'
        "按代码字节数统计 · 每日自动更新</text>" % (w / 2.0, h - 12, DIM)
    )
    return svg_doc(w, h, "".join(body), "Top languages")


def graph_card(user, days=28):
    flat = []
    for week in user["contributionsCollection"]["contributionCalendar"]["weeks"]:
        for d in week["contributionDays"]:
            flat.append(d)
    flat = flat[-days:]
    counts = [d.get("contributionCount", 0) for d in flat] or [0]
    peak = max(counts) or 1
    w, h = 760, 150
    left, right, top_y = 52, 20, 52
    plot_w = w - left - right
    plot_h = 62
    n = len(counts)
    slot = plot_w / float(n)
    bar_w = max(slot - 5, 3)
    body = [header(w, "近期贡献节奏", "近 %d 天" % n)]
    for row in range(5):
        gy = top_y + plot_h * row / 4.0
        body.append(
            '<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="%s" '
            'stroke-width="1" stroke-dasharray="3 4"/>' % (left, gy, w - right, gy, GRID)
        )
        body.append(
            '<text x="%d" y="%.1f" text-anchor="end" font-size="9.5" fill="%s">%s</text>'
            % (left - 10, gy + 3.5, DIM, human(peak * (4 - row) / 4.0))
        )
    for i, c in enumerate(counts):
        bh = max(plot_h * float(c) / peak, 2 if c else 0)
        x = left + i * slot + (slot - bar_w) / 2.0
        y = top_y + plot_h - bh
        fill = LEVELS.get(flat[i].get("contributionLevel", "NONE"), ACCENTS[0])
        if c:
            fill = ACCENTS[0]
        body.append(
            '<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="2" fill="%s">'
            "<title>%s: %d 次贡献</title></rect>"
            % (x, y, bar_w, bh, fill, esc(flat[i].get("date", "")), c)
        )
    step = max(n // 4, 1)
    for i in range(0, n, step):
        x = left + i * slot + slot / 2
        body.append(
            '<text x="%.1f" y="%d" text-anchor="middle" font-size="9.5" fill="%s">%s</text>'
            % (x, top_y + plot_h + 18, DIM, esc(str(flat[i].get("date", ""))[5:]))
        )
    avg = sum(counts) / float(n)
    body.append(
        '<text x="%d" y="%d" text-anchor="end" font-size="10.5" fill="%s">'
        "日均 %.1f 次 · 峰值 %d 次</text>" % (w - right, h - 10, DIM, avg, max(counts))
    )
    return svg_doc(w, h, "".join(body), "Contribution activity")


def flat_days(user):
    return [
        d
        for week in user["contributionsCollection"]["contributionCalendar"]["weeks"]
        for d in week["contributionDays"]
    ]


def snake_svg(days, dark=False):
    """自绘「贡献图小蛇」：按蟜道路径覆盖近 37 周的日历网格。

    不依赖第三方服务，保证首次推送就有图；Actions 会用 Platane/snk 的动效版覆盖。
    """
    weeks = {}
    for d in days:
        dt = datetime.fromisoformat(d["date"])
        weeks.setdefault(dt.isocalendar()[1], {})[dt.weekday()] = int(d.get("contributionCount", 0))
    cell, gap, left, top = 12, 3, 30, 34
    ncols, nrows = 53, 7
    w = left + ncols * (cell + gap) + 12
    h = top + nrows * (cell + gap) + 34
    bg = "#0D1117" if dark else BG
    box = "#161B22" if dark else CARD
    grid = "#21262D" if dark else GRID
    ramp = (
        ["#161B22", "#0E4429", "#006D32", "#26A649", "#39D353"]
        if dark
        else [CARD, "#28345B", "#3D59A7", "#5C82E6", "#7AA2F7"]
    )
    head = "#BC8CFF" if dark else "#BB9AF7"
    body_color = "#58A6FF" if dark else "#7DCFFF"
    out = []
    out.append(
        '<rect width="%d" height="%d" rx="12" fill="%s"/>' % (w, h, bg)
    )
    for wk in range(1, ncols + 1):
        for dow in range(nrows):
            x = left + (wk - 1) * (cell + gap)
            y = top + dow * (cell + gap)
            out.append(
                '<rect x="%d" y="%d" width="%d" height="%d" rx="2.5" fill="%s"/>'
                % (x, y, cell, cell, box)
            )
    order = []
    for wk in range(1, ncols + 1):
        rows = range(nrows) if wk % 2 else range(nrows - 1, -1, -1)
        for dow in rows:
            order.append((wk, dow))
    peak = week_max(days)
    head_pos = order[-1]
    trail = order[-10:-1]
    for wk, dow in order:
        c = weeks.get(wk, {}).get(dow, 0)
        if c <= 0:
            lvl = 0
        else:
            lvl = 1 + min(3, int(3.99 * float(c) / peak))
        x = left + (wk - 1) * (cell + gap)
        y = top + dow * (cell + gap)
        out.append(
            '<rect x="%d" y="%d" width="%d" height="%d" rx="2.5" fill="%s"/>'
            % (x, y, cell, cell, ramp[lvl])
        )
    for wk, dow in trail:
        x = left + (wk - 1) * (cell + gap)
        y = top + dow * (cell + gap)
        out.append(
            '<rect x="%d" y="%d" width="%d" height="%d" rx="3" fill="%s"/>'
            % (x, y, cell, cell, body_color)
        )
    wk, dow = head_pos
    x = left + (wk - 1) * (cell + gap)
    y = top + dow * (cell + gap)
    out.append(
        '<rect x="%d" y="%d" width="%d" height="%d" rx="3" fill="%s"/>' % (x, y, cell, cell, head)
    )
    out.append(
        '<text x="%d" y="%d" font-size="11" fill="%s">%s</text>'
        % (left, h - 14, grid if dark else DIM, esc("近 37 周贡献热力图"))
    )
    out.append(
        '<text x="%d" y="%d" text-anchor="end" font-size="11" fill="%s">%s</text>'
        % (w - 12, h - 14, grid if dark else DIM, esc("开图 @kaituai"))
    )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
        'viewBox="0 0 %d %d" role="img" aria-label="contribution snake">'
        "<title>contribution snake</title>%s</svg>" % (w, h, w, h, "".join(out))
    )


def week_max(days):
    return max((int(d.get("contributionCount", 0)) for d in days), default=1)


def main():
    base = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    build = os.environ.get("CARDS_BUILD", os.path.join(base, "build"))
    assets = os.environ.get("CARDS_ASSETS", os.path.join(base, "assets"))
    os.makedirs(assets, exist_ok=True)

    with open(os.path.join(build, "user.json"), encoding="utf-8-sig") as f:
        raw = json.load(f)
    user = raw["data"]["user"] if "data" in raw else raw.get("user", raw)

    extras = {}
    extras_path = os.path.join(build, "extras.json")
    if os.path.exists(extras_path):
        with open(extras_path, encoding="utf-8-sig") as f:
            extras = json.load(f)
    user["stars"] = int(extras.get("stars", 0))
    if not count(user.get("repositories")):
        user["repositories"] = {"totalCount": int(extras.get("non_fork_repos", 0))}

    langs = {}
    langs_path = os.path.join(build, "langs.json")
    if os.path.exists(langs_path):
        with open(langs_path, encoding="utf-8-sig") as f:
            langs = {k: int(v) for k, v in json.load(f).items()}

    for name, svg in (
        ("stats.svg", stats_card(user, extras)),
        ("langs.svg", langs_card(langs)),
        ("graph.svg", graph_card(user)),
        ("snake.svg", snake_svg(flat_days(user))),
        ("snake-dark.svg", snake_svg(flat_days(user), dark=True)),
    ):
        with open(os.path.join(assets, name), "w", encoding="utf-8") as f:
            f.write(svg)
        print("wrote assets/%s (%d bytes)" % (name, len(svg)))


if __name__ == "__main__":
    sys.exit(main())
