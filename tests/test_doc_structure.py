"""Regression tests for documentation structure and executable onboarding."""

import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "check_doc_orphans", ROOT / "docfiles/check_doc_orphans.py"
)
CHECKER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CHECKER)


def test_markdown_glob_absolute_links_and_include(tmp_path):
    (tmp_path / "_templates").mkdir()
    (tmp_path / "_templates/module.rst").write_text(
        "{{ fullname }}\n", encoding="utf-8"
    )
    (tmp_path / "guides").mkdir()
    (tmp_path / "index.rst").write_text(
        "Index\n=====\n\n.. toctree::\n   :glob:\n\n   guides/*\n",
        encoding="utf-8",
    )
    (tmp_path / "guides/start.rst").write_text(
        ":doc:`Guide </guides/guide>`\n\n.. include:: ../partial.rst\n",
        encoding="utf-8",
    )
    (tmp_path / "guides/guide.md").write_text("# Guide\n", encoding="utf-8")
    (tmp_path / "partial.rst").write_text("Included text.\n", encoding="utf-8")
    assert CHECKER.check_docs(str(tmp_path)) == ([], [])


def test_disconnected_toctree_is_not_reachable(tmp_path):
    for name, text in {
        "index.rst": "Index\n=====\n",
        "island.rst": ".. toctree::\n\n   child\n",
        "child.md": "# Child\n",
    }.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    assert CHECKER.check_docs(str(tmp_path)) == (["child.md", "island.rst"], [])


def test_broken_toctree_and_doc_targets(tmp_path):
    (tmp_path / "index.rst").write_text(
        ".. toctree::\n\n   missing\n\n:doc:`Also missing <absent>`\n",
        encoding="utf-8",
    )
    assert CHECKER.check_docs(str(tmp_path)) == (
        [],
        [("index.rst", "absent"), ("index.rst", "missing")],
    )


def test_documentation_homepage_ci_badges_match_readme():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    homepage = (ROOT / "docfiles/index.rst").read_text(encoding="utf-8")

    readme_badges = {
        label: (image, target)
        for label, image, target in re.findall(
            r"\[!\[([^\]]+)\]\(([^)]+)\)\]\(([^)]+)\)", readme
        )
    }
    homepage_badges = {
        label: (image, target)
        for image, target, label in re.findall(
            r"\.\. image:: ([^\n]+)\n\s+:target: ([^\n]+)\n\s+:alt: ([^\n]+)",
            homepage,
        )
    }

    for label in ("Tests", "Documentation"):
        assert homepage_badges[label] == readme_badges[label]


def _rst_first_python(path):
    text = path.read_text(encoding="utf-8")
    match = re.search(r"\.\. code-block:: python\n\n((?:    .*\n|\n)+)", text)
    return "\n".join(
        line[4:] if line.startswith("    ") else line
        for line in match.group(1).splitlines()
    ).strip()


def test_onboarding_queries_match_and_execute(capsys):
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    snippet = re.search(r"```python\n(.*?)```", readme, re.DOTALL).group(1).strip()
    assert readme.splitlines().index("## Quickstart") < 50
    assert len(snippet.splitlines()) <= 10
    homepage = (ROOT / "docfiles/index.rst").read_text(encoding="utf-8")
    homepage = homepage[homepage.index("Quickstart\n") : homepage.index("Start Here\n")]
    match = re.search(r"\.\. code-block:: python\n\n((?:    .*\n|\n)+)", homepage)
    home_snippet = "\n".join(
        line[4:] if line.startswith("    ") else line
        for line in match.group(1).splitlines()
    ).strip()
    assert home_snippet == snippet
    assert (
        _rst_first_python(ROOT / "docfiles/getting_started/tutorial_10min.rst")
        == snippet
    )
    namespace = {}
    exec(compile(snippet, "README quickstart", "exec"), namespace)
    result = namespace["result"]
    assert result.count == 1
    assert result.attributes["mean_centrality"]["__global__"] > 0
    assert "mean_centrality" in capsys.readouterr().out


def test_tutorial_construction_and_community_examples_execute():
    text = (ROOT / "docfiles/getting_started/tutorial_10min.rst").read_text(
        encoding="utf-8"
    )
    blocks = re.findall(r"\.\. code-block:: python\n\n((?:    .*\n|\n)+)", text)
    namespaces = []
    for block in blocks[1:]:
        snippet = "\n".join(
            line[4:] if line.startswith("    ") else line for line in block.splitlines()
        )
        namespace = {}
        exec(compile(snippet, "Quick Start Tutorial", "exec"), namespace)
        namespaces.append(namespace)
    constructed = namespaces[0]["network"]
    assert len(list(constructed.get_nodes())) == 6
    assert len(list(constructed.get_edges())) == 5
    community = namespaces[1]
    assert set(community["partition"]) == set(community["network"].get_nodes())
    assert len(set(community["partition"].values())) > 1
