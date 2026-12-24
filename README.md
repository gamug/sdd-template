# SDD Template

A reusable starting point for repositories built with **Specification-Driven Development (SDD)**.

This repository is designed to be forked. It provides a constitution template, a configuration builder, a discovery skill, and the SDD artifacts that keep requirements, design, implementation, and verification aligned. It is not a finished application. The project configuration is built from scratch during initialization from the keys the constitution template requires.

## Repository philosophy

The template is based on these principles:

- **The constitution is the governing contract.** It defines the architectural, operational, quality, AI/data, and Git guarantees for a project.
- **Specifications precede implementation.** Requirements belong in the specification before code relies on them. Plans describe architecture, risks, verification, rollout, and rollback. Tasks make the work executable and traceable.
- **The hierarchy is strict:** `FR > WI > Task`. Every Work Item belongs to a functional requirement, and every task belongs to exactly one Work Item.
- **Skills and SDD objects guide the work.** The repository uses the skill files and task register as its operating procedure; ad-hoc planning prompts are not a substitute for them.
- **Decisions are explicit and reviewable.** Missing or ambiguous information is asked as a question to the user, never guessed.
- **Reproducibility beats convenience.** Use the configured package manager and lockfile, keep one canonical configuration per tool, and run the same quality gates locally and in CI.
- **The task is the unit of delivery.** One task is one branch and one pull request, which gets at least two commented review rounds and merges only on green checks with no blockers left.
- **Tests are proven, not assumed.** Each new test is seen failing first, reviewers break the code on purpose to check that a test notices, and results are reported only for runs that include the last change.
- **Finished work is closed in the same change.** The pull request that finishes a Work Item moves it to the changelog, and CI fails when `.sdd/TASKS.md`, `.sdd/PLAN.md`, and `.sdd/CHANGELOG.md` disagree.
- **Small choices belong to the agent, all others to the user.** The constitution lists both kinds, every choice the documents do not state is reported, and only the user's own message counts as an answer or an approval.
- **Permissions are narrow.** An approval covers exactly what the user named, every upload is approved separately, and an outside service receives only the data its ADR lists.
- **Generated data is reproducible.** External inputs are pinned, raw third-party files stay out of Git, and a rerun on the same inputs gives the same bytes.
- **Long processes can stop and resume.** Anything that can take more than one minute shows its progress, continues where it stopped, and never leaves a half-written file.
- **CI stays under 5 minutes.** When a run takes longer, the agent reports it with options and the developer chooses.
- **Screens are designed before they are coded.** A project with an interface gets HTML pages that the user approves first. CI checks the pages and the recorded approvals by reading files only; review confirms that an approval is real and that the code follows the pages.
- **Agent tiers are optional.** A project can have cheaper models do routine work and the strongest one decide. It has been used in one real project, where it worked well; the savings have not been measured.
- **Forks specialize the template rather than weakening it.** Project choices must be reflected consistently in the configuration, rendered constitution, SDD artifacts, automation, and contributor documentation.

## What this repository contains

```text
.
├── skills/
│   └── sdd-init/                   # The whole template: one skill
│       ├── SKILL.md                # Discovery (phases 1-6) and initialization (WI-002..006)
│       ├── memory/                 # Immutable template inputs
│       │   ├── constitution.md     # Constitution template
│       │   ├── SPEC.md             # Initial specification template
│       │   ├── PLAN.md             # Initial FR/WI plan
│       │   ├── TASKS.md            # Initial task register
│       │   └── CHANGELOG.md        # Changelog entry shape
│       ├── references/             # One guide per discovery phase, and the design guide (07)
│       ├── templates/              # product-template.md, per-phase fragments, adr-log-template.md (adr.md), design/ (docs/design/)
│       ├── examples/               # Approved sample discovery package
│       └── scripts/                # validate_discovery.py, validate_config.py, validate_sdd.py, requirements.txt
├── tests/                          # Regression tests for the validators
├── .github/workflows/validators.yml  # Validates the sample, runs the tests (actions pinned to SHAs)
├── .github/dependabot.yml          # Proposes updates to the pinned actions and PyYAML
├── .github/CODEOWNERS              # Code owner of the template repository
├── .gitattributes                  # Git checks out Markdown files with LF on every platform
├── .editorconfig                   # Editors save Markdown as UTF-8 with LF, and do not wrap lines
├── docs/                           # Created by WI-001 (docs/PRODUCT.md)
├── adr.md                          # Created by WI-001: the live ADR record, seeded from docs/PRODUCT.md § 5
├── LICENSE                         # MIT license of the template and the skill
└── README.md
```

