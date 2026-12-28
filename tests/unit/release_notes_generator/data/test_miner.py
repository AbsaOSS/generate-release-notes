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
from copy import deepcopy
from types import SimpleNamespace

import pytest
from datetime import datetime
from typing import Optional

from github import Github, GithubException, UnknownObjectException
from github.Commit import Commit
from github.GitRelease import GitRelease
from github.Issue import Issue
from github.PullRequest import PullRequest
from github.Repository import Repository
from pytest_mock import MockerFixture

from release_notes_generator.data.miner import DataMiner
from release_notes_generator.data.utils.bulk_sub_issue_collector import BulkSubIssueCollector
from release_notes_generator.model.mined_data import MinedData
from release_notes_generator.utils.decorators import safe_call_decorator
from tests.unit.conftest import FakeRepo, make_git_release


class ChildBulkSubIssueCollector(BulkSubIssueCollector):
    """
    Inherit from the real class so isinstance checks still pass.
    We AVOID calling super().__init__ to skip any network work.
    """

    def __init__(self, patch_parent_sub_issues: Optional[dict[str, list[str]]] = None):
        super().__init__("FAKE")
        self.patch_parent_sub_issues: Optional[dict[str, list[str]]] = patch_parent_sub_issues

    def scan_sub_issues_for_parents(self, parent_ids: list[str]) -> list[str]:
        if self.patch_parent_sub_issues is None:
            for parent_id in parent_ids:
                self.parents_sub_issues.setdefault(parent_id, [])
        else:
            self.parents_sub_issues = self.patch_parent_sub_issues

        return []


def _identity(fn):
    return fn


def fake_fetch_repository(full_name: str):
    # you can branch based on input
    if full_name == "org_1/another_repo":
        return FakeRepo("org_1/another_repo")
    elif full_name == "org_2/another_repo":
        return FakeRepo("org_2/another_repo")
    elif full_name == "org_3/another_repo":
        return FakeRepo("org_3/another_repo")
    else:
        return None  # simulate “not found”


def decorator_mock(func):
    """
    Mock for the decorator to return the function itself.
    """
    return func


class MinedDataMock(MinedData):
    """
    Mock class for MinedData to simulate the behavior of the real MinedData class.
    """

    def __init__(self, mocker, rls_mock: Optional[GitRelease], mock_repo: Repository):
        super().__init__(mock_repo)
        self.release = rls_mock if rls_mock is not None else mocker.Mock(spec=GitRelease)
        self.issues = {
            mocker.Mock(spec=Issue, title="Mock Issue 1", number=1): mock_repo,
            mocker.Mock(spec=Issue, title="Mock Issue 2", number=2): mock_repo,
        }
        self.pull_requests = {
            mocker.Mock(spec=PullRequest, title="Mock PR 1", number=1): mock_repo,
            mocker.Mock(spec=PullRequest, title="Mock PR 2", number=2): mock_repo,
        }
        self.commits = {
            mocker.Mock(spec=Commit, sha="abc123", commit={"message": "Mock Commit 1"}): mock_repo,
            mocker.Mock(spec=Commit, sha="def456", commit={"message": "Mock Commit 2"}): mock_repo,
        }
        self.since = datetime.now()


def test_get_latest_release_from_tag_name_not_defined_2_releases_type_error(mocker, mock_repo, mock_git_releases):
    mocker.patch("release_notes_generator.action_inputs.ActionInputs.is_from_tag_name_defined", return_value=False)
    mock_log_info = mocker.patch("release_notes_generator.data.miner.logger.info")
    mock_log_error = mocker.patch("release_notes_generator.data.miner.logger.error")

    github_mock = mocker.Mock(spec=Github)
    github_mock.get_repo.return_value = mock_repo

    mock_repo.get_releases.return_value = mock_git_releases
    data = MinedDataMock(mocker, mock_git_releases, mock_repo)

    mock_rate_limit = mocker.Mock()
    mock_rate_limit.rate.remaining = 1000
    github_mock.get_rate_limit.return_value = mock_rate_limit

    release_notes_miner = DataMiner(github_mock, mock_rate_limit)
    release_notes_miner._safe_call = decorator_mock
    mocker.patch("semver.Version.parse", side_effect=TypeError)

    latest_release = release_notes_miner.get_latest_release(data.home_repository)

    assert latest_release is None
    assert (
        "Getting latest release by semantic ordering (could not be the last one by time).",
    ) == mock_log_info.call_args_list[0][0]
    assert ("Latest release not found for %s. 1st release for repository!", "org/repo") == mock_log_info.call_args_list[
        1
    ][0]
    assert ("Skipping invalid type of version tag: %s | Error: %s", "v1.0.0", "") == mock_log_error.call_args_list[0][0]
    assert ("Skipping invalid type of version tag: %s | Error: %s", "v2.0.0", "") == mock_log_error.call_args_list[2][0]


def test_get_latest_release_from_tag_name_not_defined_2_releases_value_error(mocker, mock_repo, mock_git_releases):
    mocker.patch("release_notes_generator.action_inputs.ActionInputs.is_from_tag_name_defined", return_value=False)
    mock_log_info = mocker.patch("release_notes_generator.data.miner.logger.info")
    mock_log_error = mocker.patch("release_notes_generator.data.miner.logger.error")

    github_mock = mocker.Mock(spec=Github)
    github_mock.get_repo.return_value = mock_repo

    mock_repo.get_releases.return_value = mock_git_releases
    data = MinedDataMock(mocker, mock_git_releases, mock_repo)

    mock_rate_limit = mocker.Mock()
    mock_rate_limit.rate.remaining = 1000
    github_mock.get_rate_limit.return_value = mock_rate_limit

    release_notes_miner = DataMiner(github_mock, mock_rate_limit)
    release_notes_miner._safe_call = decorator_mock
    mocker.patch("semver.Version.parse", side_effect=ValueError)

    data.home_repository.get_releases = mocker.MagicMock(return_value=mock_git_releases)

    latest_release = release_notes_miner.get_latest_release(data.home_repository)

    assert latest_release is None
    assert (
        "Getting latest release by semantic ordering (could not be the last one by time).",
    ) == mock_log_info.call_args_list[0][0]
    assert ("Latest release not found for %s. 1st release for repository!", "org/repo") == mock_log_info.call_args_list[
        1
    ][0]
    assert ("Skipping invalid value of version tag: %s", "v1.0.0") == mock_log_error.call_args_list[0][0]
    assert ("Skipping invalid value of version tag: %s", "v2.0.0") == mock_log_error.call_args_list[1][0]


