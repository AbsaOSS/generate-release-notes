# Feature: Duplicity Handling

## Purpose
Control whether the same record (issue / PR / hierarchy issue / commit) can appear in multiple chapters and visually mark duplicates. Prevents clutter while still allowing intentional multi-label visibility.

## How It Works
- Input `duplicity-scope` defines where duplicates are allowed: `none`, `custom`, `service`, `both` (case-insensitive).
- When a record matches multiple user-defined chapters and scope permits (`custom` or `both`), it can appear more than once.
- When scope does not permit custom duplicates (`none` or `service`), the record is placed only into the **first** matching visible custom chapter in rendered order (explicit `order` first, then YAML order).
- Hidden custom chapters never count as an occurrence: they still track the record but do not block it from a visible chapter.
- [Super chapters](./custom_chapters.md#super-chapters) are a separate grouping layer and are not limited by `duplicity-scope`: a record placed in one regular chapter is still shown under every super chapter its labels match.
- Service Chapters obey the same rule: duplicates allowed only if scope includes `service` or `both`.
- The first visible occurrence of a record is rendered without an icon. The second and every later occurrence is a duplicate and is prefixed by the single-character icon from `duplicity-icon` (default: 🔔).
- Occurrences are counted in the rendered order: custom chapters first, then Service Chapters (see `service-chapter-order`). Hidden custom and hidden service chapters are not counted.
- Repeating a regular chapter under several super chapters (or Uncategorized) does not count as another occurrence: a record keeps the same icon state in every copy of that chapter.
- If duplicates are disallowed for a given group, additional occurrences are skipped silently (no placeholder or warning). With `verbose: true`, each skipped custom chapter occurrence is logged at DEBUG level.

### Choosing `duplicity-scope`
| Value | Custom Chapters Duplicates | Service Chapters Duplicates | Icon Applied (if >1 appearance) | Typical Use Case |
|-------|----------------------------|------------------------------|---------------------------------|------------------|
| `none` | No (first matching chapter only) | No | Never (only single appearance) | Strict single-source classification |
| `custom` | Yes | No | Yes (in custom) | Emphasize multi-label themes; keep diagnostics lean |
| `service` | No (first matching chapter only) | Yes | Yes (in service) | Observe all diagnostic contexts; keep user chapters clean |
| `both` | Yes | Yes | Yes | Maximum visibility across all chapter types |

## Configuration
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
    tag-name: "v3.0.0"
    chapters: |
      - {"title": "Features", "label": "feature"}
      - {"title": "Quality", "label": "quality"}
    duplicity-scope: "both"   # none|custom|service|both
    duplicity-icon: "🔔"       # must be exactly one character
```

## Example Result
```markdown
### Features
#410 _Improve cache layer_ developed by @alice in #415

### Quality
🔔 #410 _Improve cache layer_ developed by @alice in #415
```
(The icon marks the second occurrence. The first one, in the chapter rendered earlier, has no icon.)

## Related Features
- [Service Chapters](./service_chapters.md) – also affected by duplicity scope.
- [Custom Row Formats](./custom_row_formats.md) – icon is prefixed before formatted line.
- [Skip Labels](./skip_labels.md) – skipped records never produce duplicates.
- [Release Notes Extraction](./release_notes_extraction.md) – determines which records have change increments.

← [Back to Feature Tutorials](../../README.md#feature-tutorials)
