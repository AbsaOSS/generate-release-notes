# How to Contribute?

## Purpose

This page is how to contribute: reporting a bug, proposing a feature, and naming and describing branches and pull
requests, with the checks that enforce each rule.

Read before: [README](README.md) · Next: [Developer guide](DEVELOPER.md)

## Contents

- [Identifying and Reporting Bugs](#identifying-and-reporting-bugs)
- [Proposing New Features](#proposing-new-features)
- [Contributing to Development](#contributing-to-development)
- [Branch Naming](#branch-naming)
- [PR Naming](#pr-naming)
- [PR Description](#pr-description)
- [Target Branches](#target-branches)
- [Review](#review)
- [Community and Communication](#community-and-communication)

## Identifying and Reporting Bugs

- Search the [GitHub Issues](https://github.com/AbsaOSS/generate-release-notes/issues) first: the bug may be reported already.
- Otherwise open an issue with the **Bug Report** form; the form sets the label.

## Proposing New Features

- Search the [GitHub Issues](https://github.com/AbsaOSS/generate-release-notes/issues) first: the feature may be requested already.
- Otherwise open an issue with the **Feature Request** form; the form sets the label.
- Give a concrete example under **What Must Work**: the input, and what must come out or happen.

## Contributing to Development

1. Pick an issue no one else works on, or file one first.
2. Fork the repository, or create a branch if you can push to it ([Branch Naming](#branch-naming)).
3. Write the code with its tests, and update the pages the change makes wrong.
4. Run `make qa` ([Gates](DEVELOPER.md#gates)); CI runs the same gates.
5. Open a pull request ([PR Naming](#pr-naming), [PR Description](#pr-description), [Target Branches](#target-branches)).

## Branch Naming

A branch starts with an allowed prefix, then the issue number, then a short kebab-case scope:
`<prefix>/<issue>-<scope>`.

| Prefix | Use |
|---|---|
| `feature/` | new functionality and enhancements |
| `fix/` | bug fixes |
| `docs/` | documentation only |
| `chore/` | maintenance, CI, dependency bumps, refactoring without a behavior change |

Examples:
- `feature/128-add-hierarchy-support`
- `fix/567-handle-empty-input`
- `docs/203-improve-contribution-guide`
- `chore/91-update-ci-python-version`

Rename a branch before you push it:

```shell
git branch -m <prefix>/<issue>-<new-scope>
```

The `PR Requirements` check rejects a branch without an issue number. A Dependabot pull request skips it.

## PR Naming

A PR title carries the issue number, in one of two forms: `#123: Title` or `123 - Title`.

Examples:
- `#567: Handle empty input`
- `203 - Improve contribution guide`

The `PR Requirements` check rejects any other title.

## PR Description

The PR body has these sections, as the [PR template](.github/pull_request_template.md) gives them:

- **Overview**: what changed and why.
- **Release Notes**: one bullet per user-facing change, each on one line.
- **Related**: the issue with a closing keyword, such as `Closes #123` or `Fixes #123`.

`PR Requirements` checks the sections and the closing keyword. `check-release-notes` fails while a release-notes
bullet still starts with the template's `TBD`. The label `no RN` skips the release notes, for a change users never
see.

## Target Branches

A PR targets `main`, `master`, `support/*` or `release/*`. The `PR Requirements` check rejects any other target.

## Review

- A GitHub Copilot review comes first; the owner reviews after it.
- The owner checks each acceptance criterion against the code or page that delivers it, not against a test's name.
- The `master` ruleset makes the checks of this page, and the gates, required for a merge.

## Community and Communication

Ask in the [GitHub Discussions](https://github.com/AbsaOSS/generate-release-notes/discussions) if you have a question or need
help.

Thanks! Your contributions help the AbsaOSS community grow.
