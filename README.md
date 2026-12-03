# Release Notes Scrapper Action

[![Version](https://img.shields.io/github/v/release/AbsaOSS/generate-release-notes)](https://github.com/AbsaOSS/generate-release-notes/releases)
[![GitHub Marketplace](https://img.shields.io/badge/Marketplace-Release%20Notes%20Scrapper-blue)](https://github.com/marketplace/actions/release-notes-scrapper)
[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](https://opensource.org/licenses/Apache-2.0)

## Purpose

A GitHub Action that generates structured release notes for a release tag from the repository's issues, pull
requests and commits. It groups the changes into chapters by label, and its output goes straight into a draft
release.

## Contents

- [Overview](#overview)
- [Usage](#usage)
- [Inputs and outputs](#inputs-and-outputs)
- [Where next](#where-next)
- [Developer Guide](#developer-guide)
- [Contributing](#contributing)
- [License](#license)
- [Contact](#contact)

## Overview

- Reads the bullets under a `Release Notes:` section in each issue and its linked PRs → [Release Notes Extraction](docs/features/release_notes_extraction.md)
- Falls back to a CodeRabbit summary when a PR has no notes, if enabled → [CodeRabbit Integration](docs/features/coderabbit_integration.md)
- Groups the records into chapters by label, such as "Bugfixes 🛠" or "New Features 🎉" → [Custom Chapters](docs/features/custom_chapters.md)
- Shows parent issues with their sub-issues → [Issue Hierarchy Support](docs/features/issue_hierarchy_support.md)
- Surfaces gaps, such as issues without PRs or PRs without notes → [Service Chapters](docs/features/service_chapters.md)
- Selects the release window by tags, by commit graph or by dates → [Tag Range Selection](docs/features/tag_range.md), [Compare Mode](docs/features/compare_mode.md), [Date Selection](docs/features/date_selection.md)
- Formats every row from a template → [Custom Row Formats](docs/features/custom_row_formats.md)
- Never fabricates content: the same inputs give the same notes → [Motivation](docs/motivation.md)

## Usage

One step after `actions/setup-python` ([Prerequisites](docs/action.md#prerequisites)):

```yaml
- uses: actions/setup-python@v7
  with:
    python-version: '3.11'

- name: Generate Release Notes
  id: release_notes_scrapper
  uses: AbsaOSS/generate-release-notes@v1.4.0
  env:
    GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
  with:
    tag-name: "v1.2.0"
    chapters: |
      - {"title": "Breaking Changes 💥", "label": "breaking-change"}          # legacy single-label form
      - {"title": "New Features 🎉", "labels": "feature, enhancement"}        # multi-label form (comma separated)
      - {"title": "Bugfixes 🛠", "labels": ["bug", "error"]}                  # multi-label form (YAML list)
```

The step fetches the closed issues and PRs since the previous release, sorts them into chapters, and writes the
`release-notes` output:

```markdown
### New Features 🎉
- #23 _Feature title_ author is @root assigned to @neo developed by @morpheus in #24
  - Added support for multi-factor authentication.

### Bugfixes 🛠
- PR: #25 _Copy not allowed_ author is @dependabot[bot] assigned to @smith developed by @smith
  - File copy operation has been implemented.

#### Full Changelog
https://github.com/org/repo/compare/v1.1.0...v1.2.0
```

A complete manual-release workflow: [examples/release_draft.yml](examples/release_draft.yml).

## Inputs and outputs

Every input at a glance; required flags, defaults and formats are in the [action reference](docs/action.md#inputs).

- `tag-name` (required): the release tag to generate notes for
- `from-tag-name`: the previous release tag; empty means the latest final release
- `chapters`: the chapters, each a title with its labels
- `super-chapters`: headings that group the chapters by label
- `hierarchy`: show parent issues with their sub-issues
- `published-at`: start the window at the previous release's publish time
- `skip-release-notes-labels`: labels that exclude an issue or PR
- `warnings`: generate the Service Chapters
- `hidden-service-chapters`: Service Chapters to hide
- `service-chapter-order`: the order of the Service Chapters
- `service-chapter-exclude`: labels that keep a record out of a Service Chapter
- `print-empty-chapters`: print a chapter heading with no records
- `duplicity-scope`: where a record may appear twice
- `duplicity-icon`: the icon of a duplicate row
- `open-hierarchy-sub-issue-icon`: the icon of an open sub-issue under a closed parent
- `verbose`: debug logging
- `release-notes-title`: the regex that finds the notes section in a body
- `coderabbit-support-active`: use the CodeRabbit summary when notes are missing
- `coderabbit-release-notes-title`: the regex that finds the CodeRabbit summary
- `coderabbit-summary-ignore-groups`: CodeRabbit groups to drop
- `row-format-hierarchy-issue`: the row template of a parent issue
- `row-format-issue`: the row template of an issue
- `row-format-pr`: the row template of a PR
- `row-format-link-pr`: prefix `PR:` to a PR listed without an issue
- `release-notes` (output): the generated Markdown
- `prerelease` (output): `true` when `tag-name` has a pre-release suffix

## Where next

| I want to… | Read |
|---|---|
| set every input, read a pre-release tag, check what went wrong | [Action reference](docs/action.md) |
| know why the action works as it does | [Motivation](docs/motivation.md) |
| control where release notes come from | [Release Notes Extraction](docs/features/release_notes_extraction.md), [CodeRabbit Integration](docs/features/coderabbit_integration.md) |
| keep work out of the notes | [Skip Labels](docs/features/skip_labels.md) |
| see gaps and duplicates | [Service Chapters](docs/features/service_chapters.md), [Duplicity Handling](docs/features/duplicity_handling.md) |
| choose the release window | [Tag Range Selection](docs/features/tag_range.md), [Compare Mode](docs/features/compare_mode.md), [Date Selection](docs/features/date_selection.md) |
| shape the chapters and rows | [Custom Chapters](docs/features/custom_chapters.md), [Custom Row Formats](docs/features/custom_row_formats.md), [Issue Hierarchy Support](docs/features/issue_hierarchy_support.md) |
| debug a run | [Verbose Mode](docs/features/verbose_mode.md) |
| copy a workflow, see an output | [release workflow](examples/release_draft.yml), [output with hierarchy](examples/output_example_with_hierarchy.md), [output without hierarchy](examples/output_example_no_hierarchy.md) |
| set up the repository, run the gates, cut a release | [Developer guide](DEVELOPER.md) |
| contribute a change | [Contributing](CONTRIBUTING.md) |

## Developer Guide

Setup, the gates, the integration tests, a local run, the action's venv, CI, versioning, the release and the page
rules: [DEVELOPER.md](DEVELOPER.md).

## Contributing

Contributions are welcome. Bug reports, feature requests, and branch and pull request rules:
[CONTRIBUTING.md](CONTRIBUTING.md).

## License

Licensed under the Apache License 2.0; see [LICENSE](LICENSE).

## Contact

Maintained by [ABSA Group Limited](https://github.com/AbsaOSS). Open a
[GitHub Issue](https://github.com/AbsaOSS/generate-release-notes/issues) for a bug or a feature request, or ask in
[GitHub Discussions](https://github.com/AbsaOSS/generate-release-notes/discussions). Thanks to every contributor and
team who helped evolve this action.