def test_get_latest_release_from_tag_name_not_defined_2_releases(mocker, mock_repo, mock_git_releases):
    mocker.patch("release_notes_generator.action_inputs.ActionInputs.is_from_tag_name_defined", return_value=False)
    mock_log_info = mocker.patch("release_notes_generator.data.miner.logger.info")

    github_mock = mocker.Mock(spec=Github)
    github_mock.get_repo.return_value = mock_repo

    mock_repo.get_releases.return_value = mock_git_releases
    data = MinedDataMock(mocker, mock_git_releases, mock_repo)

    mock_rate_limit = mocker.Mock()
    mock_rate_limit.core.remaining = 1000
    github_mock.get_rate_limit.return_value = mock_rate_limit

    release_notes_miner = DataMiner(github_mock, mock_rate_limit)
    release_notes_miner._safe_call = decorator_mock

    latest_release = release_notes_miner.get_latest_release(data.home_repository)

    assert latest_release is not None
    assert (
        "Getting latest release by semantic ordering (could not be the last one by time).",
    ) == mock_log_info.call_args_list[0][0]


def test_get_latest_release_from_tag_name_not_defined_no_release(mocker, mock_repo):
    mocker.patch("release_notes_generator.action_inputs.ActionInputs.is_from_tag_name_defined", return_value=False)
    mock_log_info = mocker.patch("release_notes_generator.data.miner.logger.info")

    github_mock = mocker.Mock(spec=Github)
    github_mock.get_repo.return_value = mock_repo

    mock_repo.get_releases.return_value = []
    data = MinedDataMock(mocker, None, mock_repo)

    mock_rate_limit = mocker.Mock()
    mock_rate_limit.core.remaining = 1000
    github_mock.get_rate_limit.return_value = mock_rate_limit

    release_notes_miner = DataMiner(github_mock, mock_rate_limit)
    release_notes_miner._safe_call = decorator_mock

    latest_release = release_notes_miner.get_latest_release(data.home_repository)

    assert latest_release is None
    assert 2 == len(mock_log_info.call_args_list)
    assert (
        "Getting latest release by semantic ordering (could not be the last one by time).",
    ) == mock_log_info.call_args_list[0][0]
    assert ("Latest release not found for %s. 1st release for repository!", "org/repo") == mock_log_info.call_args_list[
        1
    ][0]


def test_get_latest_release_from_tag_name_defined_release_exists(mocker, mock_repo):
    mocker.patch("release_notes_generator.action_inputs.ActionInputs.is_from_tag_name_defined", return_value=True)
    mock_exit = mocker.patch("sys.exit")
    mock_log_info = mocker.patch("release_notes_generator.data.miner.logger.info")

    github_mock = mocker.Mock(spec=Github)
    github_mock.get_repo.return_value = mock_repo

    rls_mock = mocker.Mock(spec=GitRelease)
    mock_repo.get_release.return_value = rls_mock
    data = MinedDataMock(mocker, None, mock_repo)

    mock_rate_limit = mocker.Mock()
    mock_rate_limit.core.remaining = 1000
    github_mock.get_rate_limit.return_value = mock_rate_limit

    release_notes_miner = DataMiner(github_mock, mock_rate_limit)
    release_notes_miner._safe_call = decorator_mock

    latest_release = release_notes_miner.get_latest_release(data.home_repository)

    assert rls_mock == latest_release
    mock_exit.assert_not_called()
    assert 1 == len(mock_log_info.call_args_list)
    assert ("Getting latest release by from-tag name %s", "") == mock_log_info.call_args_list[0][0]


# get_latest_release tests
def test_get_latest_release_from_tag_name_defined_no_release(mocker, mock_repo):
    mocker.patch("release_notes_generator.action_inputs.ActionInputs.is_from_tag_name_defined", return_value=True)
    mock_exit = mocker.patch("sys.exit")
    mock_log_error = mocker.patch("release_notes_generator.data.miner.logger.error")
    mock_log_info = mocker.patch("release_notes_generator.data.miner.logger.info")

    github_mock = mocker.Mock(spec=Github)
    github_mock.get_repo.return_value = mock_repo

    mock_repo.get_release.return_value = None
    data = MinedDataMock(mocker, None, mock_repo)

    mock_rate_limit = mocker.Mock()
    mock_rate_limit.core.remaining = 1000
    github_mock.get_rate_limit.return_value = mock_rate_limit

    release_notes_miner = DataMiner(github_mock, mock_rate_limit)
    release_notes_miner._safe_call = decorator_mock

    latest_release = release_notes_miner.get_latest_release(data.home_repository)

    assert latest_release is None
    mock_exit.assert_called_once_with(1)
    assert 1 == len(mock_log_info.call_args_list)
    assert 1 == len(mock_log_error.call_args_list)
    assert ("Getting latest release by from-tag name %s", "") == mock_log_info.call_args_list[0][0]
    assert ("Latest release not found for received from-tag %s. Ending!", "") == mock_log_error.call_args_list[0][0]


def test_get_latest_release_from_tag_name_prerelease(mocker, mock_repo):
    """from-tag-name 'v0.9.0rc1' fetches that pre-release by its tag name as given."""
    mocker.patch.dict("os.environ", {"INPUT_FROM_TAG_NAME": "v0.9.0rc1"})
    mocker.patch("release_notes_generator.data.miner.safe_call_decorator", return_value=decorator_mock)
    mock_exit = mocker.patch("sys.exit")
    rls_mock = make_git_release(mocker, "v0.9.0rc1", prerelease=True)
    mock_repo.get_release.return_value = rls_mock

    latest_release = DataMiner(mocker.Mock(spec=Github), mocker.Mock()).get_latest_release(mock_repo)

    assert rls_mock == latest_release
    mock_repo.get_release.assert_called_once_with("v0.9.0rc1")
    mock_exit.assert_not_called()


def test_get_latest_release_from_tag_name_not_defined_skips_prerelease_flagged(mocker, mock_repo):
    """Without from-tag-name, releases flagged as pre-release are skipped; the newest final release wins."""
    mocker.patch.dict("os.environ", {"INPUT_FROM_TAG_NAME": ""})
    mocker.patch("release_notes_generator.data.miner.safe_call_decorator", return_value=decorator_mock)
    releases = [
        make_git_release(mocker, "v0.8.0"),
        make_git_release(mocker, "v0.9.0-RC1", prerelease=True),
        make_git_release(mocker, "v0.9.0rc2", prerelease=True),
    ]
    mock_repo.get_releases.return_value = releases

    latest_release = DataMiner(mocker.Mock(spec=Github), mocker.Mock()).get_latest_release(mock_repo)

    assert releases[0] == latest_release
    mock_repo.get_release.assert_not_called()


