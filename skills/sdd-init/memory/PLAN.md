# Implementation Plan

## FR-001 — Discover and initialize the project

FR-001 is the only functional requirement. It is fulfilled by completing WI-001 through WI-006 in order. The project remains intentionally undefined until discovery produces `docs/PRODUCT.md`.

### Acceptance criteria

The acceptance criteria `AC-FR001-01` through `AC-FR001-06` are defined in [`SPEC.md`](./SPEC.md#acceptance-criteria). Each Work Item below names the criterion it satisfies.

## Work items

### WI-001 — Run the discovery skill and create PRODUCT.md

**Parent:** FR-001  
**Depends on:** none  
**Acceptance criteria:** AC-FR001-01  
**Status:** pending

Run [`SKILL.md`](../SKILL.md) through all six phases. Collect the user's problem definition, actors, workflows, requirements, user stories, stack evaluation, ADRs, environment and governance decisions, risks, and roadmap in `docs/PRODUCT.md`, built from the skill's `templates/product-template.md`, and seed the root `adr.md` from its ADRs. Discovery runs first: no other FR-001 work starts before it, and `validate_config.py` refuses to run until `docs/PRODUCT.md` is approved; it does not check `adr.md`, so the acceptance of the seeded ADRs is a manual exit criterion below.

The skill must ask focused questions interactively. It must not guess missing inputs. When an answer is required, the question must state what decision is needed, why it affects the project, and what concrete options or examples the user should consider.

**Exit criteria:** Every `UNRESOLVED:` decision has been resolved with the user, `docs/PRODUCT.md` records the user's approval and the hash of the approved content in its `## Approval` section, `validate_discovery.py docs/PRODUCT.md` passes without `--draft`, and every seeded ADR in `adr.md` is `Accepted` with `Approved by` and `Approved on` filled from the approver and first approval date recorded in `docs/PRODUCT.md`.

### WI-002 — Create config.yaml

**Parent:** FR-001  
**Depends on:** WI-001 (approved `docs/PRODUCT.md` and accepted seeded ADRs)  
**Acceptance criteria:** AC-FR001-02  
**Status:** pending

Build root `config.yaml` from scratch with `validate_config.py scaffold`, which lists every key required by the generic `$SKILL_DIR/memory/constitution.md` template and the PRODUCT.md section each one usually comes from.

1. Fill values that `docs/PRODUCT.md` states explicitly, with source `PRODUCT.md § <section>`. The cited section must have no subsections and contain each value (every item, for lists and maps) as a whole token.
2. Define the project's domain sections (`domain_sections`) from the use cases, requirements, ADRs, and risks, and confirm them with the user. The template carries no domain rules of its own. Their source is always `user, YYYY-MM-DD`.
3. Ask the user for every other value. A value PRODUCT.md only implies is proposed and confirmed, never written silently. Record answers with source `user, YYYY-MM-DD`.

Every value and its source is recorded in the `Configuration Decisions` table of `docs/PRODUCT.md`. `validate_config.py check` must pass.

**Exit criteria:** `check` passes: every key is defined and has a recorded source matching its value.

### WI-003 — Render constitution.md and synchronize SDD objects

**Parent:** FR-001  
**Depends on:** WI-002  
**Acceptance criteria:** AC-FR001-03  
**Status:** pending

Render `.sdd/constitution.md` from root `config.yaml` and the immutable `$SKILL_DIR/memory/constitution.md` template with `validate_config.py render`. Rendering re-runs `check` and fails on any missing value or leftover placeholder; no questions are asked in this WI. The rendered file is never edited by hand: any later `config.yaml` change updates its `Configuration Decisions` row and re-runs `render`.

Then create or update all SDD objects under `.sdd/`—`SPEC.md`, `PLAN.md`, `TASKS.md`, and `CHANGELOG.md`—to match the approved `docs/PRODUCT.md` definition while preserving the `FR > WI > Task` hierarchy and traceability. `FR-001` stays the initialization requirement; product requirements are numbered from `FR-002`. Task and Work Item progress starts being tracked in `.sdd/TASKS.md` here, with WI-001 to WI-003 recorded in `.sdd/CHANGELOG.md` and WI-004 to WI-006 open.

**Exit criteria:** `validate_config.py render --verify` passes, and all SDD objects agree with `docs/PRODUCT.md`.

### WI-004 — Create folders and non-programmatic dependencies

**Parent:** FR-001  
**Depends on:** WI-003  
**Acceptance criteria:** AC-FR001-04  
**Status:** pending

Create the directories, configuration locations, documentation locations, environment templates, container metadata, and other non-programmatic dependencies selected in `docs/PRODUCT.md`. Do not implement application source code in this WI.

**Exit criteria:** Required non-programmatic project structure exists and matches the approved constitution and PRODUCT definition.

### WI-005 — Set up the system environment

**Parent:** FR-001  
**Depends on:** WI-004  
**Acceptance criteria:** AC-FR001-05  
**Status:** pending

Set up the development environment using the approach selected in `docs/PRODUCT.md`: devcontainer, Docker, host tooling, or an explicitly approved no-container setup. Configure runtimes, package managers, services, environment variables, quality tools, and CI prerequisites as applicable.

**Exit criteria:** The selected environment can be created and the documented baseline checks can run without committed secrets.

### WI-006 — Automate environment reproduction

**Parent:** FR-001  
**Depends on:** WI-005  
**Acceptance criteria:** AC-FR001-06  
**Status:** pending

Create the automation needed to reproduce the environment setup from a clean checkout. Prefer `scripts/init.sh` when compatible with the approved environment; otherwise use the project-appropriate equivalent and document why. Configure the fork's pre-commit hook and `.github/workflows/validators.yml` with the project's own quality gates. Copy `validate_sdd.py` from the skill to `scripts/` unchanged and run `python scripts/validate_sdd.py tracking` and `python scripts/validate_sdd.py design` in CI, on pull requests and on pushes to the integration branch. The discovery and configuration validators serve initialization only and are not part of them.

**Exit criteria:** Re-running the initialization automation produces the documented environment or reports actionable errors, the procedure is documented for contributors, the pre-commit hook and CI run the project's quality gates, and CI runs `validate_sdd.py tracking` and `validate_sdd.py design`.

## Interface design Work Item

Used only when `.sdd/constitution.md` has an "Interface design" section. WI-003 replaces this section in `.sdd/PLAN.md` with the Work Item below, before any other Work Item from `FR-002` onward. It covers every product requirement with `**Interface:** yes`, except one whose screens all existed before that section was turned on and are not being changed. A Work Item has one parent, so `Parent` is the lowest-numbered of them and `Also covers` lists the others, or `none`. `Acceptance criteria` lists the criteria of all of them that a screen shows. The IDs are examples: use the next free Work Item ID.

```text
### WI-007 — Design the interface with the user

**Parent:** FR-002  
**Also covers:** FR-004  
**Depends on:** WI-006  
**Acceptance criteria:** AC-FR002-01, AC-FR004-01  
**Interface work:** design  
**Status:** pending

Design the screens with the user in `docs/design/`: collect the UX stories, hold the design session, build the pages, and get the user's approval. This Work Item writes no interface code. Its acceptance criteria are the ones the screens show; the Work Items that write the code meet them.

**Exit criteria:** Every requirement it covers has a screen view, and the user has approved every page in `docs/design/decisions.md`.
```

## Planning rules

- `TASKS.md` must contain the tasks for these Work Items, with one explicit parent WI per task.
- Work Items and tasks must be completed in dependency order.
- Every Work Item has a `**Status:**` line: `pending`, `in progress`, or `done`. It is `done` exactly when the Work Item is in `CHANGELOG.md`.
- Material ambiguity is a question for the user, not an implementation guess.
- When `.sdd/constitution.md` has an "Agent tiers" section, the Manager's split of a Work Item into tasks, and the `Tier` and `Trivial` choice of each task, are reviewed in the planning pull request before the first task starts. The user can overrule them.
- When `.sdd/constitution.md` has an "Interface design" section, the design Work Item is planned before any Work Item that writes interface code, and each of those Work Items depends on it. A screen added after it is done gets a new design Work Item of the same shape.
