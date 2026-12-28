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

import pytest

from release_notes_generator.model.chapter import Chapter
from release_notes_generator.chapters.service_chapters import ServiceChapters
from release_notes_generator.utils.constants import (
    MERGED_PRS_LINKED_TO_NOT_CLOSED_ISSUES,
    CLOSED_ISSUES_WITHOUT_PULL_REQUESTS,
    CLOSED_ISSUES_WITHOUT_USER_DEFINED_LABELS,
    MERGED_PRS_WITHOUT_ISSUE_AND_USER_DEFINED_LABELS,
    CLOSED_PRS_WITHOUT_ISSUE_AND_USER_DEFINED_LABELS,
    OTHERS_NO_TOPIC,
    DIRECT_COMMITS,
    DEFAULT_SERVICE_CHAPTER_ORDER,
)
from release_notes_generator.utils.enums import DuplicityScopeEnum

# __init__


def test_initialization(service_chapters):
    assert service_chapters.sort_ascending is True
    assert service_chapters.print_empty_chapters is True
    assert service_chapters.user_defined_labels == ["bug", "enhancement"]
    assert isinstance(service_chapters.chapters[CLOSED_ISSUES_WITHOUT_PULL_REQUESTS], Chapter)


# populate


def test_populate_closed_issue(service_chapters, record_with_issue_closed_no_pull):
    service_chapters.populate({1: record_with_issue_closed_no_pull})

    assert 1 == len(service_chapters.chapters[CLOSED_ISSUES_WITHOUT_PULL_REQUESTS].rows)
    assert 1 == len(service_chapters.chapters[CLOSED_ISSUES_WITHOUT_USER_DEFINED_LABELS].rows)


def test_populate_merged_pr(service_chapters, pull_request_record_merged):
    service_chapters.populate({123: pull_request_record_merged})

    assert 1 == len(service_chapters.chapters[MERGED_PRS_WITHOUT_ISSUE_AND_USER_DEFINED_LABELS].rows)


def test_populate_closed_pr(service_chapters, pull_request_record_closed):
    service_chapters.populate({2: pull_request_record_closed})

    assert 1 == len(service_chapters.chapters[CLOSED_PRS_WITHOUT_ISSUE_AND_USER_DEFINED_LABELS].rows)


def test_populate_not_closed_issue(service_chapters, record_with_issue_open_one_pull_closed):
    service_chapters.populate({1: record_with_issue_open_one_pull_closed})
    print(service_chapters.to_string())

    assert 1 == len(service_chapters.chapters[MERGED_PRS_LINKED_TO_NOT_CLOSED_ISSUES].rows)


def test_populate_not_closed_issue_without_pull(service_chapters, record_with_issue_open_no_pull):
    service_chapters.populate({1: record_with_issue_open_no_pull})
    print(service_chapters.to_string())

    assert 0 == len(service_chapters.chapters[CLOSED_ISSUES_WITHOUT_PULL_REQUESTS].rows)
    assert 0 == len(service_chapters.chapters[CLOSED_ISSUES_WITHOUT_USER_DEFINED_LABELS].rows)
    assert 0 == len(service_chapters.chapters[MERGED_PRS_WITHOUT_ISSUE_AND_USER_DEFINED_LABELS].rows)
    assert 0 == len(service_chapters.chapters[CLOSED_PRS_WITHOUT_ISSUE_AND_USER_DEFINED_LABELS].rows)
    assert 0 == len(service_chapters.chapters[MERGED_PRS_LINKED_TO_NOT_CLOSED_ISSUES].rows)
    assert 0 == len(service_chapters.chapters[OTHERS_NO_TOPIC].rows)


def test_populate_no_issue_with_pull(service_chapters, issue_request_record_with_merged_pr_with_issue_mentioned):
    service_chapters.populate({1: issue_request_record_with_merged_pr_with_issue_mentioned})
    print(service_chapters.to_string())

    assert 1 == len(service_chapters.chapters[MERGED_PRS_LINKED_TO_NOT_CLOSED_ISSUES].rows)


def test_populate_closed_issue_scope_custom(service_chapters, record_with_issue_closed_no_pull, mocker):
    mocker.patch(
        "release_notes_generator.action_inputs.ActionInputs.get_duplicity_scope", return_value=DuplicityScopeEnum.CUSTOM
    )

    service_chapters.populate({1: record_with_issue_closed_no_pull})

    assert 1 == len(service_chapters.chapters[CLOSED_ISSUES_WITHOUT_PULL_REQUESTS].rows)
    assert 0 == len(service_chapters.chapters[CLOSED_ISSUES_WITHOUT_USER_DEFINED_LABELS].rows)


