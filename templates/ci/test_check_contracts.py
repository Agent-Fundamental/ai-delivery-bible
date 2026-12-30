"""Contract checks and failures that must block an empty project."""
import shutil
import subprocess
import sys

import check_contracts as cc
import pytest
import yaml


def _x1(text):
    return list(cc.x1_no_floating_image_tags("x.yaml", text))


def test_x1_flags_latest_and_missing_tag():
    for image in ("nginx:latest", "nginx", "nginx:", "registry.local:5000/app"):
        assert _x1(f"image: {image}")
    assert _x1("  - image: 'quay.io/strimzi/kafka:latest'")


def test_x1_passes_pinned():
    for image in ("nginx:1.27.1", "registry.local:5000/app:1.2.3", "app@sha256:0123abcd"):
        assert not _x1(f"image: {image}")


def test_every_rule_in_yml_has_evaluator():
    cc.validate_rulepack(cc.RULES_YML)


def _project(tmp_path):
    (tmp_path / "ci").mkdir()
    (tmp_path / "contracts").mkdir()
    shutil.copy(cc.__file__, tmp_path / "ci/check_contracts.py")
    path = tmp_path / "contracts/rules.yml"
    path.write_text(yaml.safe_dump(cc.RULES_YML))
    return path


def _run(tmp_path):
    return subprocess.run([sys.executable, "ci/check_contracts.py"], cwd=tmp_path,
                          capture_output=True, text=True)


def test_empty_project_accepts_valid_rulepack(tmp_path):
    _project(tmp_path)
    result = _run(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "0 file(s)" in result.stdout


@pytest.mark.parametrize("kind", ["missing", "yaml", "null", "unknown", "empty_rules", "empty_scope", "waivers"])
def test_invalid_rulepack_blocks_even_without_target_files(tmp_path, kind):
    path = _project(tmp_path)
    if kind == "missing":
        path.unlink()
    elif kind == "yaml":
        path.write_text("rules: [")
    elif kind == "null":
        path.write_text("null")
    else:
        data = yaml.safe_load(path.read_text())
        if kind == "unknown":
            data["rules"][0]["id"] = "missing-evaluator"
        elif kind == "empty_rules":
            data["rules"] = []
        elif kind == "empty_scope":
            data["scope_default"] = []
        else:
            data["waivers"] = []
        path.write_text(yaml.safe_dump(data))
    result = _run(tmp_path)
    assert result.returncode != 0
    assert "FAIL" in result.stdout + result.stderr


def test_installed_gate_rejects_then_accepts_image(tmp_path):
    _project(tmp_path)
    deployment = tmp_path / "deployment.yml"
    deployment.write_text("image: nginx:latest\n")
    result = _run(tmp_path)
    assert result.returncode == 1 and "nginx:latest" in result.stdout
    deployment.write_text("image: nginx:1.26.1\n")
    result = _run(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr


def test_duplicate_rule_cannot_claim_two_checks():
    data = dict(cc.RULES_YML, rules=cc.RULES_YML["rules"] * 2)
    with pytest.raises(ValueError, match="duplicate"):
        cc.validate_rulepack(data)
