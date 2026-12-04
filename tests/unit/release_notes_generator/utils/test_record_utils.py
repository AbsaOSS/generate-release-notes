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
"""
Unit tests for format_row_with_suppression in record_utils.
"""

import pytest

from release_notes_generator.utils.record_utils import format_row_with_suppression

ROW_FMT = "{type}: {number} _{title}_"
DEVELOPED_FMT = "{number} _{title}_ developed by {developers} in {pull-requests}"


def _values(**overrides) -> dict:
    values = {"type": "Bug", "number": "#1", "title": "Plain title"}
    values.update(overrides)
    return values


# --- basic behaviour ---


@pytest.mark.parametrize(
    "template, values, expected",
    [
        pytest.param(ROW_FMT, _values(), "Bug: #1 _Plain title_", id="all-placeholders-filled"),
        pytest.param("{Type}: {NUMBER} _{Title}_", _values(), "Bug: #1 _Plain title_", id="case-insensitive"),
        pytest.param("{number} {unknown}", _values(), "#1 {unknown}", id="unknown-placeholder-untouched"),
        pytest.param("  {number}   _{title}_ ", {}, "{number} _{title}_", id="empty-values"),
        pytest.param("{type}:   {number}\n_{title}_", _values(), "Bug: #1 _Plain title_", id="whitespace-collapsed"),
    ],
)
def test_format_row_basic_behaviour(template, values, expected):
    """Placeholders are filled from the values and whitespace runs are collapsed."""
    assert format_row_with_suppression(template, values) == expected


# --- suppression of fragments for empty values ---


@pytest.mark.parametrize(
    "template, overrides, expected",
    [
        pytest.param(ROW_FMT, {"type": ""}, "#1 _Plain title_", id="empty-type"),
        pytest.param(
            "{number} _{title}_ assigned to {assignees}",
            {"assignees": ""},
            "#1 _Plain title_",
            id="empty-assignees",
        ),
        pytest.param(
            DEVELOPED_FMT,
            {"developers": "", "pull-requests": ""},
            "#1 _Plain title_",
            id="empty-developers-and-pull-requests",
        ),
        pytest.param(
            DEVELOPED_FMT,
            {"developers": "@dev", "pull-requests": ""},
            "#1 _Plain title_ developed by @dev",
            id="empty-pull-requests-only",
        ),
        pytest.param(
            "{number} _{title}_ assigned to {assignees}",
            {"title": "Explain {assignees}", "assignees": ""},
            "#1 _Explain {assignees}_",
            id="placeholder-in-value-kept",
        ),
    ],
)
def test_format_row_suppresses_fragments_for_empty_values(template, overrides, expected):
    """Fragments of empty values are removed from the template, never from inserted values."""
    assert format_row_with_suppression(template, _values(**overrides)) == expected


# --- values are inserted literally (#371) ---


@pytest.mark.parametrize(
    "title",
    [
        pytest.param(r"Support \d in paths", id="unknown-escape-d"),
        pytest.param(r"Path C:\Users\docs", id="unknown-escape-U"),
        pytest.param(r"Match \p{L} letters", id="unknown-escape-p"),
        pytest.param(r"Fix C:\new folder", id="escape-n"),
        pytest.param(r"Tab \t separated", id="escape-t"),
        pytest.param(r"Escape \g<0> handling", id="group-ref-g0"),
        pytest.param(r"Backref \1 support", id="group-ref-1"),
        pytest.param("Trailing backslash \\", id="trailing-backslash"),
        pytest.param(r"Double \\ backslash", id="double-backslash"),
    ],
)
def test_format_row_inserts_backslash_title_literally(title):
    """A backslash in the title is not read as a regex escape."""
    assert format_row_with_suppression(ROW_FMT, _values(title=title)) == f"Bug: #1 _{title}_"


@pytest.mark.parametrize("key", ["type", "author", "assignees", "developers", "pull-requests"])
def test_format_row_inserts_backslash_in_any_field_literally(key):
    """A backslash in any other field is inserted as written."""
    template = "{type} {number} {author} {assignees} {developers} {pull-requests}"
    values = {
        "type": "Bug",
        "number": "#1",
        "author": "@a",
        "assignees": "@b",
        "developers": "@c",
        "pull-requests": "#2",
    }
    values[key] = r"x\d\U\g<0>y"
    expected = template.format(**values)
    assert format_row_with_suppression(template, values) == expected


@pytest.mark.parametrize(
    "title",
    [
        pytest.param("Docs: explain {assignees} placeholder", id="later-key"),
        pytest.param("Rename {developers} field", id="developers"),
        pytest.param("Mention {number} in docs", id="earlier-key"),
        pytest.param("Self {title} reference", id="self"),
        pytest.param("Upper {ASSIGNEES} case", id="other-case"),
    ],
)
def test_format_row_does_not_expand_placeholders_inside_values(title):
    """A placeholder name inside a value stays as text."""
    template = "{number} _{title}_ assigned to {assignees} developed by {developers}"
    values = {"number": "#1", "title": title, "assignees": "@alice", "developers": "@bob"}
    expected = f"#1 _{title}_ assigned to @alice developed by @bob"
    assert format_row_with_suppression(template, values) == expected
