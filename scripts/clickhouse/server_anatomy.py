#!/usr/bin/env python3
"""ClickHouse post, 1.2: the server components diagram.

Usage: python3 scripts/clickhouse/server_anatomy.py assets/img/posts/clickhouse/clickhouse-server-anatomy.svg
then python3 scripts/svg_theme.py on the output. route.py reuses this file as its base map.

Style: .claude/internals-style-guide.md section 3 (monospace, square boxes, palette,
arrows as line + head). Query path blue, background work orange, storage green, Keeper purple.
"""
import sys

W, H = 1120, 744
BLUE, BLUE_T, BLUE_1 = "#dae8fc", "#ecf3fd", "#d2e3fb"
ORANGE, ORANGE_T, ORANGE_1 = "#ffe6cc", "#fff2e5", "#ffe1c2"
GREEN, GREEN_3 = "#d5e8d4", "#c0ddbe"
PURPLE = "#e1d5e7"
RED = "#b85450"
out = []


def rect(x, y, w, h, fill="#ffffff", dash=None):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    f = "none" if fill is None else fill
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{f}" stroke="#000000"{d} pointer-events="all"/>')


def text(x, y, s, size=14, anchor="start", fill="#000000"):
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    out.append(f'<text x="{x}" y="{y}" font-family="monospace" font-size="{size}px" text-anchor="{anchor}" fill="{fill}">{s}</text>')


def box(x, y, w, h, title, lines=(), fill="#ffffff", center=False, dash=None):
    rect(x, y, w, h, fill, dash)
    if center:
        ty = y + h / 2 + 5 - 9 * len(lines)
        text(x + w / 2, ty, title, anchor="middle")
        for i, l in enumerate(lines):
            text(x + w / 2, ty + 18 * (i + 1), l, size=12, anchor="middle")
    else:
        text(x + 14, y + 22, title)
        for i, l in enumerate(lines):
            text(x + 14, y + 44 + 18 * i, l, size=12)


def arrow(x1, y1, x2, y2, color="#000000", dash=None, label=None, lx=None, ly=None):
    """Straight horizontal or vertical arrow, head at (x2, y2)."""
    d = f' stroke-dasharray="{dash}"' if dash else ""
    if x1 == x2:  # vertical
        sgn = 1 if y2 > y1 else -1
        ey = y2 - sgn * 5.25
        out.append(f'<path d="M {x1} {y1} L {x2} {ey}" fill="none" stroke="{color}" stroke-miterlimit="10"{d}/>')
        out.append(f'<path d="M {x2} {y2} L {x2-3.5} {y2-sgn*7} L {x2} {y2-sgn*5.25} L {x2+3.5} {y2-sgn*7} Z" fill="{color}" stroke="{color}" stroke-miterlimit="10"/>')
    else:  # horizontal
        sgn = 1 if x2 > x1 else -1
        ex = x2 - sgn * 5.25
        out.append(f'<path d="M {x1} {y1} L {ex} {y2}" fill="none" stroke="{color}" stroke-miterlimit="10"{d}/>')
        out.append(f'<path d="M {x2} {y2} L {x2-sgn*7} {y2+3.5} L {x2-sgn*5.25} {y2} L {x2-sgn*7} {y2-3.5} Z" fill="{color}" stroke="{color}" stroke-miterlimit="10"/>')
    if label:
        text(lx, ly, label, size=12, anchor="middle", fill=(color if color == RED else "#000000"))


text(W / 2, 28, "ClickHouse server components", anchor="middle")

# clients
box(40, 48, 700, 40, "clients: native TCP, HTTP, MySQL, PostgreSQL", center=True)

# server process container
rect(20, 108, 1080, 488, "#ffffff")
text(34, 130, "clickhouse-server process")