def test_populate_closed_issue_duplicity(service_chapters, record_with_issue_closed_no_pull, mocker):
    mocker.patch(
        "release_notes_generator.action_inputs.ActionInputs.get_duplicity_scope", return_value=DuplicityScopeEnum.NONE
    )

    service_chapters.used_record_numbers.append(1)
    service_chapters.populate({1: record_with_issue_closed_no_pull})

    assert 0 == len(service_chapters.chapters[CLOSED_ISSUES_WITHOUT_PULL_REQUESTS].rows)
    assert 0 == len(service_chapters.chapters[CLOSED_ISSUES_WITHOUT_USER_DEFINED_LABELS].rows)


# to_string with hidden chapters


def test_to_string_with_no_hidden_chapters(service_chapters, record_with_issue_closed_no_pull):
    service_chapters.populate({1: record_with_issue_closed_no_pull})
    result = service_chapters.to_string()

    assert CLOSED_ISSUES_WITHOUT_PULL_REQUESTS in result
    assert CLOSED_ISSUES_WITHOUT_USER_DEFINED_LABELS in result


def test_to_string_with_single_hidden_chapter(record_with_issue_closed_no_pull):
    service_chapters = ServiceChapters(
        sort_ascending=True,
        print_empty_chapters=True,
        user_defined_labels=["bug", "enhancement"],
        hidden_chapters=[CLOSED_ISSUES_WITHOUT_PULL_REQUESTS],
    )
    service_chapters.populate({1: record_with_issue_closed_no_pull})
    result = service_chapters.to_string()

    assert CLOSED_ISSUES_WITHOUT_PULL_REQUESTS not in result
    assert CLOSED_ISSUES_WITHOUT_USER_DEFINED_LABELS in result


def test_to_string_with_multiple_hidden_chapters(record_with_issue_closed_no_pull):
    service_chapters = ServiceChapters(
        sort_ascending=True,
        print_empty_chapters=True,
        user_defined_labels=["bug", "enhancement"],
        hidden_chapters=[
            CLOSED_ISSUES_WITHOUT_PULL_REQUESTS,
            CLOSED_ISSUES_WITHOUT_USER_DEFINED_LABELS,
        ],
    )
    service_chapters.populate({1: record_with_issue_closed_no_pull})
    result = service_chapters.to_string()

    assert CLOSED_ISSUES_WITHOUT_PULL_REQUESTS not in result
    assert CLOSED_ISSUES_WITHOUT_USER_DEFINED_LABELS not in result
    # Other empty chapters should still be shown since print_empty_chapters=True
    assert MERGED_PRS_WITHOUT_ISSUE_AND_USER_DEFINED_LABELS in result


def test_to_string_with_hidden_chapter_not_in_results(pull_request_record_merged):
    service_chapters = ServiceChapters(
        sort_ascending=True,
        print_empty_chapters=True,
        user_defined_labels=["bug", "enhancement"],
        hidden_chapters=[CLOSED_ISSUES_WITHOUT_PULL_REQUESTS],  # This chapter won't be populated
    )
    service_chapters.populate({123: pull_request_record_merged})
    result = service_chapters.to_string()

    # CLOSED_ISSUES_WITHOUT_PULL_REQUESTS shouldn't appear anyway (not populated)
    assert CLOSED_ISSUES_WITHOUT_PULL_REQUESTS not in result
    # MERGED_PRS_WITHOUT_ISSUE_AND_USER_DEFINED_LABELS should appear
    assert MERGED_PRS_WITHOUT_ISSUE_AND_USER_DEFINED_LABELS in result


# to_string - duplicity icon