def test_get_latest_release_from_tag_name_not_defined_uses_flag_not_tag_name(mocker, mock_repo):
    """Without from-tag-name, a suffixed tag published without the pre-release flag is eligible and can win."""
    mocker.patch.dict("os.environ", {"INPUT_FROM_TAG_NAME": ""})
    mocker.patch("release_notes_generator.data.miner.safe_call_decorator", return_value=decorator_mock)
    releases = [make_git_release(mocker, "v0.8.0"), make_git_release(mocker, "v0.9.0-RC1")]
    mock_repo.get_releases.return_value = releases

    latest_release = DataMiner(mocker.Mock(spec=Github), mocker.Mock()).get_latest_release(mock_repo)

    assert releases[1] == latest_release


def test_get_latest_release_from_tag_name_not_defined_selects_pep440_prerelease(mocker, mock_repo):
    """An unflagged PEP 440 prerelease is compared with regular releases."""
    mocker.patch.dict("os.environ", {"INPUT_FROM_TAG_NAME": ""})
    mocker.patch("release_notes_generator.data.miner.safe_call_decorator", return_value=decorator_mock)
    releases = [make_git_release(mocker, "v0.8.0"), make_git_release(mocker, "v0.9.0rc1")]
    mock_repo.get_releases.return_value = releases

    latest_release = DataMiner(mocker.Mock(spec=Github), mocker.Mock()).get_latest_release(mock_repo)

    assert latest_release == releases[1]


def test_mine_data_repo_none_raises(mocker):
    github_mock = mocker.Mock(spec=Github)
    # Ensure github.get_repo returns None -> DataMiner.get_repository returns None
    github_mock.get_repo.return_value = None

    rate_limiter_mock = mocker.Mock()
    miner = DataMiner(github_mock, rate_limiter_mock)
    # Bypass safe_call wrapper so the raw ValueError surfaces
    miner._safe_call = _identity

    # ActionInputs.get_github_repository is consulted inside mine_data
    mocker.patch("release_notes_generator.data.miner.ActionInputs.get_github_repository", return_value="owner/repo")

    with pytest.raises(ValueError, match="Repository not found"):
        miner.mine_data()


def test_mine_data_commits_without_since(mocker, mock_repo):
    # GitHub instance mock
    gh = mocker.Mock()
    gh.get_repo.return_value = mock_repo
    mock_repo.get_issues.return_value = []
    mock_repo.get_pulls.return_value = []
    mock_repo.get_commits.return_value = []

    # Miner instance
    miner = DataMiner(gh, mocker.Mock())

    # Bypass safe_call wrapper
    miner._safe_call = lambda f: f

    # Inputs / release behavior
    mocker.patch(
        "release_notes_generator.action_inputs.ActionInputs.get_github_repository",
        return_value="owner/repo",
    )
    mocker.patch.object(miner, "get_latest_release", return_value=None)

    # Execute
    data = miner.mine_data()

    # Assert commits retrieved without since arg
    mock_repo.get_commits.assert_called_once()
    assert mock_repo.get_commits.call_args.kwargs == {}
    assert data.since is None


# mine_missing_sub_issues


def test_scan_sub_issues_for_parents(mocker, mock_repo, mined_data_simple):
    gh = mocker.Mock()
    gh.get_repo.return_value = mock_repo

    # miner setup
    miner = DataMiner(gh, mocker.Mock())
    miner._safe_call = lambda f: f
    mocker.patch.object(miner, "_make_bulk_sub_issue_collector", return_value=ChildBulkSubIssueCollector())

    mocker.patch.object(miner, "_fetch_all_repositories_in_cache", return_value=None)
    mocker.patch.object(miner, "_fetch_missing_issues", return_value={})
    mocker.patch.object(miner, "_fetch_prs_for_fetched_cross_issues", return_value={})

    fetched_issues, prs_of_fetched_cross_repo_issues = miner.mine_missing_sub_issues(mined_data_simple)

    assert 1 == len(mined_data_simple.parents_sub_issues.keys())
    assert mined_data_simple.parents_sub_issues["org/repo#121"] == []

    # No additional calls to get_issues
    assert {} == fetched_issues
    assert {} == prs_of_fetched_cross_repo_issues


def test_fetch_all_repositories_in_cache(mocker, mock_repo, mined_data_simple):
    gh = mocker.Mock()
    gh.get_repo.return_value = mock_repo

    # miner setup
    miner = DataMiner(gh, mocker.Mock())
    miner._safe_call = lambda f: f

    patch_parents_sub_issues: dict[str, list[str]] = {}
    patch_parents_sub_issues["org_1/another_repo#122"] = ["org_2/another_repo#122", "org_3/another_repo#122", "o/r#1"]

    mocker.patch.object(
        miner, "_make_bulk_sub_issue_collector", return_value=ChildBulkSubIssueCollector(patch_parents_sub_issues)
    )
    mocker.patch.object(miner, "_fetch_missing_issues", return_value={})
    mocker.patch.object(miner, "_fetch_prs_for_fetched_cross_issues", return_value={})

    mocker.patch.object(miner, "_fetch_repository", side_effect=fake_fetch_repository)

    fetched_issues, prs_of_fetched_cross_repo_issues = miner.mine_missing_sub_issues(mined_data_simple)

    assert 4 == len(mined_data_simple._repositories.keys())
    assert "org/repo" in mined_data_simple._repositories
    assert "org_1/another_repo" in mined_data_simple._repositories
    assert "org_2/another_repo" in mined_data_simple._repositories
    assert "org_3/another_repo" in mined_data_simple._repositories

    # No additional calls to get_issues
    assert {} == fetched_issues
    assert {} == prs_of_fetched_cross_repo_issues