# left column: query path
box(40, 146, 420, 40, "Protocol handlers: client sessions", fill=BLUE, center=True)
box(500, 146, 240, 40, "Async insert queue", fill=BLUE_1, center=True)
arrow(390, 48 + 40, 390, 146)                       # clients -> handlers
arrow(460, 166, 500, 166)                           # handlers -> async queue

rect(40, 210, 700, 92, BLUE_T)
text(54, 232, "Query engine")
stages = ["parser", "analyzer", "planner", "optimizer", "executor"]
sx = 54
for i, s in enumerate(stages):
    box(sx, 246, 120, 40, s, fill=BLUE, center=True)
    if i < len(stages) - 1:
        arrow(sx + 120, 266, sx + 136, 266)
    sx += 136
arrow(280, 186, 280, 210)                           # handlers -> query engine
arrow(650, 186, 650, 210, label="flush", lx=690, ly=202)  # async queue flush -> query engine

box(40, 326, 400, 92, "Table engines", ["MergeTree family: parts on disk", "Distributed, Memory, Buffer, ..."], fill=GREEN)
box(460, 326, 280, 92, "Integration engines", ["S3, MySQL, Kafka,", "table functions"])
arrow(240, 302, 240, 326)
arrow(600, 302, 600, 326)

# right column: background work
rect(760, 146, 320, 272, ORANGE_T)
text(774, 168, "Background")
box(774, 180, 292, 94, "Schedule pool", ["periodic table tasks:", "choose merges, pull the", "replication log, remove old parts"], fill=ORANGE)
box(774, 298, 292, 108, "Executors", ["merges and mutations", "fetches from replicas", "moves between disks", "common: partition drops, alters"], fill=ORANGE)
arrow(920, 274, 920, 298, label="tasks", lx=952, ly=290)

# bottom band: shared services (left) and cluster-only components (dashed group)
box(40, 442, 200, 134, "Shared services", ["caches,", "access control,", "backups,", "system tables", "and logs"])
rect(260, 442, 820, 134, None, dash="4 4")
text(274, 464, "with a cluster")
bw = 190
xs = [276, 478, 680, 882]
box(xs[0], 478, bw, 62, "DDL worker", ["runs ON CLUSTER"], fill=PURPLE)
box(xs[1], 478, bw, 62, "Keeper client", ["replication, DDL"], fill=PURPLE)
box(xs[2], 478, bw, 62, "Distributed sender", ["queued inserts"], fill=ORANGE_1)
box(xs[3], 478, bw, 62, "Interserver", ["endpoint :9009"], fill=BLUE_1)

# outside the process, each under what uses it
box(40, 640, 216, 44, "local disks", fill=GREEN, center=True)
box(276, 640, 392, 44, "ClickHouse Keeper", fill=PURPLE, center=True)
box(680, 640, 392, 44, "other servers", center=True)
arrow(250, 418, 250, 640, color=RED, label="parts", lx=222, ly=620)      # table engines -> disks
arrow(371, 540, 371, 640, dash="4 4")                                     # DDL worker -> Keeper
arrow(573, 540, 573, 640, dash="4 4")                                     # Keeper client -> Keeper
arrow(775, 540, 775, 640, color=RED, label="rows, :9000", lx=820, ly=620)  # sender -> shards
arrow(977, 540, 977, 640, color=RED, label="parts, :9009", lx=1024, ly=620) # interserver <-> replicas
text(W / 2, 724, "Components in the dashed box run when the server is part of a cluster.", anchor="middle")

svg = ('<?xml version="1.0" encoding="UTF-8"?>\n'
       f'<svg xmlns="http://www.w3.org/2000/svg" style="background: transparent; background-color: transparent; color-scheme: light;" '
       f'xmlns:xlink="http://www.w3.org/1999/xlink" version="1.1" width="{W}px" height="{H}px" viewBox="0 0 {W} {H}"><defs/><g>\n'
       + "\n".join(o for o in out if o) + "\n</g></svg>\n")
open(sys.argv[1], "w").write(svg)
