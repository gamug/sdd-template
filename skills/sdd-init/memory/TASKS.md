# SDD Tasks

Task register for the hierarchy `FR-001 > WI > Task` defined in [`PLAN.md`](./PLAN.md). Every task has exactly one parent Work Item.

**Completed Work Items:** none

`$SKILL_DIR` is the directory containing the `sdd-init` skill's `SKILL.md` (see "Running the tooling" there); commands run from the project root.

Every Work Item and task carries a checkbox: `[ ]` is the template value and `[x]` means done. This register is immutable, so progress is not tracked before TASK-010, which carries it into `.sdd/TASKS.md`; progress is tracked there from then on. The change that finishes a Work Item's last task also closes the Work Item: it moves the section to `.sdd/CHANGELOG.md` in the shape shown there, adds the ID to the `Completed Work Items` line, and sets the `Status` in `.sdd/PLAN.md` to `done`. A Work Item whose tasks are all checked therefore never stays in `.sdd/TASKS.md`. Work Items and tasks added there carry the same boxes and fields and follow the same rule. Every task added to `.sdd/TASKS.md` for `FR-002` onward also carries: `- **Done when:** its pull request is merged after the review rounds the constitution requires, the last one with no blockers.`

When `.sdd/constitution.md` has an "Agent tiers" section, every task added for `FR-002` onward also carries the two lines below once its Work Item is designed; they are not filled in before the design. Without that section, leave both out. Tasks of a Work Item that had already started when the section was turned on do not carry them.

```text
- **Tier:** cheap, medium, or strong (`medium` when Trivial is yes); one-line reason
- **Trivial:** yes or no; one-line reason
```

## WI-001 — Run the discovery skill and create PRODUCT.md

- [ ] **Done** (checked only when every task below is checked)

### TASK-001 — Execute the discovery workflow

- [ ] **Done**
- **Work Item:** WI-001
- **Depends on:** none
- **Acceptance criteria:** AC-FR001-01
- **Action:** Run all six phases of `$SKILL_DIR/SKILL.md`, including the Governance & Workflow checklist, except that writing `docs/PRODUCT.md` and seeding `adr.md` are TASK-003, and approving PRODUCT.md and accepting the seeded ADRs are TASK-004. Nothing else in FR-001 may start before this task.

### TASK-002 — Collect discovery outputs

- [ ] **Done**
- **Work Item:** WI-001
- **Depends on:** TASK-001
- **Acceptance criteria:** AC-FR001-01
- **Action:** Assemble use cases, requirements, user stories, stack evaluation, ADRs (seeded into the root `adr.md` in TASK-003), environment and governance decisions, risks, and roadmap.

### TASK-003 — Write PRODUCT.md

- [ ] **Done**
- **Work Item:** WI-001
- **Depends on:** TASK-002
- **Acceptance criteria:** AC-FR001-01
- **Action:** Write `docs/PRODUCT.md` from `$SKILL_DIR/templates/product-template.md`, filling each numbered section from its phase fragment. Seed the root `adr.md` from the ADRs in section 5 as Phase 4 step 5 of `$SKILL_DIR/SKILL.md` describes, and keep it in sync while iterating. Use three-digit IDs, each defined once and every reference resolving; give each FR an EARS pattern that matches its statement and one MoSCoW priority; score risks as Impact × Probability. Mark every open decision with `UNRESOLVED:`, and run `python "$SKILL_DIR/scripts/validate_discovery.py" --draft docs/PRODUCT.md` until it passes. Draft mode lists the template placeholders still to replace; approval fails while any remain.

### TASK-004 — Resolve open decisions and record approval

