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

"""Check the page rules of DEVELOPER.md § Writing documentation.

Every page opens with `## Purpose`, then `## Contents` listing every other `##` chapter; every relative link and
anchor resolves; README.md reaches every page; and the inputs and outputs listed in docs/action.md and README.md
are exactly the ones action.yml declares.
"""

from __future__ import annotations

import re
from collections import deque
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
ROOT_PAGES = ("README.md", "CONTRIBUTING.md", "DEVELOPER.md")

FENCE = re.compile(r"^\s*(```|~~~)")
HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
LINK = re.compile(r"!?\[(?:[^\[\]]|\[[^\]]*\])*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
CONTENTS_ITEM = re.compile(r"^- \[[^\]]+\]\(#([^)]+)\)$")
REDIRECT = re.compile(r"\A# [^\n]+\n\nMoved to \[`[^`]+`\]\([^)]+\)\.\n?\Z")
BACKTICKED_NAME = re.compile(r"^`([A-Za-z0-9_-]+)`")
INLINE_CODE = re.compile(r"(`+).+?\1")


def pages() -> list[Path]:
    """Return every documentation page: the three root pages and every Markdown file under docs/."""
    found = [ROOT / name for name in ROOT_PAGES]
    found += sorted((ROOT / "docs").rglob("*.md"))
    return found


def rel(page: Path) -> str:
    """Return the page's path relative to the repository root, with forward slashes."""
    return page.relative_to(ROOT).as_posix()


def text_of(page: Path) -> str:
    """Return the page's text with Unix line endings."""
    return page.read_text(encoding="utf-8").replace("\r\n", "\n")


def is_redirect(page: Path) -> bool:
    """Return True when the page is a redirect stub: a title and one `Moved to` line."""
    return REDIRECT.match(text_of(page)) is not None


def prose_lines(text: str) -> list[str]:
    """Return the lines outside fenced code blocks."""
    lines: list[str] = []
    in_fence = False
    for line in text.split("\n"):
        if FENCE.match(line):
            in_fence = not in_fence
            continue
        if not in_fence:
            lines.append(line)
    return lines


def slug(heading: str) -> str:
    """Return the anchor GitHub gives a heading."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading)
    text = text.replace("`", "").strip().lower()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def headings(text: str) -> list[tuple[int, str]]:
    """Return each heading outside code blocks as (level, title)."""
    found: list[tuple[int, str]] = []
    for line in prose_lines(text):
        match = HEADING.match(line)
        if match:
            found.append((len(match.group(1)), match.group(2)))
    return found


def anchors(text: str) -> set[str]:
    """Return every heading anchor of a page, with GitHub's suffix for a repeated heading."""
    seen: dict[str, int] = {}
    result: set[str] = set()
    for _, title in headings(text):
        base = slug(title)
        count = seen.get(base, 0)
        result.add(base if count == 0 else f"{base}-{count}")
        seen[base] = count + 1
    return result


def chapters(text: str) -> list[str]:
    """Return the titles of the `##` chapters."""
    return [title for level, title in headings(text) if level == 2]


def section(text: str, title: str) -> list[str]:
    """Return the prose lines of one `##` chapter, without its heading."""
    lines = prose_lines(text)
    out: list[str] = []
    inside = False
    for line in lines:
        if line.startswith("## "):
            inside = line[3:].strip() == title
            continue
        if inside:
            out.append(line)
    return out


def links(text: str) -> list[str]:
    """Return every link target outside code blocks and inline code."""
    targets: list[str] = []
    for line in prose_lines(text):
        targets += LINK.findall(INLINE_CODE.sub("", line))
    return targets


def local_target(page: Path, target: str) -> tuple[Path | None, str]:
    """Split a link into the local file it names (None for an external link) and its anchor."""
    if re.match(r"^[a-z][a-z0-9+.-]*:", target):
        return None, ""
    path_part, _, anchor = target.partition("#")
    if not path_part:
        return page, anchor
    return (page.parent / path_part).resolve(), anchor


def action_names(section_name: str) -> set[str]:
    """Return the input or output names that action.yml declares under a top-level key."""
    names: set[str] = set()
    inside = False
    for line in text_of(ROOT / "action.yml").split("\n"):
        if re.match(r"^\S", line):
            inside = line.startswith(f"{section_name}:")
            continue
        match = re.match(r"^  ([A-Za-z0-9_-]+):", line)
        if inside and match:
            names.add(match.group(1))
    return names


def table_names(lines: list[str]) -> set[str]:
    """Return the backticked names in the first column of a Markdown table."""
    names: set[str] = set()
    for line in lines:
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if line.lstrip().startswith("|") and cells:
            match = BACKTICKED_NAME.match(cells[0])
            if match:
                names.add(match.group(1))
    return names


CONTENT_PAGES = [page for page in pages() if not is_redirect(page)]


@pytest.mark.parametrize("page", CONTENT_PAGES, ids=rel)
def test_page_opens_with_purpose_then_contents(page: Path) -> None:
    found = headings(text_of(page))
    assert found and found[0][0] == 1, f"{rel(page)} must open with a `# Title`"
    assert chapters(text_of(page))[:2] == ["Purpose", "Contents"], f"{rel(page)}: `## Purpose`, then `## Contents`"


@pytest.mark.parametrize("page", CONTENT_PAGES, ids=rel)
def test_contents_lists_every_other_chapter(page: Path) -> None:
    text = text_of(page)
    items = [line for line in section(text, "Contents") if line.strip()]
    listed = [match.group(1) for match in map(CONTENTS_ITEM.match, items) if match]
    assert len(listed) == len(items), f"{rel(page)}: Contents holds only `- [title](#chapter)` lines"
    expected = [slug(title) for title in chapters(text)[2:]]
    assert listed == expected, f"{rel(page)}: Contents must list {expected}"


@pytest.mark.parametrize("page", pages(), ids=rel)
def test_relative_links_and_anchors_resolve(page: Path) -> None:
    for target in links(text_of(page)):
        path, anchor = local_target(page, target)
        if path is None:
            continue
        assert path.exists(), f"{rel(page)}: link `{target}` names a missing file"
        if anchor and path.suffix == ".md":
            assert anchor in anchors(text_of(path)), f"{rel(page)}: link `{target}` names a missing anchor"


def test_readme_reaches_every_page() -> None:
    reached = {ROOT / "README.md"}
    queue = deque(reached)
    while queue:
        page = queue.popleft()
        for target in links(text_of(page)):
            path, _ = local_target(page, target)
            if path is not None and path.suffix == ".md" and path.exists() and path not in reached:
                reached.add(path)
                queue.append(path)
    missing = [rel(page) for page in CONTENT_PAGES if page.resolve() not in reached]
    assert not missing, f"no link path from README.md reaches {missing}"


def test_no_page_links_a_redirect() -> None:
    redirects = {page.resolve() for page in pages() if is_redirect(page)}
    for page in CONTENT_PAGES:
        for target in links(text_of(page)):
            path, _ = local_target(page, target)
            assert path not in redirects, f"{rel(page)}: link `{target}` names a redirect stub; link its new page"


def test_action_reference_defines_every_input_and_output() -> None:
    text = text_of(ROOT / "docs" / "action.md")
    assert table_names(section(text, "Inputs")) == action_names("inputs")
    assert table_names(section(text, "Outputs")) == action_names("outputs")


def test_readme_lists_every_input_and_output() -> None:
    items = [line[2:] for line in section(text_of(ROOT / "README.md"), "Inputs and outputs") if line.startswith("- ")]
    listed = {match.group(1) for match in map(BACKTICKED_NAME.match, items) if match}
    assert listed == action_names("inputs") | action_names("outputs")
