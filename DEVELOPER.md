# Generate Release Notes: developer guide

## Purpose

This page is how to change this repository: setup, the quality gates, the integration tests, a local run, how the
action builds its venv, what CI runs, how a release is versioned and cut, and the page rules.

Read before: [README](README.md) · Next: [Contributing](CONTRIBUTING.md)

## Contents

- [Setup](#setup)
- [Gates](#gates)
- [Integration tests](#integration-tests)
- [Run locally](#run-locally)
- [Action venv](#action-venv)
- [CI](#ci)
- [Versioning](#versioning)
- [Release](#release)
- [Writing documentation](#writing-documentation)

## Setup

1. Use Python 3.11 or later: `python3 --version`. Python 3.14 is recommended for local work.
2. Create and activate a virtual environment: `python3 -m venv .venv`, then `source .venv/bin/activate`.
3. Run `make install`: `pip install -r requirements-dev.txt`, which pulls in `requirements.txt`.

| File | What it holds | Who installs it |
|---|---|---|
| `requirements.txt` | runtime only: the packages `main.py` and `release_notes_generator/` import | `action.yml`, into its venv, on every run |
| `requirements-dev.txt` | `-r requirements.txt`, the gate and test tools | `make install` and `test.yml` |

- The supported floor is 3.11; `action.yml` rejects older interpreters.
- Ruff (`target-version`) and mypy (`python_version`) target 3.11, which catches some version-specific syntax on 3.14.
  - They do not prove runtime compatibility with every standard-library API: CI also runs the tests on 3.11.
- Dependabot keeps both files up to date.

## Gates

`make qa` runs `coverage`, `format-check`, `lint`, `types` and `audit`. Run it before opening a pull request; CI runs
`make all`, which is `make install`, then `make qa`.

| Target | Runs | Gate |
|---|---|---|
| `make format` | `ruff check --fix .`, then `ruff format .`, rewriting files | line length 120 |
| `make format-check` | `ruff format --check .` | clean |
| `make lint` | `ruff check .`: lint, import sorting, security `S` and complexity `C90` rules | clean |
| `make types` | `mypy .`; `tests/` is excluded | clean |
| `make test` | `pytest -v tests/unit tests/docs` | pass |
| `make test-integration` | `pytest -v tests/integration/ --ignore=tests/integration/live` | pass |
| `make coverage` | `make test` with coverage; `tests/` is not measured | at least 80 % (`COV_MIN`) |
| `make coverage-html` | `make coverage` plus an HTML report in `htmlcov/` | at least 80 % |
| `make audit` | `pip-audit -r requirements-dev.txt`; needs network access | no known vulnerability |

- Ruff and mypy read their settings from `pyproject.toml`; `make help` lists every target.
- `make test` and `make coverage` also run the page checks in `tests/docs/` ([Writing documentation](#writing-documentation)).

## Integration tests

The integration suite runs the full pipeline from `main.run()` to the final Markdown.

- **Offline tests** (`tests/integration/`) replace the GitHub API layer with mocks; CI runs them on every PR.
  - Each test calls `main.run()` with `INPUT_*` variables; `DataMiner.mine_data()` returns a hand-crafted `MinedData`.
  - `FilterByRelease`, `DefaultRecordFactory`, `ReleaseNotesBuilder`, `CustomChapters` and `ServiceChapters` run as
    real code.
- **Live tests** (`tests/integration/live/`) call the real GitHub API against this repository, with `GITHUB_TOKEN`.
  - They check network-dependent behavior, such as `BulkSubIssueCollector`; CI skips them on fork PRs.

| Component | Location | Role |
|---|---|---|
| Fixture factories | `conftest.py` | `make_issue`, `make_pr`, `make_commit`, `make_repo`, `make_release`: typed mocks with minimal attributes |
| `build_mined_data()` | `helpers.py` | assembles a `MinedData` from fixture objects for the pipeline |
| `capture_run()` | `helpers.py` | sets the variables, calls `main.run()`, and parses the action's output back to a string |
| Golden snapshot | `fixtures/test_full_pipeline_snapshot.md` | the byte-for-byte expected output of `T-INT-01` |

```shell
make test-integration                                                                     # offline, no token
WRITE_SNAPSHOTS=1 pytest tests/integration/test_snapshot.py::test_full_pipeline_snapshot  # rewrite the snapshot
pytest tests/integration/live/ -v                                                         # live, needs GITHUB_TOKEN
```

Rewrite the golden snapshot only after an intended output change, and review its diff.

## Run locally

Run `main.py` against a real repository, with a token that can read it:

```shell
export INPUT_TAG_NAME="v0.2.0"
export INPUT_CHAPTERS='[
{ title: Breaking Changes 💥, label: breaking-change },
{ title: New Features 🎉, label: enhancement },
{ title: Bugfixes 🛠, label: bug }
]'
export INPUT_WARNINGS="true"
export INPUT_PUBLISHED_AT="true"
export INPUT_SKIP_RELEASE_NOTES_LABELS="ignore-in-release"
export INPUT_PRINT_EMPTY_CHAPTERS="true"
export INPUT_VERBOSE="true"
export INPUT_GITHUB_REPOSITORY="<owner>/<repo-name>"
export INPUT_GITHUB_TOKEN="$GITHUB_TOKEN"
python3 main.py
```

- Each input reaches `main.py` as `INPUT_<NAME>`, upper case with `_` for `-`, as `action.yml` maps it.
- Python puts `main.py`'s folder on the path, so no `PYTHONPATH` is needed.
- Without `GITHUB_OUTPUT`, the outputs land in `default_output.txt`.
- `run_locally.sh` in the repository root is ignored by git: keep a script like the one above there.

## Action venv

`action.yml` runs the generator in a venv of its own, built from the caller's Python. What the caller provides:
[Prerequisites](docs/action.md#prerequisites).

- `PIP_TARGET`, `PIP_PREFIX`, `PIP_USER`, `PIP_ROOT`, `PIP_PYTHON` and `PYTHONPATH` are unset before the install.
  - Why: pip reads them as configuration, so a caller exporting one could empty or shadow the venv.
- The step takes `python3`, else `python`, from `PATH`, and fails with one `::error::` line below 3.11.
- The venv is `$RUNNER_TEMP/generate-release-notes-venv`, reused only when the interpreter now on `PATH` built it.
  - The interpreter is compared as `sys.base_prefix` plus version; otherwise the venv is rebuilt.
  - Why: a venv in the caller's workspace would change the caller's checkout.
- After the install, one import of the requirements and `release_notes_generator` through the venv's interpreter
  proves the packages landed there.
- `main.py` runs on the venv's interpreter with `-E`, so a caller's `PYTHONPATH` cannot shadow the venv.
  - Every input reaches it through the run step's `env:`; nothing is written to `$GITHUB_ENV` or `$GITHUB_PATH`.
- `tests/unit/test_action_yml.py` checks these rules against `action.yml`.
- `Action Smoke Test` runs the action through `uses: ./` and asserts the venv under `$RUNNER_TEMP`, no `.venv` in the
  workspace and no `PYTHONPATH` left behind.

## CI

| Workflow | Runs on | Does |
|---|---|---|
| `test.yml` | every pull request | `Python Quality Gates` (`make all`) and `Offline Integration Tests` on Python 3.11 and 3.14; `Live Integration Tests` on 3.14 and `Action Smoke Test` through `uses: ./`, both skipped on fork PRs; then `QA Gate` over them all |
| `check-pr-requirements.yml` | every pull request but Dependabot's | `PR Requirements`: the rules of [CONTRIBUTING.md](CONTRIBUTING.md) |
| `check_pr_release_notes.yml` | pull requests to `master` | `check-release-notes`: release notes present and no `TBD` placeholder |
| `link-check.yml` | pushes to `master`, pull requests | lychee over the changed Markdown files: links and anchors |
| `release_draft.yml` | manual, from `master` | the tag, the release notes and a draft release ([Release](#release)) |
| `update_v1_tag.yml` | a published release | moves the `v1` tag to the release's commit |
| `dependabot.yml` | Dependabot's pull requests | approval and auto-merge |
| `aquasec-night-scan.yml` | nightly, manual | an Aqua security scan through the organization's reusable workflow and secrets |

- `QA Gate` needs every other `test.yml` job and fails when one fails or is cancelled; a skipped job passes.
  - Why: it always reports, so the ruleset names one test check, and a new job joins it through `needs`.
- The `master` ruleset requires `QA Gate`, `PR Requirements` and `check-release-notes`.
  - Dependabot's skip of `PR Requirements` reports success, so its pull requests still merge.
- `Live Integration Tests` also runs `main.py` against this repository at `v0.2.0` and checks the chapter headers.
- Every `uses:` is pinned to a full commit SHA, with the version in a trailing comment.
- The PR rules live in `CONTRIBUTING.md`, `.github/pull_request_template.md` and the two PR workflows: change them
  together.

## Versioning

- Releases follow Semantic Versioning: `vMAJOR.MINOR.PATCH`; the latest published release is `v1.3.3`.
- Callers pin a release tag, such as `@v1.4.0`, its commit SHA, or the `v1` tag, which follows the latest `v1.x`.
- A breaking change to an input, an output or the rendered notes is a major release; the release notes give its
  migration.
- Every `uses:` of this action on a page names the same release, `v1.4.0`, the release `master` prepares.
- Nothing in `pyproject.toml` holds the version: the tag is the version.

## Release

1. Merge every change of the release into `master` through a pull request, after `make qa`.
2. Actions → **Draft Release** → **Run workflow** on `master`, with `tag-name` `vX.Y.Z` and `from-tag-name` the
   previous tag → `.github/workflows/release_draft.yml`
   - From the CLI: `gh workflow run release_draft.yml --ref master -f tag-name=vX.Y.Z -f from-tag-name=vX.Y.W`.
3. The workflow checks that the tag is well formed and a valid increment, tags the head of `master` and pushes the
   tag, collects the release notes, then creates a draft release.
4. Review and edit the draft, then click **Publish release**.
5. Publishing runs `update_v1_tag.yml`, which moves the `v1` tag to the release's commit →
   `.github/workflows/update_v1_tag.yml`
   - Why: callers that pin `@v1` get the new release without changing their workflow.

- The workflow fails unless it runs from `master` → `.github/workflows/release_draft.yml::Run only from master`
  - Why: callers pin the tag, so it must name a reviewed commit.
- The tag is pushed when the workflow runs, not when the draft is published.
  - Why: deleting a draft leaves its tag; a wrong release is followed by the next patch, never by a moved tag.
- Each merged pull request gives the bullets under its `## Release Notes` heading, one line each: a bullet wrapped
  over two lines is cut after the first.
- An issue or pull request labelled `no RN`, `duplicate`, `invalid` or `wontfix` gives nothing.
- The chapters follow the labels the issue forms set; `operative`, `spike` and `pointer` work is hidden.

## Writing documentation

These rules hold for every page: `README.md`, `CONTRIBUTING.md`, `DEVELOPER.md` and every page under `docs/`. This
section is their only copy; they follow the
[living-doc page rules](https://github.com/AbsaOSS/living-doc/blob/master/CONTRIBUTING.md#writing-documentation).

### Pages

| Page | Holds |
|---|---|
| `README.md` | the entry: what the action does, an overview, one usage step, the inputs and outputs at a glance, where next |
| `docs/action.md` | the action reference: prerequisites, every input and output, the errors; the only page that defines an input or output |
| `docs/<topic>.md` | one topic in depth, such as a specification or a feature guide |
| `CONTRIBUTING.md` | issues, branches and pull requests |
| `DEVELOPER.md` | setup, gates, local run, CI, versioning, release and these rules |

- One fact, one page: a fact is defined on one page; other pages name it and link.
- A moved page keeps a redirect stub at its old path: its `# Title`, a blank line and one
  ``Moved to [`<path>`](<link>).`` line. No page links a stub.

### Every page

1. `# Title`.
2. `## Purpose`: one to three sentences on what the page is for; then `Read before:` and `Next:` links where the page
   sits on a reading path. `README.md`'s Purpose says what the action does instead.
3. `## Contents`: one `- [title](#chapter)` line for each other `##` chapter, and nothing else.
4. Only the parts the page needs.

### Parts

| Part | Form |
|---|---|
| Fact or decision list | one line per item |
| Option list | every option with a one-line meaning; complete |
| Why | one indented `Why:` line under a rule, at most 20 words |
| Example | at most 20 lines |
| Prose | only in Purpose and one-line list lead-ins; a block is at most four lines |
| Language | sentences of at most 20 words; active voice; one term per idea |

- Nothing planned is described as available.
- The limits are targets: exceed one only with a reason, in an `<!-- over limit: <reason> -->` comment next to it.

### Checks

| Check | Where |
|---|---|
| Purpose, then Contents listing every other chapter; relative links and anchors resolve; `README.md` reaches every page; no page links a stub; `docs/action.md` and `README.md` list exactly the inputs and outputs of `action.yml` | `tests/docs/test_page_structure.py`, in `make test` and `make coverage` |
| external links and their anchors resolve | `.github/workflows/link-check.yml` |

To add a page: put it under `docs/`, give it Purpose and Contents, and link it from `README.md` § Where next.