- [ ] **Done**
- **Work Item:** WI-001
- **Depends on:** TASK-003
- **Acceptance criteria:** AC-FR001-01
- **Action:** Ask the user about every `UNRESOLVED:` item and update `docs/PRODUCT.md`, applying any change to a section 5 ADR to its `adr.md` block in the same step. Present the document for approval and record it in its `## Approval` section (`Approved by:`, `First approved on: YYYY-MM-DD`, `Approved on: YYYY-MM-DD`, and `Approved content:` with the hash printed by `validate_discovery.py --hash docs/PRODUCT.md` once the user has approved). Run the validator without `--draft`; it must pass. Any later edit outside the Approval and Configuration Decisions sections invalidates the approval until the user approves again. This is the entry gate of WI-002, enforced by `validate_config.py`. Then accept the seeded ADRs as Phase 6 step 5 of `$SKILL_DIR/SKILL.md` describes (reconcile with section 5, accept, re-read). `validate_config.py` does not check the ADR acceptance; it is a manual gate. This task is not done, and TASK-005 does not start, until every seeded ADR in `adr.md` is `Accepted` with `Approved by` and `Approved on` filled.

## WI-002 — Create config.yaml

- [ ] **Done** (checked only when every task below is checked)

### TASK-005 — Scaffold config.yaml and fill stated values

- [ ] **Done**
- **Work Item:** WI-002
- **Depends on:** TASK-004
- **Acceptance criteria:** AC-FR001-02
- **Action:** Run `validate_config.py scaffold`. It writes the `config.yaml` skeleton, with the PRODUCT.md section each key usually comes from, and appends the `Configuration Decisions` table to `docs/PRODUCT.md`. Fill only values that `docs/PRODUCT.md` states explicitly, and record each one in the table with source `PRODUCT.md § <section>`; `check` verifies that the section exists, has no subsections, and contains the value (every item, for lists and maps) as a whole token, so `3.1` is not evidence for "3.12.2". The Approval and Configuration Decisions sections are never evidence. Record lists and maps as compact JSON and escape `|` in values as `\|`.

### TASK-006 — Define domain sections

- [ ] **Done**
- **Work Item:** WI-002
- **Depends on:** TASK-005
- **Acceptance criteria:** AC-FR001-02
- **Action:** From the use cases, functional requirements, ADRs, and risks in `docs/PRODUCT.md`, propose the domain-specific constitution sections (for example models, services, storage, AI behavior, evaluation) as `domain_sections` entries with a `title` and `rules`. Confirm them with the user, write them to `config.yaml`, and record the `domain_sections` row as compact JSON with source `user, YYYY-MM-DD` (`check` rejects a `PRODUCT.md §` source here) so `check` detects any later change. An empty list is valid only when the user confirms the project needs none.

### TASK-007 — Ask the user for every remaining value

- [ ] **Done**
- **Work Item:** WI-002
- **Depends on:** TASK-006
- **Acceptance criteria:** AC-FR001-02
- **Action:** During initialization, this task is the only place configuration questions are asked. For every value `docs/PRODUCT.md` does not state, ask a context-rich question. A value the document only implies is proposed to the user and confirmed, never written silently. Record each answer in the table with source `user, YYYY-MM-DD`. Propose `.github/workflows/validators.yml` as `quality.ci_file`: the project's quality gates replace the template's maintenance steps in that workflow, so it stays the single CI file. Propose `python scripts/validate_sdd.py tracking` and `python scripts/validate_sdd.py design` as two of the gates in `quality.ci_gate_order`; TASK-015 installs them. If `docs/PRODUCT.md` does not state `long_running.progress_library`, ask which processes can take more than one minute and which library shows their progress. The answer is a library name, `own code` for no library, or `none` only when the user confirms that there is no such process. When the answer is a library that no `Accepted` ADR covers, add a `Proposed` ADR to `adr.md` and name both in the question, so one decision answers both. Ask about agent tiers as "The agent tiers question" in `$SKILL_DIR/SKILL.md` describes: show the tiers, the flow, the risks, that the design has been used in one real project, where it worked well, and that its savings have not been measured, before asking for `agents.enabled`, and ask for the three models only after `true`. Set the `ui` keys as "The interface keys" in `$SKILL_DIR/SKILL.md` describes.

### TASK-008 — Validate config.yaml

