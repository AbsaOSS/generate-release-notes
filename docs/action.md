# Action reference

## Purpose

This page is the action's full reference: what the runner needs, the tags it takes, how it builds chapters, every
input and output, and what to check when the notes look wrong.

Read before: [README](../README.md) · Next: [Developer guide](../DEVELOPER.md)

## Contents

- [Prerequisites](#prerequisites)
- [Pre-release tags](#pre-release-tags)
- [Which inputs to set](#which-inputs-to-set)
- [Chapters](#chapters)
- [Row placeholders](#row-placeholders)
- [Linking and skipping](#linking-and-skipping)
- [Inputs](#inputs)
- [Outputs](#outputs)
- [Errors](#errors)

## Prerequisites

- Python 3.11 or later is on `PATH` as `python3`, or as `python` when there is no `python3`; the caller prepares it
  - Below 3.11, or with no Python, the step fails with one `::error::` line before it installs anything.
- The step's environment has `GITHUB_TOKEN`: a token that can read issues, pull requests and releases
  - `secrets.GITHUB_TOKEN` is enough; a later step that drafts the release needs `contents: write`.
- The action brings its own venv: it installs `requirements.txt` into `$RUNNER_TEMP/generate-release-notes-venv` and
  runs there
  - It never changes the caller's interpreter, `PATH` or environment, and writes nothing to `$GITHUB_ENV` or
    `$GITHUB_PATH`.
  - How it builds, checks and reuses the venv: [Action venv](../DEVELOPER.md#action-venv).
- The runner reaches a package index: each run installs the pinned requirements with `pip`
- It runs on Linux runners: the venv's POSIX `bin/` layout is assumed
- `tag-name` exists as a git tag; in compare mode, `from-tag-name` exists too
  - The action checks each tag through the API before the compare call, and exits with a tag-specific error if one is
    missing ([Compare Mode](features/compare_mode.md)).

Put `actions/setup-python` before the step:

```yaml
- uses: actions/setup-python@v7
  with:
    python-version: '3.11'
```

## Pre-release tags

`tag-name` and `from-tag-name` accept a tag with a pre-release suffix. The action keeps the suffix as given in every
tag name it uses, such as the Full Changelog link.

| Form | Examples |
|---|---|
| SemVer | `v0.9.0-RC1`, `v1.0.0-alpha.1` |
| PEP 440 | `v0.9.0rc1`, `v0.9.0a1`, `v0.9.0b2` |

- The `prerelease` output is `true` when `tag-name` has a pre-release suffix, `false` otherwise.
  - Pass it to the step that drafts the release, as [examples/release_draft.yml](../examples/release_draft.yml) does.
- Without `from-tag-name`, the notes start at the newest published release that isn't a pre-release.
  - So the notes of a final release after candidates cover everything since the previous final release.
  - This relies on the release's GitHub **pre-release flag**, not on the tag name: a candidate published without the
    flag can become the start.
- A hotfix suffix such as `v1.0.0-HF1` counts as a pre-release, as SemVer has it.
- [AbsaOSS/version-tag-check](https://github.com/AbsaOSS/version-tag-check), used in the example workflow, accepts
  `vX.Y.Z-RCn` from v1.0.0 on, but not the PEP 440 form `vX.Y.ZrcN`.

## Which inputs to set

| Goal | Inputs |
|---|---|
| Basic release notes | `tag-name`, `chapters` |
| Restrict time window manually | add `from-tag-name` |
| Prefer published timestamp | `published-at: true` |
| Hide all service chapters | `warnings: false` |
| Hide specific service chapters | `hidden-service-chapters: "Direct Commits ⚠️, Others - No Topic ⚠️"` |
| Reorder service chapters | `service-chapter-order: "Others - No Topic ⚠️, Direct commits ⚠️"` |
| Tight output (no empty headings) | `print-empty-chapters: false` |
| Enforce no duplicates | `duplicity-scope: none` |
| Enable hierarchy rollups | `hierarchy: true` |
| Track in-progress hierarchy work | `hierarchy: true` and a `catch-open-hierarchy: true` chapter |
| Use AI fallback | `coderabbit-support-active: true` |

## Chapters

### Chapters Configuration

Provide chapters as a YAML multi-line string. Each entry defines a `title` and either `label` (legacy) or `labels`.

- `hidden: true` excludes the chapter from output while its records are still processed.
- `catch-open-hierarchy: true` makes a Conditional Custom Chapter that captures open hierarchy parents before label
  routing.

```yaml
with:
  chapters: |
    - {"title": "Breaking Changes 💥", "label": "breaking-change"}          # legacy single-label form
    - {"title": "Internal Notes 📝", "labels": "internal", "hidden": true}  # hidden chapter
    - {"title": "Silent Live 🤫", "catch-open-hierarchy": true}              # Conditional Custom Chapter
```

- Chapter headings are unique by title; label sets aggregate across repeated titles (logical OR).
- Whitespace is trimmed; duplicates are removed, keeping first-seen order.
- More examples and the FAQ: [Custom Chapters](features/custom_chapters.md).

### Custom Chapters Behavior

- A record (issue, PR or hierarchy issue) is eligible for a user-defined chapter if it:
  - is not skipped (no skip label), and
  - contains a change increment, and
  - has at least one label in the chapter's label set.
- Direct commits are excluded: they have no labels.
- `label` vs `labels`: if both exist, `labels` is used and a warning is logged once.
- Multi-label tokens may be separated by commas.
- Empty or invalid label definitions skip the chapter with a warning; generation does not abort.
- A record may appear in several chapters, whatever `duplicity-scope` says; duplicates inside a chapter are dropped.
- Chapters render in the order of each unique title's first appearance.
- With verbose mode on, normalized label sets are logged at DEBUG level.
- **Hidden chapters** (`hidden: true`) are processed normally, records assigned and tracked, but:
  - they are excluded from the final output;
  - they do not count toward duplicity detection (no 🔔 icon contribution);
  - they are omitted whatever `print-empty-chapters` says.

### Conditional Custom Chapters (`catch-open-hierarchy`)

A chapter with `catch-open-hierarchy: true` intercepts **open** `HierarchyIssueRecord` parents before any label-based
routing, into a dedicated section such as "Silent Live". A parent that closes falls back to label-based routing.

- Requires `hierarchy: true`. Without it, the key is accepted, has no effect, and a warning is logged.
- At most **one** chapter may set `catch-open-hierarchy: true`; extras are ignored with a warning.
- **Optional label filter**: `labels` next to `catch-open-hierarchy` restricts interception to matching labels.
  - Open hierarchy parents without those labels fall through to normal routing.
- It combines with `hidden: true` to track in-progress hierarchy work silently.
- With `hierarchy: true`, the generator fetches parent and sub-issues the first issues query missed.
  - `DataMiner.mine_missing_sub_issues` runs after `FilterByRelease` and before the record factory.
  - The fetched issues are merged into the `MinedData`, so sub-issues from other repositories still render.

```yaml
chapters: |
  - title: "New Features 🎉"
    labels: "feature, epic"
  - title: "Silent Live 🤫"
    catch-open-hierarchy: true      # capture all open hierarchy parents
    labels: "feature, epic"         # optional: only open parents carrying these labels
  - title: "Bugfixes 🛠️"
    labels: "bug"
```

## Row placeholders

| Context | Placeholders |
|---|---|
| Issue | `{type}`, `{number}`, `{title}`, `{author}`, `{assignees}`, `{developers}`, `{pull-requests}` |
| PR | `{number}`, `{title}`, `{author}`, `{assignees}`, `{developers}` |
| Hierarchy Issue | `{type}`, `{number}`, `{title}`, `{author}`, `{assignees}`, `{developers}`, `{progress}` |

- Placeholders are case-insensitive; unknown placeholders are removed silently.
- `{progress}` renders the direct sub-issue count as `X/Y done` ([Issue Hierarchy Support](features/issue_hierarchy_support.md)).
- How rows are built: [Custom Row Formats](features/custom_row_formats.md).

## Linking and skipping

### Issue ↔ PR Linking

Link detection fills the chapters and the Service Chapters:

- GitHub links a PR to an issue by a closing keyword, such as `Fixes #123` or `Closes org/repo#45`.
- The action also asks GitHub (GraphQL) for each PR's closing issue references.
- A PR with no linked issue and missing metadata can appear in a Service Chapter, such as *Merged PRs without Issue
  and User Defined Labels ⚠️*.

### Skip Logic

An issue or PR with at least one label of `skip-release-notes-labels` is excluded from:

- Release Notes Extraction (manual section parsing);
- the CodeRabbit fallback;
- Custom (user-defined) Chapters;
- Service Chapters.

### Duplicates

`duplicity-scope` and `duplicity-icon` control duplicates ([Duplicity Handling](features/duplicity_handling.md)).

## Inputs

| Input | Required | Default | Meaning |
|---|---|---|---|
| `tag-name` | yes | | Target release tag; it must exist. `vMAJOR.MINOR[.PATCH]` with an optional pre-release suffix kept as given: SemVer (`v1.2.3-RC1`) or PEP 440 (`v1.2.3rc1`) ([Pre-release tags](#pre-release-tags)). |
| `from-tag-name` | no | empty | Explicit previous release tag, same format as `tag-name`; empty means the semantic latest published release that isn't flagged as a pre-release. |
| `chapters` | no | empty | YAML multi-line list of chapter entries: `title` and `label` or `labels`; optional `hidden` and `catch-open-hierarchy` ([Chapters](#chapters)). |
| `super-chapters` | no | empty | YAML multi-line list of super-chapter entries (`title` and `label`/`labels`) that group regular chapters under higher-level headings ([Super Chapters](features/custom_chapters.md#super-chapters)). |
| `hierarchy` | no | `false` | Enable Issue Hierarchy Support. |
| `published-at` | no | `false` | Use the previous release's `published_at` timestamp instead of `created_at`. |
| `skip-release-notes-labels` | no | `skip-release-notes` | Comma-separated labels that fully exclude issues and PRs ([Skip Logic](#skip-logic)). |
| `warnings` | no | `true` | Toggle Service Chapters generation. |
| `hidden-service-chapters` | no | empty | Comma or newline list of service chapter titles to hide; exact, case-sensitive match. Only with `warnings: true`. |
| `service-chapter-order` | no | empty | Comma or newline list of service chapter titles: listed titles render first, the rest follow in default order; exact, case-sensitive match. Only with `warnings: true`. |
| `service-chapter-exclude` | no | empty | YAML mapping of service chapter title to label-exclusion groups: labels in a group are AND, groups are OR; the key `"*"` applies to every service chapter. Only with `warnings: true`. |
| `print-empty-chapters` | no | `true` | Print chapter headings even when empty. |
| `duplicity-scope` | no | `both` | Where duplicates are allowed: `none`, `custom`, `service`, `both`; case-insensitive. |
| `duplicity-icon` | no | `🔔` | One-character icon prefixed on duplicate rows. |
| `open-hierarchy-sub-issue-icon` | no | `🟡` | Icon prepended to open children under a closed hierarchy parent. |
| `verbose` | no | `false` | Enable verbose (debug) logging. |
| `release-notes-title` | no | `[Rr]elease [Nn]otes:` | Regex for the section header of manual notes in a PR body; first match only. |
| `coderabbit-support-active` | no | `false` | Use the CodeRabbit summary when manual notes are absent. |
| `coderabbit-release-notes-title` | no | `Summary by CodeRabbit` | Regex for the CodeRabbit summary header. |
| `coderabbit-summary-ignore-groups` | no | empty | Comma or newline list of group names to discard from the CodeRabbit summary. |
| `row-format-hierarchy-issue` | no | `{type}: _{title}_ {number} {progress}` | Template for hierarchy (parent) issue rows ([Row placeholders](#row-placeholders)). |
| `row-format-issue` | no | `{type}: {number} _{title}_ developed by {developers} in {pull-requests}` | Template for issue rows. |
| `row-format-pr` | no | `{number} _{title}_ developed by {developers}` | Template for PR rows. |
| `row-format-link-pr` | no | `true` | Add a `PR:` prefix when a PR is listed without an issue. |

- CodeRabbit summaries must already be in the PR body, produced by your own CI or app setup.
  - The action only parses existing summaries; it neither configures nor calls CodeRabbit.

## Outputs

| Output | Meaning |
|---|---|
| `release-notes` | The final Markdown block: user-defined chapters, Service Chapters if enabled, and a Full Changelog link. |
| `prerelease` | `true` when `tag-name` has a pre-release suffix (such as `v1.2.3-RC1` or `v1.2.3rc1`), `false` otherwise; pass it to the step that drafts the release. |

## Errors

| Symptom | Likely cause | Read more |
|---|---|---|
| The step fails with `needs Python >= 3.11 on PATH` | no Python 3.11 or later before the step | [Prerequisites](#prerequisites) |
| The step fails on a missing tag in compare mode | `tag-name` or `from-tag-name` is not a git tag | [Compare Mode](features/compare_mode.md) |
| Issue or PR missing from a chapter | a skip label is applied | [Skip Labels](features/skip_labels.md) |
| Issue missing but its PR appears | no change increment for the issue (no merged PR linkage) | [Release Notes Extraction](features/release_notes_extraction.md) |
| Chapter heading is empty | no qualifying records, or duplicates suppressed | [Custom Chapters](features/custom_chapters.md#faq) |
| Expected duplicate not shown | `duplicity-scope` excludes that chapter category | [Duplicity Handling](features/duplicity_handling.md) |
| CodeRabbit section ignored | a manual release notes section is present, or support is off | [CodeRabbit Integration](features/coderabbit_integration.md) |

More questions and answers: the [Custom Chapters FAQ](features/custom_chapters.md#faq).
