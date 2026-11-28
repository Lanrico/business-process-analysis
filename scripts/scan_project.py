#!/usr/bin/env python3
"""Inventory a repository for business-process analysis.

This script collects evidence, not business decisions: manifests, languages,
directories, README excerpt, git state and candidate entry points (HTTP/CLI/
job/event/domain model). The agent groups that evidence into modules and
features.

Usage:
  python scripts/scan_project.py --root /path/to/repo --json
  python scripts/scan_project.py --root /path/to/repo --markdown
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from bpa_common import (
    BpaError,
    ensure_utf8_stdout,
    git_info,
    now_iso,
    posix,
    print_json,
    safe_int,
    write_json,
)

SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    "vendor",
    "dist",
    "build",
    "out",
    "target",
    "coverage",
    ".next",
    ".nuxt",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".idea",
    ".vscode",
    "site-packages",
    "bower_components",
    ".terraform",
    ".serverless",
    ".cache",
    "tmp",
    "temp",
}

CANDIDATE_SKIP_DIRS = SKIP_DIRS | {
    "test",
    "tests",
    "__tests__",
    "spec",
    "specs",
    "fixtures",
    "examples",
    "example",
    "migrations",
    "migration",
    "seeds",
    "docs",
    "doc",
}

LANG_BY_EXT = {
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".vue": "Vue",
    ".svelte": "Svelte",
    ".java": "Java",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".go": "Go",
    ".rs": "Rust",
    ".cs": "C#",
    ".fs": "F#",
    ".php": "PHP",
    ".rb": "Ruby",
    ".swift": "Swift",
    ".scala": "Scala",
    ".clj": "Clojure",
    ".ex": "Elixir",
    ".exs": "Elixir",
    ".dart": "Dart",
    ".c": "C",
    ".h": "C/C++",
    ".cpp": "C++",
    ".cc": "C++",
    ".hpp": "C++",
    ".sql": "SQL",
    ".sh": "Shell",
    ".ps1": "PowerShell",
}

SOURCE_EXTS = set(LANG_BY_EXT) | {".m", ".r", ".lua", ".pl", ".pm", ".groovy", ".graphql", ".proto"}

MANIFEST_NAMES = {
    "package.json": "Node.js",
    "pnpm-lock.yaml": "pnpm",
    "yarn.lock": "Yarn",
    "package-lock.json": "npm",
    "pyproject.toml": "Python",
    "setup.py": "Python",
    "setup.cfg": "Python",
    "requirements.txt": "Python",
    "Pipfile": "Python",
    "go.mod": "Go",
    "Cargo.toml": "Rust",
    "pom.xml": "Maven",
    "build.gradle": "Gradle",
    "build.gradle.kts": "Gradle",
    "settings.gradle": "Gradle",
    "composer.json": "PHP",
    "Gemfile": "Ruby",
    "mix.exs": "Elixir",
    "pubspec.yaml": "Dart",
    "*.csproj": "C#",
    "*.fsproj": "F#",
    "*.sln": "C#",
    "Dockerfile": "Docker",
    "docker-compose.yml": "Docker Compose",
    "docker-compose.yaml": "Docker Compose",
    "compose.yml": "Docker Compose",
    "compose.yaml": "Docker Compose",
    "Makefile": "Make",
    "justfile": "Just",
    "Procfile": "Process",
    "README.md": "README",
}

# (kind, extensions, regex, label)
PATTERNS: List[Tuple[str, set[str], re.Pattern, str]] = [
    ("http", {".py"}, re.compile(r"@(?:app|router|bp|api)\.(?:get|post|put|patch|delete)\(\s*['\"]([^'\"]*)['\"]"), "Python web route"),
    ("http", {".py"}, re.compile(r"@api_view\(\s*\[?\s*['\"]([A-Z]+)"), "DRF api_view"),
    ("http", {".py"}, re.compile(r"class\s+(\w+View(?:Set)?)\b"), "Django/FastAPI view"),
    ("http", {".py"}, re.compile(r"(?:path|re_path)\(\s*r?['\"]([^'\"]+)['\"]"), "Django URL pattern"),
    ("http", {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}, re.compile(r"(?:app|router|server|api)\.(?:get|post|put|patch|delete)\(\s*['\"`]([^'\"`]+)"), "Express/Fastify route"),
    ("http", {".js", ".jsx", ".ts", ".tsx"}, re.compile(r"@(Get|Post|Put|Patch|Delete|Controller)\(([^)]*)\)"), "NestJS decorator"),
    ("http", {".java", ".kt"}, re.compile(r"@(RestController|RequestMapping|GetMapping|PostMapping|PutMapping|DeleteMapping|PatchMapping)\b"), "Spring route"),
    ("http", {".go"}, re.compile(r"(?:http\.HandleFunc|\.(?:GET|POST|PUT|PATCH|DELETE))\(\s*\"([^\"]+)\""), "Go route"),
    ("http", {".cs"}, re.compile(r"\[(HttpGet|HttpPost|HttpPut|HttpPatch|HttpDelete|Route)\b"), "ASP.NET route"),
    ("http", {".php"}, re.compile(r"Route::(?:get|post|put|patch|delete|resource)\(\s*['\"]([^'\"]+)"), "Laravel route"),
    ("http", {".rb"}, re.compile(r"^\s*(?:get|post|put|patch|delete|resources)\s+['\"]([^'\"]+)"), "Rails route"),
    ("http", {".rs"}, re.compile(r"(?:\.route|get|post|put|delete)\(\s*\"([^\"]+)\""), "Rust web route"),
    ("cli", {".py"}, re.compile(r"(?:argparse\.ArgumentParser|@click\.command|@app\.command|typer\.Typer|def\s+main\s*\()"), "Python CLI entry"),
    ("cli", {".js", ".ts"}, re.compile(r"(?:commander|yargs|\.command\()"), "Node CLI entry"),
    ("cli", {".go"}, re.compile(r"(?:cobra\.Command|urfave/cli|flag\.Parse)"), "Go CLI entry"),
    ("job", {".py"}, re.compile(r"@(?:shared_task|celery\.task|app\.task|scheduled_job|periodic_task)\b"), "Python background job"),
    ("job", {".js", ".ts"}, re.compile(r"(?:cron\.schedule|@Cron\(|setInterval\(|scheduleJob|agenda\.define)"), "Node scheduled job"),
    ("job", {".java", ".kt"}, re.compile(r"@Scheduled\b"), "JVM scheduled job"),
    ("job", {".go"}, re.compile(r"(?:time\.NewTicker|cron\.New|cron\.AddFunc)"), "Go scheduled job"),
    ("event", {".py", ".js", ".ts", ".java", ".kt", ".go", ".cs"}, re.compile(r"(?:@event|on_event|subscribe\(|consume\(|@KafkaListener|@RabbitListener|EventBus|listener\()"), "event handler/subscriber"),
    ("model", {".py"}, re.compile(r"class\s+(\w+)\(.*(?:models\.Model|Model|Base)\)"), "Python domain model"),
    ("model", {".ts", ".js"}, re.compile(r"(?:@Entity\(|class\s+\w+\s+extends\s+Model)"), "TS/JS domain entity"),
    ("model", {".java", ".kt"}, re.compile(r"@Entity\b"), "JVM entity"),
    ("model", {".go"}, re.compile(r"type\s+(\w+)\s+struct\s*\{" ), "Go domain type"),
    ("model", {".sql"}, re.compile(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[`\"]?(\w+)", re.IGNORECASE), "SQL table"),
]


def _is_hidden(name: str) -> bool:
    return name.startswith(".") and name not in (".", "..")


def iter_files(root: Path, skip_dirs: set[str], max_files: int = 200000) -> Iterable[Path]:
    count = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d.lower() not in skip_dirs and not _is_hidden(d)]
        for name in filenames:
            if _is_hidden(name):
                continue
            yield Path(dirpath) / name
            count += 1
            if count >= max_files:
                return


def read_small_text(path: Path, max_bytes: int = 512 * 1024) -> Optional[str]:
    try:
        if path.stat().st_size > max_bytes:
            return None
        data = path.read_bytes()
        if b"\x00" in data[:4096]:
            return None
        return data.decode("utf-8", errors="replace")
    except OSError:
        return None


def detect_manifests(root: Path) -> List[Dict[str, str]]:
    found: List[Dict[str, str]] = []
    candidates = [root]
    for child in sorted(root.iterdir()):
        if child.is_dir() and child.name.lower() not in SKIP_DIRS and not _is_hidden(child.name):
            candidates.append(child)
            for grand in sorted(child.iterdir()):
                if grand.is_dir() and grand.name.lower() not in SKIP_DIRS and not _is_hidden(grand.name):
                    candidates.append(grand)
    for directory in candidates:
        try:
            files = list(directory.iterdir())
        except OSError:
            continue
        for file in files:
            if not file.is_file():
                continue
            name = file.name
            kind = MANIFEST_NAMES.get(name)
            if kind is None:
                for pattern, pattern_kind in MANIFEST_NAMES.items():
                    if pattern.startswith("*.") and name.endswith(pattern[1:]):
                        kind = pattern_kind
                        break
            if kind:
                found.append({"path": posix(file.relative_to(root)), "kind": kind})
    # de-duplicate, keep root-first
    seen = set()
    out = []
    for item in found:
        key = item["path"]
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def language_stats(root: Path) -> List[Dict[str, Any]]:
    counter: Counter[str] = Counter()
    for file in iter_files(root, SKIP_DIRS):
        lang = LANG_BY_EXT.get(file.suffix.lower())
        if lang:
            counter[lang] += 1
    return [{"language": lang, "files": count} for lang, count in counter.most_common(12)]


def directory_summary(root: Path, limit: int = 30) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    try:
        children = sorted(root.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        return rows
    for child in children:
        if not child.is_dir() or child.name.lower() in SKIP_DIRS or _is_hidden(child.name):
            continue
        count = 0
        samples: List[str] = []
        for file in iter_files(child, SKIP_DIRS, max_files=50000):
            count += 1
            if len(samples) < 3 and file.suffix.lower() in SOURCE_EXTS:
                samples.append(posix(file.relative_to(root)))
        rows.append({"path": posix(child.relative_to(root)), "files": count, "samples": samples})
    rows.sort(key=lambda r: (-r["files"], r["path"]))
    return rows[:limit]


def readme_excerpt(root: Path, lines: int = 80) -> str:
    candidates = sorted(root.glob("README*")) + sorted(root.glob("readme*"))
    if not candidates:
        return ""
    text = read_small_text(candidates[0], max_bytes=256 * 1024)
    if not text:
        return ""
    out = []
    for line in text.splitlines()[:lines]:
        out.append(line.rstrip())
    return "\n".join(out).strip()[:6000]


def _confidence(path: Path, kind: str) -> str:
    lower = posix(path).lower()
    if any(part in lower for part in ("/test", "/spec", "/example", "/fixture", "/migration")):
        return "low"
    if any(part in lower for part in ("/api/", "/routes/", "/controllers/", "/handlers/", "/views/", "/endpoints/", "/tasks/", "/jobs/")):
        return "high"
    return "medium"


def scan_candidates(root: Path, max_candidates: int, include_tests: bool, max_file_kb: int) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    skip_dirs = SKIP_DIRS if include_tests else CANDIDATE_SKIP_DIRS
    max_bytes = max_file_kb * 1024
    for file in iter_files(root, skip_dirs):
        if len(results) >= max_candidates:
            break
        ext = file.suffix.lower()
        if ext not in SOURCE_EXTS:
            continue
        text = read_small_text(file, max_bytes=max_bytes)
        if not text:
            continue
        lines = text.splitlines()
        for kind, exts, pattern, label in PATTERNS:
            if ext not in exts:
                continue
            for lineno, line in enumerate(lines, 1):
                if len(results) >= max_candidates:
                    break
                match = pattern.search(line)
                if not match:
                    continue
                evidence = ""
                if match.groups():
                    evidence = next((g for g in match.groups() if g), "") or match.group(0)
                else:
                    evidence = match.group(0)
                results.append(
                    {
                        "kind": kind,
                        "label": label,
                        "path": posix(file.relative_to(root)),
                        "line": lineno,
                        "evidence": evidence.strip()[:160],
                        "confidence": _confidence(file.relative_to(root), kind),
                    }
                )
                continue  # one match per pattern per line is enough
    return results


def scan(root: Path, args: argparse.Namespace) -> Dict[str, Any]:
    root = root.resolve()
    if not root.exists() or not root.is_dir():
        raise BpaError(f"仓库目录不存在: {root}")
    manifests = detect_manifests(root)
    languages = language_stats(root)
    directories = directory_summary(root)
    readme = readme_excerpt(root, lines=args.readme_lines)
    git = None if args.no_git else git_info(root)
    candidates = scan_candidates(root, args.max_candidates, args.include_tests, args.max_file_kb)
    project_name = root.name
    package_name = ""
    for item in manifests:
        if item["path"] == "package.json":
            try:
                data = json.loads((root / "package.json").read_text(encoding="utf-8"))
                package_name = str(data.get("name") or "")
            except Exception:
                pass
    existing_docs = {"root": "docs/business-process", "found": False, "schema": ""}
    project_doc = root / "docs" / "business-process" / "project.md"
    if project_doc.exists():
        existing_docs["found"] = True
        try:
            from bpa_common import parse_frontmatter
            fm, _ = parse_frontmatter(project_doc.read_text(encoding="utf-8"))
            existing_docs["schema"] = str(fm.get("bpa_schema") or "")
        except Exception:
            pass
    warnings: List[str] = []
    if not manifests:
        warnings.append("没有发现常见构建/包管理清单；请根据目录结构判断技术栈。")
    if git is None:
        warnings.append("当前目录不是 git 仓库；增量分析需要人工指定变更文件。")
    if len(candidates) >= args.max_candidates:
        warnings.append(f"候选入口达到上限 {args.max_candidates}，结果已截断；可调大 --max-candidates 或缩小扫描范围。")
    kinds = Counter(item["kind"] for item in candidates)
    return {
        "schema": "bpa/project-scan/v1",
        "root": posix(root),
        "generated_at": now_iso(),
        "project": {
            "name": package_name or project_name,
            "directory": project_name,
            "readme_excerpt": readme,
            "manifests": manifests,
            "languages": languages,
            "git": git,
        },
        "directories": directories,
        "candidates": candidates,
        "candidate_counts": dict(sorted(kinds.items())),
        "existing_docs": existing_docs,
        "warnings": warnings,
    }


def to_markdown(data: Dict[str, Any]) -> str:
    project = data["project"]
    lines = [f"# Project scan: {project['name']}", ""]
    lines.append(f"- Root: `{data['root']}`")
    lines.append(f"- Generated: {data['generated_at']}")
    if project.get("git"):
        git = project["git"]
        lines.append(f"- Git: `{git.get('branch')}` @ `{git.get('head')}` (dirty files: {git.get('dirty_files')})")
    lines.append("")
    lines.append("## Manifests")
    if project["manifests"]:
        for item in project["manifests"]:
            lines.append(f"- `{item['path']}` — {item['kind']}")
    else:
        lines.append("- (none found)")
    lines.append("")
    lines.append("## Languages")
    if project["languages"]:
        for item in project["languages"]:
            lines.append(f"- {item['language']}: {item['files']} files")
    else:
        lines.append("- (none found)")
    lines.append("")
    lines.append("## Top directories")
    for item in data["directories"][:15]:
        lines.append(f"- `{item['path']}/` — {item['files']} files")
    lines.append("")
    lines.append("## Candidate entry points")
    if not data["candidates"]:
        lines.append("- (none found; inspect manually)")
    else:
        lines.append("| kind | confidence | file:line | evidence |")
        lines.append("|---|---|---|---|")
        for item in data["candidates"][:80]:
            ev = str(item["evidence"]).replace("|", "\\|")
            lines.append(f"| {item['kind']} | {item['confidence']} | `{item['path']}:{item['line']}` | `{ev}` |")
        if len(data["candidates"]) > 80:
            lines.append(f"\n… {len(data['candidates']) - 80} more; see JSON output.")
    lines.append("")
    lines.append("## Existing analysis docs")
    if data["existing_docs"]["found"]:
        lines.append(f"- Found `{data['existing_docs']['root']}/project.md` (schema: `{data['existing_docs']['schema'] or 'unknown'}`)")
    else:
        lines.append("- Not initialized.")
    if data["warnings"]:
        lines.append("")
        lines.append("## Warnings")
        for warning in data["warnings"]:
            lines.append(f"- {warning}")
    return "\n".join(lines) + "\n"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scan_project.py",
        description="Inventory a repository for business-process analysis (manifests, languages, directories, candidate entry points).",
    )
    parser.add_argument("--root", default=".", help="repository root (default: current directory)")
    parser.add_argument("--json", action="store_true", help="emit JSON (default)")
    parser.add_argument("--markdown", action="store_true", help="emit a human-readable Markdown summary")
    parser.add_argument("-o", "--output", help="write JSON or Markdown to this file")
    parser.add_argument("--max-candidates", type=int, default=200, help="cap candidate entry points (default 200)")
    parser.add_argument("--max-file-kb", type=int, default=512, help="skip files larger than this for candidate scanning")
    parser.add_argument("--readme-lines", type=int, default=80, help="README excerpt lines (default 80)")
    parser.add_argument("--include-tests", action="store_true", help="also scan test/spec/example directories")
    parser.add_argument("--no-git", action="store_true", help="skip git inspection")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    ensure_utf8_stdout()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        data = scan(Path(args.root), args)
    except BpaError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 2
    if args.markdown:
        text = to_markdown(data)
    else:
        text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        out = Path(args.output).resolve()
        if args.markdown:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(text, encoding="utf-8", newline="\n")
        else:
            write_json(out, data)
        print(f"OK  {out}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
