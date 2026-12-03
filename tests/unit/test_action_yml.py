#
# Copyright 2026 ABSA Group Limited
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#

"""Check that action.yml keeps the caller's job untouched, as DEVELOPER.md § Action venv describes."""

from pathlib import Path

import yaml

ACTION = yaml.safe_load((Path(__file__).resolve().parents[2] / "action.yml").read_text(encoding="utf-8"))
STEPS = ACTION["runs"]["steps"]


def step(step_id: str) -> dict:
    return next(s for s in STEPS if s.get("id") == step_id)


def test_venv_lives_under_runner_temp():
    run = step("venv")["run"]
    assert 'VENV="$RUNNER_TEMP/generate-release-notes-venv"' in run
    assert "venv .venv" not in run


def test_venv_step_unsets_variables_that_redirect_pip():
    assert "unset PIP_TARGET PIP_PREFIX PIP_USER PIP_ROOT PIP_PYTHON PYTHONPATH" in step("venv")["run"]


def test_venv_step_rejects_python_below_3_11():
    run = step("venv")["run"]
    assert "sys.version_info >= (3, 11)" in run
    assert "::error::generate-release-notes needs Python >= 3.11 on PATH." in run


def test_no_step_writes_to_the_callers_environment():
    for s in STEPS:
        run = s.get("run", "")
        assert "GITHUB_ENV" not in run, s["name"]
        assert "GITHUB_PATH" not in run, s["name"]


def test_main_runs_on_the_venv_python_with_isolated_environment():
    run = step("release-notes-generator")["run"]
    assert '"${{ steps.venv.outputs.python }}" -E "${{ github.action_path }}/main.py"' in run


def test_every_input_reaches_main_py():
    env = step("release-notes-generator")["env"]
    for name in ACTION["inputs"]:
        key = "INPUT_" + name.upper().replace("-", "_")
        assert env.get(key) == "${{ inputs." + name + " }}", name