- [ ] **Done**
- **Work Item:** WI-002
- **Depends on:** TASK-007
- **Acceptance criteria:** AC-FR001-02
- **Action:** Run `validate_config.py check`. It fails on missing or empty keys, keys without a valid recorded source, and recorded values that differ from `config.yaml`. Return to TASK-007 for every reported key.

## WI-003 — Render constitution.md and synchronize SDD objects

- [ ] **Done** (checked only when every task below is checked)

### TASK-009 — Render constitution.md

- [ ] **Done**
- **Work Item:** WI-003
- **Depends on:** TASK-008
- **Acceptance criteria:** AC-FR001-03
- **Action:** Run `validate_config.py render` to create `.sdd/constitution.md` from root `config.yaml` and the immutable `$SKILL_DIR/memory/constitution.md`. Rendering re-runs `check` and fails on any missing value or leftover placeholder. Do not edit the rendered file by hand; re-run `render` after any `config.yaml` change.

### TASK-010 — Synchronize all SDD objects

- [ ] **Done**
- **Work Item:** WI-003
- **Depends on:** TASK-009
- **Acceptance criteria:** AC-FR001-03
- **Action:** Create or update `.sdd/SPEC.md`, `.sdd/PLAN.md`, `.sdd/TASKS.md`, and `.sdd/CHANGELOG.md` to match the approved `docs/PRODUCT.md` and preserve traceability. Keep `FR-001` and its Work Items as the initialization requirement and add the product requirements from `docs/PRODUCT.md`, which are numbered from `FR-002`. Carry this task register into `.sdd/TASKS.md` without WI-001, WI-002, and WI-003: this task completes the last of them, so record all three in `.sdd/CHANGELOG.md` with `PRs: none`, list them in the `Completed Work Items` line, and set their `Status` to `done` in `.sdd/PLAN.md`. WI-004 to WI-006 stay open. When `.sdd/constitution.md` has an "Interface design" section, write `**Interface:** yes` under the heading of every product requirement in `.sdd/SPEC.md` that a story's `Interface` line in `docs/PRODUCT.md` names, or that the user confirmed in TASK-007 when the document has no such lines, and `**Interface:** no` under every other one; then add the design Work Item to `.sdd/PLAN.md` and `.sdd/TASKS.md`, replacing the "Interface design Work Item" section of each template with the filled shape. Give every product Work Item in `.sdd/PLAN.md` its `**Interface work:**` line, and name the design Work Item in the `Depends on` line of each one whose value is `code`. Without that constitution section, leave out the lines and both template sections. Progress is tracked there from now on. Finish with `validate_config.py render --verify`, `python "$SKILL_DIR/scripts/validate_sdd.py" tracking`, and `python "$SKILL_DIR/scripts/validate_sdd.py" design`; all three must pass.

## WI-004 — Create folders and non-programmatic dependencies

- [ ] **Done** (checked only when every task below is checked)

### TASK-011 — Create the approved project structure

- [ ] **Done**
- **Work Item:** WI-004
- **Depends on:** TASK-010
- **Acceptance criteria:** AC-FR001-04
- **Action:** Create approved folders, configuration locations, documentation paths, environment templates, and other non-programmatic dependencies.

### TASK-012 — Verify non-programmatic dependencies

- [ ] **Done**
- **Work Item:** WI-004
- **Depends on:** TASK-011
- **Acceptance criteria:** AC-FR001-04
- **Action:** Check that the structure matches PRODUCT.md and constitution.md without adding application source code.

## WI-005 — Set up the system environment

- [ ] **Done** (checked only when every task below is checked)

### TASK-013 — Implement the selected environment setup

- [ ] **Done**
- **Work Item:** WI-005
- **Depends on:** TASK-012
- **Acceptance criteria:** AC-FR001-05
- **Action:** Configure the approved devcontainer, Docker, host-only, or explicitly no-container environment. If this task adds a long process, it also creates the shared progress helper the constitution describes; otherwise it creates none. Install the library named in `long_running.progress_library` with the other approved dependencies, once an `Accepted` ADR covers it, unless the value is `none` or `own code`.

### TASK-014 — Run baseline environment checks