def test_fetch_missing_issues(mocker, mock_repo, mined_data_simple, mock_issue_closed_i1_bug):
    def fake_get_issue(num):
        if num == 1:
            return mock_issue_closed_i1_bug
        if num == 2:
            i = deepcopy(mock_issue_closed_i1_bug)
            i.closed_at = None
            return i
        if num == 3:
            i = deepcopy(mock_issue_closed_i1_bug)
            i.closed_at = datetime(2019, 12, 31)
            return i
        if num == 7:
            raise RuntimeError("Issue 7 not found")
        else:
            return None

    gh = mocker.Mock()
    gh.get_repo.return_value = mock_repo
    mock_repo.get_issue.side_effect = fake_get_issue

    # miner setup
    miner = DataMiner(gh, mocker.Mock())
    miner._safe_call = lambda f: f

    patch_parents_sub_issues: dict[str, list[str]] = {}
    patch_parents_sub_issues["org/repo#1"] = [
        "org/repo#2",
        "org/repo#3",
        "org*repo#4",
        "org/repoX#5",
        "org/repo#6",
        "org/repo#7",
        "org/repo#8",
        "org/repo#9",
    ]
    for i in range(2, 10):
        if i == 4:
            patch_parents_sub_issues[f"org*repo#{i}"] = []
        if i == 5:
            patch_parents_sub_issues[f"org/repoX#{i}"] = []
        else:
            patch_parents_sub_issues[f"org/repo#{i}"] = []

    mocker.patch.object(
        miner, "_make_bulk_sub_issue_collector", return_value=ChildBulkSubIssueCollector(patch_parents_sub_issues)
    )
    mocker.patch.object(miner, "_fetch_all_repositories_in_cache", return_value={})
    mocker.patch.object(miner, "_fetch_prs_for_fetched_cross_issues", return_value={})

    mined_data_simple.since = datetime(2020, 1, 1)

    fetched_issues, prs_of_fetched_cross_repo_issues = miner.mine_missing_sub_issues(mined_data_simple)

    assert 1 == len(mined_data_simple.parents_sub_issues.keys())
    assert [] == mined_data_simple.parents_sub_issues["org/repo#1"]

    # No additional calls to get_issues
    assert 1 == len(fetched_issues.keys())
    assert mock_issue_closed_i1_bug == next(iter(fetched_issues.keys()))
    assert {} == prs_of_fetched_cross_repo_issues


def test_fetch_missing_issues_no_fetch(mocker, mock_repo, mined_data_simple, mock_issue_closed_i1_bug):
    def fake_get_issue(num):
        return None

    gh = mocker.Mock()
    gh.get_repo.return_value = mock_repo
    mock_repo.get_issue.side_effect = fake_get_issue

    # miner setup
    miner = DataMiner(gh, mocker.Mock())
    miner._safe_call = lambda f: f

    patch_parents_sub_issues: dict[str, list[str]] = {}

    mocker.patch.object(
        miner, "_make_bulk_sub_issue_collector", return_value=ChildBulkSubIssueCollector(patch_parents_sub_issues)
    )
    mocker.patch.object(miner, "_fetch_all_repositories_in_cache", return_value={})
    mocker.patch.object(miner, "_fetch_prs_for_fetched_cross_issues", return_value={})

    mined_data_simple.since = datetime(2020, 1, 1)

    fetched_issues, prs_of_fetched_cross_repo_issues = miner.mine_missing_sub_issues(mined_data_simple)

    assert 0 == len(mined_data_simple.parents_sub_issues.keys())
    assert 0 == len(fetched_issues.keys())
    assert {} == prs_of_fetched_cross_repo_issues


def test_fetch_prs_for_fetched_cross_issues(mocker, mock_repo):
    # Miner with safe_call bypassed
    gh = mocker.Mock()
    miner = DataMiner(gh, mocker.Mock())
    miner._safe_call = lambda f: f  # no decorator wrapping

    # PR object returned by as_pull_request()
    pr_obj = mocker.Mock(spec=PullRequest)

    # Event that should add PR
    src_issue_with_pr = mocker.Mock()
    src_issue_with_pr.pull_request = object()
    src_issue_with_pr.as_pull_request.return_value = pr_obj
    ev_add = SimpleNamespace(event="cross-referenced", source=SimpleNamespace(issue=src_issue_with_pr))

    # Event with PR closed without merge (skip)
    src_issue_unmerged = mocker.Mock()
    src_issue_unmerged.as_pull_request.return_value = mocker.Mock(
        spec=PullRequest, number=5, state="closed", merged_at=None
    )
    ev_unmerged = SimpleNamespace(event="cross-referenced", source=SimpleNamespace(issue=src_issue_unmerged))

    # Event with cross-reference but no pull_request attribute (skip)
    src_issue_plain = mocker.Mock()
    if hasattr(src_issue_plain, "pull_request"):
        delattr(src_issue_plain, "pull_request")
    ev_skip = SimpleNamespace(event="cross-referenced", source=SimpleNamespace(issue=src_issue_plain))

    # Irrelevant event (skip)
    ev_other = SimpleNamespace(event="assigned", source=None)

    # Issue 1: normal timeline
    issue_ok = mocker.Mock(spec=Issue)
    issue_ok.number = 10
    issue_ok.get_timeline.return_value = [ev_unmerged, ev_add, ev_skip, ev_other]

    # Issue 2: raises on timeline
    issue_err = mocker.Mock(spec=Issue)
    issue_err.number = 11
    issue_err.get_timeline.side_effect = RuntimeError("boom")

    # Logger warning spy
    warn_mock = mocker.patch("release_notes_generator.data.miner.logger.warning")

    issues_map = {issue_ok: mock_repo, issue_err: mock_repo}

    result = miner._fetch_prs_for_fetched_cross_issues(issues_map)

    key_ok = f"{mock_repo.full_name}#{issue_ok.number}"
    key_err = f"{mock_repo.full_name}#{issue_err.number}"

    assert key_ok in result and result[key_ok] == [pr_obj]
    assert key_err in result and result[key_err] == []
    warn_mock.assert_called_once()


# --- _get_pull_ignoring_not_found ---


def test_get_pull_ignoring_not_found_returns_none_on_404(mocker, mock_repo):
    """A bare `#N` commit reference is as likely to point at an issue as at a PR; a 404 for it is
    expected and must not surface as an error-level traceback."""
    mock_repo.get_pull.side_effect = UnknownObjectException(404, {"message": "Not Found"}, None)
    error_mock = mocker.patch("release_notes_generator.data.miner.logger.error")

    not_found_numbers: set[int] = set()

    result = DataMiner._get_pull_ignoring_not_found(mock_repo, 1384, not_found_numbers)

    assert result is None
    assert not_found_numbers == {1384}
    error_mock.assert_not_called()


def test_get_pull_ignoring_not_found_propagates_other_errors(mock_repo):
    mock_repo.get_pull.side_effect = GithubException(403, {"message": "rate limited"}, None)

    not_found_numbers: set[int] = set()
    with pytest.raises(GithubException):
        DataMiner._get_pull_ignoring_not_found(mock_repo, 1384, not_found_numbers)

    assert not_found_numbers == set()


# --- _extract_pr_numbers_from_commits ---


def test_extract_pr_numbers_squash_format(mocker):
    commit = mocker.Mock()
    commit.commit.message = "Fix service access role (#1363)"
    assert DataMiner._extract_pr_numbers_from_commits([commit]) == {1363}


def test_extract_pr_numbers_merge_format(mocker):
    commit = mocker.Mock()
    commit.commit.message = "Merge pull request #1358 from org/branch"
    assert DataMiner._extract_pr_numbers_from_commits([commit]) == {1358}


