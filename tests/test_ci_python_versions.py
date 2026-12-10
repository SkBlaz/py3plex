from pathlib import Path


def test_main_tests_workflow_includes_python_313_and_drops_38():
    workflow = Path(__file__).resolve().parents[1] / ".github/workflows/tests.yml"
    text = workflow.read_text(encoding="utf-8")

    assert 'python-version: ["3.9", "3.10", "3.11", "3.12", "3.13"]' in text
    assert "python-version: \"3.8\"" not in text


def test_main_tests_workflow_does_not_cache_cleared_venv():
    workflow = Path(__file__).resolve().parents[1] / ".github/workflows/tests.yml"
    text = workflow.read_text(encoding="utf-8")
    cache_step = text.split("- name: Cache uv dependencies", 1)[1].split(
        "- name: Install system dependencies", 1
    )[0]

    assert "uses: actions/cache@v4" in cache_step
    assert "path: ~/.cache/uv" in cache_step
    assert ".venv" not in cache_step


def test_main_tests_workflow_installs_uv_with_python():
    workflow = Path(__file__).resolve().parents[1] / ".github/workflows/tests.yml"
    text = workflow.read_text(encoding="utf-8")
    test_job = text.split("  test:\n", 1)[1].split("\n  test-minimal:", 1)[0]
    uv_step = test_job.split("- name: Install uv", 1)[1].split(
        "- name: Cache uv dependencies", 1
    )[0]

    assert "run: python -m pip install uv" in uv_step


def test_main_tests_workflow_installs_test_and_arrow_extras():
    workflow = Path(__file__).resolve().parents[1] / ".github/workflows/tests.yml"
    text = workflow.read_text(encoding="utf-8")
    test_job = text.split("  test:\n", 1)[1].split("\n  test-minimal:", 1)[0]

    assert 'uv pip install -e ".[tests,arrow]"' in test_job


def test_pyproject_classifiers_include_python_313():
    pyproject = Path(__file__).resolve().parents[1] / "pyproject.toml"
    text = pyproject.read_text(encoding="utf-8")

    assert "Programming Language :: Python :: 3.13" in text
