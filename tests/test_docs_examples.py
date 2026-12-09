"""
Test documentation examples pipeline.

This test suite validates:
1. Examples in examples/getting_started/ can be executed
2. Outputs are captured correctly
3. RST files reference the correct outputs
4. Validation catches errors
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest


# Paths
REPO_ROOT = Path(__file__).parent.parent
EXAMPLES_DIR = REPO_ROOT / "examples" / "getting_started"
SCRIPTS_DIR = REPO_ROOT / "scripts"


@pytest.fixture(scope="module")
def generated_outputs(tmp_path_factory):
    output_dir = tmp_path_factory.mktemp("docs_outputs")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("PY3PLEX_DOCS_OUTPUT_DIR", str(output_dir))
        subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "generate_docs_outputs.py")],
            cwd=REPO_ROOT, check=True, timeout=60,
        )
        yield output_dir


def test_examples_directory_exists():
    """Test that examples/getting_started directory exists."""
    assert EXAMPLES_DIR.exists(), f"Examples directory not found: {EXAMPLES_DIR}"
    assert EXAMPLES_DIR.is_dir(), f"Examples path is not a directory: {EXAMPLES_DIR}"


def test_generate_script_exists():
    """Test that the generate_docs_outputs.py script exists."""
    script = SCRIPTS_DIR / "generate_docs_outputs.py"
    assert script.exists(), f"Generate script not found: {script}"


def test_validate_script_exists():
    """Test that the validate_docs_outputs.py script exists."""
    script = SCRIPTS_DIR / "validate_docs_outputs.py"
    assert script.exists(), f"Validate script not found: {script}"


def test_generate_outputs(generated_outputs):
    """Test that generate_docs_outputs.py runs successfully."""
    with open(generated_outputs / "manifest.json") as f:
        manifest = json.load(f)
    
    assert 'version' in manifest
    assert 'examples' in manifest
    assert len(manifest['examples']) > 0, "No examples found in manifest"


def test_manifest_structure(generated_outputs):
    """Test that the manifest has the correct structure."""
    with open(generated_outputs / "manifest.json") as f:
        manifest = json.load(f)
    
    # Check structure
    assert 'version' in manifest
    assert 'examples' in manifest
    assert 'generated' in manifest
    
    # Check each example entry
    for example_name, example_data in manifest['examples'].items():
        assert 'success' in example_data
        if example_data['success']:
            assert 'output_file' in example_data
            # Verify output file exists
            output_file = generated_outputs / example_data['output_file']
            assert output_file.exists(), f"Output file not found: {output_file}"


def test_output_files_created(generated_outputs):
    """Test that output files are created for successful examples."""
    with open(generated_outputs / "manifest.json") as f:
        manifest = json.load(f)
    
    # Check each successful example has an output file
    for example_name, example_data in manifest['examples'].items():
        if example_data['success']:
            output_file = generated_outputs / f"{example_name}.txt"
            assert output_file.exists(), f"Output file not found: {output_file}"
            # Check file is not empty
            content = output_file.read_text()
            assert len(content) > 0, f"Output file is empty: {output_file}"


def test_validate_outputs(generated_outputs):
    """Test that validate_docs_outputs.py runs successfully."""
    # Validate
    val_script = SCRIPTS_DIR / "validate_docs_outputs.py"
    result = subprocess.run(
        [sys.executable, str(val_script)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )
    
    assert result.returncode == 0, (
        f"Validate script failed:\n"
        f"stdout: {result.stdout}\n"
        f"stderr: {result.stderr}"
    )


@pytest.mark.parametrize("example_file", list(EXAMPLES_DIR.glob("*.py")) if EXAMPLES_DIR.exists() else [])
def test_individual_example(example_file):
    """Test that each example can be run individually."""
    # Respect SKIP_CI markers declared in the file's docstring
    try:
        content = example_file.read_text(encoding="utf-8")
        for line in content.splitlines()[:20]:
            if "SKIP_CI" in line:
                pytest.skip(f"SKIP_CI marker: {line.strip()}")
    except Exception:
        pass

    result = subprocess.run(
        [sys.executable, str(example_file)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=30,
        env={
            **subprocess.os.environ,
            'TQDM_DISABLE': '1',
            'PYTHONWARNINGS': 'ignore',
            'PYTHONPATH': str(REPO_ROOT),
        },
    )
    
    assert result.returncode == 0, (
        f"Example {example_file.name} failed:\n"
        f"stdout: {result.stdout}\n"
        f"stderr: {result.stderr}"
    )
