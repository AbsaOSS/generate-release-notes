# Motivation

## Purpose

This page is why the action exists and why it works as it does: the problems it addresses, its design principles,
and the reasons behind chapters, service chapters, duplicity, hierarchy and the AI fallback.

Read before: [README](../README.md) · Next: [Action reference](action.md)

## Contents

- [Problems Addressed](#problems-addressed)
- [Design Principles](#design-principles)
- [Input Groups](#input-groups)
- [Why Chapters?](#why-chapters)
- [Why Service Chapters?](#why-service-chapters)
- [Why Duplicity Policy?](#why-duplicity-policy)
- [Why Hierarchy?](#why-hierarchy)
- [Why AI Fallback (Optional)?](#why-ai-fallback-optional)
- [Lifecycle Summary](#lifecycle-summary)

## Problems Addressed

Release documentation often drifts: missing PR summaries, unlabeled issues, or copy-paste errors right before a
release. This action enforces **repeatable, label-driven, metadata-rich** release notes with little friction for
contributors.

- Manual release note curation is slow and error-prone.
- Inconsistent formatting across releases reduces readability.
- Orphaned work (issues without PRs, PRs without notes) goes unnoticed.
- Large epics or feature umbrellas are hard to summarize without hierarchy.
- AI (CodeRabbit) summaries are useful, but only as a fallback: the author's intent stays primary.

## Design Principles

| Principle | Explanation |
|---|---|
| Determinism | Same inputs produce the same release notes; no hidden heuristics. |
| Explicit Configuration | Chapters defined in YAML; no magic label groupings. |
| Fail Safe | If explicit notes are missing, optionally fall back to CodeRabbit; never silently fabricate content. In compare mode, both tags must exist before the compare API is called: the action exits with a clear error rather than confusing 404 responses. |
| Transparency | Service Chapters surface hygiene issues instead of hiding them. |
| Extensibility | Row formats, hierarchy, and duplicity policy are pluggable via inputs. |
| Minimal Boilerplate | Only a tag and basic chapters are required for first adoption. |

## Input Groups

The inputs fall into these groups; each is defined in the [action reference](action.md#inputs).

- **Scope**: the release window, from the tags and the timestamps.
- **Extraction**: where the notes come from, a manual section or the CodeRabbit summary.
- **Filtering**: which work stays out, by skip label.
- **Quality**: Service Chapters and the handling of duplicates.
- **Formatting**: chapters, row templates and empty headings.
- **Structure**: issue hierarchy rollups.
- **Diagnostics**: verbose logging.

The action's one Markdown block, with its chapters, Service Chapters and Full Changelog link, is the `release-notes`
output ([Outputs](action.md#outputs)).

## Why Chapters?

Labels are already a ubiquitous classification mechanism. Mapping labels to chapter titles gives a **controllable
taxonomy**, such as marketing-friendly headings, while the developer workflow stays the same. Repeating a `title` with
different `label` values aggregates several labels under one heading, such as `bug` + `error` → "Bugfixes 🛠".

## Why Service Chapters?

Instead of silently skipping incomplete metadata, the action exposes structural gaps, such as unlabeled issues or
merged PRs with open issues, so teams can tighten their process over time.

## Why Duplicity Policy?

Some teams prefer a single canonical appearance per item; others want it in every matching chapter, such as
"Breaking Changes" and "New Features". The `duplicity-scope` input lets teams choose without forking logic.

## Why Hierarchy?

Complex efforts (epics) fragment across several issues and PRs. Hierarchical rendering bundles context and
contributors while each item is still tracked on its own.

## Why AI Fallback (Optional)?

AI summaries can fill gaps, but only when authors forget to supply release notes. The action never overrides
explicit human-authored content.

## Lifecycle Summary

1. Resolve the previous release and the time window.
2. Fetch issues, PRs and commits.
3. Extract release notes: the manual section, else the AI fallback if enabled.
4. Populate the custom chapters (label → title mapping).
5. Add the Service Chapters (if `warnings: true`).
6. Emit the final Markdown.
