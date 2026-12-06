"""Headless result plots and paginated PDF reports."""

from __future__ import annotations

import json
import textwrap
from pathlib import Path
from typing import Any

import numpy as np

from py3plex.exceptions import Py3plexIOError
from .errors import DslExecutionError


def histogram(
    result: Any, column: str, bins: int, log_x: bool, log_y: bool, ax: Any
) -> Any:
    """Render a histogram without modifying Matplotlib global state."""
    from matplotlib.figure import Figure

    if not isinstance(bins, int) or isinstance(bins, bool) or bins <= 0:
        raise DslExecutionError("Histogram bins must be a positive integer.")
    if column not in result.attributes:
        raise DslExecutionError(f"Unknown histogram column {column!r}.")
    source = result.attributes[column]
    values = [
        (
            source.get(item)
            if isinstance(source, dict)
            else (source[i] if i < len(source) else None)
        )
        for i, item in enumerate(result.items)
    ]
    numbers = []
    for value in values:
        if isinstance(value, dict):
            value = value.get("mean")
        if value is None:
            continue
        try:
            number = float(value)
        except (TypeError, ValueError) as exc:
            raise DslExecutionError(
                f"Column {column!r} contains nonnumeric values."
            ) from exc
        if np.isfinite(number) and (not log_x or number > 0):
            numbers.append(number)
    edges = bins
    if log_x and numbers:
        low, high = min(numbers), max(numbers)
        if low == high:
            low, high = low / np.sqrt(10), high * np.sqrt(10)
            low = max(np.nextafter(0.0, 1.0), low)
            high = min(np.finfo(float).max, high)
        edges = np.geomspace(low, high, bins + 1)
    if ax is None:
        ax = Figure(figsize=(8, 4.5)).subplots()
    ax.hist(numbers, bins=edges, log=log_y, color="#2563eb", edgecolor="white")
    if log_x:
        ax.set_xscale("log")
    ax.set_xlabel(column)
    ax.set_ylabel("Count")
    ax.set_title(f"{column} distribution")
    return ax


def report_pdf(
    result: Any, path: Any, title: str, columns: list[str] | None, dsl: str | None
) -> Path:
    """Export result rows, full query evidence, and metadata to PDF."""
    from matplotlib.backends.backend_pdf import PdfPages
    from matplotlib.figure import Figure
    from .result import _json_safe

    frame = result.to_pandas()
    if columns is not None:
        missing = set(columns) - set(frame.columns)
        if missing:
            raise DslExecutionError(f"Unknown report columns: {sorted(missing)}")
        frame = frame[columns]
    path = Path(path)
    query = dsl or json.dumps(
        _json_safe(
            result.meta.get("query_ast", (result.provenance or {}).get("query"))
        ),
    )
    metadata = {key: value for key, value in result.meta.items() if key != "query_ast"}
    evidence = [
        "DSL / captured query AST",
        query,
        "Provenance / analysis metadata",
        json.dumps(_json_safe(metadata), indent=2),
    ]
    lines = [
        part
        for block in evidence
        for line in block.splitlines()
        for part in (textwrap.wrap(line, width=100) or [""])
    ]
    try:
        with PdfPages(path, metadata={"Title": title, "Creator": "py3plex DSL"}) as pdf:
            for start in range(0, max(1, len(frame)), 25):
                figure = Figure(figsize=(11.7, 8.3), facecolor="#f8fafc")
                figure.text(
                    0.06, 0.93, title, fontsize=22, weight="bold", color="#0f172a"
                )
                figure.text(
                    0.06,
                    0.88,
                    f"{result.target}: {len(frame):,} result rows",
                    fontsize=11,
                )
                ax = figure.add_axes((0.06, 0.12, 0.88, 0.70))
                ax.set_axis_off()
                rows = frame.iloc[start : start + 25]
                if len(rows) and len(frame.columns):
                    table = ax.table(
                        cellText=[
                            [
                                (
                                    f"{value:.6g}"
                                    if isinstance(value, float)
                                    and column
                                    not in ("id", "node", "source", "target", "layer")
                                    else str(value)
                                )
                                for column, value in zip(frame.columns, row)
                            ]
                            for row in rows.itertuples(index=False, name=None)
                        ],
                        colLabels=list(frame.columns),
                        loc="upper center",
                        cellLoc="left",
                    )
                    table.auto_set_font_size(False)
                    table.set_fontsize(8)
                    table.scale(1, 1.5)
                    for (row, _), cell in table.get_celld().items():
                        cell.set_edgecolor("#e2e8f0")
                        cell.set_facecolor("#dbeafe" if row == 0 else "#ffffff")
                else:
                    ax.text(0, 1, "No result rows.", va="top")
                figure.text(
                    0.06,
                    0.05,
                    "Metrics: 6 significant digits. Query and provenance follow in the appendix.",
                    fontsize=9,
                )
                pdf.savefig(figure)
            for start in range(0, len(lines), 48):
                figure = Figure(figsize=(11.7, 8.3))
                figure.text(
                    0.06, 0.94, "Query & provenance", fontsize=18, weight="bold"
                )
                figure.text(
                    0.06,
                    0.88,
                    "\n".join(lines[start : start + 48]),
                    family="monospace",
                    fontsize=8,
                    va="top",
                )
                pdf.savefig(figure)
    except OSError as exc:
        raise Py3plexIOError(f"Failed to write PDF report: {path}") from exc
    return path