The constitution template uses `{{key}}` placeholders for scalar values, `{{#each key}}` blocks for collections, `{{#if key}}` blocks for optional content, and `{{!-- --}}` comments. `validate_config.py render` implements this subset and fails when a required value is missing. Keys used only inside an `{{#if}}` block that is off need no value or source; an empty optional key still needs its `Configuration Decisions` row. A key tested by `{{#if}}` and never used inside that block is a switch and accepts exactly `true` or `false`; one used inside the block takes any value, or empty to leave the block out. Using it both inside and outside its block is a template error. The switch rule applies to root keys only: `{{#if this.field}}` is always a presence test (empty or `false` turns it off; any other text, including `no`, turns it on).

The files under [`skills/sdd-init/memory/`](./skills/sdd-init/memory/) are immutable template inputs. After discovery, root `config.yaml` becomes the authoritative normalized configuration. WI-003 creates the canonical project artifacts under `.sdd/`.

## Initial SDD workflow

The initial project setup is already modeled as one functional requirement and six Work Items:

```text
FR-001 — Discover and initialize the project
├── WI-001 — Run the discovery skill and create docs/PRODUCT.md
├── WI-002 — Create root config.yaml
├── WI-003 — Create .sdd/constitution.md and synchronize SDD objects
├── WI-004 — Create folders and non-programmatic dependencies
├── WI-005 — Set up the system environment
└── WI-006 — Automate environment reproduction
```

The complete definitions and dependencies are in [`skills/sdd-init/memory/PLAN.md`](./skills/sdd-init/memory/PLAN.md), and the executable task register is in [`skills/sdd-init/memory/TASKS.md`](./skills/sdd-init/memory/TASKS.md). Complete the tasks in dependency order.

### Running the tooling

`validate_config.py` needs the PyYAML version pinned in `skills/sdd-init/scripts/requirements.txt`. Run it from the repository root as:

```bash
uv run --with-requirements skills/sdd-init/scripts/requirements.txt python skills/sdd-init/scripts/validate_config.py <mode>
```

Everywhere else in this repository, `validate_config.py <mode>` (for example `validate_config.py check`) stands for this command. `validate_discovery.py` needs only the standard library and runs with plain `python`.

### WI-001: discover the use case

Discovery always runs first. Run [`skills/sdd-init/SKILL.md`](./skills/sdd-init/SKILL.md) through all six phases. The skill guides the user through:

- use-case definition and stakeholders;
- requirements and user stories;
- technology-stack evaluation;
- architecture decision records;
- development-environment, governance, and workflow decisions; and
- risks, validation, and roadmap.

The output is `docs/PRODUCT.md`, built from the skill's [`product-template.md`](./skills/sdd-init/templates/product-template.md) with three-digit IDs (`UC-001`, `FR-002`, …), and the root `adr.md`, seeded in Phase 4 from the ADRs in `docs/PRODUCT.md` section 5 with the skill's [`adr-log-template.md`](./skills/sdd-init/templates/adr-log-template.md). The skill must ask focused questions and must not invent missing product, technical, or operational decisions. Open decisions are marked `UNRESOLVED:` and must all be resolved with the user, who then approves the document in its `## Approval` section. The approval records who, when it was first approved, when it was last approved, and a hash of the approved content:

```bash
python skills/sdd-init/scripts/validate_discovery.py --hash docs/PRODUCT.md
python skills/sdd-init/scripts/validate_discovery.py docs/PRODUCT.md
```

`validate_config.py` refuses to run until this passes. It does not check `adr.md`; accepting the seeded ADRs is a manual step before WI-002, described in Phase 6 step 5 of the skill. Editing `docs/PRODUCT.md` after approval, outside the Approval and Configuration Decisions sections, invalidates the approval until the user approves again. A re-approval updates `Approved on` and the hash but keeps `First approved on`, so configuration decisions recorded since the first approval stay valid.

### WI-002: create the configuration

Every placeholder in the constitution template is a decision the project must make. The skill's [Initialization Workflow](./skills/sdd-init/SKILL.md#wi-002-create-the-configuration) walks through `validate_config.py scaffold` and `check`: it builds root `config.yaml` and the `Configuration Decisions` table in `docs/PRODUCT.md`, recording the source of every value (`PRODUCT.md § <section>` or `user, YYYY-MM-DD`). Values PRODUCT.md only implies are proposed and confirmed with the user, never written silently. Keys inside an `{{#if}}` block that is off need no value or source; an empty optional key still needs its row. A switch (marked `true or false` by `scaffold`) accepts exactly `true` or `false`; a presence test (marked `(optional)`) takes any value or stays empty.

