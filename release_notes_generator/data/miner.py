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
This module contains logic for mining data from GitHub, including issues, pull requests, commits, and releases.
"""

import logging
import re
import sys
import traceback
from concurrent.futures import CancelledError, ThreadPoolExecutor, as_completed
from typing import Any, Callable, Iterable, Optional, TypeVar

import semver
from github import Github, GithubException, UnknownObjectException
from github.Commit import Commit as GithubCommit
from github.GitRelease import GitRelease
from github.Issue import Issue
from github.PullRequest import PullRequest
from github.Repository import Repository

from release_notes_generator.action_inputs import ActionInputs
from release_notes_generator.data.utils.bulk_sub_issue_collector import BulkSubIssueCollector
from release_notes_generator.model.mined_data import MinedData
from release_notes_generator.model.record.issue_record import IssueRecord
from release_notes_generator.model.record.pull_request_record import PullRequestRecord
from release_notes_generator.utils.decorators import safe_call_decorator
from release_notes_generator.utils.github_rate_limiter import GithubRateLimiter
from release_notes_generator.utils.record_utils import get_commit_subject, get_id, parse_issue_id

# GitHub PR references: merge/squash markers and bare #N from rebase-merge commits
_PR_MERGE_ARTIFACT_RE = re.compile(r"\(#(\d+)\)|Merge pull request #(\d+)")
_PR_NUMBER_RE = re.compile(r"\(#(\d+)\)|Merge pull request #(\d+)|^#(\d+)\b")
_PEP440_PRERELEASE_RE = re.compile(r"(?P<release>[0-9]+\.[0-9]+\.[0-9]+)(?P<pre>a|b|rc)(?P<number>[0-9]+)")
_COMPARE_COMMITS_MAX_RESULTS = 10_000
_MAX_DIRECT_COMMIT_PR_LOOKUPS = 200  # Prevent API call explosion from large commit batches

logger = logging.getLogger(__name__)

T = TypeVar("T")


class DataMiner:
    """
    Class responsible for mining data from GitHub.
    """

    def __init__(self, github_instance: Github, rate_limiter: GithubRateLimiter):
        self.github_instance = github_instance
        # Lazy pagination errors must be caught inside safe_call, not propagated
        self._safe_call = safe_call_decorator(rate_limiter)

    def mine_data(self) -> MinedData:
        """
        Mines data from GitHub, including repository information, issues, pull requests, commits, and releases.
        """
        logger.info("Starting data mining from GitHub...")
        repo: Optional[Repository] = self.get_repository(ActionInputs.get_github_repository())
        if repo is None:
            raise ValueError("Repository not found")

        data = MinedData(repo)
        data.release = self.get_latest_release(repo)

        # Ensure `since` is derived from resolved release when running in compare mode
        if data.release is not None:
            prefer_published = ActionInputs.get_published_at()
            if prefer_published and getattr(data.release, "published_at", None) is not None:
                data.since = data.release.published_at
            elif getattr(data.release, "created_at", None) is not None:
                data.since = data.release.created_at
            else:
                data.since = None

        if ActionInputs.is_from_tag_name_defined():
            self._handle_compare_mode(repo, data)
        else:
            self._handle_since_time_mode(repo, data)

        logger.info("Initial data mining from GitHub completed.")

        logger.info("Filtering duplicated issues from the list of issues...")
        de_duplicated_data = self.__filter_duplicated_issues(data)
        logger.info("Filtering duplicated issues from the list of issues finished.")

        return de_duplicated_data

    def _handle_compare_mode(self, repo: Repository, data: MinedData) -> None:
        """
        Handle comparison mode: mine commits and PRs between two tags.

        Logic:
          - Fetch commits between from_tag and to_tag using repo.compare().
          - Extract PR numbers from commit messages and fetch those PRs.
          - Filter out commits that already have a PR reference to avoid duplication.
        """
        from_tag = ActionInputs.get_from_tag_name()
        to_tag = ActionInputs.get_tag_name()

        logger.info("Compare mode: using repo.compare('%s', '%s').", from_tag, to_tag)

        self._validate_tag_exists(repo, from_tag)
        self._validate_tag_exists(repo, to_tag)

        comparison = self._safe_call(repo.compare)(from_tag, to_tag)
        if comparison is None:
            logger.error(
                "Compare API returned no result for '%s'...'%s'. Ending!",
                from_tag,
                to_tag,
            )
            sys.exit(1)
        compare_commits_result = self._safe_call(lambda: list(comparison.commits))()
        if compare_commits_result is None:
            logger.error(
                "Compare API failed while retrieving commits for '%s'...'%s'. Ending!",
                from_tag,
                to_tag,
            )
            sys.exit(1)
        compare_commits: list[GithubCommit] = compare_commits_result
        total_commits = getattr(comparison, "total_commits", None)
        if isinstance(total_commits, int) and total_commits > len(compare_commits):
            logger.warning(
                "Compare mode: retrieved %d commit(s) but comparison reports %d total; results may be truncated.",
                len(compare_commits),
                total_commits,
            )
        elif len(compare_commits) >= _COMPARE_COMMITS_MAX_RESULTS:
            logger.warning(
                "Compare mode: retrieved %d commit(s); comparison ranges over %d commits may be truncated.",
                len(compare_commits),
                _COMPARE_COMMITS_MAX_RESULTS,
            )
        data.compare_commit_shas = {c.sha for c in compare_commits}
        data.commits = {c: data.home_repository for c in compare_commits}
        pr_numbers = self._extract_pr_numbers_from_commits(compare_commits)
        logger.debug("Compare mode: PR number(s) extracted from commit subjects: %s", sorted(pr_numbers))
        pulls: dict[PullRequest, Repository] = {}
        pr_commit_shas: set[str] = set()
        for number in sorted(pr_numbers):
            pr = self._safe_call(lambda n=number: self._get_pull_ignoring_not_found(repo, n))()
            if pr is None:
                logger.debug("Compare mode: PR #%d could not be fetched; skipping.", number)
                continue
            self._register_pr_commit_shas(pr, pulls, pr_commit_shas, data.home_repository)

        # Only include commits that aren't already accounted for by a PR
        # (commits identified by PR, or belonging to a PR's commit list, are redundant with the PR itself)
        commits_without_pr: dict[GithubCommit, Repository] = {}
        for commit in compare_commits:
            subject = get_commit_subject(commit)
            if commit.sha in pr_commit_shas:
                logger.debug("Compare mode: commit %s ('%s') excluded, matched PR commit SHA.", commit.sha, subject)
                continue
            has_pr_ref = bool(_PR_MERGE_ARTIFACT_RE.search(subject))
            if has_pr_ref:
                logger.debug("Compare mode: commit %s ('%s') excluded, subject references a PR.", commit.sha, subject)
                continue
            commits_without_pr[commit] = data.home_repository

        # Fallback: query GitHub's commit→PR association for candidates without explicit PR refs
        if len(commits_without_pr) > _MAX_DIRECT_COMMIT_PR_LOOKUPS:
            logger.debug(
                "Compare mode: %d commit(s) without a detected PR exceed the fallback lookup cap of %d; "
                "skipping commit -> PR association fallback, some may still belong to a PR.",
                len(commits_without_pr),
                _MAX_DIRECT_COMMIT_PR_LOOKUPS,
            )
        else:
            registered_pr_numbers = {p.number for p in pulls}
            for commit in list(commits_without_pr):
                associated_prs = self._safe_call(lambda c=commit: list(c.get_pulls()))()
                for pr in associated_prs or []:
                    # Simple PR objects need lazy-loading via _safe_call to access `merged` attribute
                    is_merged = self._safe_call(lambda p=pr: p.merged)()
                    if not is_merged or pr.number in registered_pr_numbers:
                        continue
                    logger.debug(
                        "Compare mode: commit %s is associated with merged PR #%d not found via commit subjects.",
                        commit.sha,
                        pr.number,
                    )
                    self._register_pr_commit_shas(pr, pulls, pr_commit_shas, data.home_repository)
                    registered_pr_numbers.add(pr.number)
                if commit.sha in pr_commit_shas:
                    subject = get_commit_subject(commit)
                    logger.debug(
                        "Compare mode: commit %s ('%s') excluded, matched PR commit SHA via association fallback.",
                        commit.sha,
                        subject,
                    )
                    del commits_without_pr[commit]

        for commit in commits_without_pr:
            subject = get_commit_subject(commit)
            logger.debug("Compare mode: commit %s ('%s') classified as direct commit.", commit.sha, subject)

        data.pull_requests = pulls
        sorted_pr_commit_shas = sorted(pr_commit_shas)
        logger.debug(
            "Compare mode: total %d unique PR-associated commit SHA(s): %s",
            len(sorted_pr_commit_shas),
            sorted_pr_commit_shas,
        )

        data.commits = commits_without_pr
        logger.info(
            "Compare mode: found %d commit(s) without PR, %d PR(s).",
            len(commits_without_pr),
            len(data.pull_requests),
        )

    def _register_pr_commit_shas(
        self,
        pr: PullRequest,
        pulls: dict[PullRequest, Repository],
        pr_commit_shas: set[str],
        home_repository: Repository,
    ) -> None:
        """
        Store `pr` alongside its home repository and add all commit SHAs GitHub associates with it.

        Notes:
            - Uses `get_commits()` plus `merge_commit_sha` to cover both regular and rebase-merge SHAs.
            - Sync-merge commits (base branch merged back into PR branch) are captured by SHA,
              preventing misclassification as "direct commits".
            - For rebase-merge, `get_commits()` returns pre-rebase SHAs; `merge_commit_sha` has the
              new SHA(s) that landed on the base branch.
            - In compare mode, all PRs come from home_repository; cross-repo handled elsewhere.
        """
        pulls[pr] = home_repository
        pr_commits = self._safe_call(lambda p=pr: list(p.get_commits()))()
        pr_commit_sha_list = [c.sha for c in pr_commits] if pr_commits is not None else []
        pr_commit_shas.update(pr_commit_sha_list)
        if pr.merge_commit_sha:
            pr_commit_shas.add(pr.merge_commit_sha)
        logger.debug(
            "Compare mode: PR #%d has %d commit(s) via get_commits(): %s, merge_commit_sha=%s.",
            pr.number,
            len(pr_commit_sha_list),
            pr_commit_sha_list,
            pr.merge_commit_sha,
        )

    @staticmethod
    def _get_pull_ignoring_not_found(repo: Repository, number: int) -> Optional[PullRequest]:
        """
        Fetch a PR by number, treating "not found" as an expected outcome (bare `#N` commit
        references are as likely to point at an issue as at a PR) rather than an error worth a
        full traceback in the logs.
        """
        try:
            return repo.get_pull(number)
        except UnknownObjectException:
            return None

    def _validate_tag_exists(self, repo: Repository, tag: str) -> None:
        try:
            repo.get_git_ref(f"tags/{tag}")
        except GithubException as e:
            if e.status == 404:
                logger.error(
                    "Tag '%s' does not exist in repository '%s'. "
                    "Both 'tag-name' and 'from-tag-name' must exist as git tags before compare mode is used. Ending!",
                    tag,
                    repo.full_name,
                )
            else:
                logger.error(
                    "GitHub API error validating tag '%s' in repository '%s' (HTTP %s): %s. Ending!",
                    tag,
                    repo.full_name,
                    e.status,
                    e.data,
                )
            sys.exit(1)
        except Exception as exc:
            logger.error(
                "Unexpected error validating tag '%s' in repository '%s': %s. Ending!",
                tag,
                repo.full_name,
                exc,
            )
            sys.exit(1)

    def _handle_since_time_mode(self, repo: Repository, data: MinedData) -> None:
        """
        Handle since-time mode: mine issues, PRs, and commits based on release timestamp.

        Logic:
          - Fetch all issues and open issues since the release timestamp.
          - De-duplicate by issue number to include long-lived open issues.
          - Fetch all closed PRs on default branch.
          - Fetch commits since the release timestamp (or all commits if no release).
          - Exit when any of these fetches fails, so incomplete release notes are never generated.
        """
        self._get_issues(data)

        # Fetch closed PRs and commits, then reduce them by the latest release since time
        pull_requests = self._fetch_all_or_exit(
            lambda: repo.get_pulls(state=PullRequestRecord.PR_STATE_CLOSED, base=repo.default_branch),
            "closed pull requests",
        )
        data.pull_requests = {pr: data.home_repository for pr in pull_requests}
        since_filter = self._since_filter(data)
        commits = self._fetch_all_or_exit(lambda: repo.get_commits(**since_filter), "commits")
        data.commits = {c: data.home_repository for c in commits}

    def _fetch_all_or_exit(self, fetch: Callable[[], Iterable[T]], description: str) -> list[T]:
        """
        Fetch every page of a GitHub listing, ending the action when the API call fails.

        Parameters:
            fetch: Callable returning the (lazily paginated) listing.
            description: Human-readable name of the fetched items used in the error message.
        Returns:
            list[T]: All fetched items; an empty list means GitHub really returned none.
        """
        # Pagination is lazy, so the listing must be consumed inside the safe call
        items: Optional[list[T]] = self._safe_call(lambda: list(fetch()))()
        if items is None:
            logger.error("GitHub API failed while retrieving %s. Ending!", description)
            sys.exit(1)
        return items

    @staticmethod
    def _since_filter(data: MinedData) -> dict[str, Any]:
        """
        Build the optional `since` keyword argument for PyGithub listings.

        PyGithub rejects an explicit `since=None`, so the argument is omitted when there is no timestamp.
        """
        return {"since": data.since} if data.since is not None else {}

    def mine_missing_sub_issues(self, data: MinedData) -> tuple[dict[Issue, Repository], dict[str, list[PullRequest]]]:
        """
        Mines missing sub-issues from GitHub.
        Parameters:
            data (MinedData): The mined data containing origin sets of issues and pull requests.
        Returns:
            dict[Issue, Repository]: A dictionary mapping fetched issues to their repositories.
            dict[str, list[PullRequest]]: A dictionary mapping fetched cross-repo issue with its pull requests.
        """
        logger.info("Mapping sub-issues...")
        data.parents_sub_issues = self._scan_sub_issues_for_parents([get_id(i, r) for i, r in data.issues.items()])

        logger.info("Fetch all repositories in cache...")
        self._fetch_all_repositories_in_cache(data)

        logger.info("Fetching missing issues...")
        fetched_issues = self._fetch_missing_issues(data)

        logger.info("Getting PRs and Commits for missing issues...")
        prs_of_fetched_cross_repo_issues = self._fetch_prs_for_fetched_cross_issues(fetched_issues)

        return fetched_issues, prs_of_fetched_cross_repo_issues

    def _make_bulk_sub_issue_collector(self) -> BulkSubIssueCollector:
        return BulkSubIssueCollector(ActionInputs.get_github_token())

    def _scan_sub_issues_for_parents(self, parents_to_check: list[str]) -> dict[str, list[str]]:
        """
        Scan sub-issues for parents.

        Parameters:
            parents_to_check (list[str]): List of parent issue IDs to check.
        Returns:
            dict[str, list[str]]: A dictionary mapping parent issue IDs to their sub-issue IDs.
        """
        new_parent_ids: list[str] = parents_to_check
        bulk_sub_issue_collector = self._make_bulk_sub_issue_collector()
        parents_sub_issues: dict[str, list[str]] = {}

        # run in cycle to get all levels of hierarchy
        while new_parent_ids:
            logger.debug("Scanning sub-issues with parent ids: %s", new_parent_ids)
            new_parent_ids = bulk_sub_issue_collector.scan_sub_issues_for_parents(new_parent_ids)
            parents_sub_issues.update(bulk_sub_issue_collector.parents_sub_issues)

        return parents_sub_issues

    def _fetch_all_repositories_in_cache(self, data: MinedData) -> None:
        def _check_repo_and_add(iid: str):
            org, repo, _num = parse_issue_id(iid)
            full_name = f"{org}/{repo}"
            if data.get_repository(full_name) is None:
                new_repo = self._fetch_repository(full_name=full_name)
                if new_repo is None:
                    logger.error("Repository fetch returned None for %s", full_name)
                    return

                data.add_repository(new_repo)
                logger.debug("Fetched missing repository: %s", full_name)

        # check keys
        for iid in data.parents_sub_issues.keys():
            _check_repo_and_add(iid)

        # check values
        for ids in data.parents_sub_issues.values():
            for iid in ids:
                _check_repo_and_add(iid)

    def _fetch_missing_issues(
        self,
        data: MinedData,
        max_workers: int = 8,
    ) -> dict[Issue, Repository]:
        """
        Parallel version of _fetch_missing_issues.
        Threaded to speed up GitHub API calls while avoiding data races.
        """
        fetched_issues: dict[Issue, Repository] = {}
        origin_issue_ids = {get_id(i, r) for i, r in data.issues.items()}

        # Worklist: only parents not already present among origin_issue_ids
        to_check: list[str] = [pid for pid in data.parents_sub_issues.keys() if pid not in origin_issue_ids]

        # Collect IDs to remove (those that don't meet criteria) and errors
        issues_for_remove: set[str] = set()
        errors: list[tuple[str, str]] = []  # (parent_id, error_msg)

        if not to_check:
            logger.debug("Fetched 0 missing issues (nothing to check).")
            return fetched_issues

        # Thread pool
        with ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="fetch-issue") as ex:
            futures = {ex.submit(self.__worker, pid, data, self._safe_call): pid for pid in to_check}
            for fut in as_completed(futures):
                parent_id = futures[fut]
                try:
                    pid, issue, repo, err = fut.result()
                except CancelledError as e:
                    errors.append((parent_id, f"worker cancelled: {e}"))
                    continue
                except TimeoutError as e:
                    errors.append((parent_id, f"worker timed out: {e}"))
                    continue
                except Exception as e:  # pylint: disable=broad-exception-caught
                    errors.append((parent_id, f"worker crash: {e}"))
                    continue

                if err:
                    logger.error("Error fetching %s: %s", pid, err)

                if issue is None:
                    # Did not meet criteria => schedule removal
                    issues_for_remove.add(pid)
                else:
                    # Add to results
                    fetched_issues[issue] = repo  # type: ignore[assignment]

        # Apply removals AFTER parallelism to avoid concurrent mutation
        if issues_for_remove:
            for iid in issues_for_remove:
                data.parents_sub_issues.pop(iid, None)
                for sub_issues in data.parents_sub_issues.values():
                    # parents_sub_issues can be dict[str, list[str]] or now dict[str, str] per your later change;
                    # if it's list[str], this removal is ok; if changed to str, guard it.
                    if isinstance(sub_issues, list) and iid in sub_issues:
                        sub_issues.remove(iid)

        logger.debug(
            "Fetched %d missing issues in parallel (removed %d).",
            len(fetched_issues),
            len(issues_for_remove),
        )

        return fetched_issues

    @staticmethod
    def __should_fetch(issue: Issue, data: MinedData) -> bool:
        # Mirrors original logic
        if not issue.closed_at:
            return False
        if data.since:
            # if since > closed_at => skip
            if issue.closed_at and data.since > issue.closed_at:
                return False
        return True

    @staticmethod
    def __worker(
        parent_id: str, data: MinedData, safe_call: Callable
    ) -> tuple[str, Optional[Issue], Optional[Repository], Optional[str]]:
        """
        Returns (parent_id, issue|None, repo|None, error|None)
        - issue=None & error=None  => mark for remove (didn't meet criteria)
        - issue=None & error!=None => log error
        """
        try:
            org, repo, num = parse_issue_id(parent_id)
        except Exception as e:  # pylint: disable=broad-exception-caught
            return (parent_id, None, None, f"parse_issue_id failed: {e}")

        r = data.get_repository(f"{org}/{repo}")
        if r is None:
            return (parent_id, None, None, f"Cannot get repository for {org}/{repo}")

        # GitHub call
        try:
            logger.debug("Fetching missing issue: %s", parent_id)
            issue = safe_call(r.get_issue)(num)
        except Exception as e:  # pylint: disable=broad-exception-caught
            return (parent_id, None, r, f"get_issue failed: {e}")

        if issue is None:
            return (parent_id, None, r, "Issue not found")

        # Criteria
        if DataMiner.__should_fetch(issue, data):
            return (parent_id, issue, r, None)

        return (parent_id, None, r, None)  # means: mark for remove

    def _fetch_repository(self, full_name: str) -> Optional[Repository]:
        """
        Fetch a repository by its full name.

        Returns:
            Optional[Repository]: The GitHub repository if found, None otherwise.
        """
        repo: Optional[Repository] = self._safe_call(self.github_instance.get_repo)(full_name)
        if repo is None:
            logger.error("Repository not found: %s", full_name)
            return None
        return repo

    def check_repository_exists(self) -> bool:
        """
        Checks if the specified GitHub repository exists.

        Returns:
            bool: True if the repository exists, False otherwise.
        """
        repo: Repository = self._safe_call(self.github_instance.get_repo)(ActionInputs.get_github_repository())
        if repo is None:
            logger.error("Repository not found: %s", ActionInputs.get_github_repository())
            return False
        return True

    def get_repository(self, full_name: str) -> Optional[Repository]:
        """
        Retrieves the specified GitHub repository.

        Returns:
            Optional[Repository]: The GitHub repository if found, None otherwise.
        """
        repo: Optional[Repository] = self._safe_call(self.github_instance.get_repo)(full_name)
        if repo is None:
            logger.error("Repository not found: %s", full_name)
            return None
        return repo

    def get_latest_release(self, repository: Repository) -> Optional[GitRelease]:
        """
        Get the latest release of the repository.

        @param repository: The repository to get the latest release from.
        @return: The latest release of the repository, or None if no releases are found.
        """

        rls: Optional[GitRelease] = None

        # check if from-tag name is defined
        if ActionInputs.is_from_tag_name_defined():
            logger.info("Getting latest release by from-tag name %s", ActionInputs.get_from_tag_name())
            rls = self._safe_call(repository.get_release)(ActionInputs.get_from_tag_name())

            if rls is None:
                logger.error(
                    "Latest release not found for received from-tag %s. Ending!", ActionInputs.get_from_tag_name()
                )
                sys.exit(1)

        else:
            logger.info("Getting latest release by semantic ordering (could not be the last one by time).")
            gh_releases = self._fetch_all_or_exit(repository.get_releases, "releases")
            rls = self.__get_latest_semantic_release(gh_releases)

            if rls is None:
                logger.info("Latest release not found for %s. 1st release for repository!", repository.full_name)
                return None

        if rls is not None:
            logger.debug(
                "Latest release with tag:'%s' created_at: %s, published_at: %s",
                rls.tag_name,
                rls.created_at,
                rls.published_at,
            )

        return rls

    def _get_issues(self, data: MinedData) -> None:
        """
        Populate data.issues.

        Logic:
          - If no release: fetch all issues.
          - If release exists: fetch issues updated since the release timestamp AND all currently open issues
            (to include long-lived open issues not updated recently). De-duplicate by issue.number.
        """
        if data.home_repository is None:
            raise AssertionError("Repository must not be None")
        logger.info("Fetching issues from repository...")

        if data.release is None:
            issues = self._fetch_all_or_exit(
                lambda: data.home_repository.get_issues(state=IssueRecord.ISSUE_STATE_ALL), "issues"
            )
            data.issues = {i: data.home_repository for i in issues}

            logger.info("Fetched %d issues", len(data.issues.items()))
            return

        # Derive 'since' from release
        prefer_published = ActionInputs.get_published_at()
        # Ensure data.since is only set if a valid datetime is available
        data.since = None
        if prefer_published and getattr(data.release, "published_at", None) is not None:
            data.since = data.release.published_at
        elif getattr(data.release, "created_at", None) is not None:
            data.since = data.release.created_at

        since_filter = self._since_filter(data)
        issues_since = self._fetch_all_or_exit(
            lambda: data.home_repository.get_issues(state=IssueRecord.ISSUE_STATE_ALL, **since_filter),
            "issues updated since the latest release",
        )
        open_issues = self._fetch_all_or_exit(
            lambda: data.home_repository.get_issues(state=IssueRecord.ISSUE_STATE_OPEN), "open issues"
        )

        by_number = {}
        for issue in issues_since:
            num = getattr(issue, "number", None)
            if num is not None and num not in by_number:
                by_number[num] = issue
        for issue in open_issues:
            num = getattr(issue, "number", None)
            if num is not None and num not in by_number:
                by_number[num] = issue

        data.issues = {i: data.home_repository for i in list(by_number.values())}
        logger.info("Fetched %d issues (deduplicated).", len(data.issues))

    @staticmethod
    def __get_latest_semantic_release(releases) -> Optional[GitRelease]:
        published_releases = [release for release in releases if not release.draft and not release.prerelease]
        latest_version: Optional[semver.Version] = None
        rls: Optional[GitRelease] = None

        for release in published_releases:
            try:
                version_str = release.tag_name.lstrip("v")
                pep440_match = _PEP440_PRERELEASE_RE.fullmatch(version_str)
                if pep440_match:
                    version_str = "{0}-{1}.{2}".format(
                        pep440_match.group("release"),
                        pep440_match.group("pre"),
                        int(pep440_match.group("number")),
                    )
                current_version: Optional[semver.Version] = semver.VersionInfo.parse(version_str)
            except ValueError:
                logger.error("Skipping invalid value of version tag: %s", release.tag_name)
                continue
            except TypeError as error:
                logger.error("Skipping invalid type of version tag: %s | Error: %s", release.tag_name, str(error))
                logger.error("Full traceback:\n%s", traceback.format_exc())
                continue

            if latest_version is None or current_version > latest_version:  # type: ignore[operator]
                # mypy: check for None is done first
                latest_version = current_version
                rls = release

        return rls

    @staticmethod
    def _extract_pr_numbers_from_commits(commits: list[GithubCommit]) -> set[int]:
        """
        Extract unique PR numbers from commit messages.

        Note: Only the first line (subject) of each commit message is scanned to avoid matching
        references in the commit body.

        Parameters:
            commits: Commit objects whose messages are scanned.
        Returns:
            set[int]: Unique PR numbers found across all messages.
        """
        pr_numbers: set[int] = set()
        for commit in commits:
            subject = get_commit_subject(commit)
            for match in _PR_NUMBER_RE.finditer(subject):
                number_str = match.group(1) or match.group(2) or match.group(3)
                pr_numbers.add(int(number_str))
        return pr_numbers

    @staticmethod
    def __filter_duplicated_issues(data: MinedData) -> "MinedData":
        """
        Filters out duplicated issues from the list of issues.
        This method address problem in output of GitHub API where issues list contains PR values.

        Parameters:
            data (MinedData): The mined data containing issues and pull requests.

        Returns:
            MinedData: The mined data with duplicated issues removed.
        """
        filtered_issues = {issue: repo for issue, repo in data.issues.items() if "/issues/" in issue.html_url}

        logger.debug("Duplicated issues removed: %s", len(data.issues.items()) - len(filtered_issues.items()))

        data.issues = filtered_issues
        return data

    def _fetch_prs_for_fetched_cross_issues(self, issues: dict[Issue, Repository]) -> dict[str, list[PullRequest]]:
        prs_of_cross_repo_issues: dict[str, list[PullRequest]] = {}
        for i, repo in issues.items():
            prs_of_cross_repo_issues[iid := get_id(i, repo)] = []
            try:
                for ev in i.get_timeline():  # timeline includes cross-references
                    if ev.event == "cross-referenced" and getattr(ev, "source", None):
                        # <- this is a github.Issue.Issue
                        src_issue = ev.source.issue  # type: ignore[union-attr]
                        if getattr(src_issue, "pull_request", None):
                            pr = src_issue.as_pull_request()  # github.PullRequest.PullRequest
                            prs_of_cross_repo_issues[iid].append(pr)
            except Exception as e:  # pylint: disable=broad-exception-caught
                logger.warning("Failed to fetch timeline events for issue %s: %s", iid, str(e))

        return prs_of_cross_repo_issues
