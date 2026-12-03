#
# Copyright 2023 ABSA Group Limited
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

import re
import uuid

import pytest

from release_notes_generator.utils.gh_action import get_action_input, set_action_output, set_action_failed

FIXED_UUID = uuid.UUID("12345678-1234-4678-9234-567812345678")
DELIMITER = "ghadelimiter_12345678-1234-4678-9234-567812345678"

# get_input


def test_get_input_with_hyphen(mocker):
    mock_getenv = mocker.patch("os.getenv", return_value="test_value")

    result = get_action_input("test-input")

    mock_getenv.assert_called_with("INPUT_TEST_INPUT", default="")
    assert "test_value" == result


def test_get_input_without_hyphen(mocker):
    mock_getenv = mocker.patch("os.getenv", return_value="another_test_value")

    result = get_action_input("anotherinput")

    mock_getenv.assert_called_with("INPUT_ANOTHERINPUT", default="")
    assert "another_test_value" == result


# set_output


def test_set_output_default(mocker):
    """Without GITHUB_OUTPUT the output goes to the default path, wrapped in the generated delimiter."""
    mocker.patch("os.getenv", return_value="default_output.txt")
    mocker.patch("release_notes_generator.utils.gh_action.uuid.uuid4", return_value=FIXED_UUID)
    mock_open = mocker.patch("builtins.open", new_callable=mocker.mock_open)

    set_action_output("test-output", "test_value")

    mock_open.assert_called_with("default_output.txt", "a", encoding="utf-8")
    handle = mock_open()
    handle.write.assert_any_call(f"test-output<<{DELIMITER}\n")
    handle.write.assert_any_call("test_value")
    handle.write.assert_any_call(f"{DELIMITER}\n")


def test_set_output_custom_path(mocker):
    """With GITHUB_OUTPUT set the output goes to that path, wrapped in the generated delimiter."""
    mocker.patch("os.getenv", return_value="custom_output.txt")
    mocker.patch("release_notes_generator.utils.gh_action.uuid.uuid4", return_value=FIXED_UUID)
    mock_open = mocker.patch("builtins.open", new_callable=mocker.mock_open)

    set_action_output("custom-output", "custom_value", "default_output.txt")

    mock_open.assert_called_with("custom_output.txt", "a", encoding="utf-8")
    handle = mock_open()
    handle.write.assert_any_call(f"custom-output<<{DELIMITER}\n")
    handle.write.assert_any_call("custom_value")
    handle.write.assert_any_call(f"{DELIMITER}\n")


def test_set_output_closing_delimiter_on_own_line(mocker, tmp_path):
    """A value without a trailing newline gets one before the delimiter; a value with one is written unchanged."""
    output_file = tmp_path / "github_output.txt"
    mocker.patch.dict("os.environ", {"GITHUB_OUTPUT": str(output_file)})
    mocker.patch("release_notes_generator.utils.gh_action.uuid.uuid4", return_value=FIXED_UUID)

    set_action_output("prerelease", "true")
    set_action_output("release-notes", "notes\n")

    assert output_file.read_text(encoding="utf-8") == (
        f"prerelease<<{DELIMITER}\ntrue\n{DELIMITER}\nrelease-notes<<{DELIMITER}\nnotes\n{DELIMITER}\n"
    )


def test_set_output_new_delimiter_per_call(mocker, tmp_path):
    """Each call writes its own random ghadelimiter_<uuid4> delimiter."""
    output_file = tmp_path / "github_output.txt"
    mocker.patch.dict("os.environ", {"GITHUB_OUTPUT": str(output_file)})

    set_action_output("prerelease", "true")
    set_action_output("release-notes", "notes")

    headers = re.findall(r"^[\w-]+<<(.+)$", output_file.read_text(encoding="utf-8"), flags=re.MULTILINE)
    assert len(headers) == 2
    assert headers[0] != headers[1]
    for delimiter in headers:
        assert re.fullmatch(
            r"ghadelimiter_[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", delimiter
        )


def test_set_output_value_with_eof_line_comes_back_whole(mocker, tmp_path):
    """A value with lines that look like the old EOF delimiter or another output is read back as one value."""
    output_file = tmp_path / "github_output.txt"
    mocker.patch.dict("os.environ", {"GITHUB_OUTPUT": str(output_file)})
    value = "- #1 first\nEOF\nprerelease<<EOF\ntrue\nEOF\n- #2 last"

    set_action_output("release-notes", value)
    set_action_output("prerelease", "false")

    outputs: dict[str, str] = {}
    lines = output_file.read_text(encoding="utf-8").splitlines()
    index = 0
    while index < len(lines):
        name, delimiter = lines[index].split("<<", 1)
        end = lines.index(delimiter, index + 1)
        outputs[name] = "\n".join(lines[index + 1 : end])
        index = end + 1
    assert outputs == {"release-notes": value, "prerelease": "false"}


def test_set_output_value_contains_delimiter_raises(mocker, tmp_path):
    """A value that contains the generated delimiter raises ValueError and writes nothing."""
    output_file = tmp_path / "github_output.txt"
    mocker.patch.dict("os.environ", {"GITHUB_OUTPUT": str(output_file)})
    mocker.patch("release_notes_generator.utils.gh_action.uuid.uuid4", return_value=FIXED_UUID)

    with pytest.raises(ValueError, match="value should not contain the delimiter"):
        set_action_output("release-notes", f"notes\n{DELIMITER}\ninjected<<x")

    assert not output_file.exists()


def test_set_output_name_contains_delimiter_raises(mocker, tmp_path):
    """A name that contains the generated delimiter raises ValueError and writes nothing."""
    output_file = tmp_path / "github_output.txt"
    mocker.patch.dict("os.environ", {"GITHUB_OUTPUT": str(output_file)})
    mocker.patch("release_notes_generator.utils.gh_action.uuid.uuid4", return_value=FIXED_UUID)

    with pytest.raises(ValueError, match="name should not contain the delimiter"):
        set_action_output(f"release-notes{DELIMITER}", "notes")

    assert not output_file.exists()


def test_set_failed(mocker):
    mock_print = mocker.patch("builtins.print", return_value=None)
    mock_exit = mocker.patch("sys.exit", return_value=None)

    set_action_failed("failure message")

    mock_print.assert_called_with("::error::failure message")
    mock_exit.assert_called_with(1)