def test_extract_pr_numbers_multiple_commits(mocker):
    c1, c2, c3 = mocker.Mock(), mocker.Mock(), mocker.Mock()
    c1.commit.message = "Feature A (#10)"
    c2.commit.message = "Merge pull request #20 from org/feat-b"
    c3.commit.message = "Hotfix C (#30)"
    assert DataMiner._extract_pr_numbers_from_commits([c1, c2, c3]) == {10, 20, 30}


def test_extract_pr_numbers_deduplicates(mocker):
    c1, c2 = mocker.Mock(), mocker.Mock()
    c1.commit.message = "Fix A (#42)"
    c2.commit.message = "Follow-up for #42 (#42)"
    assert DataMiner._extract_pr_numbers_from_commits([c1, c2]) == {42}


def test_extract_pr_numbers_no_references(mocker):
    c1, c2 = mocker.Mock(), mocker.Mock()
    c1.commit.message = "Initial commit"
    c2.commit.message = "Fix typo in README"
    assert DataMiner._extract_pr_numbers_from_commits([c1, c2]) == set()


def test_extract_pr_numbers_empty_input():
    assert DataMiner._extract_pr_numbers_from_commits([]) == set()


def test_extract_pr_numbers_multiline_message(mocker):
    commit = mocker.Mock()
    commit.commit.message = "Subject line\n\nFixes behaviour (#77)"
    assert DataMiner._extract_pr_numbers_from_commits([commit]) == set()


def test_extract_pr_numbers_leading_bare_hash_format(mocker):
    commit = mocker.Mock()
    commit.commit.message = "#1403 Investigate and fix omd dockerfile certificate issue"
    assert DataMiner._extract_pr_numbers_from_commits([commit]) == {1403}


def test_extract_pr_numbers_leading_bare_hash_not_matched_mid_subject(mocker):
    commit = mocker.Mock()
    commit.commit.message = "Feature/#1366 prebuild kerberos dependencies"
    assert DataMiner._extract_pr_numbers_from_commits([commit]) == set()



# --- mine_data compare mode ---


def _make_compare_miner(mocker, mock_repo, *, from_tag="v2.6.3", to_tag="v2.6.4",
                        created_at=datetime(2026, 5, 7), published_at=None, prefer_published=False,
                        compare_commits=None, get_pull_side_effect=None, total_commits=None):
    """Wire a DataMiner for compare-mode mine_data calls."""
    mocker.patch("release_notes_generator.action_inputs.ActionInputs.is_from_tag_name_defined", return_value=True)
    mocker.patch("release_notes_generator.action_inputs.ActionInputs.get_from_tag_name", return_value=from_tag)
    mocker.patch("release_notes_generator.action_inputs.ActionInputs.get_tag_name", return_value=to_tag)
    mocker.patch("release_notes_generator.action_inputs.ActionInputs.get_github_repository", return_value="org/repo")
    mocker.patch("release_notes_generator.action_inputs.ActionInputs.get_published_at", return_value=prefer_published)

    release_mock = mocker.Mock(spec=GitRelease)
    release_mock.created_at = created_at
    release_mock.published_at = published_at
    release_mock.tag_name = from_tag
    mock_repo.get_release.return_value = release_mock
    mock_repo.get_git_ref.return_value = mocker.Mock()
    mock_repo.get_issues.return_value = []

    comparison_mock = mocker.Mock()
    comparison_mock.commits = compare_commits if compare_commits is not None else []
    if total_commits is not None:
        comparison_mock.total_commits = total_commits
    mock_repo.compare.return_value = comparison_mock

    if get_pull_side_effect is not None:
        mock_repo.get_pull.side_effect = get_pull_side_effect
    else:
        default_pr = mocker.Mock(spec=PullRequest)
        default_pr.get_commits.return_value = []
        default_pr.merge_commit_sha = None
        mock_repo.get_pull.return_value = default_pr

    github_mock = mocker.Mock(spec=Github)
    github_mock.get_repo.return_value = mock_repo

    miner = DataMiner(github_mock, mocker.Mock())
    miner._safe_call = decorator_mock
    return miner


def test_mine_data_compare_mode_uses_compare_api(mocker, mock_repo):
    commit_mock = mocker.Mock()
    commit_mock.sha = "abc123"
    commit_mock.commit.message = "Fix service access role (#1363)"

    miner = _make_compare_miner(mocker, mock_repo, compare_commits=[commit_mock])
    data = miner.mine_data()

    mock_repo.compare.assert_called_once_with("v2.6.3", "v2.6.4")
    mock_repo.get_commits.assert_not_called()
    assert data.compare_commit_shas == {"abc123"}


def test_mine_data_compare_mode_fetches_prs_by_number(mocker, mock_repo):
    commit_mock = mocker.Mock()
    commit_mock.sha = "abc123"
    commit_mock.commit.message = "Fix service access role (#42)"
    pr_mock = mocker.Mock(spec=PullRequest)
    pr_mock.number = 42
    pr_mock.get_commits.return_value = []
    pr_mock.merge_commit_sha = None

    miner = _make_compare_miner(mocker, mock_repo, compare_commits=[commit_mock],
                                get_pull_side_effect=lambda n: pr_mock if n == 42 else None)
    data = miner.mine_data()

    mock_repo.get_pull.assert_called_once_with(42)
    assert pr_mock in data.pull_requests
    assert data.pull_requests[pr_mock] == mock_repo


def test_mine_data_compare_mode_multiple_prs(mocker, mock_repo):
    c1, c2 = mocker.Mock(), mocker.Mock()
    c1.sha, c2.sha = "sha1", "sha2"
    c1.commit.message = "Feature A (#10)"
    c2.commit.message = "Fix B (#20)"
    pr10 = mocker.Mock(spec=PullRequest)
    pr10.number = 10
    pr10.get_commits.return_value = []
    pr10.merge_commit_sha = None
    pr20 = mocker.Mock(spec=PullRequest)
    pr20.number = 20
    pr20.get_commits.return_value = []
    pr20.merge_commit_sha = None

    miner = _make_compare_miner(mocker, mock_repo, compare_commits=[c1, c2],
                                get_pull_side_effect=lambda n: pr10 if n == 10 else pr20)
    data = miner.mine_data()

    assert len(data.pull_requests) == 2


def test_mine_data_compare_mode_leaves_issues_empty(mocker, mock_repo):
    miner = _make_compare_miner(mocker, mock_repo, compare_commits=[])
    data = miner.mine_data()
    assert data.issues == {}


def test_mine_data_compare_mode_sets_data_since(mocker, mock_repo):
    miner = _make_compare_miner(mocker, mock_repo, created_at=datetime(2026, 5, 7), prefer_published=False)
    data = miner.mine_data()
    assert data.since == datetime(2026, 5, 7)


