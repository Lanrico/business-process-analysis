#!/usr/bin/env python3
"""Shared helpers for the business-process-analysis skill.

Standard library only. Designed to run on Windows and POSIX with Python 3.9+.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple
from xml.etree import ElementTree as ET

SCHEMA_PROJECT = "bpa/project/v1"
SCHEMA_MODULE = "bpa/module/v1"
SCHEMA_FEATURE = "bpa/feature/v1"
SCHEMA_ITERATION = "bpa/iteration/v1"
SCHEMA_FLOW = "bpa/flow/v1"

FLOW_MODEL_START = "<!-- bpa:flow-model:start -->"
FLOW_MODEL_END = "<!-- bpa:flow-model:end -->"
INVENTORY_START = "<!-- bpa:inventory:start -->"
INVENTORY_END = "<!-- bpa:inventory:end -->"

FEATURE_STATUSES = [
    "todo",
    "analyzing",
    "documented",
    "diagrammed",
    "needs_review",
    "stale",
    "deprecated",
]
PROJECT_STATUSES = ["inventory", "active", "deprecated"]

STATUS_LABELS_ZH = {
    "todo": "待分析",
    "analyzing": "分析中",
    "documented": "已建档",
    "diagrammed": "已出图",
    "needs_review": "待确认",
    "stale": "已过期",
    "deprecated": "已废弃",
    "inventory": "已盘点",
    "active": "维护中",
}
STATUS_LABELS_EN = {
    "todo": "todo",
    "analyzing": "analyzing",
    "documented": "documented",
    "diagrammed": "diagrammed",
    "needs_review": "needs review",
    "stale": "stale",
    "deprecated": "deprecated",
    "inventory": "inventory",
    "active": "active",
}


class BpaError(Exception):
    """A user-facing error with a short, actionable message."""


# ---------------------------------------------------------------------------
# Files and text
# ---------------------------------------------------------------------------

def read_text(path: os.PathLike | str) -> str:
    p = Path(path)
    try:
        return p.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return p.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise BpaError(f"无法读取 {p}: {exc}") from exc


def atomic_write(path: os.PathLike | str, text: str) -> None:
    """Write UTF-8 text atomically (same directory, then replace)."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{p.name}.", suffix=".tmp", dir=str(p.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        os.replace(tmp_name, p)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def write_json(path: os.PathLike | str, data: Any) -> None:
    atomic_write(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def load_json(path: os.PathLike | str) -> Any:
    try:
        return json.loads(read_text(path))
    except json.JSONDecodeError as exc:
        raise BpaError(f"JSON 解析失败 {path}: {exc}") from exc


def posix(path: os.PathLike | str) -> str:
    return str(path).replace("\\", "/")


def rel_link(target: os.PathLike | str, from_file: os.PathLike | str) -> str:
    """Relative link from the directory containing *from_file* to *target*."""
    from_dir = Path(from_file).resolve().parent
    target_path = Path(target).resolve()
    try:
        return posix(os.path.relpath(target_path, from_dir))
    except ValueError:
        return posix(target_path)


def ensure_utf8_stdout() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        sys.stderr.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except Exception:
        pass


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def today() -> str:
    return date.today().isoformat()


# ---------------------------------------------------------------------------
# Frontmatter (minimal, deliberate subset of YAML)
# ---------------------------------------------------------------------------

def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def _parse_scalar(value: str) -> Any:
    value = _unquote(value)
    if value.lower() in ("true", "false"):
        return value.lower() == "true"
    if value.lower() in ("null", "~"):
        return None
    return value


def _parse_inline_list(value: str) -> List[str]:
    inner = value.strip()[1:-1].strip()
    if not inner:
        return []
    return [_unquote(part) for part in inner.split(",") if part.strip()]


def parse_frontmatter(text: str) -> Tuple[Dict[str, Any], str]:
    """Return (frontmatter dict, body).

    Supports only what this skill writes: flat ``key: value`` pairs, inline
    ``[a, b]`` lists, and block lists with ``- item`` lines. It intentionally
    does not pretend to be a full YAML parser.
    """
    if not text.startswith("---"):
        return {}, text
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return {}, text
    end_index = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end_index = i
            break
    if end_index is None:
        raise BpaError("frontmatter 未闭合（缺少结束的 ---）")
    fm_text = "".join(lines[1:end_index])
    body = "".join(lines[end_index + 1:])
    data: Dict[str, Any] = {}
    current_key: Optional[str] = None
    for raw in fm_text.splitlines():
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line[:1] in (" ", "\t") and current_key:
            item = line.strip()
            if item.startswith("- "):
                if not isinstance(data.get(current_key), list):
                    data[current_key] = []
                data[current_key].append(_parse_scalar(item[2:].strip()))
            continue
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        if not key:
            continue
        value = value.strip()
        current_key = key
        if not value:
            data[key] = []
        elif value.startswith("[") and value.endswith("]"):
            data[key] = _parse_inline_list(value)
        else:
            data[key] = _parse_scalar(value)
    return data, body


def get_list(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v) for v in value if v is not None]
    if isinstance(value, str):
        if not value.strip():
            return []
        if value.strip().startswith("[") and value.strip().endswith("]"):
            return _parse_inline_list(value.strip())
        return [v.strip() for v in value.split(",") if v.strip()]
    return [str(value)]


# ---------------------------------------------------------------------------
# Flow model extraction
# ---------------------------------------------------------------------------

_FENCE_RE = re.compile(r"```(?:json)?\s*\n?(.*?)```", re.DOTALL | re.IGNORECASE)


def extract_flow_model(markdown: str, source: str = "") -> Dict[str, Any]:
    start = markdown.find(FLOW_MODEL_START)
    if start < 0:
        raise BpaError(
            f"{source or '文档'} 中找不到 {FLOW_MODEL_START} 标记。"
            "请在文档末尾加入流程图模型块（见 references/flow-model-schema.md）。"
        )
    end = markdown.find(FLOW_MODEL_END, start + len(FLOW_MODEL_START))
    if end < 0:
        raise BpaError(
            f"{source or '文档'} 中找不到 {FLOW_MODEL_END} 标记。"
        )
    block = markdown[start + len(FLOW_MODEL_START):end]
    match = _FENCE_RE.search(block)
    raw = match.group(1) if match else block
    raw = raw.strip()
    if not raw:
        raise BpaError(f"{source or '文档'} 的流程图模型块为空。")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise BpaError(
            f"{source or '文档'} 的流程图模型不是合法 JSON：{exc.msg}（第 {exc.lineno} 行第 {exc.colno} 列）"
        ) from exc
    if not isinstance(data, dict):
        raise BpaError("流程图模型顶层必须是 JSON 对象。")
    return data


def load_flow_model(path: os.PathLike | str) -> Dict[str, Any]:
    p = Path(path)
    if p.suffix.lower() == ".json":
        data = load_json(p)
        if not isinstance(data, dict):
            raise BpaError("流程图模型 JSON 顶层必须是对象。")
        return data
    return extract_flow_model(read_text(p), source=str(p))


def find_docs_root(doc_path: os.PathLike | str) -> Optional[Path]:
    """Walk up from a doc looking for the project.md of this skill."""
    p = Path(doc_path).resolve()
    if p.is_file():
        p = p.parent
    for cur in [p, *p.parents]:
        project = cur / "project.md"
        if project.exists():
            try:
                fm, _ = parse_frontmatter(read_text(project))
            except BpaError:
                continue
            if fm.get("bpa_schema") == SCHEMA_PROJECT:
                return cur
    return None


# ---------------------------------------------------------------------------
# Slugs and status labels
# ---------------------------------------------------------------------------

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def slugify(value: str, fallback: str = "item", max_len: int = 48) -> str:
    value = (value or "").strip().lower()
    value = _SLUG_RE.sub("-", value).strip("-")
    if not value:
        value = fallback
    if len(value) > max_len:
        value = value[:max_len].rstrip("-")
    if value in ("0", "1"):
        value = f"{fallback}-{value}"
    return value or fallback


def status_label(status: str, lang: str = "zh") -> str:
    table = STATUS_LABELS_EN if lang == "en" else STATUS_LABELS_ZH
    return table.get(status, status or "")


def model_hash(model: Dict[str, Any]) -> str:
    raw = json.dumps(model, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------------------
# drawio XML helpers
# ---------------------------------------------------------------------------

def iter_cells(model: ET.Element) -> List[Tuple[ET.Element, ET.Element]]:
    """Yield (holder, mxCell) for every root-level cell, unwrapping UserObject."""
    root = model.find("root")
    if root is None:
        return []
    out: List[Tuple[ET.Element, ET.Element]] = []
    for child in list(root):
        if child.tag == "mxCell":
            out.append((child, child))
        elif child.tag in ("UserObject", "object"):
            cell = child.find("mxCell")
            if cell is not None:
                out.append((child, cell))
    return out


def cell_id(holder: ET.Element, cell: ET.Element) -> str:
    return holder.get("id") or cell.get("id") or ""


def holder_label(holder: ET.Element, cell: ET.Element) -> str:
    if holder is not cell:
        return holder.get("label") or ""
    return cell.get("value") or ""


def set_holder_label(holder: ET.Element, cell: ET.Element, value: str) -> None:
    if holder is not cell:
        holder.set("label", value)
    else:
        cell.set("value", value)


def set_link(holder: ET.Element, cell: ET.Element, link: str) -> None:
    if link:
        if holder is not cell:
            holder.set("link", link)
        else:
            cell.set("link", link)
    else:
        if holder is not cell and "link" in holder.attrib:
            del holder.attrib["link"]
        if "link" in cell.attrib:
            del cell.attrib["link"]


def set_tooltip(holder: ET.Element, cell: ET.Element, tip: str) -> None:
    if tip:
        if holder is not cell:
            holder.set("tooltip", tip)
        else:
            cell.set("tooltip", tip)
    else:
        if holder is not cell and "tooltip" in holder.attrib:
            del holder.attrib["tooltip"]
        if "tooltip" in cell.attrib:
            del cell.attrib["tooltip"]


def get_link(holder: ET.Element, cell: ET.Element) -> str:
    return holder.get("link") or cell.get("link") or ""


def get_tooltip(holder: ET.Element, cell: ET.Element) -> str:
    return holder.get("tooltip") or cell.get("tooltip") or ""


def model_id(holder: ET.Element, cell: ET.Element) -> str:
    return cell.get("data-model-id") or holder.get("data-model-id") or ""


def is_edge_label(cell: ET.Element) -> bool:
    style = cell.get("style") or ""
    if "edgeLabel" in style:
        return True
    geom = cell.find("mxGeometry")
    return bool(geom is not None and geom.get("relative") == "1")


def parse_drawio(path: os.PathLike | str) -> Tuple[ET.ElementTree, ET.Element, ET.Element]:
    p = Path(path)
    try:
        tree = ET.parse(p)
    except ET.ParseError as exc:
        raise BpaError(f"{p} 不是合法 XML：{exc}") from exc
    root = tree.getroot()
    if root.tag == "mxfile":
        pages = root.findall("diagram")
        if not pages:
            raise BpaError(f"{p} 中没有 <diagram> 页面。")
        page = pages[0]
    elif root.tag == "diagram":
        page = root
    else:
        raise BpaError(f"{p} 不是 drawio 文件（根元素 {root.tag}）。")
    model = page.find("mxGraphModel")
    if model is None:
        raise BpaError(
            f"{p} 的页面是压缩格式或缺少 <mxGraphModel>。"
            "本技能只处理无压缩 XML；请在 draw.io 中关闭压缩后另存，或重新 render。"
        )
    return tree, page, model


def drawio_label(holder: ET.Element, cell: ET.Element) -> str:
    return holder_label(holder, cell)


def xml_attr(value: Any) -> str:
    """Escape an attribute value and convert newlines to drawio's &#xa;."""
    from xml.sax.saxutils import escape

    text = "" if value is None else str(value)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return escape(text, {'"': "&quot;", "\n": "&#xa;", "\t": "&#9;"})


# ---------------------------------------------------------------------------
# Git
# ---------------------------------------------------------------------------

def git_available(cwd: os.PathLike | str) -> bool:
    return shutil.which("git") is not None and Path(cwd).exists()


def run_git(args: Sequence[str], cwd: os.PathLike | str, timeout: int = 40) -> Tuple[int, str, str]:
    git = shutil.which("git")
    if not git:
        return 127, "", "git 未安装或不在 PATH"
    try:
        proc = subprocess.run(
            [git, "-C", str(cwd), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        return proc.returncode, (proc.stdout or "").strip(), (proc.stderr or "").strip()
    except subprocess.TimeoutExpired:
        return 124, "", f"git {' '.join(args)} 超时"
    except OSError as exc:
        return 1, "", str(exc)


def git_info(cwd: os.PathLike | str) -> Optional[Dict[str, Any]]:
    code, out, _ = run_git(["rev-parse", "--is-inside-work-tree"], cwd)
    if code != 0 or out.strip().lower() != "true":
        return None
    info: Dict[str, Any] = {}
    for key, args in (
        ("root", ["rev-parse", "--show-toplevel"]),
        ("branch", ["rev-parse", "--abbrev-ref", "HEAD"]),
        ("head", ["rev-parse", "--short", "HEAD"]),
        ("head_full", ["rev-parse", "HEAD"]),
    ):
        c, o, _ = run_git(args, cwd)
        info[key] = o if c == 0 else ""
    c, o, _ = run_git(["status", "--porcelain"], cwd)
    info["dirty_files"] = len([line for line in o.splitlines() if line.strip()]) if c == 0 else 0
    return info


def git_head(cwd: os.PathLike | str) -> str:
    code, out, _ = run_git(["rev-parse", "--short", "HEAD"], cwd)
    return out if code == 0 else ""


# ---------------------------------------------------------------------------
# Misc
# ---------------------------------------------------------------------------

def dedupe(items: Iterable[str]) -> List[str]:
    seen = set()
    out: List[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def print_json(data: Any) -> None:
    ensure_utf8_stdout()
    sys.stdout.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
