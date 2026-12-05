#!/usr/bin/env python3
"""Check documentation reachability and local document links without Sphinx."""

from __future__ import annotations

import fnmatch
import posixpath
import re
import sys
from pathlib import Path

EXCLUDED_DIRS = {"_build", "_templates", "AUTOGEN_results", "generated"}
DIRECTIVE = re.compile(
    r"^([ \t]*)\.\.\s+toctree::[^\n]*\n" r"((?:(?:[ \t]+[^\n]*)?\n)*)",
    re.MULTILINE,
)
DOC_LINK = re.compile(r":doc:`(?:[^`<]*<)?([^`>]+)>?`")
INCLUDE = re.compile(r"^\s*\.\.\s+include::\s+(\S+)", re.MULTILINE)


def _normalize(source: str, target: str) -> str:
    if target.startswith("/"):
        return posixpath.normpath(target.lstrip("/"))
    return posixpath.normpath(posixpath.join(posixpath.dirname(source), target))


def _resolve(source: str, target: str, documents: set[str]) -> str:
    normalized = _normalize(source, target)
    if normalized in documents:
        return normalized
    for suffix in (".rst", ".md"):
        if normalized + suffix in documents:
            return normalized + suffix
    return normalized


def check_docs(docfiles_dir: str) -> tuple[list[str], list[tuple[str, str]]]:
    """Return unreachable RST/Markdown pages and broken local document links."""
    root = Path(docfiles_dir)
    documents = {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.suffix in {".rst", ".md"}
        and not (set(path.relative_to(root).parts) & EXCLUDED_DIRS)
    }
    edges: dict[str, set[str]] = {doc: set() for doc in documents}
    broken: set[tuple[str, str]] = set()

    for source in sorted(documents):
        text = (root / source).read_text(encoding="utf-8")
        for directive in DIRECTIVE.finditer(text + "\n"):
            lines = directive.group(2).splitlines()
            use_glob = any(line.strip() == ":glob:" for line in lines)
            for line in lines:
                target = line.strip()
                if not target or target.startswith(":"):
                    continue
                target = target.split("<")[-1].rstrip(">").strip()
                if "://" in target or target == "self":
                    continue
                if use_glob:
                    pattern = _normalize(source, target)
                    matches = {
                        doc
                        for doc in documents
                        if fnmatch.fnmatchcase(posixpath.splitext(doc)[0], pattern)
                    }
                    if not matches:
                        broken.add((source, target))
                    edges[source].update(matches)
                else:
                    resolved = _resolve(source, target, documents)
                    if resolved not in documents:
                        broken.add((source, target))
                    else:
                        edges[source].add(resolved)

        for target in INCLUDE.findall(text):
            resolved = _normalize(source, target)
            if resolved in documents:
                edges[source].add(resolved)
            elif not (root / resolved).is_file():
                broken.add((source, target))

        for target in DOC_LINK.findall(text):
            if _resolve(source, target.strip(), documents) not in documents:
                broken.add((source, target.strip()))

    reachable: set[str] = set()
    pending = ["index.rst"]
    while pending:
        source = pending.pop()
        if source not in reachable:
            reachable.add(source)
            pending.extend(edges.get(source, set()) - reachable)

    return sorted(documents - reachable), sorted(broken)


def main() -> int:
    orphans, broken = check_docs(str(Path(__file__).resolve().parent))
    if orphans:
        print(f"ERROR: {len(orphans)} documentation page(s) unreachable from index:")
        for path in orphans:
            print(f"  - {path}")
    if broken:
        print(f"ERROR: {len(broken)} broken local document link(s):")
        for source, target in broken:
            print(f"  - {source} -> {target}")
    if orphans or broken:
        return 1
    print("OK: 0 orphaned documentation pages and 0 broken local document links.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
