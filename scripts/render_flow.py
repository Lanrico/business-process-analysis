#!/usr/bin/env python3
"""Render, validate, synchronize and export business-process .drawio diagrams.

The diagram model is embedded in a Markdown document between the markers
``<!-- bpa:flow-model:start -->`` and ``<!-- bpa:flow-model:end -->`` (a fenced
JSON block), or passed as a standalone .json file.

Commands
--------
  check  <doc.md|model.json|diagram.drawio>
  render <doc.md|model.json> [-o out.drawio] [--svg-preview out.svg]
  sync   <doc.md|model.json> <existing.drawio> [-o out.drawio] [--report report.json]
  export <diagram.drawio> [-o model.json]

Standard library only. Writes uncompressed draw.io XML with stable semantic
cell ids (``n-<id>`` / ``e-<id>``) and ``data-model-*`` metadata so a later sync
can preserve manual geometry, styles and labels. Link values in the model are
relative to the source document's directory.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple
from xml.etree import ElementTree as ET

from bpa_common import (
    BpaError,
    SCHEMA_FLOW,
    atomic_write,
    cell_id,
    ensure_utf8_stdout,
    get_link,
    get_tooltip,
    holder_label,
    is_edge_label,
    iter_cells,
    load_flow_model,
    model_hash,
    model_id,
    now_iso,
    parse_drawio,
    posix,
    print_json,
    read_text,
    rel_link,
    set_holder_label,
    set_link,
    set_tooltip,
    today,
    xml_attr,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SCHEMA = SCHEMA_FLOW
MARGIN = 40
TOP = 78
H_GAP = 50
V_GAP = 54
LANE_PAD = 30
LANE_HEADER = 36
LANE_GAP = 24
LANE_MIN_W = 240
PAGE_MIN_W = 900
PAGE_MIN_H = 600

NODE_TYPES = {
    "start",
    "end",
    "process",
    "decision",
    "io",
    "subprocess",
    "note",
    "module",
    "feature",
    "actor",
    "external",
}
EDGE_KINDS = {"normal", "exception", "async"}
KINDS = {"feature", "module", "project"}

SIZES: Dict[str, Tuple[float, float]] = {
    "start": (160, 56),
    "end": (160, 56),
    "process": (180, 70),
    "decision": (180, 96),
    "io": (180, 70),
    "subprocess": (180, 70),
    "note": (220, 60),
    "module": (220, 90),
    "feature": (190, 64),
    "actor": (160, 64),
    "external": (180, 64),
}

BASE_STYLES: Dict[str, str] = {
    "start": "ellipse;whiteSpace=wrap;html=1;fillColor=#d5e8d4;strokeColor=#82b366;fontSize=12;",
    "end": "ellipse;whiteSpace=wrap;html=1;fillColor=#d5e8d4;strokeColor=#82b366;fontSize=12;",
    "process": "rounded=0;whiteSpace=wrap;html=1;fillColor=#dae8fc;strokeColor=#6c8ebf;fontSize=12;",
    "decision": "rhombus;whiteSpace=wrap;html=1;fillColor=#fff2cc;strokeColor=#d6b656;fontSize=12;",
    "io": "shape=parallelogram;perimeter=parallelogramPerimeter;whiteSpace=wrap;html=1;fillColor=#ffe6cc;strokeColor=#d79b00;fontSize=12;",
    "subprocess": "rounded=0;whiteSpace=wrap;html=1;fillColor=#e1d5e7;strokeColor=#9673a6;fontSize=12;",
    "note": "shape=note;whiteSpace=wrap;html=1;fillColor=#f5f5f5;strokeColor=#999999;align=left;verticalAlign=top;fontSize=11;",
    "module": "rounded=1;whiteSpace=wrap;html=1;fillColor=#dae8fc;strokeColor=#6c8ebf;fontStyle=1;fontSize=14;",
    "feature": "rounded=1;whiteSpace=wrap;html=1;fillColor=#ffffff;strokeColor=#6c8ebf;fontSize=12;",
    "actor": "rounded=1;whiteSpace=wrap;html=1;fillColor=#f5f5f5;strokeColor=#666666;fontSize=12;",
    "external": "rounded=1;dashed=1;whiteSpace=wrap;html=1;fillColor=#f5f5f5;strokeColor=#666666;fontSize=12;",
}

STATUS_SUFFIX = {
    "todo": "（待分析）",
    "analyzing": "（分析中）",
    "stale": "（已过期）",
    "needs_review": "（待确认）",
    "deprecated": "（已废弃）",
}

STATUS_STYLE = {
    "exception": "dashed=1;fillColor=#f8cecc;strokeColor=#b85450;fontColor=#b85450;",
    "todo": "dashed=1;fillColor=#f5f5f5;strokeColor=#999999;fontColor=#666666;",
    "analyzing": "fillColor=#fff2cc;strokeColor=#d6b656;",
    "needs_review": "fillColor=#ffe6cc;strokeColor=#d79b00;",
    "stale": "dashed=1;fillColor=#fff2cc;strokeColor=#d79b00;fontColor=#8a5a00;",
    "deprecated": "dashed=1;opacity=45;strokeColor=#999999;fontColor=#888888;",
}

EDGE_BASE = (
    "edgeStyle=orthogonalEdgeStyle;rounded=1;orthogonalLoop=1;jettySize=auto;"
    "html=1;endArrow=block;endSize=8;labelBackgroundColor=#ffffff;fontSize=11;"
)
EDGE_STYLE_BY_KIND = {
    "normal": EDGE_BASE,
    "exception": EDGE_BASE + "dashed=1;strokeColor=#b85450;fontColor=#b85450;",
    "async": EDGE_BASE + "dashed=1;strokeColor=#666666;fontColor=#666666;",
}


# ---------------------------------------------------------------------------
# Model normalization and validation
# ---------------------------------------------------------------------------

def _num(value: Any, default: Optional[float] = None) -> Optional[float]:
    if value is None or value == "":
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _node_label(node: Dict[str, Any]) -> str:
    node_type = node.get("type", "process")
    base = str(node.get("label") or node.get("id") or "").strip()
    if node_type in ("module", "feature"):
        suffix = STATUS_SUFFIX.get(str(node.get("status") or ""), "")
        if suffix and not base.endswith(suffix):
            base = base + "\n" + suffix
    return base


def node_style(node: Dict[str, Any]) -> str:
    node_type = str(node.get("type") or "process")
    style = BASE_STYLES.get(node_type, BASE_STYLES["process"])
    status = str(node.get("status") or "")
    extra = STATUS_STYLE.get(status, "")
    if extra:
        style = style + extra
    if node.get("style"):
        style = str(node["style"])
    return style


def normalize_model(raw: Dict[str, Any], link_base: Optional[Path] = None) -> Tuple[Dict[str, Any], List[str], List[str]]:
    """Return (normalized model, errors, warnings)."""
    errors: List[str] = []
    warnings: List[str] = []

    if not isinstance(raw, dict):
        return {}, ["流程图模型顶层必须是对象"], warnings

    schema = raw.get("schema")
    if schema and schema != SCHEMA:
        warnings.append(f"模型 schema 为 {schema!r}，当前脚本按 {SCHEMA} 处理")
    kind = str(raw.get("kind") or "feature")
    if kind not in KINDS:
        errors.append(f"未知的 kind: {kind!r}（允许 {', '.join(sorted(KINDS))}）")
        kind = "feature"
    title = str(raw.get("title") or "").strip() or "未命名流程"
    direction = str(raw.get("direction") or "TB").upper()
    if direction not in ("TB", "LR"):
        warnings.append(f"direction={direction!r} 不支持，按 TB 处理")
        direction = "TB"

    # lanes
    lanes: List[Dict[str, Any]] = []
    lane_ids: set[str] = set()
    for item in raw.get("lanes") or []:
        if not isinstance(item, dict):
            warnings.append("lanes 中存在非对象项，已忽略")
            continue
        lane_id = str(item.get("id") or "").strip()
        if not lane_id:
            lane_id = re.sub(r"[^a-z0-9]+", "-", str(item.get("label") or "lane").lower()).strip("-") or "lane"
        if lane_id in lane_ids:
            errors.append(f"lane id 重复: {lane_id}")
            continue
        lane_ids.add(lane_id)
        lanes.append(
            {
                "id": lane_id,
                "label": str(item.get("label") or lane_id),
                "width": _num(item.get("width")),
            }
        )

    # nodes
    nodes: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()
    for idx, item in enumerate(raw.get("nodes") or []):
        if not isinstance(item, dict):
            errors.append(f"nodes[{idx}] 不是对象")
            continue
        node_id = str(item.get("id") or "").strip()
        if not node_id:
            errors.append(f"nodes[{idx}] 缺少 id")
            continue
        if node_id in ("0", "1"):
            errors.append(f"节点 id 不能使用 drawio 保留值: {node_id}")
            continue
        if not re.match(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$", node_id):
            errors.append(f"节点 id 只允许字母/数字/下划线/点/连字符: {node_id!r}")
            continue
        if node_id in seen_ids:
            errors.append(f"节点 id 重复: {node_id}")
            continue
        seen_ids.add(node_id)
        node_type = str(item.get("type") or "process").strip().lower()
        if node_type not in NODE_TYPES:
            warnings.append(f"节点 {node_id} 的类型 {node_type!r} 未知，按 process 处理")
            node_type = "process"
        label = str(item.get("label") or node_id).strip()
        lane = str(item.get("lane") or "").strip() or None
        if lane and lane not in lane_ids:
            warnings.append(f"节点 {node_id} 引用了不存在的 lane {lane!r}")
            lane = None
        status = str(item.get("status") or "").strip()
        if not status:
            status = "todo" if node_type in ("module", "feature") else "normal"
        if node_type in ("module", "feature") and status not in {
            "todo", "analyzing", "documented", "diagrammed", "needs_review", "stale", "deprecated", "active", "normal"
        }:
            warnings.append(f"节点 {node_id} 的 status={status!r} 不是已知功能状态")
        width = _num(item.get("width"))
        height = _num(item.get("height"))
        default_w, default_h = SIZES.get(node_type, (180, 70))
        nodes.append(
            {
                "id": node_id,
                "label": label,
                "type": node_type,
                "lane": lane,
                "status": status,
                "row": _num(item.get("row")),
                "col": _num(item.get("col")),
                "x": _num(item.get("x")),
                "y": _num(item.get("y")),
                "width": width or default_w,
                "height": height or default_h,
                "link": str(item["link"]).strip() if item.get("link") else "",
                "description": str(item.get("description") or "").strip(),
                "style": str(item["style"]).strip() if item.get("style") else "",
            }
        )

    # edges
    edges: List[Dict[str, Any]] = []
    edge_ids: set[str] = set()
    node_ids = {n["id"] for n in nodes}
    for idx, item in enumerate(raw.get("edges") or []):
        if not isinstance(item, dict):
            errors.append(f"edges[{idx}] 不是对象")
            continue
        source = str(item.get("from") or item.get("source") or "").strip()
        target = str(item.get("to") or item.get("target") or "").strip()
        if not source or not target:
            errors.append(f"edges[{idx}] 缺少 from/to")
            continue
        if source not in node_ids:
            errors.append(f"边 {item.get('id') or idx} 的 from={source!r} 不存在")
            continue
        if target not in node_ids:
            errors.append(f"边 {item.get('id') or idx} 的 to={target!r} 不存在")
            continue
        if source == target:
            warnings.append(f"边 {item.get('id') or idx} 是自环（{source}）")
        edge_id = str(item.get("id") or "").strip()
        if not edge_id:
            edge_id = f"e-{source}-{target}"
        base_id = edge_id
        n = 2
        while edge_id in edge_ids:
            edge_id = f"{base_id}-{n}"
            n += 1
        edge_ids.add(edge_id)
        kind = str(item.get("kind") or "normal").strip().lower()
        if kind not in EDGE_KINDS:
            warnings.append(f"边 {edge_id} 的 kind={kind!r} 未知，按 normal 处理")
            kind = "normal"
        points: List[Tuple[float, float]] = []
        for point in item.get("points") or []:
            if isinstance(point, dict):
                px, py = _num(point.get("x")), _num(point.get("y"))
            elif isinstance(point, (list, tuple)) and len(point) >= 2:
                px, py = _num(point[0]), _num(point[1])
            else:
                continue
            if px is not None and py is not None:
                points.append((px, py))
        edges.append(
            {
                "id": edge_id,
                "from": source,
                "to": target,
                "label": str(item.get("label") or "").strip(),
                "kind": kind,
                "points": points,
            }
        )

    # structural checks
    if kind == "feature":
        if not any(n["type"] == "start" for n in nodes):
            errors.append("feature 流程图至少需要一个 type=start 节点")
        if not any(n["type"] == "end" for n in nodes):
            errors.append("feature 流程图至少需要一个 type=end 节点")

    outgoing: Dict[str, List[Dict[str, Any]]] = {n["id"]: [] for n in nodes}
    incoming: Dict[str, List[Dict[str, Any]]] = {n["id"]: [] for n in nodes}
    for edge in edges:
        outgoing[edge["from"]].append(edge)
        incoming[edge["to"]].append(edge)
    for node in nodes:
        nid = node["id"]
        if node["type"] == "decision":
            outs = outgoing[nid]
            if len(outs) < 2:
                warnings.append(f"判断节点 {nid} 少于 2 条出边，分支可能不完整")
            for edge in outs:
                if not edge["label"]:
                    warnings.append(f"判断节点 {nid} 的出边 {edge['id']} 没有标签（建议写“是/否”）")
        if node["type"] not in ("note", "start", "end") and not outgoing[nid] and not incoming[nid]:
            # Overview diagrams often contain a single feature/module node on
            # purpose; only warn for process nodes in a feature flow.
            if kind == "feature" and node["type"] not in ("module", "feature", "actor", "external"):
                warnings.append(f"节点 {nid} 没有关联边，可能是孤立节点")

    # links are relative to the source document's directory
    if link_base is not None:
        for node in nodes:
            link = node.get("link") or ""
            if not link or re.match(r"^(https?:|mailto:|data:|#)", link):
                continue
            target = (link_base / link).resolve()
            if not target.exists():
                warnings.append(f"节点 {node['id']} 的 link 目标不存在: {link}（相对 {posix(link_base)}）")

    model = {
        "schema": SCHEMA,
        "kind": kind,
        "title": title,
        "direction": direction,
        "subtitle": str(raw.get("subtitle") or "").strip(),
        "lanes": lanes,
        "nodes": nodes,
        "edges": edges,
    }
    return model, errors, warnings


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------

@dataclass
class Placed:
    node: Dict[str, Any]
    x: float
    y: float
    w: float
    h: float
    parent: str = "1"
    lane: Optional[str] = None
    abs_x: float = 0.0
    abs_y: float = 0.0


@dataclass
class LaneBox:
    lane: Dict[str, Any]
    x: float
    y: float
    w: float
    h: float


def _compute_ranks(nodes: List[Dict[str, Any]], edges: List[Dict[str, Any]]) -> Dict[str, int]:
    """Longest-path rank from sources; cycle-safe via visit tracking."""
    preds: Dict[str, List[str]] = {n["id"]: [] for n in nodes}
    for edge in edges:
        preds[edge["to"]].append(edge["from"])
    memo: Dict[str, int] = {}

    def rank(nid: str, visiting: set[str]) -> int:
        if nid in memo:
            return memo[nid]
        if nid in visiting:
            return 0
        visiting = visiting | {nid}
        if not preds.get(nid):
            value = 0
        else:
            value = 1 + max(rank(p, visiting) for p in preds[nid])
        memo[nid] = value
        return value

    for node in nodes:
        rank(node["id"], set())
    return memo


def layout_model(model: Dict[str, Any]) -> Tuple[List[Placed], List[LaneBox], Dict[str, float]]:
    nodes = model["nodes"]
    lanes = model["lanes"]
    ranks = _compute_ranks(nodes, model["edges"])

    # Determine row/col for nodes that do not have explicit x/y.
    row_of: Dict[str, float] = {}
    col_of: Dict[str, float] = {}
    for node in nodes:
        nid = node["id"]
        row_of[nid] = node["row"] if node["row"] is not None else float(ranks.get(nid, 0))
        if node["col"] is not None:
            col_of[nid] = node["col"]
    # Auto columns: per (lane,row), preserve model order, skip explicit cols.
    groups: Dict[Tuple[Optional[str], float], List[Dict[str, Any]]] = {}
    for node in nodes:
        if node["x"] is not None and node["y"] is not None:
            continue
        key = (node.get("lane") if lanes else None, row_of[node["id"]])
        groups.setdefault(key, []).append(node)
    for (_, _), group in groups.items():
        used = {int(col_of[n["id"]]) for n in group if n["id"] in col_of}
        next_col = 0
        for node in group:
            nid = node["id"]
            if nid in col_of:
                continue
            while next_col in used:
                next_col += 1
            col_of[nid] = float(next_col)
            used.add(next_col)
            next_col += 1

    # Row heights and offsets (global, so rows align across lanes).
    row_values = sorted({row_of[n["id"]] for n in nodes if not (n["x"] is not None and n["y"] is not None)})
    row_h: Dict[float, float] = {}
    for row in row_values:
        row_h[row] = max(
            (n["height"] for n in nodes if row_of[n["id"]] == row and not (n["x"] is not None and n["y"] is not None)),
            default=70,
        )
    row_y: Dict[float, float] = {}
    content_top = TOP + (LANE_HEADER + LANE_PAD if lanes else 0)
    cursor = content_top
    for row in row_values:
        row_y[row] = cursor
        cursor += row_h[row] + V_GAP

    # Per-lane column widths.
    lane_col_w: Dict[str, Dict[int, float]] = {}
    for lane in lanes:
        lane_col_w[lane["id"]] = {}
    for node in nodes:
        if node["x"] is not None and node["y"] is not None:
            continue
        lane_id = node.get("lane") if lanes else None
        if lane_id:
            col = int(col_of[node["id"]])
            lane_col_w[lane_id][col] = max(lane_col_w[lane_id].get(col, 0), node["width"])
    # No lanes: global column widths.
    global_col_w: Dict[int, float] = {}
    if not lanes:
        for node in nodes:
            if node["x"] is not None and node["y"] is not None:
                continue
            col = int(col_of[node["id"]])
            global_col_w[col] = max(global_col_w.get(col, 0), node["width"])

    def col_x_map(col_widths: Dict[int, float]) -> Dict[int, float]:
        out: Dict[int, float] = {}
        cur = MARGIN
        for col in sorted(col_widths):
            out[col] = cur
            cur += col_widths[col] + H_GAP
        return out

    lane_boxes: List[LaneBox] = []
    lane_x: Dict[str, float] = {}
    lane_w: Dict[str, float] = {}
    if lanes:
        x_cursor = MARGIN
        for lane in lanes:
            widths = lane_col_w.get(lane["id"], {})
            content_w = sum(widths.values()) + H_GAP * max(0, len(widths) - 1)
            width = max(LANE_MIN_W, content_w + 2 * LANE_PAD, lane.get("width") or 0)
            lane_x[lane["id"]] = x_cursor
            lane_w[lane["id"]] = width
            x_cursor += width + LANE_GAP
        content_bottom = max(
            [row_y[r] + row_h[r] for r in row_values] + [content_top]
        )
        for lane in lanes:
            lane_boxes.append(
                LaneBox(
                    lane=lane,
                    x=lane_x[lane["id"]],
                    y=TOP,
                    w=lane_w[lane["id"]],
                    h=content_bottom - TOP + LANE_PAD,
                )
            )

    placed: List[Placed] = []
    for node in nodes:
        nid = node["id"]
        w, h = float(node["width"]), float(node["height"])
        if node["x"] is not None and node["y"] is not None:
            p = Placed(node=node, x=float(node["x"]), y=float(node["y"]), w=w, h=h, parent="1")
            p.abs_x, p.abs_y = p.x, p.y
            placed.append(p)
            continue
        row = row_of[nid]
        col = int(col_of[nid])
        lane_id = node.get("lane") if lanes else None
        if lanes and lane_id:
            widths = lane_col_w.get(lane_id, {})
            xmap = col_x_map(widths)
            x = lane_x[lane_id] + LANE_PAD + xmap.get(col, LANE_PAD)
            y = row_y[row] + (row_h[row] - h) / 2
            p = Placed(node=node, x=x - lane_x[lane_id], y=y - TOP, w=w, h=h,
                       parent=f"lane-{lane_id}", lane=lane_id)
            p.abs_x, p.abs_y = x, y
            placed.append(p)
        else:
            xmap = col_x_map(global_col_w)
            x = xmap.get(col, MARGIN)
            y = row_y[row] + (row_h[row] - h) / 2
            p = Placed(node=node, x=x, y=y, w=w, h=h, parent="1")
            p.abs_x, p.abs_y = x, y
            placed.append(p)

    # Bounds
    max_x = 0.0
    max_y = 0.0
    for p in placed:
        max_x = max(max_x, p.abs_x + p.w)
        max_y = max(max_y, p.abs_y + p.h)
    for box in lane_boxes:
        max_x = max(max_x, box.x + box.w)
        max_y = max(max_y, box.y + box.h)
    bounds = {
        "width": max(PAGE_MIN_W, max_x + MARGIN),
        "height": max(PAGE_MIN_H, max_y + 140),
        "max_x": max_x,
        "max_y": max_y,
    }
    return placed, lane_boxes, bounds


# ---------------------------------------------------------------------------
# Edge geometry
# ---------------------------------------------------------------------------

def _edge_points(edge: Dict[str, Any], placed: Dict[str, Placed]) -> Tuple[str, Dict[str, str], List[Tuple[float, float]]]:
    """Return (edge_style, pin_style_dict, waypoints)."""
    source = placed[edge["from"]]
    target = placed[edge["to"]]
    kind = edge.get("kind") or "normal"
    style = EDGE_STYLE_BY_KIND.get(kind, EDGE_BASE)
    pins: Dict[str, str] = {}
    points: List[Tuple[float, float]] = list(edge.get("points") or [])

    sx, sy = source.abs_x, source.abs_y
    tx, ty = target.abs_x, target.abs_y
    scx, scy = sx + source.w / 2, sy + source.h / 2
    tcx, tcy = tx + target.w / 2, ty + target.h / 2

    is_decision = source.node.get("type") == "decision"
    if is_decision and ty >= sy + source.h * 0.5:
        # Straight diagonal from the lower-left/right edge midpoint to the
        # target top center; avoids the elbow crossing the diamond interior.
        label = (edge.get("label") or "").lower()
        left = bool(re.search(r"(否|no|n\b|失败|异常|拒绝|取消)", label)) or kind == "exception"
        style = "edgeStyle=none;html=1;endArrow=block;endSize=8;labelBackgroundColor=#ffffff;fontSize=11;"
        if kind == "exception":
            style += "dashed=1;strokeColor=#b85450;fontColor=#b85450;"
        elif kind == "async":
            style += "dashed=1;strokeColor=#666666;fontColor=#666666;"
        pins.update(
            {
                "exitX": "0.25" if left else "0.75",
                "exitY": "0.75",
                "exitDx": "0",
                "exitDy": "0",
                "entryX": "0.5",
                "entryY": "0",
                "entryDx": "0",
                "entryDy": "0",
            }
        )
        return style, pins, points

    if ty > sy + source.h * 0.55 and abs(tcx - scx) < max(source.w, target.w) * 0.9:
        pins.update({"exitX": "0.5", "exitY": "1", "exitDx": "0", "exitDy": "0",
                     "entryX": "0.5", "entryY": "0", "entryDx": "0", "entryDy": "0"})
    elif ty + target.h < sy + source.h * 0.45:
        # Back edge: route around the right side.
        pins.update({"exitX": "1", "exitY": "0.5", "exitDx": "0", "exitDy": "0",
                     "entryX": "1", "entryY": "0.5", "entryDx": "0", "entryDy": "0"})
        right = max(sx + source.w, tx + target.w) + 40
        points = [(right, scy), (right, tcy)] + points
    elif tcx >= scx:
        pins.update({"exitX": "1", "exitY": "0.5", "exitDx": "0", "exitDy": "0",
                     "entryX": "0", "entryY": "0.5", "entryDx": "0", "entryDy": "0"})
    else:
        pins.update({"exitX": "0", "exitY": "0.5", "exitDx": "0", "exitDy": "0",
                     "entryX": "1", "entryY": "0.5", "entryDx": "0", "entryDy": "0"})
    return style, pins, points


# ---------------------------------------------------------------------------
# Render .drawio
# ---------------------------------------------------------------------------

def _node_cell_xml(placed: Placed, output_path: Path, link_base: Optional[Path]) -> str:
    node = placed.node
    nid = node["id"]
    label = _node_label(node)
    style = node_style(node)
    link = resolve_link(node.get("link") or "", link_base, output_path)
    tooltip = node.get("description") or ""
    data_attrs = {
        "data-model-id": nid,
        "data-model-type": node["type"],
        "data-source-label": label,
        "data-source-style": style,
        "data-status": node.get("status") or "",
    }
    attrs = " ".join(f'{k}="{xml_attr(v)}"' for k, v in data_attrs.items() if v)
    geom = (
        f'<mxGeometry x="{placed.x:.0f}" y="{placed.y:.0f}" '
        f'width="{placed.w:.0f}" height="{placed.h:.0f}" as="geometry" />'
    )
    if link or tooltip:
        wrapper_attrs = f'id="n-{xml_attr(nid)}" label="{xml_attr(label)}"'
        if link:
            wrapper_attrs += f' link="{xml_attr(link)}"'
        if tooltip:
            wrapper_attrs += f' tooltip="{xml_attr(tooltip)}"'
        return (
            f'        <UserObject {wrapper_attrs}>\n'
            f'          <mxCell style="{xml_attr(style)}" vertex="1" parent="{xml_attr(placed.parent)}" {attrs}>\n'
            f'            {geom}\n'
            f'          </mxCell>\n'
            f'        </UserObject>'
        )
    return (
        f'        <mxCell id="n-{xml_attr(nid)}" value="{xml_attr(label)}" '
        f'style="{xml_attr(style)}" vertex="1" parent="{xml_attr(placed.parent)}" {attrs}>\n'
        f'          {geom}\n'
        f'        </mxCell>'
    )


def _edge_cell_xml(edge: Dict[str, Any], placed: Dict[str, Placed]) -> str:
    style, pins, points = _edge_points(edge, placed)
    if pins:
        style += "".join(f"{k}={v};" for k, v in pins.items())
    geom_parts = []
    if points:
        pts = "".join(f'<mxPoint x="{x:.0f}" y="{y:.0f}" />' for x, y in points)
        geom_parts.append(f'<Array as="points">{pts}</Array>')
    geometry = f'<mxGeometry relative="1" as="geometry">{"".join(geom_parts)}</mxGeometry>'
    return (
        f'        <mxCell id="e-{xml_attr(edge["id"])}" value="{xml_attr(edge.get("label") or "")}" '
        f'style="{xml_attr(style)}" edge="1" parent="1" '
        f'source="n-{xml_attr(edge["from"])}" target="n-{xml_attr(edge["to"])}" '
        f'data-model-id="{xml_attr(edge["id"])}" data-kind="{xml_attr(edge.get("kind") or "normal")}" '
        f'data-source-label="{xml_attr(edge.get("label") or "")}" data-source-style="{xml_attr(style)}">\n'
        f'          {geometry}\n'
        f'        </mxCell>'
    )


def resolve_link(link: str, link_base: Optional[Path], output_path: Path) -> str:
    if not link:
        return ""
    if re.match(r"^(https?:|mailto:|data:|#)", link):
        return link
    if link_base is not None:
        target = (link_base / link).resolve()
        return rel_link(target, output_path)
    return posix(link)


def _legend_text(model: Dict[str, Any]) -> str:
    types = {n["type"] for n in model["nodes"]}
    statuses = {n.get("status") for n in model["nodes"]}
    parts: List[str] = []
    if types & {"start", "end"}:
        parts.append("绿=开始/结束")
    if "process" in types:
        parts.append("蓝=业务步骤")
    if "decision" in types:
        parts.append("黄=判断")
    if "io" in types:
        parts.append("橙=输入/输出")
    if "subprocess" in types:
        parts.append("紫=子流程")
    if any(e.get("kind") == "exception" for e in model["edges"]):
        parts.append("红虚线=异常")
    if "todo" in statuses:
        parts.append("灰=待分析")
    if "stale" in statuses:
        parts.append("橙虚线=已过期")
    return "图例： " + " · ".join(parts) if parts else ""


def render_drawio(model: Dict[str, Any], output_path: Path, link_base: Optional[Path] = None) -> Dict[str, Any]:
    placed_list, lane_boxes, bounds = layout_model(model)
    placed = {p.node["id"]: p for p in placed_list}
    h = model_hash(model)
    page_w = max(PAGE_MIN_W, bounds["width"])
    page_h = max(PAGE_MIN_H, bounds["height"])

    cells: List[str] = []
    # Lanes first (containers), then nodes.
    for box in lane_boxes:
        lane = box.lane
        style = (
            "swimlane;html=1;startSize=36;horizontal=1;collapsible=0;"
            "fillColor=none;strokeColor=#999999;rounded=0;fontStyle=1;fontSize=13;"
        )
        cells.append(
            f'        <mxCell id="lane-{xml_attr(lane["id"])}" value="{xml_attr(lane["label"])}" '
            f'style="{xml_attr(style)}" vertex="1" parent="1" data-model-lane="{xml_attr(lane["id"])}">\n'
            f'          <mxGeometry x="{box.x:.0f}" y="{box.y:.0f}" width="{box.w:.0f}" height="{box.h:.0f}" as="geometry" />\n'
            f'        </mxCell>'
        )
    for p in placed_list:
        cells.append(_node_cell_xml(p, output_path, link_base))
    for edge in model["edges"]:
        cells.append(_edge_cell_xml(edge, placed))

    title_parts = [model["title"]]
    if model.get("subtitle"):
        title_parts.append(model["subtitle"])
    else:
        kind_label = {"feature": "功能流程", "module": "模块功能地图", "project": "项目业务总览"}.get(model["kind"], "流程图")
        title_parts.append(kind_label)
    title = " · ".join(title_parts)
    legend = _legend_text(model)
    footer = f"生成：business-process-analysis · {today()} · model {h} · 可手动编辑；再次同步会保留手工调整"

    cells.append(
        f'        <mxCell id="bpa-title" value="{xml_attr(title)}" '
        f'style="text;html=1;align=left;verticalAlign=middle;fontSize=20;fontStyle=1;fontColor=#17202a;" '
        f'vertex="1" parent="1"><mxGeometry x="40" y="16" width="{page_w - 80:.0f}" height="34" as="geometry" /></mxCell>'
    )
    if legend:
        cells.append(
            f'        <mxCell id="bpa-legend" value="{xml_attr(legend)}" '
            f'style="text;html=1;align=left;verticalAlign=middle;fontSize=11;fontColor=#555555;" '
            f'vertex="1" parent="1"><mxGeometry x="40" y="{bounds["height"] - 80:.0f}" width="{page_w - 80:.0f}" height="22" as="geometry" /></mxCell>'
        )
    cells.append(
        f'        <mxCell id="bpa-footer" value="{xml_attr(footer)}" '
        f'style="text;html=1;align=left;verticalAlign=middle;fontSize=10;fontColor=#888888;" '
        f'vertex="1" parent="1"><mxGeometry x="40" y="{bounds["height"] - 54:.0f}" width="{page_w - 80:.0f}" height="20" as="geometry" /></mxCell>'
    )
    cells.append(
        '        <mxCell id="bpa-meta" value="" '
        'style="text;html=1;strokeColor=none;fillColor=none;align=left;verticalAlign=top;whiteSpace=wrap;rounded=0;visible=0;" '
        f'vertex="1" parent="1" data-bpa-model-hash="{xml_attr(h)}">'
        '<mxGeometry x="0" y="0" width="10" height="10" as="geometry" /></mxCell>'
    )

    body = "\n".join(cells)
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<mxfile host="business-process-analysis" modified="{xml_attr(now_iso())}" '
        'agent="business-process-analysis" version="0.1.0">\n'
        f'  <diagram id="bpa-page" name="{xml_attr(model["title"])}">\n'
        f'    <mxGraphModel dx="1200" dy="900" grid="1" gridSize="10" guides="1" tooltips="1" '
        f'connect="1" arrows="1" fold="1" page="1" pageScale="1" pageWidth="{page_w:.0f}" '
        f'pageHeight="{page_h:.0f}" math="0" shadow="0">\n'
        '      <root>\n'
        '        <mxCell id="0" />\n'
        '        <mxCell id="1" parent="0" />\n'
        f'{body}\n'
        '      </root>\n'
        '    </mxGraphModel>\n'
        '  </diagram>\n'
        '</mxfile>\n'
    )
    atomic_write(output_path, xml)
    return {
        "ok": True,
        "output": posix(output_path),
        "hash": h,
        "nodes": len(model["nodes"]),
        "edges": len(model["edges"]),
        "lanes": len(model["lanes"]),
        "page": {"width": round(page_w), "height": round(page_h)},
    }


# ---------------------------------------------------------------------------
# SVG preview
# ---------------------------------------------------------------------------

def _svg_escape(text: str) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _wrap(text: str, max_units: float = 16.0) -> List[str]:
    lines: List[str] = []
    for raw_line in str(text).split("\n"):
        current = ""
        units = 0.0
        for ch in raw_line:
            w = 1.0 if ord(ch) > 127 else 0.55
            if units + w > max_units and current:
                lines.append(current)
                current = ""
                units = 0.0
            current += ch
            units += w
        lines.append(current or " ")
    return lines


def _svg_node(p: Placed) -> str:
    node = p.node
    ntype = node["type"]
    status = node.get("status") or ""
    fill = "#dae8fc"
    stroke = "#6c8ebf"
    if ntype in ("start", "end"):
        fill, stroke = "#d5e8d4", "#82b366"
    elif ntype == "decision":
        fill, stroke = "#fff2cc", "#d6b656"
    elif ntype == "io":
        fill, stroke = "#ffe6cc", "#d79b00"
    elif ntype == "subprocess":
        fill, stroke = "#e1d5e7", "#9673a6"
    elif ntype in ("actor", "external"):
        fill, stroke = "#f5f5f5", "#666666"
    if status in ("todo", "deprecated"):
        fill, stroke = "#f5f5f5", "#999999"
    elif status in ("stale", "needs_review"):
        fill, stroke = "#fff2cc", "#d79b00"
    elif status == "exception":
        fill, stroke = "#f8cecc", "#b85450"
    dash = ' stroke-dasharray="6 4"' if status in ("todo", "deprecated", "stale", "exception") else ""
    x, y, w, h = p.abs_x, p.abs_y, p.w, p.h
    if ntype in ("start", "end"):
        shape = f'<ellipse cx="{x + w / 2:.0f}" cy="{y + h / 2:.0f}" rx="{w / 2:.0f}" ry="{h / 2:.0f}" fill="{fill}" stroke="{stroke}" stroke-width="1.5"{dash}/>'
    elif ntype == "decision":
        points = f"{x + w / 2:.0f},{y:.0f} {x + w:.0f},{y + h / 2:.0f} {x + w / 2:.0f},{y + h:.0f} {x:.0f},{y + h / 2:.0f}"
        shape = f'<polygon points="{points}" fill="{fill}" stroke="{stroke}" stroke-width="1.5"{dash}/>'
    elif ntype == "io":
        skew = 18
        points = f"{x + skew:.0f},{y:.0f} {x + w:.0f},{y:.0f} {x + w - skew:.0f},{y + h:.0f} {x:.0f},{y + h:.0f}"
        shape = f'<polygon points="{points}" fill="{fill}" stroke="{stroke}" stroke-width="1.5"{dash}/>'
    else:
        rx = 8 if ntype in ("module", "feature", "actor", "external") else 0
        shape = f'<rect x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="1.5"{dash}/>'
    lines = _wrap(_node_label(node), max(8, w / 12))
    total = len(lines) * 16
    text_parts = []
    start_y = y + h / 2 - total / 2 + 12
    for i, line in enumerate(lines):
        text_parts.append(
            f'<text x="{x + w / 2:.0f}" y="{start_y + i * 16:.0f}" text-anchor="middle" '
            f'font-size="12" fill="#17202a">{_svg_escape(line)}</text>'
        )
    return shape + "".join(text_parts)


def _svg_edge(edge: Dict[str, Any], placed: Dict[str, Placed]) -> str:
    source = placed[edge["from"]]
    target = placed[edge["to"]]
    kind = edge.get("kind") or "normal"
    color = "#b85450" if kind == "exception" else ("#666666" if kind == "async" else "#65717e")
    dash = ' stroke-dasharray="6 4"' if kind in ("exception", "async") else ""
    is_decision = source.node.get("type") == "decision"
    sx, sy = source.abs_x, source.abs_y
    tx, ty = target.abs_x, target.abs_y
    if is_decision and ty >= sy + source.h * 0.5:
        label = (edge.get("label") or "").lower()
        left = bool(re.search(r"(否|no|n\b|失败|异常|拒绝|取消)", label)) or kind == "exception"
        x1 = sx + source.w * (0.25 if left else 0.75)
        y1 = sy + source.h * 0.75
        x2 = tx + target.w / 2
        y2 = ty
        points = [(x1, y1), (x2, y2)]
    else:
        scx, scy = sx + source.w / 2, sy + source.h / 2
        tcx, tcy = tx + target.w / 2, ty + target.h / 2
        if ty > sy + source.h * 0.55 and abs(tcx - scx) < max(source.w, target.w) * 0.9:
            points = [(scx, sy + source.h), (scx, (sy + source.h + ty) / 2), (tcx, (sy + source.h + ty) / 2), (tcx, ty)]
        elif ty + target.h < sy + source.h * 0.45:
            right = max(sx + source.w, tx + target.w) + 40
            points = [(sx + source.w, scy), (right, scy), (right, tcy), (tx + target.w, tcy)]
        elif tcx >= scx:
            points = [(sx + source.w, scy), ((sx + source.w + tx) / 2, scy), ((sx + source.w + tx) / 2, tcy), (tx, tcy)]
        else:
            points = [(sx, scy), ((sx + tx + target.w) / 2, scy), ((sx + tx + target.w) / 2, tcy), (tx + target.w, tcy)]
    if edge.get("points"):
        points = list(edge["points"]) + [points[-1]]
    path = " ".join(f"{x:.0f},{y:.0f}" for x, y in points)
    label = edge.get("label") or ""
    label_svg = ""
    if label:
        mx = (points[0][0] + points[-1][0]) / 2
        my = (points[0][1] + points[-1][1]) / 2
        label_svg = (
            f'<text x="{mx:.0f}" y="{my - 4:.0f}" text-anchor="middle" font-size="11" fill="{color}" '
            f'stroke="#ffffff" stroke-width="3" paint-order="stroke">{_svg_escape(label)}</text>'
        )
    return (
        f'<polyline points="{path}" fill="none" stroke="{color}" stroke-width="1.6"{dash} '
        f'marker-end="url(#arrow-{kind})" />' + label_svg
    )


def render_svg(model: Dict[str, Any], output_path: Path, link_base: Optional[Path] = None) -> Dict[str, Any]:
    placed_list, lane_boxes, bounds = layout_model(model)
    placed = {p.node["id"]: p for p in placed_list}
    w = max(PAGE_MIN_W, bounds["width"])
    h = max(PAGE_MIN_H, bounds["height"])
    parts: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="{h:.0f}" '
        f'viewBox="0 0 {w:.0f} {h:.0f}" font-family="system-ui, -apple-system, Segoe UI, sans-serif">',
        "<defs>",
    ]
    for kind, color in (("normal", "#65717e"), ("exception", "#b85450"), ("async", "#666666")):
        parts.append(
            f'<marker id="arrow-{kind}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            f'<path d="M 0 0 L 10 5 L 0 10 z" fill="{color}" /></marker>'
        )
    parts.append("</defs>")
    parts.append(f'<rect x="0" y="0" width="{w:.0f}" height="{h:.0f}" fill="#ffffff" />')
    for box in lane_boxes:
        parts.append(
            f'<rect x="{box.x:.0f}" y="{box.y:.0f}" width="{box.w:.0f}" height="{box.h:.0f}" '
            f'fill="none" stroke="#999999" stroke-width="1.2" stroke-dasharray="6 4" />'
        )
        parts.append(
            f'<text x="{box.x + 12:.0f}" y="{box.y + 23:.0f}" font-size="13" font-weight="600" fill="#555555">'
            f'{_svg_escape(box.lane["label"])}</text>'
        )
    for edge in model["edges"]:
        parts.append(_svg_edge(edge, placed))
    for p in placed_list:
        parts.append(_svg_node(p))
    title_parts = [model["title"]]
    if model.get("subtitle"):
        title_parts.append(model["subtitle"])
    title = " · ".join(title_parts)
    parts.append(
        f'<text x="40" y="40" font-size="20" font-weight="700" fill="#17202a">{_svg_escape(title)}</text>'
    )
    legend = _legend_text(model)
    if legend:
        parts.append(
            f'<text x="40" y="{h - 72:.0f}" font-size="11" fill="#555555">{_svg_escape(legend)}</text>'
        )
    parts.append(
        f'<text x="40" y="{h - 46:.0f}" font-size="10" fill="#888888">'
        f'生成：business-process-analysis · {today()} · model {model_hash(model)} · 可手动编辑</text>'
    )
    parts.append("</svg>")
    atomic_write(output_path, "\n".join(parts) + "\n")
    return {"ok": True, "output": posix(output_path), "width": round(w), "height": round(h)}


# ---------------------------------------------------------------------------
# drawio XML validation
# ---------------------------------------------------------------------------

def validate_drawio(path: Path, link_base: Optional[Path] = None) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []
    try:
        _, _, model = parse_drawio(path)
    except BpaError as exc:
        return [str(exc)], warnings
    root = model.find("root")
    if root is None:
        return ["drawio 缺少 <root>"], warnings
    rows = iter_cells(model)
    if not rows:
        return ["drawio 没有可识别的 cell"], warnings
    ids: Dict[str, int] = {}
    cell_by_id: Dict[str, Tuple[ET.Element, ET.Element]] = {}
    for holder, cell in rows:
        cid = cell_id(holder, cell)
        if not cid:
            warnings.append("存在没有 id 的 cell")
            continue
        ids[cid] = ids.get(cid, 0) + 1
        cell_by_id[cid] = (holder, cell)
    for cid, count in ids.items():
        if count > 1:
            errors.append(f"cell id 重复: {cid} ({count} 次)")
    if "0" not in ids or "1" not in ids:
        errors.append("缺少 drawio 根 cell 0/1")
    for holder, cell in rows:
        cid = cell_id(holder, cell)
        parent = cell.get("parent")
        if cid in ("0", "1"):
            continue
        if parent and parent not in cell_by_id:
            errors.append(f"cell {cid} 的 parent {parent} 不存在")
        if cell.get("edge") == "1":
            source = cell.get("source")
            target = cell.get("target")
            if not source or source not in cell_by_id:
                errors.append(f"边 {cid} 的 source {source!r} 不存在")
            if not target or target not in cell_by_id:
                errors.append(f"边 {cid} 的 target {target!r} 不存在")
            geom = cell.find("mxGeometry")
            if geom is None or geom.get("relative") != "1":
                errors.append(f"边 {cid} 缺少 <mxGeometry relative=\"1\">")
        elif cell.get("vertex") == "1" and not is_edge_label(cell):
            geom = cell.find("mxGeometry")
            if geom is None:
                errors.append(f"节点 {cid} 缺少 mxGeometry")
            else:
                try:
                    float(geom.get("width", "nan"))
                    float(geom.get("height", "nan"))
                except ValueError:
                    errors.append(f"节点 {cid} 的 width/height 不是数字")
            link = get_link(holder, cell)
            if link and not re.match(r"^(https?:|mailto:|data:|#)", link):
                target_path = (path.parent / link).resolve()
                if not target_path.exists():
                    warnings.append(f"节点 {cid} 的链接目标不存在: {link}")
    return errors, warnings


# ---------------------------------------------------------------------------
# Sync
# ---------------------------------------------------------------------------

def _abs_rect(holder: ET.Element, cell: ET.Element, by_id: Dict[str, Tuple[ET.Element, ET.Element]],
              depth: int = 0) -> Tuple[float, float, float, float]:
    geom = cell.find("mxGeometry")
    if geom is None:
        return (0.0, 0.0, 0.0, 0.0)
    try:
        x = float(geom.get("x", 0))
        y = float(geom.get("y", 0))
        w = float(geom.get("width", 0))
        h = float(geom.get("height", 0))
    except ValueError:
        x = y = w = h = 0.0
    parent = cell.get("parent")
    if parent and parent not in ("0", "1") and depth < 10 and parent in by_id:
        ph, pc = by_id[parent]
        px, py, _, _ = _abs_rect(ph, pc, by_id, depth + 1)
        return (x + px, y + py, w, h)
    return (x, y, w, h)


def _merge_label(current: str, prior: Optional[str], incoming: str) -> Tuple[str, bool]:
    if current == incoming:
        return incoming, False
    if prior is None:
        return incoming, False
    if current == prior:
        return incoming, False
    if incoming == prior or incoming == current:
        return current, False
    return current, True


def _merge_style(current: str, prior: Optional[str], incoming: str, type_changed: bool) -> Tuple[str, bool]:
    if type_changed:
        return incoming, current != incoming
    if current == incoming:
        return incoming, False
    if prior is None:
        return incoming, False
    if current == prior:
        return incoming, False
    if incoming == prior or incoming == current:
        return current, False
    return current, True


def _new_node_element(node: Dict[str, Any], parent: str, x: float, y: float,
                      output_path: Path, link_base: Optional[Path]) -> Tuple[ET.Element, ET.Element]:
    label = _node_label(node)
    style = node_style(node)
    link = resolve_link(node.get("link") or "", link_base, output_path)
    tooltip = node.get("description") or ""
    cell = ET.Element(
        "mxCell",
        {
            "style": style,
            "vertex": "1",
            "parent": parent,
            "data-model-id": node["id"],
            "data-model-type": node["type"],
            "data-source-label": label,
            "data-source-style": style,
            "data-status": node.get("status") or "",
        },
    )
    ET.SubElement(
        cell,
        "mxGeometry",
        {
            "x": f"{x:.0f}",
            "y": f"{y:.0f}",
            "width": f"{node['width']:.0f}",
            "height": f"{node['height']:.0f}",
            "as": "geometry",
        },
    )
    holder: ET.Element = cell
    if link or tooltip:
        holder = ET.Element(
            "UserObject",
            {
                "id": f"n-{node['id']}",
                "label": label,
                **({"link": link} if link else {}),
                **({"tooltip": tooltip} if tooltip else {}),
            },
        )
        holder.append(cell)
    else:
        cell.set("id", f"n-{node['id']}")
        cell.set("value", label)
    return holder, cell


def _new_edge_element(edge: Dict[str, Any], source_cell: str, target_cell: str) -> Tuple[ET.Element, ET.Element]:
    style = EDGE_STYLE_BY_KIND.get(edge.get("kind") or "normal", EDGE_BASE)
    cell = ET.Element(
        "mxCell",
        {
            "id": f"e-{edge['id']}",
            "value": edge.get("label") or "",
            "style": style,
            "edge": "1",
            "parent": "1",
            "source": source_cell,
            "target": target_cell,
            "data-model-id": edge["id"],
            "data-kind": edge.get("kind") or "normal",
            "data-source-label": edge.get("label") or "",
            "data-source-style": style,
        },
    )
    geom = ET.SubElement(cell, "mxGeometry", {"relative": "1", "as": "geometry"})
    points = edge.get("points") or []
    if points:
        arr = ET.SubElement(geom, "Array", {"as": "points"})
        for px, py in points:
            ET.SubElement(arr, "mxPoint", {"x": f"{px:.0f}", "y": f"{py:.0f}"})
    return cell, cell


def sync_drawio(existing_path: Path, model: Dict[str, Any], output_path: Path,
                link_base: Optional[Path], prune: bool = False) -> Dict[str, Any]:
    tree, page, mxmodel = parse_drawio(existing_path)
    root = mxmodel.find("root")
    if root is None:
        raise BpaError(f"{existing_path} 缺少 <root>")
    rows = iter_cells(mxmodel)
    by_id = {cell_id(h, c): (h, c) for h, c in rows if cell_id(h, c)}

    # Lanes
    lane_cells: Dict[str, Tuple[ET.Element, ET.Element]] = {}
    for holder, cell in rows:
        lane_id = cell.get("data-model-lane") or holder.get("data-model-lane")
        if not lane_id and cell_id(holder, cell).startswith("lane-"):
            lane_id = cell_id(holder, cell)[5:]
        if lane_id:
            lane_cells[lane_id] = (holder, cell)

    incoming_lanes = {lane["id"]: lane for lane in model["lanes"]}
    for lane_id, (holder, cell) in lane_cells.items():
        if lane_id in incoming_lanes:
            set_holder_label(holder, cell, incoming_lanes[lane_id]["label"])
    # New lanes on the right.
    max_lane_x = 0.0
    for holder, cell in lane_cells.values():
        x, _, w, _ = _abs_rect(holder, cell, by_id)
        max_lane_x = max(max_lane_x, x + w)
    for lane in model["lanes"]:
        if lane["id"] in lane_cells:
            continue
        lx = max_lane_x + LANE_GAP if max_lane_x else MARGIN
        ly = TOP
        lw = max(LANE_MIN_W, (lane.get("width") or 0))
        lh = 260
        holder = ET.Element(
            "mxCell",
            {
                "id": f"lane-{lane['id']}",
                "value": lane["label"],
                "style": "swimlane;html=1;startSize=36;horizontal=1;collapsible=0;fillColor=none;strokeColor=#999999;rounded=0;fontStyle=1;fontSize=13;",
                "vertex": "1",
                "parent": "1",
                "data-model-lane": lane["id"],
            },
        )
        ET.SubElement(holder, "mxGeometry", {"x": f"{lx:.0f}", "y": f"{ly:.0f}", "width": f"{lw:.0f}", "height": f"{lh:.0f}", "as": "geometry"})
        root.append(holder)
        lane_cells[lane["id"]] = (holder, holder)
        by_id[f"lane-{lane['id']}"] = (holder, holder)
        max_lane_x = lx + lw

    # Existing nodes
    node_cells: Dict[str, Tuple[ET.Element, ET.Element]] = {}
    max_y = 0.0
    for holder, cell in rows:
        if cell.get("vertex") != "1" or is_edge_label(cell):
            continue
        mid = model_id(holder, cell)
        if not mid:
            continue
        if cell.get("data-model-lane") or cell_id(holder, cell).startswith("lane-"):
            continue
        node_cells[mid] = (holder, cell)
        x, y, w, h = _abs_rect(holder, cell, by_id)
        max_y = max(max_y, y + h)

    incoming_nodes = {n["id"]: n for n in model["nodes"]}
    added: List[str] = []
    updated: List[str] = []
    removed: List[str] = []
    conflicts: List[Dict[str, Any]] = []
    lane_added_count: Dict[str, int] = {}

    # Lane max-y for new nodes.
    lane_bottom: Dict[str, float] = {}
    for lane_id, (holder, cell) in lane_cells.items():
        lx, ly, lw, lh = _abs_rect(holder, cell, by_id)
        lane_bottom[lane_id] = ly + LANE_HEADER + LANE_PAD
    for mid, (holder, cell) in node_cells.items():
        x, y, w, h = _abs_rect(holder, cell, by_id)
        lane_id = cell.get("data-model-lane") or ""
        if not lane_id:
            parent = cell.get("parent") or ""
            if parent.startswith("lane-"):
                lane_id = parent[5:]
        if lane_id:
            lane_bottom[lane_id] = max(lane_bottom.get(lane_id, 0), y + h)

    for node in model["nodes"]:
        nid = node["id"]
        incoming_label = _node_label(node)
        incoming_style = node_style(node)
        if nid in node_cells:
            holder, cell = node_cells[nid]
            changed = False
            current_label = holder_label(holder, cell)
            prior_label = cell.get("data-source-label")
            merged_label, label_conflict = _merge_label(current_label, prior_label, incoming_label)
            if prior_label is not None and prior_label != incoming_label:
                changed = True
            if merged_label != current_label:
                set_holder_label(holder, cell, merged_label)
                changed = True
            if label_conflict:
                conflicts.append({"id": nid, "field": "label", "manual": current_label, "incoming": incoming_label})
                cell.set("data-conflict", "label")
            old_type = cell.get("data-model-type") or ""
            type_changed = bool(old_type and old_type != node["type"])
            current_style = cell.get("style") or ""
            prior_style = cell.get("data-source-style")
            merged_style, style_conflict = _merge_style(current_style, prior_style, incoming_style, type_changed)
            if prior_style is not None and prior_style != incoming_style:
                changed = True
            if merged_style != current_style:
                cell.set("style", merged_style)
                changed = True
            if old_type and old_type != node["type"]:
                changed = True
            if style_conflict and type_changed:
                conflicts.append({"id": nid, "field": "type", "manual": old_type, "incoming": node["type"]})
            new_link = resolve_link(node.get("link") or "", link_base, output_path)
            old_link = get_link(holder, cell)
            if new_link != old_link:
                set_link(holder, cell, new_link)
                changed = True
            new_tip = node.get("description") or ""
            old_tip = get_tooltip(holder, cell)
            if new_tip != old_tip:
                set_tooltip(holder, cell, new_tip)
                changed = True
            if (cell.get("data-status") or "") != (node.get("status") or ""):
                changed = True
            cell.set("data-model-id", nid)
            cell.set("data-model-type", node["type"])
            cell.set("data-source-label", incoming_label)
            cell.set("data-source-style", incoming_style)
            cell.set("data-status", node.get("status") or "")
            if changed:
                updated.append(nid)
        else:
            # New node: place below the lane or the whole canvas.
            lane_id = node.get("lane") or ""
            parent = "1"
            if lane_id and lane_id in lane_cells:
                parent = f"lane-{lane_id}"
                lh, lc = lane_cells[lane_id]
                lx, ly, lw, lhgt = _abs_rect(lh, lc, by_id)
                idx = lane_added_count.get(lane_id, 0)
                lane_added_count[lane_id] = idx + 1
                x = LANE_PAD
                y = max(lane_bottom.get(lane_id, ly + LANE_HEADER + LANE_PAD) + V_GAP - ly,
                        LANE_HEADER + LANE_PAD)
                abs_x, abs_y = lx + x, ly + y
                lane_bottom[lane_id] = abs_y + node["height"]
            else:
                idx = len(added)
                x = 60 + (idx % 4) * 230
                y = max_y + 90 + (idx // 4) * 120
                abs_x, abs_y = x, y
            holder, cell = _new_node_element(node, parent, x, y, output_path, link_base)
            root.append(holder)
            node_cells[nid] = (holder, cell)
            by_id[cell_id(holder, cell)] = (holder, cell)
            added.append(nid)
            max_y = max(max_y, abs_y + node["height"])

    # Resize lanes to fit children (height only; new nodes are placed at LANE_PAD).
    for lane_id, (lholder, lcell) in lane_cells.items():
        lx, ly, lw, lh = _abs_rect(lholder, lcell, by_id)
        max_bottom = ly + LANE_HEADER + LANE_PAD
        for h, c in node_cells.values():
            if (c.get("parent") or "") == f"lane-{lane_id}":
                _, y, _, hh = _abs_rect(h, c, by_id)
                max_bottom = max(max_bottom, y + hh)
        new_h = max(lh, max_bottom - ly + LANE_PAD)
        if new_h > lh:
            geom = lcell.find("mxGeometry")
            if geom is not None:
                geom.set("height", f"{new_h:.0f}")

    # Removed nodes
    for nid, (holder, cell) in list(node_cells.items()):
        if nid in incoming_nodes:
            continue
        removed.append(nid)
        if prune:
            try:
                root.remove(holder)
            except ValueError:
                pass
            del node_cells[nid]
        else:
            cell.set("data-status", "removed")
            style = cell.get("style") or ""
            if "opacity=45" not in style:
                cell.set("style", style + "dashed=1;opacity=45;strokeColor=#b85450;")

    # Edges
    edge_cells: Dict[str, Tuple[ET.Element, ET.Element]] = {}
    for holder, cell in rows:
        if cell.get("edge") != "1":
            continue
        mid = model_id(holder, cell) or cell_id(holder, cell)
        if mid:
            edge_cells[mid] = (holder, cell)
    incoming_edges = {e["id"]: e for e in model["edges"]}
    added_edges: List[str] = []
    updated_edges: List[str] = []
    for edge in model["edges"]:
        eid = edge["id"]
        source_cell = f"n-{edge['from']}"
        target_cell = f"n-{edge['to']}"
        if source_cell not in by_id:
            for h, c in node_cells.values():
                if model_id(h, c) == edge["from"]:
                    source_cell = cell_id(h, c)
                    break
        if target_cell not in by_id:
            for h, c in node_cells.values():
                if model_id(h, c) == edge["to"]:
                    target_cell = cell_id(h, c)
                    break
        if eid in edge_cells:
            holder, cell = edge_cells[eid]
            changed = False
            old_source = cell.get("source")
            old_target = cell.get("target")
            if old_source != source_cell or old_target != target_cell:
                cell.set("source", source_cell)
                cell.set("target", target_cell)
                geom = cell.find("mxGeometry")
                if geom is not None:
                    for arr in list(geom.findall("Array")):
                        geom.remove(arr)
                changed = True
            current_label = holder_label(holder, cell)
            prior_label = cell.get("data-source-label")
            merged_label, label_conflict = _merge_label(current_label, prior_label, edge.get("label") or "")
            if prior_label is not None and prior_label != (edge.get("label") or ""):
                changed = True
            if merged_label != current_label:
                set_holder_label(holder, cell, merged_label)
                changed = True
            if label_conflict:
                conflicts.append({"id": eid, "field": "edge-label", "manual": current_label, "incoming": edge.get("label") or ""})
                cell.set("data-conflict", "edge-label")
            current_style = cell.get("style") or ""
            prior_style = cell.get("data-source-style")
            old_kind = cell.get("data-kind") or "normal"
            kind_changed = old_kind != (edge.get("kind") or "normal")
            incoming_style = EDGE_STYLE_BY_KIND.get(edge.get("kind") or "normal", EDGE_BASE)
            merged_style, _ = _merge_style(current_style, prior_style, incoming_style, kind_changed)
            if prior_style is not None and prior_style != incoming_style:
                changed = True
            if merged_style != current_style:
                cell.set("style", merged_style)
                changed = True
            if kind_changed:
                changed = True
            cell.set("data-model-id", eid)
            cell.set("data-kind", edge.get("kind") or "normal")
            cell.set("data-source-label", edge.get("label") or "")
            cell.set("data-source-style", incoming_style)
            if changed:
                updated_edges.append(eid)
        else:
            new_edge, new_cell = _new_edge_element(edge, source_cell, target_cell)
            root.append(new_edge)
            edge_cells[eid] = (new_edge, new_cell)
            by_id[cell_id(new_edge, new_cell)] = (new_edge, new_cell)
            added_edges.append(eid)

    # Removed edges
    removed_edges: List[str] = []
    for eid, (holder, cell) in list(edge_cells.items()):
        if eid in incoming_edges:
            continue
        removed_edges.append(eid)
        if prune:
            try:
                root.remove(holder)
            except ValueError:
                pass
        else:
            cell.set("data-status", "removed")
            style = cell.get("style") or ""
            if "opacity=35" not in style:
                cell.set("style", style + "dashed=1;opacity=35;strokeColor=#b85450;")

    # Update meta hash
    h = model_hash(model)
    meta = None
    for holder, cell in iter_cells(mxmodel):
        if cell_id(holder, cell) == "bpa-meta":
            meta = cell
            break
    if meta is None:
        meta = ET.Element(
            "mxCell",
            {
                "id": "bpa-meta",
                "value": "",
                "style": "text;html=1;strokeColor=none;fillColor=none;align=left;verticalAlign=top;whiteSpace=wrap;rounded=0;visible=0;",
                "vertex": "1",
                "parent": "1",
            },
        )
        ET.SubElement(meta, "mxGeometry", {"x": "0", "y": "0", "width": "10", "height": "10", "as": "geometry"})
        root.append(meta)
    meta.set("data-bpa-model-hash", h)
    if page.tag == "diagram":
        page.set("modified", now_iso())
    tree.getroot().set("modified", now_iso())

    ET.indent(tree, space="  ")
    atomic_write(
        output_path,
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        + ET.tostring(tree.getroot(), encoding="unicode")
        + "\n",
    )
    return {
        "ok": True,
        "output": posix(output_path),
        "hash": h,
        "added": added,
        "added_edges": added_edges,
        "updated": updated,
        "updated_edges": updated_edges,
        "removed": removed,
        "removed_edges": removed_edges,
        "conflicts": conflicts,
        "preserved_manual": [
            cell_id(h, c) for h, c in rows
            if c.get("vertex") == "1" and not model_id(h, c) and not is_edge_label(c)
        ],
    }


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------

def infer_type_from_style(style: str, label: str) -> str:
    s = (style or "").lower()
    if "rhombus" in s:
        return "decision"
    if "parallelogram" in s:
        return "io"
    if "ellipse" in s:
        if any(word in label for word in ("开始", "start", "提交", "触发")):
            return "start"
        if any(word in label for word in ("结束", "end", "完成", "终止")):
            return "end"
        return "start"
    if "shape=note" in s:
        return "note"
    if "swimlane" in s:
        return "subprocess"
    return "process"


def export_model(drawio_path: Path) -> Dict[str, Any]:
    tree, page, model = parse_drawio(drawio_path)
    rows = iter_cells(model)
    by_id = {cell_id(h, c): (h, c) for h, c in rows if cell_id(h, c)}
    nodes: List[Dict[str, Any]] = []
    id_map: Dict[str, str] = {}
    for holder, cell in rows:
        if cell.get("vertex") != "1" or is_edge_label(cell):
            continue
        cid = cell_id(holder, cell)
        if cid in ("0", "1") or cid.startswith("lane-") or cid.startswith("bpa-"):
            continue
        mid = model_id(holder, cell) or cid
        label = holder_label(holder, cell)
        x, y, w, h = _abs_rect(holder, cell, by_id)
        style = cell.get("style") or ""
        ntype = cell.get("data-model-type") or infer_type_from_style(style, label)
        node = {
            "id": re.sub(r"^n-", "", mid),
            "label": label,
            "type": ntype,
            "x": round(x),
            "y": round(y),
            "width": round(w),
            "height": round(h),
            "status": cell.get("data-status") or "normal",
        }
        link = get_link(holder, cell)
        if link:
            node["link"] = link
        tip = get_tooltip(holder, cell)
        if tip:
            node["description"] = tip
        nodes.append(node)
        id_map[cid] = node["id"]
        id_map[mid] = node["id"]
    edges: List[Dict[str, Any]] = []
    for holder, cell in rows:
        if cell.get("edge") != "1":
            continue
        cid = cell_id(holder, cell)
        mid = model_id(holder, cell) or cid
        source = id_map.get(cell.get("source") or "", cell.get("source") or "")
        target = id_map.get(cell.get("target") or "", cell.get("target") or "")
        if not source or not target:
            continue
        style = cell.get("style") or ""
        kind = cell.get("data-kind") or ("exception" if ("dashed=1" in style and "b85450" in style) else ("async" if "dashed=1" in style else "normal"))
        edge = {
            "id": re.sub(r"^e-", "", mid),
            "from": source,
            "to": target,
            "label": holder_label(holder, cell),
            "kind": kind,
        }
        geom = cell.find("mxGeometry")
        if geom is not None:
            arr = geom.find("Array")
            if arr is not None:
                points = []
                for pt in arr.findall("mxPoint"):
                    try:
                        points.append([float(pt.get("x", 0)), float(pt.get("y", 0))])
                    except ValueError:
                        pass
                if points:
                    edge["points"] = points
        edges.append(edge)
    title = page.get("name") or "导出流程"
    return {"schema": SCHEMA, "kind": "feature", "title": title, "nodes": nodes, "edges": edges}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _load_source(source: str) -> Tuple[Dict[str, Any], Optional[Path], Optional[Path]]:
    path = Path(source).resolve()
    if not path.exists():
        raise BpaError(f"文件不存在: {path}")
    raw = load_flow_model(path)
    return raw, path, path.parent


def _default_output(source: Path, link_base: Optional[Path]) -> Path:
    if source.suffix.lower() == ".json":
        return source.with_suffix(".drawio")
    text = read_text(source)
    try:
        from bpa_common import parse_frontmatter
        fm, _ = parse_frontmatter(text)
        if fm.get("bpa_diagram"):
            return (source.parent / str(fm["bpa_diagram"])).resolve()
    except Exception:
        pass
    if source.name == "project.md":
        return source.parent / "project-flow.drawio"
    if source.name == "module.md":
        return source.parent / "module-flow.drawio"
    return source.with_suffix(".drawio")


def cmd_check(args: argparse.Namespace) -> int:
    source = Path(args.source).resolve()
    if source.suffix.lower() == ".drawio":
        errors, warnings = validate_drawio(source, None)
        result = {"ok": not errors, "source": posix(source), "errors": errors, "warnings": warnings}
    else:
        raw, path, link_base = _load_source(str(source))
        if args.docs_root:
            link_base = Path(args.docs_root).resolve()
        model, errors, warnings = normalize_model(raw, link_base)
        result = {"ok": not errors, "source": posix(source), "errors": errors, "warnings": warnings,
                  "nodes": len(model.get("nodes", [])), "edges": len(model.get("edges", []))}
    if args.json:
        print_json(result)
    else:
        print(("OK  " if result["ok"] else "FAIL") + f"  {result['source']}")
        for err in result["errors"]:
            print(f"  ERROR {err}")
        for warn in result["warnings"]:
            print(f"  WARN  {warn}")
        if result["ok"] and not result["warnings"]:
            print("  没有发现问题。")
    return 0 if result["ok"] and not (args.strict and result["warnings"]) else 1


def cmd_render(args: argparse.Namespace) -> int:
    raw, source, link_base = _load_source(args.source)
    if args.docs_root:
        link_base = Path(args.docs_root).resolve()
    model, errors, warnings = normalize_model(raw, link_base)
    if errors:
        for err in errors:
            print(f"ERROR {err}", file=sys.stderr)
        return 2
    output = Path(args.output).resolve() if args.output else _default_output(source, link_base)
    h = model_hash(model)
    if args.if_changed and output.exists():
        try:
            _, _, mx = parse_drawio(output)
            existing_hash = ""
            for holder, cell in iter_cells(mx):
                if cell_id(holder, cell) == "bpa-meta":
                    existing_hash = cell.get("data-bpa-model-hash") or ""
                    break
            if existing_hash == h:
                result = {"ok": True, "unchanged": True, "output": posix(output), "hash": h}
                print_json(result) if args.json else print(f"UNCHANGED  {output}  (model hash {h})")
                return 0
        except BpaError:
            pass
    result = render_drawio(model, output, link_base)
    result["warnings"] = warnings
    if args.svg_preview:
        svg = render_svg(model, Path(args.svg_preview).resolve(), link_base)
        result["svg_preview"] = svg["output"]
    if args.json:
        print_json(result)
    else:
        print(f"OK  {output}  ({result['nodes']} nodes, {result['edges']} edges, {result['lanes']} lanes)")
        if result.get("svg_preview"):
            print(f"SVG {result['svg_preview']}")
        for warn in warnings:
            print(f"WARN {warn}")
    return 0


def cmd_sync(args: argparse.Namespace) -> int:
    raw, source, link_base = _load_source(args.source)
    if args.docs_root:
        link_base = Path(args.docs_root).resolve()
    model, errors, warnings = normalize_model(raw, link_base)
    if errors:
        for err in errors:
            print(f"ERROR {err}", file=sys.stderr)
        return 2
    existing = Path(args.existing).resolve()
    if not existing.exists():
        raise BpaError(f"要同步的图不存在: {existing}")
    if args.in_place:
        output = existing
    elif args.output:
        output = Path(args.output).resolve()
    else:
        output = existing.with_name(existing.stem + ".updated.drawio")
    h = model_hash(model)
    if args.if_changed and existing.exists():
        try:
            _, _, mx = parse_drawio(existing)
            existing_hash = ""
            for holder, cell in iter_cells(mx):
                if cell_id(holder, cell) == "bpa-meta":
                    existing_hash = cell.get("data-bpa-model-hash") or ""
                    break
            if existing_hash == h:
                result = {"ok": True, "unchanged": True, "output": posix(existing), "hash": h}
                print_json(result) if args.json else print(f"UNCHANGED  {existing}  (model hash {h})")
                return 0
        except BpaError:
            pass
    result = sync_drawio(existing, model, output, link_base, prune=args.prune)
    result["warnings"] = warnings
    if args.report:
        report_path = Path(args.report).resolve()
        atomic_write(report_path, json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        result["report"] = posix(report_path)
    if args.json:
        print_json(result)
    else:
        print(f"OK  {output}")
        print(f"  added={len(result['added'])} updated={len(result['updated'])} removed={len(result['removed'])} "
              f"edges+={len(result['added_edges'])} edges~={len(result.get('updated_edges', []))} "
              f"edges-={len(result['removed_edges'])} conflicts={len(result['conflicts'])}")
        for conflict in result["conflicts"]:
            print(f"  CONFLICT {conflict['id']} {conflict['field']}: manual={conflict.get('manual')!r} incoming={conflict.get('incoming')!r}")
        if result.get("report"):
            print(f"  report={result['report']}")
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    path = Path(args.drawio).resolve()
    if not path.exists():
        raise BpaError(f"文件不存在: {path}")
    model = export_model(path)
    if args.output:
        atomic_write(Path(args.output).resolve(), json.dumps(model, ensure_ascii=False, indent=2) + "\n")
        if not args.json:
            print(f"OK  {args.output}")
    if args.json or not args.output:
        print_json(model)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="render_flow.py",
        description="Render, validate, sync and export business-process draw.io diagrams from a Markdown flow model.",
    )
    parser.add_argument("--version", action="version", version="render_flow.py 0.1.0")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("check", help="validate a flow model or an existing .drawio")
    p.add_argument("source", help="doc.md / model.json / diagram.drawio")
    p.add_argument("--docs-root", help="link base directory (default: the source document's directory)")
    p.add_argument("--strict", action="store_true", help="warnings also fail")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("render", help="render a new .drawio from a flow model")
    p.add_argument("source", help="doc.md / model.json")
    p.add_argument("-o", "--output", help="output .drawio (default: from bpa_diagram or sibling name)")
    p.add_argument("--svg-preview", help="also write a static SVG preview")
    p.add_argument("--docs-root", help="link base directory (default: the source document's directory)")
    p.add_argument("--if-changed", action="store_true", help="skip when the existing diagram has the same model hash")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_render)

    p = sub.add_parser("sync", help="update an existing .drawio while preserving manual edits")
    p.add_argument("source", help="doc.md / model.json")
    p.add_argument("existing", help="existing .drawio")
    p.add_argument("-o", "--output", help="output .drawio (default: <existing>.updated.drawio)")
    p.add_argument("--report", help="write a JSON sync report")
    p.add_argument("--prune", action="store_true", help="delete removed nodes/edges instead of fading them")
    p.add_argument("--in-place", action="store_true", help="overwrite the existing diagram")
    p.add_argument("--docs-root", help="link base directory (default: the source document's directory)")
    p.add_argument("--if-changed", action="store_true", help="skip when the existing diagram has the same model hash")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_sync)

    p = sub.add_parser("export", help="export an existing .drawio to a flow-model skeleton")
    p.add_argument("drawio")
    p.add_argument("-o", "--output")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_export)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    ensure_utf8_stdout()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except BpaError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("INTERRUPTED", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
