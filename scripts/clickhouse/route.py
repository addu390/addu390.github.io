#!/usr/bin/env python3
"""Section 8: the 09:05 view numbered on the 1.2 server map, one SVG per deployment and insert mode.

Reuses server_anatomy.py (the 1.2 diagram) as the base map, then adds yellow step badges
on the boxes that act and a numbered legend below.

Usage: python3 scripts/clickhouse/route.py assets/img/posts/clickhouse
then python3 scripts/svg_theme.py on the six outputs.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = open(os.path.join(HERE, "server_anatomy.py")).read()
BASE = BASE.split("\nsvg = ('<?xml")[0]
BASE = BASE.replace('text(W / 2, 28, "ClickHouse server components", anchor="middle")', "")
BASE = BASE.replace('text(W / 2, 724, "Components in the dashed box run when the server is part of a cluster.", anchor="middle")', "")
BASE = BASE.replace('box(500, 146, 240, 40, "Async insert queue", fill=BLUE_1, center=True)',
                    'box(500, 146, 240, 40, "Async insert queue", fill=BLUE_1)')

# top-right corner (x_right, y) for the badges of each box
ANCHOR = {
    "PH": (454, 156), "AQ": (734, 156), "QE": (734, 216), "TE": (434, 332),
    "SP": (1060, 186), "EX": (1060, 304), "DISK": (250, 646),
    "KC": (662, 484), "DS": (864, 512), "IS": (1066, 484),
    "K": (662, 646), "OTHER": (1066, 646),
}

VARIANTS = {
    "single-async": ("The 09:05 view on one server", [
        ("the INSERT reaches a protocol handler", ["PH"]),
        ("the rows wait, unparsed, in the async insert queue", ["AQ"]),
        ("the flush parses one block into the insert pipeline", ["QE"]),
        ("the table engine splits, sorts and writes the part", ["TE"]),
        ("the part lands on the local disk, then commits", ["DISK"]),
        ("merge selection finds a run that qualifies", ["SP"]),
        ("the merges and mutations executor merges", ["EX"]),
        ("the merged part commits, the sources become Outdated", ["TE"]),
        ("the SELECT reaches a protocol handler", ["PH"]),
        ("the query engine parses, analyzes, plans, executes", ["QE"]),
        ("the table engine snapshots the parts, reads granules", ["TE"]),
        ("the cleanup task deletes the Outdated parts", ["SP"]),
    ]),
    "single-sync": ("The 09:05 view on one server", [
        ("the INSERT reaches a protocol handler", ["PH"]),
        ("the insert pipeline joins the blocks", ["QE"]),
        ("the table engine splits, sorts and writes the part", ["TE"]),
        ("the part lands on the local disk, then commits", ["DISK"]),
        ("merge selection finds a run that qualifies", ["SP"]),
        ("the merges and mutations executor merges", ["EX"]),
        ("the merged part commits, the sources become Outdated", ["TE"]),
        ("the SELECT reaches a protocol handler", ["PH"]),
        ("the query engine parses, analyzes, plans, executes", ["QE"]),
        ("the table engine snapshots the parts, reads granules", ["TE"]),
        ("the cleanup task deletes the Outdated parts", ["SP"]),
    ]),
    "replicated-async": ("The 09:05 view on s1-r1 and s1-r2", [
        ("s1-r1: the INSERT reaches a protocol handler", ["PH"]),
        ("s1-r1: the rows wait, unparsed, in the async insert queue", ["AQ"]),
        ("s1-r1: the flush parses one block into the insert pipeline", ["QE"]),
        ("s1-r1: the table engine splits, sorts and writes the part", ["TE"]),
        ("s1-r1: the part lands on the local disk", ["DISK"]),
        ("s1-r1: the Keeper client takes a block number and commits", ["KC", "K"]),
        ("s1-r2: a schedule pool task pulls the log entry", ["SP"]),
        ("s1-r2: the fetch executor downloads the part over :9009", ["EX", "IS"]),
        ("any replica: merge selection adds a merge entry to the log", ["SP", "K"]),
        ("each replica: its merges and mutations executor merges", ["EX"]),
        ("each replica: the merged part commits, sources Outdated", ["TE"]),
        ("s1-r1: the SELECT reaches a protocol handler", ["PH"]),
        ("s1-r1: the query engine parses, analyzes, plans, executes", ["QE"]),
        ("s1-r1: the table engine snapshots the parts, reads granules", ["TE"]),
        ("each replica: the cleanup task deletes the Outdated parts", ["SP"]),
    ]),
    "replicated-sync": ("The 09:05 view on s1-r1 and s1-r2", [
        ("s1-r1: the INSERT reaches a protocol handler", ["PH"]),
        ("s1-r1: the insert pipeline joins the blocks", ["QE"]),
        ("s1-r1: the table engine splits, sorts and writes the part", ["TE"]),
        ("s1-r1: the part lands on the local disk", ["DISK"]),
        ("s1-r1: the Keeper client takes a block number and commits", ["KC", "K"]),
        ("s1-r2: a schedule pool task pulls the log entry", ["SP"]),
        ("s1-r2: the fetch executor downloads the part over :9009", ["EX", "IS"]),
        ("any replica: merge selection adds a merge entry to the log", ["SP", "K"]),
        ("each replica: its merges and mutations executor merges", ["EX"]),
        ("each replica: the merged part commits, sources Outdated", ["TE"]),
        ("s1-r1: the SELECT reaches a protocol handler", ["PH"]),
        ("s1-r1: the query engine parses, analyzes, plans, executes", ["QE"]),
        ("s1-r1: the table engine snapshots the parts, reads granules", ["TE"]),
        ("each replica: the cleanup task deletes the Outdated parts", ["SP"]),
    ]),
    "sharded-async": ("The 09:05 view on s1-r1 and the replicas of shard 2", [
        ("s1-r1: the INSERT reaches a protocol handler", ["PH"]),
        ("s1-r1: the rows wait, unparsed, in the async insert queue", ["AQ"]),
        ("s1-r1: the flush parses one block into the insert pipeline", ["QE"]),
        ("s1-r1: events_distributed queues the site 7 row in a file", ["TE", "DISK"]),
        ("s1-r1: the Distributed sender picks s2-r1, sends the row over :9000", ["DS", "OTHER"]),
        ("s2-r1: the block waits in the async insert queue, then flushes", ["AQ"]),
        ("s2-r1: the table engine splits, sorts and writes the part", ["TE"]),
        ("s2-r1: the Keeper client takes a block number and commits", ["KC", "K"]),
        ("s2-r2: a schedule pool task pulls the entry, the fetch executor downloads the part over :9009", ["SP", "EX", "IS"]),
        ("shard 2: merge selection adds a merge entry, each replica merges", ["SP", "EX", "TE"]),
        ("s1-r1: the SELECT reaches a protocol handler", ["PH"]),
        ("s1-r1: the query engine reads shard 1 locally, sends the query to shard 2 over :9000", ["QE", "OTHER"]),
        ("s1-r1: the query engine merges the partial states of the shards", ["QE"]),
        ("shard 2: the cleanup task deletes the Outdated parts", ["SP"]),
    ]),
    "sharded-sync": ("The 09:05 view on s1-r1 and the replicas of shard 2", [
        ("s1-r1: the INSERT reaches a protocol handler", ["PH"]),
        ("s1-r1: the insert pipeline joins the blocks", ["QE"]),
        ("s1-r1: events_distributed queues the site 7 row in a file", ["TE", "DISK"]),
        ("s1-r1: the Distributed sender picks s2-r1, sends the row over :9000", ["DS", "OTHER"]),
        ("s2-r1: the table engine splits, sorts and writes the part", ["TE"]),
        ("s2-r1: the Keeper client takes a block number and commits", ["KC", "K"]),
        ("s2-r2: a schedule pool task pulls the entry, the fetch executor downloads the part over :9009", ["SP", "EX", "IS"]),
        ("shard 2: merge selection adds a merge entry, each replica merges", ["SP", "EX", "TE"]),
        ("s1-r1: the SELECT reaches a protocol handler", ["PH"]),
        ("s1-r1: the query engine reads shard 1 locally, sends the query to shard 2 over :9000", ["QE", "OTHER"]),
        ("s1-r1: the query engine merges the partial states of the shards", ["QE"]),
        ("shard 2: the cleanup task deletes the Outdated parts", ["SP"]),
    ]),
}

YEL = "#fff2cc"
CHAR_W = 7.2  # 12px monospace


def build(title, steps, path):
    ns = {}
    exec(BASE, ns)
    out, text = ns["out"], ns["text"]
    W = ns["W"]
    text(W / 2, 28, title, anchor="middle")

    per_box = {}
    for i, (_, boxes) in enumerate(steps, 1):
        for b in boxes:
            per_box.setdefault(b, []).append(i)
    for b, nums in per_box.items():
        xr, y = ANCHOR[b]
        ws = [22 if n < 10 else 28 for n in nums]
        x = xr - sum(ws) - 4 * (len(ws) - 1)
        for n, w in zip(nums, ws):
            out.append(f'<rect x="{x}" y="{y}" width="{w}" height="20" fill="{YEL}" stroke="#000000" pointer-events="all"/>')
            text(x + w / 2, y + 14, str(n), size=12, anchor="middle")
            x += w + 4

    # legend: two columns, long lines wrap onto a second line
    lines = []
    for i, (s, _) in enumerate(steps, 1):
        label = f"{i} {s}"
        if len(label) * CHAR_W > 520:
            cut = label.rfind(",", 0, 70)
            lines.append([label[:cut + 1], label[cut + 2:]])
        else:
            lines.append([label])
    half = (sum(len(l) for l in lines) + 1) // 2
    col, row, y0 = 0, 0, 724
    used = 0
    for l in lines:
        if col == 0 and used + len(l) > half:
            col, row = 1, 0
        for k, part in enumerate(l):
            text(40 + col * 540 + (0 if k == 0 else 22), y0 + row * 20, part, size=12)
            row += 1
        used += len(l)
    H = y0 + max(half, sum(len(l) for l in lines) - half) * 20 + 10
    out.append("")
    svg = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           f'<svg xmlns="http://www.w3.org/2000/svg" style="background: transparent; background-color: transparent; color-scheme: light;" '
           f'xmlns:xlink="http://www.w3.org/1999/xlink" version="1.1" width="{W}px" height="{H}px" viewBox="0 0 {W} {H}"><defs/><g>\n'
           + "\n".join(o for o in out if o) + "\n</g></svg>\n")
    open(path, "w").write(svg)


if __name__ == "__main__":
    od = sys.argv[1]
    for name, (title, steps) in VARIANTS.items():
        build(title, steps, os.path.join(od, f"clickhouse-route-{name}.svg"))