### WI-003: render the constitution and create the SDD objects

`validate_config.py render` writes `.sdd/constitution.md` (never edit it by hand; `render --verify` fails when it is out of date). The remaining objects, `.sdd/SPEC.md`, `.sdd/PLAN.md`, `.sdd/TASKS.md` and `.sdd/CHANGELOG.md`, are created from `docs/PRODUCT.md`. Details are in the skill's [Initialization Workflow](./skills/sdd-init/SKILL.md#wi-003-render-the-constitution-and-create-the-sdd-objects).

### WI-004 through WI-006: prepare and reproduce the environment

Create the approved folders and non-programmatic dependencies in WI-004. Set up the approved devcontainer, Docker, host-only, or no-container environment in WI-005. In WI-006, create `scripts/init.sh` or the approved equivalent so the environment can be reproduced from a clean checkout, and configure the fork's pre-commit hook and CI with the project's quality gates, copy `validate_sdd.py` to `scripts/`, and run its `tracking` and `design` modes in CI on pull requests and on pushes to the integration branch; a CI job that runs it sets up Python 3.10 or later if it does not already have it (see [Ongoing development workflow](#ongoing-development-workflow)).

## Getting started after forking

This repository is an agent-guided initialization framework. A fork is not initialized by manually following a checklist alone; a coding agent must read the SDD artifacts, execute the tasks, update the artifacts, and ask for human decisions when the workflow reaches an unresolved input.

### Prerequisites

Before starting the agent, prepare:

1. A fork of this repository with a clean Git working tree and permission to create branches and commits.
2. A coding-agent framework installed and authenticated. Supported examples include:
   - **GitHub Copilot**, using the Copilot SDK agent workflow;
   - **Claude Code**;
   - **OpenAI Codex**; or
   - another framework that can read and edit repository files, run shell commands, and report results.
3. The agent's workspace set to the root of the fork, with access to the repository's terminal and Git history.
4. Any framework-specific configuration required to allow file edits, command execution, and human approval for consequential actions.
5. Access to the user who will answer discovery questions. The agent must not invent answers when the project has not yet defined its use case.
6. Python 3.10 or later and [`uv`](https://docs.astral.sh/uv/) on the host. The initialization tooling (`validate_discovery.py` and `validate_config.py`, which needs the PyYAML version pinned in `skills/sdd-init/scripts/requirements.txt`, installed by `uv run --with-requirements`) runs in WI-001 to WI-003, before the project's own environment exists. The fork's CI also needs Python 3.10 or later, for `validate_sdd.py`.

Do not create `config.yaml` or application source code manually before the agent starts. The initial tasks define when those files are created. Apart from the initialization tooling above, the project's runtime, package manager, container tooling, and other prerequisites are discovered and configured by WI-001 through WI-006.

### Start the initialization agent

Launch the coding agent from the fork root and instruct it to execute the initial SDD plan. Use the equivalent action command or task instruction for the selected framework:

```text
Use the sdd-init skill (skills/sdd-init/SKILL.md) to initialize this project.
```

The text above is an execution instruction, not a brainstorming prompt. The skill, [`skills/sdd-init/memory/PLAN.md`](./skills/sdd-init/memory/PLAN.md), and [`skills/sdd-init/memory/TASKS.md`](./skills/sdd-init/memory/TASKS.md) contain the workflow the agent must follow.

### Agent initialization responsibilities

The agent must:

1. Execute WI-001 and use [`skills/sdd-init/SKILL.md`](./skills/sdd-init/SKILL.md) to create `docs/PRODUCT.md` and the root `adr.md`, and to accept the seeded ADRs once the user approves `docs/PRODUCT.md`.
2. Execute WI-002 to build root `config.yaml` with [`validate_config.py`](./skills/sdd-init/scripts/validate_config.py), recording the source of every value (`docs/PRODUCT.md` or an explicit user decision).
3. Execute WI-003 to render `.sdd/constitution.md` with `validate_config.py render` and create `.sdd/SPEC.md`, `.sdd/PLAN.md`, `.sdd/TASKS.md`, and `.sdd/CHANGELOG.md`.
4. Execute WI-004 through WI-006 to create the approved project structure, configure the environment, and automate its reproduction.
5. Validate each result, preserve task traceability, and leave a clear handoff when user input or external access blocks progress.

The user remains the decision authority. The agent may recommend options and perform approved changes, but it must not silently select the project's purpose, scope, stack, architecture, environment, or constitutional values.

### Upgrading a v1 fork to v2

v2.0.0 adds required configuration keys, so `validate_config.py check` and `render` fail until the user answers them, and it gives `.sdd/` a stricter shape for finished work. Merge or close the open pull requests of the fork first, then do all the steps in one pull request, from the project root. A fork that still has `ADR.md` follows the [next section](#upgrading-a-fork-created-before-the-rename) first. A fork that has no `.sdd/` yet takes the new skill (step 2), adds the new keys and gates if it already has `config.yaml` (step 3 and the first change of step 4), and continues its initialization.

1. Add a Work Item for the upgrade to `.sdd/PLAN.md` and `.sdd/TASKS.md`, with one task, the parent `FR-001`, and the acceptance criteria `AC-FR001-03, AC-FR001-06`. Its commits cite these IDs.
2. Take the new skill. The second command overwrites any edit of yours in that folder:

   ```bash
   git fetch https://github.com/gamug/sdd-template refs/tags/v2.0.1
   git checkout FETCH_HEAD -- skills/sdd-init
   ```

   If the fork still has the template's own tests, remove them and the CI step that runs them, because the v1 copies fail with the new skill: `git rm --ignore-unmatch tests/fixtures.py tests/test_markdown_format.py tests/test_validate_config.py tests/test_validate_discovery.py`.
3. Ask the user for every new key, as "WI-002: create the configuration" in [`SKILL.md`](./skills/sdd-init/SKILL.md#wi-002-create-the-configuration) describes. Add each one by hand to `config.yaml` and to the `Configuration Decisions` table of `docs/PRODUCT.md`, with source `user, YYYY-MM-DD`. Never run `scaffold --force`: it overwrites `config.yaml`.

   | Key | Answer |
   | :--- | :--- |
   | `review.min_rounds` | The minimum number of review rounds for each pull request: 2 or more |
   | `code_git.commit_trailer` | The line that ends every commit message, or empty; the row is needed in both cases |
   | `code_git.pr_trailer` | The same for pull request descriptions |
   | `long_running.progress_library` | A library name, `own code`, or `none` when no process takes more than one minute. An existing long process must meet the new rules in the next pull request that changes it |
   | `agents.enabled` | `true` or `false`, after showing "The agent tiers question" of `SKILL.md`; `true` also needs the three `agents.tiers` keys |
   | `ui.has_interface` | `true` or `false`, as "The interface keys" of `SKILL.md` describes; `true` also needs `ui.kinds` |

4. Change these existing values and their rows, also with source `user, YYYY-MM-DD`:
   - `quality.ci_gate_order`: add `python scripts/validate_sdd.py tracking` and `python scripts/validate_sdd.py design`.
   - `governance.version` and `governance.last_amended`: the upgrade is a MAJOR amendment, because it redefines guarantees (for example, a pull request comment no longer approves an ADR). Set `governance.version` to the next MAJOR version after the fork's own (for example, `1.4.2` becomes `2.0.0`) and `governance.last_amended` to the date of the amendment, as `YYYY-MM-DD`. Add a `Proposed` ADR for it to `adr.md`, and continue only when the user has accepted it.
   - `project_structure.tests`, only if it allows recorded third-party data as fixtures: the constitution now forbids that.
5. Run `validate_config.py check`, then `render`. If `check` rejects a `User interface` line in `docs/PRODUCT.md`, correct the line and ask the user to approve the document again; otherwise it needs no new approval.
6. Bring the `.sdd/` files to the new shape, which the files of the same name in `skills/sdd-init/memory/` show:
   - `.sdd/CHANGELOG.md`: one entry with all six fields for every finished Work Item. Take the values from the Git history, never from memory. A product Work Item that had no pull request gets the `https://` link of its commit in `PRs`.
   - `.sdd/TASKS.md`: remove the sections of finished Work Items, add the `**Completed Work Items:**` line, and replace the paragraph that starts with "Every Work Item and task carries a checkbox" with the one in `skills/sdd-init/memory/TASKS.md`, without its sentence that starts with "This register is immutable"; "there" in the rest of it means `.sdd/TASKS.md`.
   - `.sdd/PLAN.md`: add a `**Status:**` line to every Work Item: `pending`, `in progress`, or `done`.
7. Copy `skills/sdd-init/scripts/validate_sdd.py` to `scripts/validate_sdd.py`, and run its `tracking` and `design` modes in CI, on pull requests and on pushes to the integration branch, with Python 3.10 or later.
8. Only when `ui.has_interface` is `true`:
   - In `.sdd/SPEC.md`, give every product requirement its own heading (such as `### FR-002 — Title`) and, under it, `**Interface:** yes` or `**Interface:** no`.
   - In `.sdd/PLAN.md`, give every open product Work Item an `**Interface work:**` line: `earlier` when it is in progress, otherwise `design`, `code`, or `none`. Finished ones need no line.
   - Add a design Work Item, in the shape of the "Interface design Work Item" sections of `memory/PLAN.md` and `memory/TASKS.md`, for the `yes` requirements that get new or changed screens, and name it in `Depends on` of every `code` Work Item. Leave it out when no screen will change.
9. Close the upgrade Work Item as step 6 describes; its `PRs` may be `none`. Then `validate_config.py render --verify`, `python scripts/validate_sdd.py tracking`, and `python scripts/validate_sdd.py design` must pass. Read every `[SKIP]` line of `design` and confirm that it is right.

### Upgrading a fork created before the rename

A fork initialized before the lowercase `adr` rename may still have `ADR.md`. Merge or close any open pull request that edits `ADR.md` first, or do the rename in a pull request of its own, because a rename conflicts with those edits.

1. Bring in the upstream template's changes first (for example `git fetch https://github.com/gamug/sdd-template refs/tags/v1.0.0`, then `git merge FETCH_HEAD`; v2 comes later, with the section above), because the fork's own `skills/` files are the older versions. Before renaming, list what points at the old name with `git grep -l "ADR.md"`. Do not edit `.sdd/constitution.md` by hand: take the updated `skills/sdd-init/memory/constitution.md` from the upstream template, then run `validate_config.py render` and `render --verify` so the rendered file is regenerated. Update the references in `.sdd/SPEC.md`, `.sdd/PLAN.md`, `.sdd/TASKS.md`, and every other file the grep lists, such as `docs/PRODUCT.md`, `config.yaml`, and your templates. A change of file name alone does not normally need a constitution amendment; follow your own Governance section if it says otherwise.
2. Rename the file in two steps, because Windows and macOS treat `ADR.md` and `adr.md` as the same file: `git mv ADR.md adr.tmp && git mv adr.tmp adr.md`.
3. `adr-001` style IDs are matched case-insensitively, so existing `ADR-001` headings still validate. The validator now reports them as `adr-001`, so update any test of your own that asserts the old uppercase messages, such as `Duplicate ID definition(s): ADR-001`.

Until the rename is done, on a case-sensitive filesystem the docs and agents refer to a different file than the one you have.

## Ongoing development workflow

After initialization, every product change follows this cycle:

1. Update the relevant functional requirement in `.sdd/SPEC.md`.
2. Add or update a Work Item in `.sdd/PLAN.md`, including dependencies, acceptance criteria, architecture, risks, and verification.
3. Decompose the Work Item into traceable tasks in `.sdd/TASKS.md`.
4. Execute tasks in dependency order, using applicable skills.
5. Run the configured tests, linting, type checks, security scans, and other validation commands.
6. Update affected SDD and architecture artifacts. A change to `config.yaml` also updates its `Configuration Decisions` row and is followed by `validate_config.py render`; a change to the approved content of `docs/PRODUCT.md` needs the user's re-approval.
7. Check each completed task's box in `.sdd/TASKS.md`. The change that finishes a Work Item's last task also closes the Work Item: move its section to `.sdd/CHANGELOG.md` in the shape shown there, add its ID to the `Completed Work Items` line, and set its `Status` in `.sdd/PLAN.md` to `done`.

An architecture change (for example a new runtime version, framework, library, storage engine, API contract, or schema) also needs an ADR in `adr.md`, which the user accepts before the change is implemented; the constitution's "Architecture decisions" section has the rule. `docs/PRODUCT.md` section 5 stays a frozen discovery snapshot.

Bring in only tagged releases of the template. When a fork takes an update that changes `skills/sdd-init/memory/constitution.md`, it must also re-run `validate_config.py render`, because `render --verify` fails while `.sdd/constitution.md` is out of date.

The validators, the template tests and the sample check prepare the repository; the pre-commit hook and CI that WI-006 configures run the project's own quality gates, not the skill's; the one exception is the copy of `validate_sdd.py` that CI runs.

Every production code commit must use Conventional Commits and include the traceability suffix required by the constitution:

```text
type(scope): imperative summary [FR-001][WI-002][TASK-005]
```

## Working agreement for contributors and coding agents

Before changing a fork:

- Read the rendered constitution and current `.sdd/SPEC.md`.
- Inspect `.sdd/PLAN.md` and `.sdd/TASKS.md` before creating work.
- Check branch freshness and worktree state.
- Match existing placement, naming, bootstrap, and configuration patterns.
- Prefer the smallest complete change and avoid unrelated refactors.
- Obtain approval before expanding scope covered by the constitution.
- Update documentation and architecture records (`adr.md`) when implementation changes their documented state.
- Never weaken a check, fabricate repository state, commit secrets, or hide a failure to make a change pass.
- Write Markdown with one paragraph or list item per line; do not hard-wrap at a column. This is a template-maintenance rule: `tests/test_markdown_format.py` enforces it in CI for the tracked `.md` files, and a fork that keeps `tests/` inherits it. The constitution does not impose it on projects.
- Write ADR in uppercase in Markdown prose and headings; keep `adr` lowercase in filenames (`adr.md`), IDs (`adr-001`), and code identifiers. `tests/test_markdown_format.py` flags a lowercase `adr` in the tracked `.md` prose; the validator messages are covered by the assertions in `tests/test_validate_discovery.py`.
- Keep Markdown files in UTF-8 with LF line endings. `.gitattributes` makes Git check them out with LF on every platform, `.editorconfig` makes editors save them that way, and `tests/test_markdown_format.py` fails on a tracked `.md` file that is not valid UTF-8.

Commits that maintain this template itself (validators, skill, docs, tests) use plain Conventional Commits, `type(scope): summary`, without the `[FR][WI][TASK]` suffix. That suffix traces a fork's FR-001 initialization and product work, and template maintenance is not part of it.

## Commands and environment

The rendered constitution's configured package manager is the only supported way to run dependency, test, lint, formatting, type-checking, and operational commands. The concrete commands belong to the fork's `config.yaml`.

Keep real environment files out of Git:

- commit placeholder values only in environment examples;
- never commit secrets; and
- reproduce setup through the approved initialization script or equivalent.

## Testing the template tooling

The tests live outside the skill: the skill ships only what a project needs to start, while `tests/` and `.github/workflows/validators.yml` maintain this template. A fork that replaces this README also removes these tests, because some of them read it.

The validators carry a stdlib `unittest` regression suite under `tests/`. It also includes `test_markdown_format.py`, which fails on hard-wrapped Markdown. `.github/workflows/validators.yml` runs the suite on Python 3.10 and the latest Python for every pull request:

```bash
uv run --no-project --with-requirements skills/sdd-init/scripts/requirements.txt python -m unittest discover -s tests
```

## Versions

Releases are tagged `vMAJOR.MINOR.PATCH`; the notes for each are on the [Releases page](https://github.com/gamug/sdd-template/releases). A MAJOR release can need changes in existing forks: see [Upgrading a v1 fork to v2](#upgrading-a-v1-fork-to-v2).

## License and ownership

This template and the `sdd-init` skill are released under the [MIT License](./LICENSE). Copyright (c) 2026 Gabriel Jaime Múnera González. Contributions are accepted under the same license.

[@gamug](https://github.com/gamug) owns and maintains this template repository and is its code owner in [`.github/CODEOWNERS`](./.github/CODEOWNERS), which requests that review automatically on pull requests; it does not by itself block a merge.

To contribute, fork the repository, make the change on a branch in your fork, and open a pull request against `master`. Follow the [working agreement](#working-agreement-for-contributors-and-coding-agents), and make sure the CI checks pass. Issues are welcome for questions, bugs, and suggestions. There is no separate security channel: open an issue and leave exploit details out.

A fork keeps `LICENSE` and adds its own copyright line to it, and replaces `.github/CODEOWNERS` with its own owners. This section describes the template; a fork replaces it with its own.

Optional: a fork's own README may credit this template, for example "Built from [SDD Template](https://github.com/gamug/sdd-template) by Gabriel Jaime Múnera González". The MIT License only requires keeping the copyright notice; a citation is appreciated but not required.