def test_mine_data_compare_mode_sets_data_since_published_at(mocker, mock_repo):
    miner = _make_compare_miner(mocker, mock_repo,
                                created_at=datetime(2026, 5, 7),
                                published_at=datetime(2026, 5, 8),
                                prefer_published=True)
    data = miner.mine_data()
    assert data.since == datetime(2026, 5, 8)


def test_mine_data_compare_mode_skips_none_prs(mocker, mock_repo):
    commit_mock = mocker.Mock()
    commit_mock.sha = "dead99"
    commit_mock.commit.message = "Fix something (#99)"

    miner = _make_compare_miner(mocker, mock_repo, compare_commits=[commit_mock],
                                get_pull_side_effect=lambda _: None)
    data = miner.mine_data()

    assert data.pull_requests == {}


def test_mine_data_compare_mode_bare_hash_ref_to_unresolved_pr_stays_direct_commit(mocker, mock_repo):
    """A bare leading "#N" is a common convention for referencing an issue, not proof the commit
    belongs to a real merged PR. If #N can't be resolved to a merged PR, the commit must remain a
    direct commit rather than silently vanishing from the release notes."""
    commit_mock = mocker.Mock()
    commit_mock.sha = "dead450"
    commit_mock.commit.message = "#450 Fix typo in docs"
    commit_mock.get_pulls.return_value = []

    miner = _make_compare_miner(mocker, mock_repo, compare_commits=[commit_mock],
                                get_pull_side_effect=lambda _: None)
    data = miner.mine_data()

    assert data.pull_requests == {}
    assert "dead450" in {c.sha for c in data.commits}


def test_mine_data_compare_mode_no_pr_numbers_in_message(mocker, mock_repo):
    commit_mock = mocker.Mock()
    commit_mock.sha = "bumpsha"
    commit_mock.commit.message = "Bump version to 2.6.4"
    commit_mock.get_pulls.return_value = []

    miner = _make_compare_miner(mocker, mock_repo, compare_commits=[commit_mock])
    data = miner.mine_data()

    assert data.pull_requests == {}
    assert "bumpsha" in data.compare_commit_shas


def test_mine_data_compare_mode_excludes_sync_merge_commit_belonging_to_pr(
    mocker: MockerFixture, mock_repo: Repository
) -> None:
    """A sync-merge commit (base branch merged back into the PR branch) has no PR-number reference in its
    message, but it's still returned by pull.get_commits() for the PR it belongs to. It must not be
    misclassified as a stand-alone direct commit (issue #335)."""
    sync_merge_commit = mocker.Mock()
    sync_merge_commit.sha = "syncmergesha"
    sync_merge_commit.commit.message = "Merge branch 'main' into feature-x"

    squash_commit = mocker.Mock()
    squash_commit.sha = "squashsha"
    squash_commit.commit.message = "Feature X done (#7)"

    pr7 = mocker.Mock(spec=PullRequest)
    pr7.number = 7
    pr7.get_commits.return_value = [sync_merge_commit, squash_commit]
    pr7.merge_commit_sha = None

    miner = _make_compare_miner(
        mocker,
        mock_repo,
        compare_commits=[sync_merge_commit, squash_commit],
        get_pull_side_effect=lambda n: pr7 if n == 7 else None,
    )
    data = miner.mine_data()

    assert pr7 in data.pull_requests
    assert data.commits == {}


def test_mine_data_compare_mode_finds_pr_via_commit_association_fallback(
    mocker: MockerFixture, mock_repo: Repository
) -> None:
    """A merged PR's commit message may never reference the PR number at all (e.g. "Set project
    version to 1.8.0"). Such commits must still be excluded via the commit -> PRs association
    fallback, not left as misclassified direct commits (issue #337 follow-up)."""
    commit_mock = mocker.Mock()
    commit_mock.sha = "versionbumpsha"
    commit_mock.commit.message = "Set project version to 1.8.0"

    pr1430 = mocker.Mock(spec=PullRequest)
    pr1430.number = 1430
    pr1430.merged = True
    pr1430.merge_commit_sha = "mergeshaxyz"
    pr1430.get_commits.return_value = [commit_mock]
    commit_mock.get_pulls.return_value = [pr1430]

    miner = _make_compare_miner(mocker, mock_repo, compare_commits=[commit_mock])
    data = miner.mine_data()

    assert pr1430 in data.pull_requests
    assert data.commits == {}


def test_mine_data_compare_mode_ignores_unmerged_pr_from_association_fallback(
    mocker: MockerFixture, mock_repo: Repository
) -> None:
    """An open (not-yet-merged) PR returned by the commit association endpoint must not suppress
    a direct commit."""
    commit_mock = mocker.Mock()
    commit_mock.sha = "directsha"
    commit_mock.commit.message = "Quick fix"

    open_pr = mocker.Mock(spec=PullRequest)
    open_pr.number = 55
    open_pr.merged = False
    commit_mock.get_pulls.return_value = [open_pr]

    miner = _make_compare_miner(mocker, mock_repo, compare_commits=[commit_mock])
    data = miner.mine_data()

    assert "directsha" in {c.sha for c in data.commits}


def test_mine_data_compare_mode_ignores_referenced_pr_closed_without_merge(
    mocker: MockerFixture, mock_repo: Repository
) -> None:
    """A PR closed without merge is ignored even when a commit subject references it, and the commit
    itself stays in the release as a direct commit instead of silently vanishing (issue #361)."""
    commit_mock = mocker.Mock()
    commit_mock.sha = "landedsha"
    commit_mock.commit.message = "Apply change by hand (#99)"
    commit_mock.get_pulls.return_value = []

    pr99 = mocker.Mock(spec=PullRequest)
    pr99.number = 99
    pr99.state = "closed"
    pr99.merged_at = None
    pr99.get_commits.return_value = [commit_mock]
    pr99.merge_commit_sha = None

    miner = _make_compare_miner(mocker, mock_repo, compare_commits=[commit_mock],
                                get_pull_side_effect=lambda _: pr99)
    data = miner.mine_data()

    assert data.pull_requests == {}
    assert {c.sha for c in data.commits} == {"landedsha"}


