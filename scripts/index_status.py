#!/usr/bin/env python3
"""Index, validate and refresh business-process documentation.

Reads project/module/feature frontmatter and the flow-model blocks embedded in
project/module documents, then:

  --update   rewrite the generated inventory tables inside the marker blocks
  --check    validate links, diagrams, models and required headings
  --next     print the next feature to analyze (for resume/batch/scheduled work)
  --check-git  detect features whose code refs changed since their baseline

Usage:
  python scripts/index_status.py --root docs/business-process --update --check
  python scripts/index_status.py --root docs/business-process --next --json
  python scripts/index_status.py --root docs/business-process --check --check-git
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from bpa_common import (
    BpaError,
    INVENTORY_END,
    INVENTORY_START,
    SCHEMA_PROJECT,
    atomic_write,
    ensure_utf8_stdout,
    extract_flow_model,
    find_docs_root,
    get_list,
    git_info,
    now_iso,
    parse_drawio,
    parse_frontmatter,
    posix,
    print_json,
    read_text,
    run_git,
    safe_int,
    status_label,
    today,
)
from render_flow import validate_drawio

WORKING_STATUSES = {"todo", "inventory", "analyzing", "stale"}
DONE_STATUSES = {"documented", "diagrammed"}
ALL_STATUSES = WORKING_STATUSES | DONE_STATUSES | {"needs_review", "deprecated", "active"}

LABELS = {
    "zh": {
        "project_table_head": "| 模块 | 职责 | 功能数 | 已出图 | 状态 | 文档 | 流程图 |\n|---|---|---|---|---|---|---|",
        "module_table_head": "| 功能 | 状态 | 最后分析 | 迭代 | 文档 | 流程图 |\n|---|---|---|---|---|---|",
        "none": "—",
        "auto_note": "<!-- 自动生成，请勿手工编辑；运行 scripts/index_status.py --update 刷新 -->",
        "todo": "待分析",
        "inventory": "已盘点",
        "analyzing": "分析中",
        "documented": "已建档",
        "diagrammed": "已出图",
        "needs_review": "待确认",
        "stale": "已过期",
        "deprecated": "已废弃",
        "active": "维护中",
        "code_changed": "代码已变",
        "total": "功能",
        "done": "已出图",
    },
    "en": {
        "project_table_head": "| Module | Responsibility | Features | Diagrammed | Status | Doc | Diagram |\n|---|---|---|---|---|---|---|",
        "module_table_head": "| Feature | Status | Last analyzed | Iteration | Doc | Diagram |\n|---|---|---|---|---|---|",
        "none": "—",
        "auto_note": "<!-- generated; run scripts/index_status.py --update to refresh -->",
        "todo": "todo",
        "inventory": "inventory",
        "analyzing": "analyzing",
        "documented": "documented",
        "diagrammed": "diagrammed",
        "needs_review": "needs review",
        "stale": "stale",
        "deprecated": "deprecated",
        "active": "active",
        "code_changed": "code changed",
        "total": "features",
        "done": "diagrammed",
    },
}


def labels(lang: str) -> Dict[str, str]:
    return LABELS.get(lang, LABELS["zh"])


def _cell(value: Any) -> str:
    text = "" if value is None else str(value)
    return text.replace("|", "\\|").replace("\n", " ").strip()


def _status_text(record: Dict[str, Any], lang: str) -> str:
    table = labels(lang)
    status = record.get("status") or "todo"
    text = table.get(status, status_label(status, lang))
    if record.get("stale"):
        text += f"（{table['code_changed']}）" if lang == "zh" else f" ({table['code_changed']})"
    return text


def _rel(path: Optional[Path], base: Path) -> str:
    if not path:
        return ""
    try:
        return posix(path.resolve().relative_to(base.resolve()))
    except ValueError:
        try:
            import os
            return posix(os.path.relpath(path.resolve(), base.resolve()))
        except ValueError:
            return posix(path)


def _resolve(doc: Path, value: str) -> Optional[Path]:
    if not value:
        return None
    value = str(value).strip()
    if not value:
        return None
    p = Path(value)
    if p.is_absolute():
        return p
    return (doc.parent / p).resolve()


def find_repo_root(docs_root: Path) -> Optional[Path]:
    info = git_info(docs_root)
    if info and info.get("root"):
        return Path(info["root"]).resolve()
    # Default layout docs/business-process -> repo root is two levels up.
    parts = [p.name.lower() for p in docs_root.parents]
    if "docs" in parts:
        idx = len(docs_root.parents) - parts.index("docs") - 1
        return docs_root.parents[idx].resolve()
    return None


def read_doc(path: Path) -> Tuple[Dict[str, Any], str]:
    text = read_text(path)
    fm, body = parse_frontmatter(text)
    return fm, body


def load_project(root: Path) -> Dict[str, Any]:
    project_doc = root / "project.md"
    if not project_doc.exists():
        raise BpaError(f"{root} 下没有 project.md；请先运行初始化（references/workflow-init.md）。")
    fm, body = read_doc(project_doc)
    schema = str(fm.get("bpa_schema") or "")
    if schema and schema != SCHEMA_PROJECT:
        raise BpaError(f"project.md 的 bpa_schema={schema!r}，不是 {SCHEMA_PROJECT}")
    model = None
    model_error = ""
    try:
        model = extract_flow_model(body, source=str(project_doc))
    except BpaError as exc:
        model_error = str(exc)
    return {
        "path": project_doc,
        "frontmatter": fm,
        "body": body,
        "model": model,
        "model_error": model_error,
        "language": str(fm.get("bpa_language") or "zh")[:2] if str(fm.get("bpa_language") or "zh")[:2] in ("zh", "en") else "zh",
        "diagram": _resolve(project_doc, str(fm.get("bpa_diagram") or "project-flow.drawio")),
    }


def load_module(root: Path, module_doc: Path) -> Dict[str, Any]:
    fm, body = read_doc(module_doc)
    module_dir = module_doc.parent
    slug = str(fm.get("bpa_module") or module_dir.name)
    model = None
    model_error = ""
    try:
        model = extract_flow_model(body, source=str(module_doc))
    except BpaError as exc:
        model_error = str(exc)
    features: Dict[str, Dict[str, Any]] = {}
    if model:
        for node in model.get("nodes") or []:
            if str(node.get("type") or "") != "feature":
                continue
            fid = str(node.get("id") or "").strip()
            if not fid:
                continue
            link = str(node.get("link") or "").strip()
            diagram = _resolve(module_doc, link) if link.lower().endswith(".drawio") else None
            features[fid] = {
                "feature": fid,
                "name": str(node.get("label") or fid),
                "model_status": str(node.get("status") or "todo"),
                "model_link": link,
                "model_diagram": diagram,
                "doc": None,
                "diagram": diagram,
                "status": str(node.get("status") or "todo"),
                "last_started": "",
                "last_analyzed": "",
                "last_iteration": "",
                "baseline": "",
                "code_refs": [],
                "source": "model",
            }
    return {
        "path": module_doc,
        "dir": module_dir,
        "slug": slug,
        "frontmatter": fm,
        "body": body,
        "model": model,
        "model_error": model_error,
        "name": str(fm.get("bpa_name") or slug),
        "summary": str(fm.get("bpa_summary") or ""),
        "status": str(fm.get("bpa_status") or "active"),
        "last_analyzed": str(fm.get("bpa_last_analyzed") or ""),
        "baseline": str(fm.get("bpa_baseline") or ""),
        "diagram": _resolve(module_doc, str(fm.get("bpa_diagram") or "module-flow.drawio")),
        "features": features,
    }


def load_feature_docs(root: Path) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for doc in sorted(root.glob("modules/*/features/*.md")):
        fm, body = read_doc(doc)
        module_dir = doc.parent.parent
        feature = str(fm.get("bpa_feature") or doc.stem)
        module = str(fm.get("bpa_module") or module_dir.name)
        diagram_value = fm.get("bpa_diagram") or (doc.stem + ".drawio")
        diagram = _resolve(doc, str(diagram_value))
        out.append(
            {
                "doc": doc,
                "module": module,
                "feature": feature,
                "name": str(fm.get("bpa_name") or feature),
                "status": str(fm.get("bpa_status") or "todo"),
                "last_started": str(fm.get("bpa_last_started") or ""),
                "last_analyzed": str(fm.get("bpa_last_analyzed") or ""),
                "last_iteration": str(fm.get("bpa_last_iteration") or ""),
                "baseline": str(fm.get("bpa_baseline") or ""),
                "code_refs": get_list(fm.get("bpa_code_refs")),
                "diagram": diagram,
                "diagram_value": str(diagram_value),
                "summary": str(fm.get("bpa_summary") or ""),
                "body": body,
            }
        )
    return out


def _merge_feature(record: Dict[str, Any], doc: Dict[str, Any], warnings: List[str]) -> None:
    if record["status"] != doc["status"]:
        warnings.append(
            f"功能 {record['module']}/{record['feature']}: 模块模型状态={record['status']!r}，"
            f"功能文档状态={doc['status']!r}；以文档为准，请同步模型。"
        )
    record.update(
        {
            "doc": doc["doc"],
            "name": doc["name"],
            "status": doc["status"],
            "last_started": doc["last_started"],
            "last_analyzed": doc["last_analyzed"],
            "last_iteration": doc["last_iteration"],
            "baseline": doc["baseline"],
            "code_refs": doc["code_refs"],
            "diagram": doc["diagram"],
            "diagram_value": doc["diagram_value"],
            "body": doc["body"],
            "source": "doc",
        }
    )


def build_inventory(root: Path) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[str]]:
    project = load_project(root)
    warnings: List[str] = []
    if project["model_error"]:
        warnings.append(f"project.md: {project['model_error']}")
    module_docs = sorted(root.glob("modules/*/module.md"))
    modules = [load_module(root, doc) for doc in module_docs]
    module_by_slug = {m["slug"]: m for m in modules}
    docs_by_module: Dict[str, List[Dict[str, Any]]] = {}
    for doc in load_feature_docs(root):
        docs_by_module.setdefault(doc["module"], []).append(doc)
        if doc["module"] not in module_by_slug:
            warnings.append(f"功能文档 {_rel(doc['doc'], root)} 的 bpa_module={doc['module']!r} 没有对应模块文档。")

    for module in modules:
        if module["model_error"]:
            warnings.append(f"{_rel(module['path'], root)}: {module['model_error']}")
        for doc in docs_by_module.get(module["slug"], []):
            if doc["feature"] in module["features"]:
                _merge_feature(module["features"][doc["feature"]], doc, warnings)
            else:
                if module["model"]:
                    warnings.append(
                        f"功能文档 {_rel(doc['doc'], root)} 在模块流程模型中缺少 id={doc['feature']!r} 的 feature 节点。"
                    )
                module["features"][doc["feature"]] = {
                    "feature": doc["feature"],
                    "name": doc["name"],
                    "model_status": "",
                    "model_link": "",
                    "model_diagram": None,
                    "doc": doc["doc"],
                    "diagram": doc["diagram"],
                    "diagram_value": doc["diagram_value"],
                    "status": doc["status"],
                    "last_started": doc["last_started"],
                    "last_analyzed": doc["last_analyzed"],
                    "last_iteration": doc["last_iteration"],
                    "baseline": doc["baseline"],
                    "code_refs": doc["code_refs"],
                    "body": doc["body"],
                    "source": "doc",
                }
        # Model feature without a doc: keep it as todo/whatever the model says.
        for fid, record in list(module["features"].items()):
            if record.get("doc") is None and record.get("status") not in ("todo", "deprecated"):
                warnings.append(
                    f"模块 {module['slug']} 的功能 {fid} 状态为 {record.get('status')!r} 但没有功能文档。"
                )
            if record.get("status") in ("documented", "diagrammed") and not record.get("diagram"):
                warnings.append(f"功能 {module['slug']}/{fid} 状态为 {record.get('status')!r} 但没有流程图。")
            elif record.get("status") in ("documented", "diagrammed") and record.get("diagram") and not Path(record["diagram"]).exists():
                warnings.append(f"功能 {module['slug']}/{fid} 的流程图不存在: {_rel(record['diagram'], root)}")

    # Project model module nodes
    if project["model"]:
        project_modules = {
            str(n.get("id"))
            for n in project["model"].get("nodes") or []
            if str(n.get("type") or "") == "module"
        }
        for module in modules:
            if module["slug"] not in project_modules:
                warnings.append(f"模块 {module['slug']} 在项目流程模型中缺少 type=module 的节点。")
        for mid in sorted(project_modules - set(module_by_slug)):
            warnings.append(f"项目流程模型中的模块 {mid!r} 没有对应 modules/{mid}/module.md。")
    elif project["model"] is None:
        warnings.append("project.md 没有可用的流程图模型；项目总览图无法同步。")

    # Counts
    all_features: List[Dict[str, Any]] = []
    for module in modules:
        for record in module["features"].values():
            record["module"] = module["slug"]
            record["module_name"] = module["name"]
            all_features.append(record)
    counts = Counter(str(r.get("status") or "todo") for r in all_features)
    by_iteration = Counter(str(r.get("last_iteration") or "baseline") for r in all_features)
    summary = {
        "schema": "bpa/index/v1",
        "root": posix(root),
        "generated_at": now_iso(),
        "current_month": date.today().strftime("%Y-%m"),
        "project": {
            "path": posix(project["path"]),
            "diagram": posix(project["diagram"]) if project.get("diagram") else "",
            "status": str(project["frontmatter"].get("bpa_status") or "active"),
            "language": project["language"],
            "last_updated": str(project["frontmatter"].get("bpa_last_updated") or ""),
        },
        "modules": [
            {
                "module": m["slug"],
                "name": m["name"],
                "summary": m["summary"],
                "status": m["status"],
                "doc": posix(m["path"]),
                "diagram": posix(m["diagram"]) if m.get("diagram") else "",
                "features": len(m["features"]),
                "diagrammed": sum(1 for r in m["features"].values() if r.get("status") == "diagrammed"),
            }
            for m in modules
        ],
        "features": [
            {
                "module": r.get("module"),
                "module_name": r.get("module_name"),
                "feature": r.get("feature"),
                "name": r.get("name"),
                "status": r.get("status"),
                "last_started": r.get("last_started"),
                "last_analyzed": r.get("last_analyzed"),
                "last_iteration": r.get("last_iteration"),
                "baseline": r.get("baseline"),
                "code_refs": r.get("code_refs") or [],
                "doc": posix(r["doc"]) if r.get("doc") else "",
                "diagram": posix(r["diagram"]) if r.get("diagram") else "",
                "stale": bool(r.get("stale")),
                "changed_files": r.get("changed_files") or [],
            }
            for r in sorted(all_features, key=lambda r: (r.get("module") or "", r.get("name") or r.get("feature") or ""))
        ],
        "counts": dict(sorted(counts.items())),
        "by_iteration": dict(sorted(by_iteration.items())),
        "warnings": warnings,
    }
    return summary, modules, warnings


def _render_project_table(root: Path, project: Dict[str, Any], modules: List[Dict[str, Any]], lang: str) -> str:
    table = labels(lang)
    rows = [table["auto_note"], "", table["project_table_head"]]
    project_dir = project["path"].parent
    for module in sorted(modules, key=lambda m: m["slug"]):
        feature_count = len(module["features"])
        done = sum(1 for r in module["features"].values() if r.get("status") == "diagrammed")
        doc_link = _rel(module["path"], project_dir)
        diagram = module.get("diagram")
        diagram_link = _rel(diagram, project_dir) if diagram and Path(diagram).exists() else ""
        doc_cell = f"[{module['slug']}]({doc_link})" if doc_link else table["none"]
        diagram_cell = f"[{Path(diagram).name}]({diagram_link})" if diagram_link else table["none"]
        rows.append(
            "| "
            + " | ".join(
                [
                    _cell(module.get("name") or module["slug"]),
                    _cell(module.get("summary") or table["none"]),
                    str(feature_count),
                    str(done),
                    _cell(table.get(module.get("status") or "active", module.get("status") or "active")),
                    _cell(doc_cell),
                    _cell(diagram_cell),
                ]
            )
            + " |"
        )
    if len(rows) == 3:
        rows.append(f"| {table['none']} | {table['none']} | 0 | 0 | — | — | — |")
    return "\n".join(rows)


def _render_module_table(module: Dict[str, Any], lang: str) -> str:
    table = labels(lang)
    rows = [table["auto_note"], "", table["module_table_head"]]
    module_dir = module["path"].parent
    for record in sorted(module["features"].values(), key=lambda r: (r.get("name") or r.get("feature") or "")):
        doc = record.get("doc")
        doc_link = _rel(doc, module_dir) if doc else ""
        diagram = record.get("diagram")
        diagram_link = _rel(diagram, module_dir) if diagram and Path(diagram).exists() else ""
        doc_cell = f"[{Path(doc).stem}]({doc_link})" if doc_link else table["none"]
        diagram_cell = f"[{Path(diagram).name}]({diagram_link})" if diagram_link else table["none"]
        rows.append(
            "| "
            + " | ".join(
                [
                    _cell(record.get("name") or record.get("feature")),
                    _cell(_status_text(record, lang)),
                    _cell(record.get("last_analyzed") or table["none"]),
                    _cell(record.get("last_iteration") or table["none"]),
                    _cell(doc_cell),
                    _cell(diagram_cell),
                ]
            )
            + " |"
        )
    if len(rows) == 3:
        rows.append(f"| {table['none']} | — | — | — | — | — |")
    return "\n".join(rows)


def replace_block(text: str, new_content: str) -> Tuple[str, bool]:
    start = text.find(INVENTORY_START)
    if start < 0:
        return text, False
    end = text.find(INVENTORY_END, start + len(INVENTORY_START))
    if end < 0:
        return text, False
    return text[: start + len(INVENTORY_START)] + "\n" + new_content + "\n" + text[end:], True


def update_docs(root: Path, project: Dict[str, Any], modules: List[Dict[str, Any]], lang: str) -> List[str]:
    changed: List[str] = []
    project_text = read_text(project["path"])
    new_table = _render_project_table(root, project, modules, lang)
    updated, ok = replace_block(project_text, new_table)
    if not ok:
        raise BpaError(f"{project['path']} 缺少 {INVENTORY_START} / {INVENTORY_END} 标记。")
    if updated != project_text:
        atomic_write(project["path"], updated)
        changed.append(posix(project["path"]))
    for module in modules:
        text = read_text(module["path"])
        new_module_table = _render_module_table(module, lang)
        updated, ok = replace_block(text, new_module_table)
        if not ok:
            raise BpaError(f"{module['path']} 缺少 {INVENTORY_START} / {INVENTORY_END} 标记。")
        if updated != text:
            atomic_write(module["path"], updated)
            changed.append(posix(module["path"]))
    return changed


def check_links(root: Path, project: Dict[str, Any], modules: List[Dict[str, Any]], repo_root: Optional[Path]) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []
    # project doc / diagram / model links
    if not project["path"].exists():
        errors.append(f"缺少项目文档: {project['path']}")
    if project.get("diagram"):
        if not Path(project["diagram"]).exists():
            errors.append(f"缺少项目总览图: {_rel(project['diagram'], root)}")
        else:
            errs, warns = validate_drawio(Path(project["diagram"]), root)
            errors.extend(f"{_rel(project['diagram'], root)}: {e}" for e in errs)
            warnings.extend(f"{_rel(project['diagram'], root)}: {w}" for w in warns)
    if project.get("model"):
        for node in project["model"].get("nodes") or []:
            link = str(node.get("link") or "")
            if link and not re.match(r"^(https?:|mailto:|data:|#)", link):
                if not (root / link).exists():
                    warnings.append(f"project.md 节点 {node.get('id')} 的链接不存在: {link}")
    for module in modules:
        if not module["path"].exists():
            errors.append(f"缺少模块文档: {module['path']}")
            continue
        if module.get("diagram"):
            if not Path(module["diagram"]).exists():
                errors.append(f"模块 {module['slug']} 缺少模块图: {_rel(module['diagram'], root)}")
            else:
                errs, warns = validate_drawio(Path(module["diagram"]), root)
                errors.extend(f"{_rel(module['diagram'], root)}: {e}" for e in errs)
                warnings.extend(f"{_rel(module['diagram'], root)}: {w}" for w in warns)
        for record in module["features"].values():
            if record.get("status") in ("documented", "diagrammed"):
                if not record.get("doc"):
                    warnings.append(f"模块 {module['slug']} 的功能 {record['feature']} 已分析但没有文档。")
                elif not Path(record["doc"]).exists():
                    errors.append(f"功能文档不存在: {_rel(record['doc'], root)}")
                if record.get("diagram"):
                    if not Path(record["diagram"]).exists():
                        warnings.append(f"功能图不存在: {_rel(record['diagram'], root)}")
                    else:
                        errs, warns = validate_drawio(Path(record["diagram"]), root)
                        errors.extend(f"{_rel(record['diagram'], root)}: {e}" for e in errs)
                        warnings.extend(f"{_rel(record['diagram'], root)}: {w}" for w in warns)
            if record.get("code_refs") and repo_root:
                for ref in record["code_refs"]:
                    target = (repo_root / ref).resolve()
                    if not target.exists() and not any(ch in ref for ch in "*?["):
                        warnings.append(f"功能 {module['slug']}/{record['feature']} 的代码引用不存在: {ref}")
    # Required headings (soft check)
    required = ["业务目标", "主流程", "决策规则", "代码地图"]
    for module in modules:
        for record in module["features"].values():
            body = record.get("body") or ""
            if not body:
                continue
            for heading in required:
                if heading not in body:
                    warnings.append(f"功能 {module['slug']}/{record['feature']} 缺少章节或关键词: {heading}")
    return errors, warnings


def apply_git_stale(root: Path, modules: List[Dict[str, Any]], repo_root: Path) -> List[str]:
    warnings: List[str] = []
    cache: Dict[Tuple[str, Tuple[str, ...]], Tuple[int, str, str]] = {}
    for module in modules:
        for record in module["features"].values():
            baseline = str(record.get("baseline") or "").strip()
            refs = [str(r) for r in (record.get("code_refs") or []) if str(r).strip()]
            if not baseline or not refs:
                continue
            key = (baseline, tuple(refs))
            if key not in cache:
                args = ["diff", "--name-only", f"{baseline}..HEAD", "--", *refs]
                cache[key] = run_git(args, repo_root)
            code, out, err = cache[key]
            if code != 0:
                warnings.append(f"功能 {module['slug']}/{record['feature']} 的 baseline {baseline!r} 无法比较: {err or out}")
                continue
            changed = [line.strip() for line in out.splitlines() if line.strip()]
            if changed:
                record["stale"] = True
                record["changed_files"] = changed
    return warnings


def next_task(summary: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    features = summary.get("features") or []
    if not features:
        return None
    priority = {"analyzing": 0, "stale": 1, "todo": 2, "inventory": 3, "documented": 4}
    candidates = []
    for feature in features:
        status = feature.get("status") or "todo"
        if feature.get("stale"):
            score = 1
        else:
            score = priority.get(status)
        if score is None:
            continue
        if status == "documented" and feature.get("diagram"):
            continue
        candidates.append((score, feature.get("last_started") or "", feature.get("last_analyzed") or "", feature))
    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[0], item[1] or "9999", item[2] or "9999", item[3].get("module") or "", item[3].get("feature") or ""))
    feature = candidates[0][3]
    status = feature.get("status") or "todo"
    if feature.get("stale"):
        reason = "代码基线之后有变更，需刷新"
    else:
        reason = {
            "analyzing": "续做上次未完成的分析",
            "stale": "代码基线之后有变更，需刷新",
            "todo": "尚未分析",
            "inventory": "已在清单中但尚未分析",
            "documented": "已有文档但缺少流程图",
        }.get(status, status)
    return {
        "module": feature.get("module"),
        "module_name": feature.get("module_name"),
        "feature": feature.get("feature"),
        "name": feature.get("name"),
        "status": status,
        "reason": reason,
        "doc": feature.get("doc") or "",
        "diagram": feature.get("diagram") or "",
        "code_refs": feature.get("code_refs") or [],
        "last_analyzed": feature.get("last_analyzed") or "",
        "last_iteration": feature.get("last_iteration") or "",
        "stale": bool(feature.get("stale")),
        "changed_files": feature.get("changed_files") or [],
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="index_status.py",
        description="Index, validate and refresh business-process docs.",
    )
    parser.add_argument("--root", default="docs/business-process", help="docs root (default: docs/business-process)")
    parser.add_argument("--update", action="store_true", help="rewrite generated inventory tables")
    parser.add_argument("--check", action="store_true", help="validate links, diagrams, models and headings")
    parser.add_argument("--next", action="store_true", help="print the next feature to analyze")
    parser.add_argument("--check-git", action="store_true", help="detect features whose code refs changed since baseline")
    parser.add_argument("--strict", action="store_true", help="warnings also fail (with --check)")
    parser.add_argument("--json", action="store_true", help="emit JSON")
    parser.add_argument("--lang", choices=["zh", "en"], help="override table language")
    parser.add_argument("--quiet", action="store_true", help="suppress human-readable summary")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    ensure_utf8_stdout()
    parser = build_parser()
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    if not root.exists():
        print(f"ERROR docs root 不存在: {root}", file=sys.stderr)
        return 2
    try:
        summary, modules, warnings = build_inventory(root)
        project = load_project(root)
        lang = args.lang or summary["project"]["language"]
        repo_root = find_repo_root(root)
        if args.check_git:
            if repo_root is None:
                warnings.append("无法确定 git 仓库根目录；跳过 --check-git。")
            else:
                warnings.extend(apply_git_stale(root, modules, repo_root))
                # rebuild summary feature stale flags
                stale_map = {
                    (m["slug"], fid): rec
                    for m in modules
                    for fid, rec in m["features"].items()
                    if rec.get("stale")
                }
                for feature in summary["features"]:
                    key = (feature.get("module"), feature.get("feature"))
                    if key in stale_map:
                        feature["stale"] = True
                        feature["changed_files"] = stale_map[key].get("changed_files") or []
        errors: List[str] = []
        if args.check:
            errors, more_warnings = check_links(root, project, modules, repo_root)
            warnings.extend(more_warnings)
        if args.update:
            changed = update_docs(root, project, modules, lang)
            summary["changed_files"] = changed
        if args.next:
            task = next_task(summary)
            if args.json:
                print_json({"task": task, "counts": summary["counts"], "warnings": warnings})
            else:
                if task:
                    print(f"NEXT  {task['module']}/{task['feature']}  ({task['status']})")
                    print(f"  name: {task['name']}")
                    print(f"  reason: {task['reason']}")
                    if task["doc"]:
                        print(f"  doc: {task['doc']}")
                    if task["diagram"]:
                        print(f"  diagram: {task['diagram']}")
                else:
                    print("NEXT  none")
            return 0
        summary["warnings"] = warnings
        summary["errors"] = errors
        if args.json:
            print_json(summary)
        elif not args.quiet:
            counts = summary["counts"]
            parts = ", ".join(f"{k}={v}" for k, v in sorted(counts.items()))
            print(f"OK  {root}")
            print(f"  modules={len(summary['modules'])} features={len(summary['features'])} {parts}")
            print(f"  current_month={summary['current_month']} by_iteration={summary['by_iteration']}")
            if summary.get("changed_files"):
                print(f"  updated={len(summary['changed_files'])} files")
            for warning in warnings:
                print(f"  WARN  {warning}")
            for error in errors:
                print(f"  ERROR {error}")
        if errors or (args.check and args.strict and warnings):
            return 1
        return 0
    except BpaError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
