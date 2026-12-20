from __future__ import annotations

import ast
import difflib
import os
import re
from pathlib import Path
from typing import Any

from app.security.policy import SecurityPolicyError, resolve_safe_path

DEFAULT_IGNORED_DIRS = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    "dist",
    "build",
    ".next",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "coverage",
}

EXTENSION_LANGUAGE_MAP = {
    ".py": "Python",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".go": "Go",
    ".rs": "Rust",
    ".java": "Java",
    ".cs": "C#",
    ".rb": "Ruby",
    ".sql": "SQL",
    ".json": "JSON",
    ".yml": "YAML",
    ".yaml": "YAML",
    ".toml": "TOML",
    ".md": "Markdown",
}


class RepoIndexer:
    """Hybrid deterministic repository intelligence engine (tree, languages, frameworks, AST symbols, context selection)."""

    def __init__(self, root_path: Path | str, ignored_dirs: set[str] | None = None) -> None:
        self.root = Path(root_path).resolve()
        self.ignored_dirs = ignored_dirs or DEFAULT_IGNORED_DIRS

    def list_files(self, max_files: int = 500) -> list[str]:
        files: list[str] = []
        if not self.root.exists():
            return files
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = sorted(d for d in dirnames if d not in self.ignored_dirs)
            for fname in sorted(filenames):
                full = Path(dirpath) / fname
                try:
                    rel = full.relative_to(self.root).as_posix()
                except ValueError:
                    continue
                files.append(rel)
                if len(files) >= max_files:
                    return files
        return files

    def build_index(self) -> dict[str, Any]:
        files = self.list_files()
        lang_counts: dict[str, int] = {}
        config_files: list[str] = []
        test_files: list[str] = []
        entry_points: list[str] = []
        symbols_index: dict[str, list[dict[str, Any]]] = {}

        for rel in files:
            p = Path(rel)
            ext = p.suffix.lower()
            if ext in EXTENSION_LANGUAGE_MAP:
                lang = EXTENSION_LANGUAGE_MAP[ext]
                lang_counts[lang] = lang_counts.get(lang, 0) + 1

            lower = rel.lower()
            name = p.name.lower()
            if name in {
                "pyproject.toml",
                "requirements.txt",
                "package.json",
                "tsconfig.json",
                "cargo.toml",
                "go.mod",
                "docker-compose.yml",
                "dockerfile",
            }:
                config_files.append(rel)

            if (
                name.startswith("test_")
                or name.endswith("_test.py")
                or ".test." in name
                or ".spec." in name
                or "/tests/" in f"/{lower}"
            ):
                test_files.append(rel)

            if name in {"main.py", "app.py", "server.py", "index.ts", "index.js", "manage.py"}:
                entry_points.append(rel)

            if ext == ".py" and len(symbols_index) < 120:
                syms = self._extract_python_symbols(self.root / rel)
                if syms:
                    symbols_index[rel] = syms

        primary_language = max(
            ((k, v) for k, v in lang_counts.items() if k not in {"JSON", "YAML", "TOML", "Markdown"}),
            key=lambda x: x[1],
            default=(None, 0),
        )[0]

        framework = self._detect_framework(files)
        test_framework = self._detect_test_framework(files)
        dependencies = self._extract_dependencies(files)
        readme_excerpt = self._read_readme_excerpt()

        return {
            "total_files": len(files),
            "files": files,
            "languages": lang_counts,
            "primary_language": primary_language,
            "framework": framework,
            "test_framework": test_framework,
            "config_files": config_files,
            "test_files": test_files,
            "entry_points": entry_points,
            "dependencies": dependencies,
            "symbols_count": sum(len(v) for v in symbols_index.values()),
            "symbols": symbols_index,
            "readme_excerpt": readme_excerpt,
        }

    def _extract_python_symbols(self, path: Path) -> list[dict[str, Any]]:
        try:
            source = path.read_text(encoding="utf-8", errors="ignore")
            tree = ast.parse(source)
        except Exception:
            return []
        symbols: list[dict[str, Any]] = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                symbols.append({"type": "function", "name": node.name, "line": node.lineno})
            elif isinstance(node, ast.ClassDef):
                symbols.append({"type": "class", "name": node.name, "line": node.lineno})
        return symbols[:50]

    def _detect_framework(self, files: list[str]) -> str | None:
        deps = " ".join(self._extract_dependencies(files)).lower()
        if "fastapi" in deps:
            return "FastAPI"
        if "django" in deps:
            return "Django"
        if "flask" in deps:
            return "Flask"
        if "next" in deps:
            return "Next.js"
        if "react" in deps:
            return "React"
        if "express" in deps:
            return "Express"
        return None

    def _detect_test_framework(self, files: list[str]) -> str | None:
        lower_files = {f.lower() for f in files}
        deps = " ".join(self._extract_dependencies(files)).lower()
        if "pytest" in deps or any(f.startswith("test_") or f.endswith("_test.py") for f in lower_files):
            return "pytest"
        if "vitest" in deps:
            return "vitest"
        if "jest" in deps:
            return "jest"
        if any(f.endswith(".py") for f in lower_files):
            return "unittest"
        return None

    def _extract_dependencies(self, files: list[str]) -> list[str]:
        deps: list[str] = []
        for candidate in ("requirements.txt", "pyproject.toml", "package.json"):
            if candidate in files:
                try:
                    content = (self.root / candidate).read_text(encoding="utf-8", errors="ignore")
                except Exception:
                    continue
                if candidate == "requirements.txt":
                    for line in content.splitlines():
                        line = line.strip()
                        if line and not line.startswith("#"):
                            pkg = re.split(r"[=<>!~\[]", line)[0].strip()
                            if pkg:
                                deps.append(pkg)
                elif candidate == "pyproject.toml":
                    for m in re.finditer(r'"([a-zA-Z0-9_\-]+)(?:\[[^\]]+\])?[><=~!]*[^"]*"', content):
                        deps.append(m.group(1))
                elif candidate == "package.json":
                    for m in re.finditer(r'"([@a-zA-Z0-9_\-/]+)"\s*:\s*"[\^~>=<0-9][^"]*"', content):
                        deps.append(m.group(1))
        return list(dict.fromkeys(deps))[:80]

    def _read_readme_excerpt(self) -> str:
        for name in ("README.md", "readme.md", "README.rst", "README.txt"):
            p = self.root / name
            if p.exists() and p.is_file():
                try:
                    return p.read_text(encoding="utf-8", errors="ignore")[:2000]
                except Exception:
                    return ""
        return ""

    def search_text(self, query: str, max_results: int = 40) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        q = query.lower().strip()
        if not q:
            return results
        for rel in self.list_files(max_files=400):
            p = self.root / rel
            if p.suffix.lower() not in EXTENSION_LANGUAGE_MAP:
                continue
            try:
                content = p.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            for lineno, line in enumerate(content.splitlines(), start=1):
                if q in line.lower():
                    results.append({"file": rel, "line": lineno, "text": line.strip()[:240]})
                    if len(results) >= max_results:
                        return results
        return results

    def select_relevant_context(
        self,
        task_text: str,
        focus_files: list[str] | None = None,
        max_tokens: int = 16_000,
    ) -> dict[str, str]:
        """Select the highest-relevance files within an approximate token budget (1 token ~= 4 chars)."""
        char_budget = max_tokens * 4
        used_chars = 0
        selected: dict[str, str] = {}

        keywords = [
            w.lower()
            for w in re.findall(r"[a-zA-Z_][a-zA-Z0-9_]{2,}", task_text)
            if w.lower() not in {"the", "and", "for", "with", "that", "this", "from", "should", "when", "bug", "fix"}
        ]
        all_files = self.list_files(max_files=400)
        scores: list[tuple[int, str]] = []
        focus_set = {f.replace("\\", "/") for f in (focus_files or [])}

        for rel in all_files:
            if Path(rel).suffix.lower() not in EXTENSION_LANGUAGE_MAP:
                continue
            score = 0
            if rel in focus_set:
                score += 100
            lower_rel = rel.lower()
            for kw in keywords[:20]:
                if kw in lower_rel:
                    score += 8
            try:
                text = (self.root / rel).read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            lower_text = text.lower()
            for kw in keywords[:15]:
                if kw in lower_text:
                    score += min(lower_text.count(kw), 5)
            if "test" in lower_rel:
                score += 2
            if score > 0 or len(all_files) <= 15:
                scores.append((score, rel))

        scores.sort(key=lambda x: x[0], reverse=True)
        for _score, rel in scores:
            try:
                target = resolve_safe_path(self.root, rel)
                content = target.read_text(encoding="utf-8", errors="ignore")
            except (SecurityPolicyError, OSError):
                continue
            if len(content) > 16_000:
                content = content[:16_000] + "\n... [truncated]"
            if used_chars + len(content) > char_budget and selected:
                break
            selected[rel] = content
            used_chars += len(content)
        return selected


def compute_unified_diff(file_path: str, original: str | None, modified: str | None) -> tuple[str, int, int]:
    orig_lines = (original or "").splitlines(keepends=True)
    mod_lines = (modified or "").splitlines(keepends=True)
    diff = "".join(
        difflib.unified_diff(
            orig_lines,
            mod_lines,
            fromfile=f"a/{file_path}" if original is not None else "/dev/null",
            tofile=f"b/{file_path}" if modified is not None else "/dev/null",
        )
    )
    added = sum(1 for ln in diff.splitlines() if ln.startswith("+") and not ln.startswith("+++"))
    removed = sum(1 for ln in diff.splitlines() if ln.startswith("-") and not ln.startswith("---"))
    return diff, added, removed