def test_mine_data_compare_mode_excludes_commit_referencing_merged_and_unmerged_pr(
    mocker: MockerFixture, mock_repo: Repository
) -> None:
    """A commit referencing both a merged and an unmerged PR is accounted for by the merged one (issue #361)."""
    commit_mock = mocker.Mock()
    commit_mock.sha = "squashsha"
    commit_mock.commit.message = "Supersede (#99) (#100)"

    pr99 = mocker.Mock(spec=PullRequest)
    pr99.number = 99
    pr99.state = "closed"
    pr99.merged_at = None

    pr100 = mocker.Mock(spec=PullRequest)
    pr100.number = 100
    pr100.state = "closed"
    pr100.merged_at = datetime(2026, 5, 8)
    pr100.get_commits.return_value = []
    pr100.merge_commit_sha = None

    miner = _make_compare_miner(mocker, mock_repo, compare_commits=[commit_mock],
                                get_pull_side_effect=lambda n: pr99 if n == 99 else pr100)
    data = miner.mine_data()

    assert list(data.pull_requests) == [pr100]
    assert data.commits == {}


@pytest.mark.parametrize(
    "message",
    ["Apply fix (#99) for bug (#100)", "Fix bug (#100)"],
    ids=["unmerged-pr-and-issue", "issue-only"],
)
def test_mine_data_compare_mode_keeps_commit_referencing_issue(
    mocker: MockerFixture, mock_repo: Repository, message: str
) -> None:
    """A reference to a number which is not a PR (404) must not hide the commit (issue #361)."""
    commit_mock = mocker.Mock()
    commit_mock.sha = "landedsha"
    commit_mock.commit.message = message
    commit_mock.get_pulls.return_value = []

    pr99 = mocker.Mock(spec=PullRequest)
    pr99.number = 99
    pr99.state = "closed"
    pr99.merged_at = None

    def get_pull(number: int) -> PullRequest:
        if number == 99:
            return pr99
        raise UnknownObjectException(404, {}, {})

    miner = _make_compare_miner(mocker, mock_repo, compare_commits=[commit_mock], get_pull_side_effect=get_pull)
    data = miner.mine_data()

    assert data.pull_requests == {}
    assert {c.sha for c in data.commits} == {"landedsha"}


def test_mine_data_compare_mode_excludes_commit_when_pr_lookup_fails(
    mocker: MockerFixture, mock_repo: Repository
) -> None:
    """A failed lookup (not a 404) does not prove the number is not a PR, so the commit stays excluded."""
    commit_mock = mocker.Mock()
    commit_mock.sha = "squashsha"
    commit_mock.commit.message = "Add feature (#101)"
    commit_mock.get_pulls.return_value = []

    miner = _make_compare_miner(mocker, mock_repo, compare_commits=[commit_mock],
                                get_pull_side_effect=GithubException(502, {}, {}))
    miner._safe_call = safe_call_decorator(lambda method: method)
    data = miner.mine_data()

    mock_repo.get_pull.assert_called_once_with(101)
    assert data.pull_requests == {}
    assert data.commits == {}


@pytest.mark.parametrize(
    "message",
    ["Apply change (#99)", "Apply change"],
    ids=["pr-already-registered", "pr-found-by-association"],
)
def test_mine_data_compare_mode_excludes_rebased_commit_associated_with_merged_pr(
    mocker: MockerFixture, mock_repo: Repository, message: str
) -> None:
    """A rebased commit associated with a merged PR is not a direct commit, even when its SHA is missing
    from the commit list of that PR (issue #361)."""
    rebased_commit = mocker.Mock()
    rebased_commit.sha = "rebasedsha"
    rebased_commit.commit.message = message

    tip_commit = mocker.Mock()
    tip_commit.sha = "tipsha"
    tip_commit.commit.message = "Finish change (#100)" if "#99" in message else "Finish change"

    pr99 = mocker.Mock(spec=PullRequest, number=99, state="closed", merged_at=None)
    pr100 = mocker.Mock(spec=PullRequest, number=100, state="closed", merged_at=datetime(2026, 5, 8), merged=True)
    pr100.get_commits.return_value = [mocker.Mock(sha="prerebasesha")]
    pr100.merge_commit_sha = "tipsha"
    rebased_commit.get_pulls.return_value = [pr100]
    tip_commit.get_pulls.return_value = [pr100]

    miner = _make_compare_miner(mocker, mock_repo, compare_commits=[rebased_commit, tip_commit],
                                get_pull_side_effect=lambda n: pr99 if n == 99 else pr100)
    data = miner.mine_data()

    assert list(data.pull_requests) == [pr100]
    assert data.commits == {}


def test_mine_data_compare_mode_association_fallback_dedupes_by_pr_number(
    mocker: MockerFixture, mock_repo: Repository
) -> None:
    """The commit -> PRs association endpoint can return a fresh PullRequest instance for a PR already
    discovered (e.g. via another commit's association lookup), distinct by object identity from that
    prior instance even though it's the same real PR. Dedup must be by PR number, not object identity,
    or the same PR ends up registered twice in data.pull_requests."""
    commit_a = mocker.Mock()
    commit_a.sha = "shaA"
    commit_a.commit.message = "Part of a PR but message doesn't say so (A)"

    commit_b = mocker.Mock()
    commit_b.sha = "shaB"
    commit_b.commit.message = "Part of a PR but message doesn't say so (B)"

    pr99_via_a = mocker.Mock(spec=PullRequest)
    pr99_via_a.number = 99
    pr99_via_a.merged = True
    pr99_via_a.merge_commit_sha = None
    pr99_via_a.get_commits.return_value = [commit_a, commit_b]
    commit_a.get_pulls.return_value = [pr99_via_a]

    pr99_via_b = mocker.Mock(spec=PullRequest)
    pr99_via_b.number = 99
    pr99_via_b.merged = True
    pr99_via_b.merge_commit_sha = None
    pr99_via_b.get_commits.return_value = [commit_a, commit_b]
    commit_b.get_pulls.return_value = [pr99_via_b]

    miner = _make_compare_miner(mocker, mock_repo, compare_commits=[commit_a, commit_b])
    data = miner.mine_data()

    assert len(data.pull_requests) == 1
    assert data.commits == {}


def test_mine_data_compare_mode_skips_association_fallback_above_cap(mocker, mock_repo):
    """When too many commits lack a detected PR, the per-commit association fallback is skipped
    rather than issuing one API call per commit."""
    commits = []
    for i in range(201):
        commit_mock = mocker.Mock()
        commit_mock.sha = f"sha{i}"
        commit_mock.commit.message = "Direct change"
        commits.append(commit_mock)

    miner = _make_compare_miner(mocker, mock_repo, compare_commits=commits)
    data = miner.mine_data()

    assert len(data.commits) == 201
    for commit_mock in commits:
        commit_mock.get_pulls.assert_not_called()


