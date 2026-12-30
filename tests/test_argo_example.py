"""Check the Argo CronWorkflow example without a cluster.

The manifest is YAML, so the test reads it, finds the ``dataranger patrol`` command in the container
script and checks it against DataRanger's own argument parser. A mistyped or removed option makes
argparse exit, which fails the test.
"""

from __future__ import annotations

from pathlib import Path
import re
import shlex

import pytest
import yaml

from dataranger.cli import build_parser

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "examples" / "argo" / "cronworkflow.yaml"


def _load_manifest() -> dict:
    return yaml.safe_load(MANIFEST_PATH.read_text(encoding="utf-8"))


def _patrol_template(manifest: dict) -> dict:
    spec = manifest["spec"]["workflowSpec"]
    templates = {t["name"]: t for t in spec["templates"]}
    return templates[spec["entrypoint"]]


def _script(manifest: dict) -> str:
    return "\n".join(_patrol_template(manifest)["container"]["args"])


def _patrol_tokens(manifest: dict) -> list[str]:
    # Join the backslash-continued lines, then find the patrol command.
    script = re.sub(r"\\[ \t]*\r?\n[ \t]*", " ", _script(manifest))
    match = re.search(r"(?m)^[ \t]*(dataranger\s+patrol\b[^\r\n]*)", script)
    assert match is not None, "Expected a 'dataranger patrol' command in the container script"
    tokens = shlex.split(match.group(1))
    assert tokens[:2] == ["dataranger", "patrol"]
    return tokens[1:]


def test_cronworkflow_structure():
    manifest = _load_manifest()
    assert manifest["apiVersion"] == "argoproj.io/v1alpha1"
    assert manifest["kind"] == "CronWorkflow"
    assert manifest["metadata"]["name"]
    assert manifest["spec"]["schedules"] == ["17 6 * * *"]
    assert manifest["spec"]["timezone"] == "UTC"
    assert manifest["spec"]["concurrencyPolicy"] == "Forbid"
    template = _patrol_template(manifest)
    artifact = template["inputs"]["artifacts"][0]
    assert artifact["git"]["repo"].endswith("/dataranger.git")
    assert template["container"]["workingDir"] == artifact["path"]


def test_script_is_safe_for_plain_sh():
    script = _script(_load_manifest())
    assert "set -eu" in script
    # The default sh in python:3.12-slim is dash, which rejects pipefail and exits with code 2,
    # the same code as an escalation.
    assert "pipefail" not in script
    assert re.search(r"dataranger==\d+\.\d+\.\d+", script), "pin a released dataranger version"


def test_patrol_command_matches_the_real_parser():
    args = build_parser().parse_args(_patrol_tokens(_load_manifest()))
    assert args.command == "patrol"
    assert args.json is True
    assert args.fail_on_escalate is True
    assert (args.table, args.ref_table, args.manifest_table) == (
        "transactions", "customers", "control_totals")


def test_invalid_patrol_command_is_rejected():
    tokens = _patrol_tokens(_load_manifest()) + ["--no-such-option"]
    with pytest.raises(SystemExit) as excinfo:
        build_parser().parse_args(tokens)
    assert excinfo.value.code == 2