@pytest.mark.parametrize(
    "chapter_order, hidden_chapters, expected_icons",
    [
        (None, [], [False, True]),
        ([CLOSED_ISSUES_WITHOUT_USER_DEFINED_LABELS, CLOSED_ISSUES_WITHOUT_PULL_REQUESTS], [], [False, True]),
        ([CLOSED_ISSUES_WITHOUT_PULL_REQUESTS, CLOSED_ISSUES_WITHOUT_USER_DEFINED_LABELS], [], [False, True]),
        (None, [CLOSED_ISSUES_WITHOUT_PULL_REQUESTS], [False]),
        (None, [CLOSED_ISSUES_WITHOUT_USER_DEFINED_LABELS], [False]),
    ],
)
def test_to_string_duplicity_icon_from_second_rendered_occurrence(
    record_with_issue_closed_no_pull, chapter_order, hidden_chapters, expected_icons
):
    """The first rendered occurrence has no icon in any chapter order, and hidden chapters are not counted."""
    service_chapters = ServiceChapters(
        user_defined_labels=["bug", "enhancement"],
        hidden_chapters=hidden_chapters,
        chapter_order=chapter_order,
    )
    service_chapters.populate({1: record_with_issue_closed_no_pull})

    rows = [line for line in service_chapters.to_string().splitlines() if "[#121]" in line]

    assert [row.startswith("- 🔔 ") for row in rows] == expected_icons


@pytest.mark.parametrize("next_batch", ["empty", "other_record", "same_record"])
def test_populate_incrementally_keeps_duplicity_icons(
    record_with_issue_closed_no_pull, pull_request_record_merged, next_batch
):
    """A later populate call does not put the icon on the first occurrence of an already rendered record."""
    batches = {
        "empty": {},
        "other_record": {2: pull_request_record_merged},
        "same_record": {1: record_with_issue_closed_no_pull},
    }
    service_chapters = ServiceChapters(user_defined_labels=["bug", "enhancement"])
    service_chapters.populate({1: record_with_issue_closed_no_pull})
    service_chapters.populate(batches[next_batch])

    rows = [line for line in service_chapters.to_string().splitlines() if "[#121]" in line]

    assert [row.startswith("- 🔔 ") for row in rows] == [False, True]


# to_string with custom chapter order


def test_to_string_default_chapter_order(service_chapters, record_with_issue_closed_no_pull):
    """Default order places CLOSED_ISSUES_WITHOUT_USER_DEFINED_LABELS before CLOSED_ISSUES_WITHOUT_PULL_REQUESTS."""
    service_chapters.populate({1: record_with_issue_closed_no_pull})
    result = service_chapters.to_string()

    pos_no_labels = result.index(CLOSED_ISSUES_WITHOUT_USER_DEFINED_LABELS)
    pos_no_pr = result.index(CLOSED_ISSUES_WITHOUT_PULL_REQUESTS)
    assert pos_no_labels < pos_no_pr


def test_to_string_custom_chapter_order(record_with_issue_closed_no_pull):
    """Custom order reverses CLOSED_ISSUES_WITHOUT_PULL_REQUESTS before CLOSED_ISSUES_WITHOUT_USER_DEFINED_LABELS."""
    custom_order = [
        CLOSED_ISSUES_WITHOUT_PULL_REQUESTS,
        CLOSED_ISSUES_WITHOUT_USER_DEFINED_LABELS,
        MERGED_PRS_WITHOUT_ISSUE_AND_USER_DEFINED_LABELS,
        CLOSED_PRS_WITHOUT_ISSUE_AND_USER_DEFINED_LABELS,
        MERGED_PRS_LINKED_TO_NOT_CLOSED_ISSUES,
        DIRECT_COMMITS,
        OTHERS_NO_TOPIC,
    ]
    sc = ServiceChapters(
        sort_ascending=True,
        print_empty_chapters=True,
        user_defined_labels=["bug", "enhancement"],
        chapter_order=custom_order,
    )
    sc.populate({1: record_with_issue_closed_no_pull})
    result = sc.to_string()

    pos_no_pr = result.index(CLOSED_ISSUES_WITHOUT_PULL_REQUESTS)
    pos_no_labels = result.index(CLOSED_ISSUES_WITHOUT_USER_DEFINED_LABELS)
    assert pos_no_pr < pos_no_labels


def test_to_string_partial_order_appends_defaults(record_with_issue_closed_no_pull):
    """Partial order: only specify OTHERS_NO_TOPIC first; rest follow default order."""
    sc = ServiceChapters(
        sort_ascending=True,
        print_empty_chapters=True,
        user_defined_labels=["bug", "enhancement"],
        chapter_order=[OTHERS_NO_TOPIC] + [t for t in DEFAULT_SERVICE_CHAPTER_ORDER if t != OTHERS_NO_TOPIC],
    )
    sc.populate({1: record_with_issue_closed_no_pull})
    result = sc.to_string()

    pos_others = result.index(OTHERS_NO_TOPIC)
    pos_no_labels = result.index(CLOSED_ISSUES_WITHOUT_USER_DEFINED_LABELS)
    assert pos_others < pos_no_labels