def test_mine_data_compare_mode_warns_on_total_commits_overflow(mocker, mock_repo):
    """Test that a warning is logged when the compare API returns more commits than it can retrieve (over 10,000)."""
    commit_mock = mocker.Mock()
    commit_mock.sha = "abc123"
    commit_mock.commit.message = "Fix service access role (#1363)"
    warning_mock = mocker.patch("release_notes_generator.data.miner.logger.warning")

    miner = _make_compare_miner(
        mocker,
        mock_repo,
        compare_commits=[commit_mock],
        total_commits=10_001,
    )
    miner.mine_data()

    warning_mock.assert_called_once_with(
        "Compare mode: retrieved %d commit(s) but comparison reports %d total; results may be truncated.",
        1,
        10_001,
    )


def test_mine_data_compare_mode_warns_on_retrieval_cap_without_total(mocker, mock_repo):
    """Test that a warning is logged when the compare API reaches the retrieval cap without a total commit count."""
    commits = []
    for i in range(10_000):
        commit_mock = mocker.Mock()
        commit_mock.sha = f"sha{i}"
        commit_mock.commit.message = "Commit without PR ref"
        commits.append(commit_mock)

    warning_mock = mocker.patch("release_notes_generator.data.miner.logger.warning")

    miner = _make_compare_miner(
        mocker,
        mock_repo,
        compare_commits=commits,
    )
    miner.mine_data()

    warning_mock.assert_called_once_with(
        "Compare mode: retrieved %d commit(s); comparison ranges over %d commits may be truncated.",
        10_000,
        10_000,
    )


# --- mine_data timestamp mode (regression) ---


def test_mine_data_timestamp_mode_uses_get_commits(mocker, mock_repo):
    mocker.patch("release_notes_generator.action_inputs.ActionInputs.is_from_tag_name_defined", return_value=False)
    mocker.patch("release_notes_generator.action_inputs.ActionInputs.get_github_repository", return_value="org/repo")
    mock_repo.get_issues.return_value = []
    mock_repo.get_pulls.return_value = []
    mock_repo.get_commits.return_value = []

    github_mock = mocker.Mock(spec=Github)
    github_mock.get_repo.return_value = mock_repo

    miner = DataMiner(github_mock, mocker.Mock())
    miner._safe_call = decorator_mock
    mocker.patch.object(miner, "get_latest_release", return_value=None)

    miner.mine_data()

    mock_repo.get_commits.assert_called_once()
    mock_repo.compare.assert_not_called()


def test_mine_data_timestamp_mode_compare_shas_empty(mocker, mock_repo):
    mocker.patch("release_notes_generator.action_inputs.ActionInputs.is_from_tag_name_defined", return_value=False)
    mocker.patch("release_notes_generator.action_inputs.ActionInputs.get_github_repository", return_value="org/repo")
    mock_repo.get_issues.return_value = []
    mock_repo.get_pulls.return_value = []
    mock_repo.get_commits.return_value = []

    github_mock = mocker.Mock(spec=Github)
    github_mock.get_repo.return_value = mock_repo

    miner = DataMiner(github_mock, mocker.Mock())
    miner._safe_call = decorator_mock
    mocker.patch.object(miner, "get_latest_release", return_value=None)

    data = miner.mine_data()

    assert data.compare_commit_shas == set()


# --- compare mode tag-ref existence validation ---


def test_mine_data_compare_mode_from_tag_not_found_exits(mocker, mock_repo):
    """from-tag-name absent as git ref → specific error logged and sys.exit(1)."""
    not_found = GithubException(404, {"message": "Not Found"}, {})
    mock_repo.get_git_ref.side_effect = lambda ref: (_ for _ in ()).throw(not_found) if ref == "tags/v2.6.3" else None
    error_mock = mocker.patch("release_notes_generator.data.miner.logger.error")

    miner = _make_compare_miner(mocker, mock_repo)

    with pytest.raises(SystemExit) as exc_info:
        miner.mine_data()

    assert exc_info.value.code == 1
    logged_messages = " ".join(str(call) for call in error_mock.call_args_list)
    assert "v2.6.3" in logged_messages
    mock_repo.compare.assert_not_called()


def test_mine_data_compare_mode_to_tag_not_found_exits(mocker, mock_repo):
    """tag-name absent as git ref → specific error logged and sys.exit(1)."""
    not_found = GithubException(404, {"message": "Not Found"}, {})
    mock_repo.get_git_ref.side_effect = lambda ref: (_ for _ in ()).throw(not_found) if ref == "tags/v2.6.4" else None
    error_mock = mocker.patch("release_notes_generator.data.miner.logger.error")

    miner = _make_compare_miner(mocker, mock_repo)

    with pytest.raises(SystemExit) as exc_info:
        miner.mine_data()

    assert exc_info.value.code == 1
    logged_messages = " ".join(str(call) for call in error_mock.call_args_list)
    assert "v2.6.4" in logged_messages
    mock_repo.compare.assert_not_called()


def test_mine_data_compare_mode_from_tag_api_error_exits(mocker, mock_repo):
    """Non-404 GitHub error on from-tag validation → API failure logged and sys.exit(1)."""
    api_error = GithubException(503, {"message": "Service Unavailable"}, {})
    mock_repo.get_git_ref.side_effect = api_error
    error_mock = mocker.patch("release_notes_generator.data.miner.logger.error")

    miner = _make_compare_miner(mocker, mock_repo)

    with pytest.raises(SystemExit) as exc_info:
        miner.mine_data()

    assert exc_info.value.code == 1
    logged_messages = " ".join(str(call) for call in error_mock.call_args_list)
    assert "503" in logged_messages
    mock_repo.compare.assert_not_called()


def test_mine_data_compare_mode_both_tags_exist_calls_compare(mocker, mock_repo):
    """Both tags exist as git refs → repo.compare() is called normally."""
    mock_repo.get_git_ref.return_value = None  # no exception = tag exists

    commit_mock = mocker.Mock()
    commit_mock.sha = "abc123"
    commit_mock.commit.message = "Fix something (#1)"

    miner = _make_compare_miner(mocker, mock_repo, compare_commits=[commit_mock])
    miner.mine_data()

    mock_repo.compare.assert_called_once_with("v2.6.3", "v2.6.4")


def test_mine_data_compare_mode_network_error_on_tag_validation_exits(mocker, mock_repo):
    """Network-layer exception (non-GithubException) on tag ref lookup → error logged and sys.exit(1)."""
    mock_repo.get_git_ref.side_effect = OSError("Connection timed out")
    error_mock = mocker.patch("release_notes_generator.data.miner.logger.error")

    miner = _make_compare_miner(mocker, mock_repo)

    with pytest.raises(SystemExit) as exc_info:
        miner.mine_data()

    assert exc_info.value.code == 1
    logged_messages = " ".join(str(call) for call in error_mock.call_args_list)
    assert "Connection timed out" in logged_messages
    mock_repo.compare.assert_not_called()
