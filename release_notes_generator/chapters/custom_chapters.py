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
This module contains the CustomChapters class which is responsible for representing the custom chapters in the release
notes.
"""

import logging
from dataclasses import dataclass, field
from typing import Any

from release_notes_generator.action_inputs import ActionInputs
from release_notes_generator.chapters.base_chapters import BaseChapters
from release_notes_generator.model.chapter import Chapter
from release_notes_generator.model.record.commit_record import CommitRecord
from release_notes_generator.model.record.hierarchy_issue_record import HierarchyIssueRecord
from release_notes_generator.model.record.record import Record
from release_notes_generator.utils.constants import UNCATEGORIZED_CHAPTER_TITLE
from release_notes_generator.utils.enums import DuplicityScopeEnum
from release_notes_generator.utils.utils import normalize_labels

logger = logging.getLogger(__name__)


@dataclass
class SuperChapter:
    """A label-based grouping that wraps regular chapters in the rendered output."""

    title: str
    labels: list[str] = field(default_factory=list)


class CustomChapters(BaseChapters):
    """
    A class used to represent the custom chapters in the release notes.
    """

    def __init__(self, sort_ascending: bool = True, print_empty_chapters: bool = True):
        super().__init__(sort_ascending, print_empty_chapters)
        self._super_chapters: list[SuperChapter] = []
        self._record_labels: dict[str, list[str]] = {}
        self._records: dict[str, Record] = {}

    def _find_catch_open_hierarchy_chapter(self) -> Chapter | None:
        """Return the first chapter with catch_open_hierarchy enabled, or None."""
        for ch in self.chapters.values():
            if ch.catch_open_hierarchy:
                return ch
        return None

    def _add_record_to_chapter(self, record_id: str, record: Record, chapter: Chapter) -> None:
        """Add a record to a chapter if not already present, tracking duplicity and verbose logging."""
        if record_id not in chapter.rows:
            if not chapter.hidden:
                record.add_to_chapter_presence(chapter.title)
            chapter.add_row(record_id, record.to_chapter_row(not chapter.hidden))
            self._records[record_id] = record
            if record_id not in self.populated_record_numbers_list:
                self.populated_record_numbers_list.append(record_id)
            if chapter.hidden and ActionInputs.get_verbose():
                logger.debug(
                    "Record %s assigned to hidden chapter '%s' (not counted for duplicity)",
                    record_id,
                    chapter.title,
                )

    def _try_route_to_coh_chapter(
        self, record_id: str, record: Record, record_labels: list[str], coh_chapter: Chapter
    ) -> bool:
        """Try to route an open HierarchyIssueRecord to the COH chapter.

        Parameters:
            record_id: The unique record identifier.
            record: The record to route.
            record_labels: Labels attached to the record.
            coh_chapter: The catch-open-hierarchy chapter to route into.

        Returns:
            True if the record was routed to the COH chapter, False if the label filter excluded it.
        """
        if not coh_chapter.labels or any(lbl in coh_chapter.labels for lbl in record_labels):
            self._add_record_to_chapter(record_id, record, coh_chapter)
            return True
        return False

    @staticmethod
    def duplicity_allowed() -> bool:
        """
        Check if a record may appear in more than one visible custom chapter.

        Returns:
            True when ``duplicity-scope`` is ``custom`` or ``both``, False otherwise.
        """
        return ActionInputs.get_duplicity_scope() in (DuplicityScopeEnum.CUSTOM, DuplicityScopeEnum.BOTH)

    def _route_by_labels(
        self,
        record_id: str,
        record: Record,
        record_labels: list[str],
        label_chapters: list[Chapter],
        allow_duplicates: bool,
    ) -> None:
        """Add a record to every label-matching chapter, honouring the duplicity scope.

        Hidden chapters always receive the record (tracking only) and never block it from a visible chapter.
        When duplicates are not allowed, only the first matching visible chapter in rendered order receives it.

        Parameters:
            record_id: The unique record identifier.
            record: The record to route.
            record_labels: Labels attached to the record.
            label_chapters: Label-routed chapters in rendered order.
            allow_duplicates: Whether the record may appear in more than one visible chapter.
        """
        first_visible_title: str | None = None
        for ch in label_chapters:
            if not any(lbl in ch.labels for lbl in record_labels):
                continue
            if not ch.hidden:
                if first_visible_title is not None and not allow_duplicates:
                    if ActionInputs.get_verbose():
                        logger.debug(
                            "Record %s not added to chapter '%s': already in '%s' and duplicity-scope "
                            "does not allow custom chapter duplicates",
                            record_id,
                            ch.title,
                            first_visible_title,
                        )
                    continue
                if first_visible_title is None:
                    first_visible_title = ch.title
            self._add_record_to_chapter(record_id, record, ch)

    def populate(self, records: dict[str, Record]) -> None:
        """
        Populates the custom chapters with records.

        When ``duplicity-scope`` does not allow custom chapter duplicates (``none`` or ``service``),
        a record is placed only into the first matching visible chapter in rendered order.

        Parameters:
            records: A dictionary of records keyed by 'owner/repo#number' and values are Record objects.
        """
        hierarchy_enabled = ActionInputs.get_hierarchy()
        coh_chapter = self._find_catch_open_hierarchy_chapter()
        allow_duplicates = self.duplicity_allowed()
        # COH chapter is only populated via the hierarchy-state gate, never by label routing.
        label_chapters = [ch for ch in self._sorted_chapters() if not ch.catch_open_hierarchy]

        if coh_chapter and not hierarchy_enabled:
            logger.warning("catch-open-hierarchy has no effect when hierarchy is disabled")

        for record_id, record in records.items():  # iterate all records
            if not record.contains_change_increment():
                continue
            if record.skip:  # check if the record should be skipped - by user defined skip labels
                continue
            if isinstance(record, CommitRecord):  # commits have no labels
                continue

            record_labels = getattr(record, "labels", [])

            # Track labels for super-chapter grouping at render time.
            # Only populated when super chapters are configured; skipped for flat rendering
            # to avoid the recursive get_labels() cost (including PR API calls) on every
            # HierarchyIssueRecord when it would never be read.
            if self._super_chapters:
                if isinstance(record, HierarchyIssueRecord):
                    all_labels = record.get_labels()
                    if all_labels:
                        self._record_labels[record_id] = list(all_labels)
                elif record_labels:
                    self._record_labels[record_id] = list(record_labels)

            # Conditional Custom Chapter gate: intercept open hierarchy parents before label routing.
            # Note: precedes the record_labels early-exit so label-less HierarchyIssueRecord
            # is still routed to a no-filter COH chapter.
            if (
                hierarchy_enabled
                and coh_chapter is not None
                and isinstance(record, HierarchyIssueRecord)
                and record.is_open
            ):
                if self._try_route_to_coh_chapter(record_id, record, record_labels, coh_chapter):
                    continue

            if not record_labels:
                continue

            self._route_by_labels(record_id, record, record_labels, label_chapters, allow_duplicates)

    def _sorted_chapters(self) -> list[Chapter]:
        """Return chapters sorted by explicit order then first-seen position.

        Chapters with explicit order are rendered first (ascending).
        Chapters without order follow, preserving dict insertion order.
        """
        indexed: list[tuple[int, Chapter]] = list(enumerate(self.chapters.values()))
        with_order: list[tuple[int, int, Chapter]] = [
            (ch.order, pos, ch) for pos, ch in indexed if ch.order is not None
        ]
        without_order = [ch for _, ch in indexed if ch.order is None]
        with_order.sort(key=lambda t: (t[0], t[1]))
        return [ch for _, _, ch in with_order] + without_order

    def to_string(self) -> str:
        """
        Converts the custom chapters to a string, excluding hidden chapters.

        When super chapters are configured, records are grouped under super-chapter
        headings (``## Title``) with regular chapters nested inside (``### Title``).
        A record may appear in multiple super chapters. Chapters with no matching
        records under a given super chapter are governed by ``print_empty_chapters``.

        Returns:
            The chapters as a string with hidden chapters filtered out.
        """
        if self._super_chapters:
            return self._to_string_with_super_chapters()

        return self._to_string_flat()

    def _to_string_flat(self) -> str:
        """Render chapters without super-chapter grouping (original behaviour)."""
        result = ""
        for chapter in self._sorted_chapters():
            # Skip hidden chapters from output
            if chapter.hidden:
                record_count = len(chapter.rows)
                if ActionInputs.get_verbose():
                    logger.debug("Skipping hidden chapter: %s (%d records tracked)", chapter.title, record_count)
                continue

            chapter_string = chapter.to_string(
                sort_ascending=self.sort_ascending, print_empty_chapters=self.print_empty_chapters
            )
            if chapter_string:
                result += chapter_string + "\n\n"

        # Note: strip is required to remove leading newline chars when empty chapters are not printed option
        return result.strip()

    def _collect_super_chapter_ids(self, sc: SuperChapter) -> set[str]:
        """Return record IDs whose labels match the given super chapter."""
        matching: set[str] = set()
        for rid, labels in self._record_labels.items():
            if any(lbl in sc.labels for lbl in labels):
                matching.add(rid)
        return matching

    def _render_chapter_for_ids(
        self,
        chapter: Chapter,
        matching_ids: set[str],
        super_labels: list[str] | None = None,
        exclude_labels: list[str] | None = None,
        print_empty_chapters: bool | None = None,
    ) -> str:
        """Render a single chapter filtered to matching_ids, delegating to Chapter.to_string.

        Parameters:
            chapter: The chapter to render.
            matching_ids: Record IDs to include.
            super_labels: When set, HierarchyIssueRecords are re-rendered with sub-issues
                filtered to those whose labels intersect *super_labels*.
            exclude_labels: When set, HierarchyIssueRecords are re-rendered with sub-issues
                whose labels intersect *exclude_labels* removed (for Uncategorized fallback).
            print_empty_chapters: Override for the empty-chapter setting; defaults to
                ``self.print_empty_chapters`` when ``None``.

        Returns:
            Rendered chapter string, or empty string if the chapter has no matching rows.
        """
        effective_print_empty = self.print_empty_chapters if print_empty_chapters is None else print_empty_chapters
        original_rows = chapter.rows
        filtered_rows: dict[int | str, str] = {}
        for rid, row in original_rows.items():
            if str(rid) not in matching_ids and rid not in matching_ids:
                continue
            record = self._records.get(str(rid))
            if super_labels and isinstance(record, HierarchyIssueRecord):
                if not record.has_matching_labels(super_labels):
                    continue
                filtered_rows[rid] = record.to_chapter_row(
                    add_into_chapters=False,
                    label_filter=super_labels,
                    first_occurrence=record.is_first_presence(chapter.title),
                )
            elif exclude_labels and isinstance(record, HierarchyIssueRecord):
                filtered_rows[rid] = record.to_chapter_row(
                    add_into_chapters=False,
                    exclude_labels=exclude_labels,
                    first_occurrence=record.is_first_presence(chapter.title),
                )
            else:
                filtered_rows[rid] = row
        chapter.rows = filtered_rows
        try:
            return chapter.to_string(sort_ascending=self.sort_ascending, print_empty_chapters=effective_print_empty)
        finally:
            chapter.rows = original_rows

    def _collect_claimed_ids(self, all_super_labels: set[str]) -> set[str]:
        """Return record IDs whose labels intersect any super-chapter label."""
        return {rid for rid, labels in self._record_labels.items() if any(lbl in all_super_labels for lbl in labels)}

    def _render_super_chapter_block(self, sc: SuperChapter) -> str:
        """Render all chapters filtered to the given super chapter's matching records."""
        matching_ids = self._collect_super_chapter_ids(sc)
        sc_block = ""
        for chapter in self._sorted_chapters():
            if chapter.hidden:
                continue
            ch_str = self._render_chapter_for_ids(chapter, matching_ids, super_labels=sc.labels)
            if ch_str:
                sc_block += ch_str + "\n\n"
        if sc_block.strip():
            return f"## {sc.title}\n{sc_block}"
        if self.print_empty_chapters:
            return f"## {sc.title}\nNo entries detected.\n\n"
        return ""

    def _collect_uncategorized_ids(self, claimed_ids: set[str], all_super_labels_list: list[str]) -> set[str]:
        """Return IDs for records not claimed by any super chapter, plus partially-matched hierarchy IDs."""
        unclaimed_ids: set[str] = set()
        partial_hierarchy_ids: set[str] = set()
        for chapter in self._sorted_chapters():
            for row_id in chapter.rows:
                row_id_str = str(row_id)
                if row_id_str not in claimed_ids:
                    unclaimed_ids.add(row_id_str)
                else:
                    record = self._records.get(row_id_str)
                    if isinstance(record, HierarchyIssueRecord) and record.has_unmatched_descendants(
                        all_super_labels_list
                    ):
                        partial_hierarchy_ids.add(row_id_str)
        return unclaimed_ids | partial_hierarchy_ids

    def _render_uncategorized_block(self, all_uncat_ids: set[str], all_super_labels_list: list[str]) -> str:
        """Render the Uncategorized section for records not claimed by any super chapter."""
        if not all_uncat_ids:
            return ""
        uc_block = ""
        for chapter in self._sorted_chapters():
            if chapter.hidden:
                continue
            ch_str = self._render_chapter_for_ids(
                chapter, all_uncat_ids, exclude_labels=all_super_labels_list, print_empty_chapters=False
            )
            if ch_str:
                uc_block += ch_str + "\n\n"
        if uc_block.strip():
            return f"## {UNCATEGORIZED_CHAPTER_TITLE}\n{uc_block}"
        return ""

    def _to_string_with_super_chapters(self) -> str:
        """Render chapters grouped under super-chapter headings."""
        all_super_labels: set[str] = {lbl for sc in self._super_chapters for lbl in sc.labels}
        all_super_labels_list = list(all_super_labels)
        claimed_ids = self._collect_claimed_ids(all_super_labels)
        result = "".join(self._render_super_chapter_block(sc) for sc in self._super_chapters)
        result += self._render_uncategorized_block(
            self._collect_uncategorized_ids(claimed_ids, all_super_labels_list),
            all_super_labels_list,
        )
        return result.strip()

    @staticmethod
    def _enforce_coh_constraint(
        title: str, catch_open_hierarchy: bool, coh_chapter_title: str | None
    ) -> tuple[bool, str | None]:
        """Enforce the single catch-open-hierarchy chapter constraint.

        Parameters:
            title: Chapter title being processed.
            catch_open_hierarchy: Whether the current entry requests COH.
            coh_chapter_title: Title of the first COH chapter seen so far, or None.

        Returns:
            Updated (catch_open_hierarchy, coh_chapter_title) tuple.
        """
        if not catch_open_hierarchy:
            return False, coh_chapter_title
        if coh_chapter_title is not None and coh_chapter_title != title:
            logger.warning(
                "Chapter '%s' has catch-open-hierarchy: true but '%s' already uses it; ignoring duplicate",
                title,
                coh_chapter_title,
            )
            return False, coh_chapter_title
        if coh_chapter_title is None:
            return True, title
        # else: same title repeating COH — silent merge pass-through
        return True, coh_chapter_title

    def from_yaml_array(self, chapters: list[dict[str, Any]]) -> "CustomChapters":
        """
        Populate the custom chapters from a list of dict objects.

        Supports legacy single 'label' as well as new multi 'labels'. When both are present, 'labels' takes precedence.
        Supports 'catch-open-hierarchy: true' to mark a chapter as a Conditional Custom Chapter that intercepts open
        HierarchyIssueRecord parents before label-based routing. A catch-open-hierarchy chapter does not require a
        labels definition; if labels are provided they act as an optional filter.
        Unknown keys trigger a warning (once per chapter definition).
        Empty / invalid label definitions are skipped with a warning.

        Parameters:
            chapters: A list of dictionaries representing the chapters.

        Returns:
            The CustomChapters instance for chaining.
        """
        allowed_keys = {"title", "label", "labels", "hidden", "order", "catch-open-hierarchy"}
        coh_chapter_title: str | None = None  # track first catch-open-hierarchy chapter
        for chapter in chapters:
            if not isinstance(chapter, dict):
                logger.warning("Skipping chapter definition with invalid type %s: %s", type(chapter), chapter)
                continue
            if "title" not in chapter:
                logger.warning("Skipping chapter without title key: %s", chapter)
                continue
            title = chapter["title"]

            hidden = self._parse_bool_flag(title, chapter.get("hidden", False), "hidden")
            catch_open_hierarchy = self._parse_bool_flag(
                title, chapter.get("catch-open-hierarchy", False), "catch-open-hierarchy"
            )
            catch_open_hierarchy, coh_chapter_title = self._enforce_coh_constraint(
                title, catch_open_hierarchy, coh_chapter_title
            )

            unknown = set(chapter.keys()) - allowed_keys
            if unknown:
                logger.warning("Chapter '%s' has unknown keys ignored: %s", title, ", ".join(sorted(unknown)))

            normalized = self._parse_labels_definition(title, chapter, catch_open_hierarchy)
            if normalized is None:
                if coh_chapter_title == title:  # release the reservation: chapter won't be created
                    coh_chapter_title = None
                continue

            parsed_order = self._parse_order_flag(title, chapter.get("order"))
            self._register_chapter(
                title,
                normalized,
                hidden=hidden,
                catch_open_hierarchy=catch_open_hierarchy,
                parsed_order=parsed_order,
            )

        # Parse super-chapter definitions from action inputs
        self._super_chapters = self._parse_super_chapters(ActionInputs.get_super_chapters())

        return self

    @staticmethod
    def _parse_super_chapters(validated: list[dict[str, Any]]) -> list[SuperChapter]:
        """Construct SuperChapter instances from pre-validated ActionInputs dicts.

        Parameters:
            validated: List of fully-validated super-chapter dicts with 'title' and 'labels' keys.

        Returns:
            List of SuperChapter instances.
        """
        return [SuperChapter(title=e["title"], labels=e["labels"]) for e in validated]

    @staticmethod
    def _parse_bool_flag(title: str, raw: Any, key: str) -> bool:
        """Parse and validate a boolean flag from a chapter config entry.

        Parameters:
            title: Chapter title (for warning messages).
            raw: Raw value from YAML.
            key: Config key name (for warning messages).

        Returns:
            Parsed boolean; defaults to False on invalid input.
        """
        if isinstance(raw, bool):
            return raw
        if isinstance(raw, str):
            if raw.lower() == "true":
                return True
            if raw.lower() == "false":
                return False
            logger.warning("Chapter '%s' has invalid '%s' value: %s. Defaulting to false.", title, key, raw)
            return False
        logger.warning("Chapter '%s' has invalid '%s' value type: %s. Defaulting to false.", title, key, type(raw))
        return False

    @staticmethod
    def _parse_order_flag(title: str, raw_order: Any) -> int | None:
        """Parse and validate the 'order' flag from a chapter config entry.

        Parameters:
            title: Chapter title (for warning messages).
            raw_order: Raw value from YAML.

        Returns:
            Parsed integer order, or None if absent or invalid.
        """
        if raw_order is None:
            return None
        if isinstance(raw_order, bool):
            logger.warning(
                "Chapter '%s' has invalid 'order' value type: %s. Ignoring custom ordering input.",
                title,
                type(raw_order),
            )
            return None
        if isinstance(raw_order, int):
            return raw_order
        if isinstance(raw_order, str):
            try:
                return int(raw_order.strip())
            except ValueError:
                logger.warning(
                    "Chapter '%s' has invalid 'order' value: %s. Must be an integer. Ignoring custom ordering input.",
                    title,
                    raw_order,
                )
                return None
        logger.warning(
            "Chapter '%s' has invalid 'order' value type: %s. Ignoring custom ordering input.",
            title,
            type(raw_order),
        )
        return None

    @staticmethod
    def _parse_labels_definition(title: str, chapter: dict[str, Any], catch_open_hierarchy: bool) -> list[str] | None:
        """Parse and validate the labels definition for a chapter config entry.

        Parameters:
            title: Chapter title (for warning messages).
            chapter: Raw chapter dict from YAML.
            catch_open_hierarchy: Whether this chapter is a Conditional Custom Chapter.

        Returns:
            Normalised label list (may be empty for COH chapters with no labels), or None if the
            chapter should be skipped entirely.
        """
        has_labels = "labels" in chapter
        has_label = "label" in chapter

        raw_labels: Any = None
        if has_labels and has_label:
            logger.warning("Chapter '%s' both 'label' and 'labels' provided; using 'labels' (precedence)", title)
            raw_labels = chapter.get("labels")
        elif has_labels:
            raw_labels = chapter.get("labels")
        elif has_label:
            raw_labels = [chapter.get("label")]
        elif catch_open_hierarchy:
            return []  # COH chapters don't require labels
        else:
            logger.warning("Chapter '%s' has no 'label' or 'labels' key; skipping", title)
            return None

        if raw_labels is None:
            if catch_open_hierarchy:
                return []  # COH chapter with explicit null labels — treat as no-label filter
            logger.warning("Chapter '%s' has null labels value; skipping", title)
            return None

        if not isinstance(raw_labels, (str, list)):
            logger.warning(
                "Chapter '%s' invalid labels type (%s); expected string or list; skipping", title, type(raw_labels)
            )
            return None

        normalized = normalize_labels(raw_labels)
        if not normalized:
            logger.warning("Chapter '%s' labels definition empty after normalization; skipping", title)
            return None

        if ActionInputs.get_verbose():
            logger.debug("Chapter '%s' normalized labels: %s", title, normalized)
        return normalized

    def _register_chapter(
        self,
        title: str,
        normalized: list[str],
        *,
        hidden: bool,
        catch_open_hierarchy: bool,
        parsed_order: int | None,
    ) -> None:
        """Register a new chapter or merge labels into an existing one.

        Parameters:
            title: Chapter title.
            normalized: Normalised label list.
            hidden: Whether the chapter is hidden.
            catch_open_hierarchy: Whether the chapter is a Conditional Custom Chapter.
            parsed_order: Explicit render order, or None.
        """
        if title not in self.chapters:
            self.chapters[title] = Chapter(title, normalized)
            self.chapters[title].hidden = hidden
            self.chapters[title].order = parsed_order
            self.chapters[title].catch_open_hierarchy = catch_open_hierarchy
            if hidden:
                logger.info(
                    "Chapter '%s' marked as hidden, will not appear in output (but records will be tracked)", title
                )
        else:
            # Merge while preserving order & avoiding duplicates
            existing = self.chapters[title].labels
            for lbl in normalized:
                if lbl not in existing:
                    existing.append(lbl)
            self.chapters[title].hidden = hidden
            if catch_open_hierarchy:
                self.chapters[title].catch_open_hierarchy = True
            if hidden:
                logger.info(
                    "Chapter '%s' marked as hidden, will not appear in output (but records will be tracked)", title
                )
            # Handle order merging: keep first explicit value, warn on conflict
            existing_order = self.chapters[title].order
            if parsed_order is not None:
                if existing_order is None:
                    self.chapters[title].order = parsed_order
                elif existing_order != parsed_order:
                    logger.warning(
                        "Chapter '%s' has conflicting order values: %d vs %d. Keeping first value %d.",
                        title,
                        existing_order,
                        parsed_order,
                        existing_order,
                    )