- [ ] **Done**
- **Work Item:** WI-005
- **Depends on:** TASK-013
- **Acceptance criteria:** AC-FR001-05
- **Action:** Create the environment and run the documented baseline checks without committing secrets.

## WI-006 — Automate environment reproduction

- [ ] **Done** (checked only when every task below is checked)

### TASK-015 — Create initialization automation

- [ ] **Done**
- **Work Item:** WI-006
- **Depends on:** TASK-014
- **Acceptance criteria:** AC-FR001-06
- **Action:** Create `scripts/init.sh` or the approved equivalent to reproduce the environment from a clean checkout. Configure the project's pre-commit hook (the configured `quality.commit_hook`, which also enforces the commit convention) and its CI workflow with the project's own quality gates. Copy `$SKILL_DIR/scripts/validate_sdd.py` to `scripts/validate_sdd.py` unchanged and run `python scripts/validate_sdd.py tracking` and `python scripts/validate_sdd.py design` as CI steps, on pull requests and on pushes to the integration branch. Install both in every project: `design` checks nothing until `.sdd/constitution.md` has an "Interface design" section. It needs only Python 3.10 or later: a CI job that runs it sets up Python 3.10 or later if it does not already have it. The discovery and configuration validators serve initialization only; they are run during WI-001 to WI-003 and are not part of the project's hook or CI. If this task adds a long process, it also creates the shared progress helper the constitution describes; otherwise it creates none.

### TASK-016 — Verify reproducibility and document recovery

- [ ] **Done**
- **Work Item:** WI-006
- **Depends on:** TASK-015
- **Acceptance criteria:** AC-FR001-06
- **Action:** Re-run initialization, verify actionable failures, and document the recovery/reproduction procedure for contributors.

## Interface design Work Item

Used only when `.sdd/constitution.md` has an "Interface design" section. TASK-010 replaces this section in `.sdd/TASKS.md` with the Work Item below. The IDs are examples: use the next free ones, the Work Item ID and parent from `.sdd/PLAN.md`, and all of its acceptance criteria in every task.

```text
## WI-007 — Design the interface with the user

- [ ] **Done** (checked only when every task below is checked)

### TASK-017 — Collect the UX stories

- [ ] **Done**
- **Work Item:** WI-007
- **Depends on:** TASK-016
- **Acceptance criteria:** AC-FR002-01, AC-FR004-01
- **Action:** Set up `docs/design/` and write `ux-stories.md` as step 1 of `$SKILL_DIR/references/07-ux-ui-design.md` describes, never copying over an existing file.
- **Done when:** its pull request is merged after the review rounds the constitution requires, the last one with no blockers.

### TASK-018 — Hold the design session

- [ ] **Done**
- **Work Item:** WI-007
- **Depends on:** TASK-017
- **Acceptance criteria:** AC-FR002-01, AC-FR004-01
- **Action:** Ask the user about every item in step 2 of the guide, one decision at a time, and record each answer in `docs/design/decisions.md`. Draft pages made during the session may be part of this pull request, with `pending` rows.
- **Done when:** its pull request is merged after the review rounds the constitution requires, the last one with no blockers.

### TASK-019 — Build the pages

- [ ] **Done**
- **Work Item:** WI-007
- **Depends on:** TASK-018
- **Acceptance criteria:** AC-FR002-01, AC-FR004-01
- **Action:** Build every new or changed page as step 3 of the guide describes, each with a `pending` row in `docs/design/decisions.md`. Ask the user about anything the answers do not settle.
- **Done when:** its pull request is merged after the review rounds the constitution requires, the last one with no blockers.

### TASK-020 — Get the user's approval

- [ ] **Done**
- **Work Item:** WI-007
- **Depends on:** TASK-019
- **Acceptance criteria:** AC-FR002-01, AC-FR004-01
- **Action:** Present the pages, change what the user rejects, and record the approval of every page as step 4 of the guide describes. This task is not done while any row in `docs/design/decisions.md` is `pending`.
- **Done when:** its pull request is merged after the review rounds the constitution requires, the last one with no blockers.
```