def test_chapter_order_none_uses_default():
    """Passing chapter_order=None should use the default order."""
    sc = ServiceChapters(chapter_order=None)
    assert sc.chapter_order == DEFAULT_SERVICE_CHAPTER_ORDER


@pytest.mark.parametrize(
    "chapter_exclude, expected_rows",
    [
        ({CLOSED_ISSUES_WITHOUT_PULL_REQUESTS: [["label1", "label2"]]}, 0),                       # full AND match -> excluded
        ({CLOSED_ISSUES_WITHOUT_PULL_REQUESTS: [["nonexistent"], ["label1", "label2"]]}, 0),       # OR: second group matches
        ({CLOSED_ISSUES_WITHOUT_PULL_REQUESTS: [["label1", "nonexistent"]]}, 1),                   # AND failure -> not excluded
        ({CLOSED_ISSUES_WITHOUT_PULL_REQUESTS: [["alpha", "beta"]]}, 1),                           # no label overlap -> not excluded
        ({CLOSED_ISSUES_WITHOUT_PULL_REQUESTS: []}, 1),                                            # empty list -> no-op
    ],
)
def test_populate_per_chapter_exclusion(record_with_issue_closed_no_pull, chapter_exclude, expected_rows):
    """Per-chapter exclusion: AND/OR logic and edge cases for CLOSED_ISSUES_WITHOUT_PULL_REQUESTS."""
    sc = ServiceChapters(user_defined_labels=["bug", "enhancement"], chapter_exclude=chapter_exclude)
    sc.populate({1: record_with_issue_closed_no_pull})
    assert expected_rows == len(sc.chapters[CLOSED_ISSUES_WITHOUT_PULL_REQUESTS].rows)


def test_populate_per_chapter_exclusion_chapter_isolation(record_with_issue_closed_no_pull):
    """Exclusion from one chapter does not affect others the record qualifies for."""
    sc = ServiceChapters(
        user_defined_labels=["bug", "enhancement"],
        chapter_exclude={CLOSED_ISSUES_WITHOUT_PULL_REQUESTS: [["label1", "label2"]]},
    )
    sc.populate({1: record_with_issue_closed_no_pull})
    assert 0 == len(sc.chapters[CLOSED_ISSUES_WITHOUT_PULL_REQUESTS].rows)
    assert 1 == len(sc.chapters[CLOSED_ISSUES_WITHOUT_USER_DEFINED_LABELS].rows)


def test_populate_global_full_match_excluded_from_all(record_with_issue_closed_no_pull):
    """'*' match drops record from all chapters."""
    sc = ServiceChapters(
        user_defined_labels=["bug", "enhancement"],
        chapter_exclude={"*": [["label1", "label2"]]},
    )
    sc.populate({1: record_with_issue_closed_no_pull})
    for chapter in sc.chapters.values():
        assert 0 == len(chapter.rows), f"Chapter '{chapter.title}' should be empty"


def test_populate_global_partial_and_failure(record_with_issue_closed_no_pull):
    """'*' AND failure -> record not excluded."""
    sc = ServiceChapters(
        user_defined_labels=["bug", "enhancement"],
        chapter_exclude={"*": [["label1", "nonexistent"]]},
    )
    sc.populate({1: record_with_issue_closed_no_pull})
    assert 1 == len(sc.chapters[CLOSED_ISSUES_WITHOUT_PULL_REQUESTS].rows)


def test_populate_global_precedes_per_chapter(record_with_issue_closed_no_pull):
    """Global exclusion takes precedence over per-chapter rules."""
    sc = ServiceChapters(
        user_defined_labels=["bug", "enhancement"],
        chapter_exclude={
            "*": [["label1", "label2"]],
            CLOSED_ISSUES_WITHOUT_PULL_REQUESTS: [["label1"]],
        },
    )
    sc.populate({1: record_with_issue_closed_no_pull})
    for chapter in sc.chapters.values():
        assert 0 == len(chapter.rows), f"Chapter '{chapter.title}' should be empty"
