"""Regression tests for validate_config.py (discovery gate, sources, render)."""

import os
import unittest
from unittest import mock

from fixtures import CONFIG_SCRIPT, TEMPLATE, Project, read, run, write
import validate_config


class DiscoveryGateTest(unittest.TestCase):
    def test_refuses_without_product(self):
        project = Project(self)
        project.write()
        os.remove(project.product_path)
        os.remove(project.config_path)
        result = project.invoke("scaffold")
        self.assertEqual(result.returncode, 1)
        self.assertFalse(os.path.exists(project.config_path))
        self.assertIn("Complete WI-001", result.stdout)

    def test_refuses_unapproved_product(self):
        project = Project(self)
        project.product = project.product.replace("- **Approved content**", "- **Content**")
        result = project.run("check")
        self.assertEqual(result.returncode, 1)
        self.assertIn("not an approved discovery package", result.stdout)
        self.assertIn("[FAIL] Missing Approval section", result.stdout)

    def test_refuses_product_edited_after_approval(self):
        # Reviewer's repro: fake evidence inserted after approval.
        project = Project(self)
        project.product = project.product.replace(
            "## 8. Governance & Workflow\n", "## 8. Governance & Workflow\n\nproject.kind-value\n"
        )
        project.set("project.kind", "project.kind-value", "PRODUCT.md § Governance")
        result = project.run("check")
        self.assertEqual(result.returncode, 1)
        self.assertIn("changed after approval", result.stdout)


class ScaffoldTest(unittest.TestCase):
    def test_scaffold_fill_check_render_verify(self):
        # The path every fork takes: scaffold -> fill -> check -> render -> verify.
        project = Project(self)
        write(project.product_path, project.product)
        result = project.invoke("scaffold")
        self.assertEqual(result.returncode, 0, result.stdout)

        config = validate_config.load_config(project.config_path)
        for key in project.required:
            self.assertTrue(validate_config.lookup(config, key)[0], key)
        self.assertIn("# PRODUCT.md: Governance & Workflow", read(project.config_path))
        product = read(project.product_path)
        self.assertEqual(product.count("\n## Configuration Decisions\n"), 1)
        for key in project.required:
            self.assertIn(f"| `{key}` |  |  |", product)

        rerun = project.invoke("scaffold")
        self.assertEqual(rerun.returncode, 1)
        self.assertIn("already exists", rerun.stdout)
        forced = project.invoke("scaffold", "--force")
        self.assertEqual(forced.returncode, 0, forced.stdout)
        self.assertEqual(read(project.product_path).count("\n## Configuration Decisions\n"), 1)

        unfilled = project.invoke("check")
        self.assertEqual(unfilled.returncode, 1)
        self.assertIn("Empty value: project.name", unfilled.stdout)

        for mode in (("check",), ("render",), ("render", "--verify")):
            result = project.run(*mode)
            self.assertEqual(result.returncode, 0, f"{mode}: {result.stdout}")

    def test_scaffold_config_does_not_reference_the_skill(self):
        # config.yaml is committed in the fork: no install path, no pointer back to the skill.
        project = Project(self)
        write(project.product_path, project.product)
        result = run(
            CONFIG_SCRIPT,
            "--config", project.config_path,
            "--product", project.product_path,
            "scaffold",
            cwd=project.dir,
        )
        self.assertEqual(result.returncode, 0, result.stdout)
        text = read(project.config_path)
        for leak in (os.path.dirname(os.path.dirname(CONFIG_SCRIPT)), "skills/sdd-init", "SKILL_DIR", "validate_config"):
            self.assertNotIn(leak, text)
        self.assertIn("$SKILL_DIR", result.stdout)


class CheckTest(unittest.TestCase):
    def assertCheckFails(self, project, message):
        result = project.run("check")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn(message, result.stdout)

    def test_baseline_passes(self):
        result = Project(self).run("check")
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_missing_key(self):
        project = Project(self)
        del project.values["project.name"]
        self.assertCheckFails(project, "Missing key: project.name")

    def test_missing_decisions_row(self):
        project = Project(self)
        project.write()
        product = read(project.product_path)
        product = "\n".join(line for line in product.split("\n") if "`project.name`" not in line)
        write(project.product_path, product)
        result = project.invoke("check")
        self.assertEqual(result.returncode, 1)
        self.assertIn("No Configuration Decisions row for: project.name", result.stdout)

    def test_escaped_pipe_in_value(self):
        project = Project(self)
        project.set("commands.test", "pytest -q | tee test.log")
        result = project.run("check")
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_fabricated_section(self):
        project = Project(self)
        project.set("project.name", "x-project-name", "PRODUCT.md § Deployment Strategy")
        self.assertCheckFails(project, "cites a section PRODUCT.md does not have")

    def test_document_title_is_not_evidence(self):
        # Reviewer's repro: the H1 spans the decisions table, so the row
        # vouched for itself.
        project = Project(self)
        project.set("project.name", "zzz-invented-name", "PRODUCT.md § Technical Discovery")
        self.assertCheckFails(
            project, "cites a section with subsections: 'PRODUCT.md § Technical Discovery'"
        )

    def test_decisions_table_is_not_citable(self):
        project = Project(self)
        project.set("project.name", "x-project-name", "PRODUCT.md § Configuration Decisions")
        self.assertCheckFails(project, "cites a section PRODUCT.md does not have")

    def test_user_source_date_is_a_real_date(self):
        # Reviewer's repro: "user, 2026-13-45" used to pass.
        project = Project(self)
        project.set("project.name", "x-project-name", "user, 2026-13-45")
        self.assertCheckFails(project, "Source date for project.name is not a valid date: '2026-13-45'")

    def test_user_source_date_is_not_in_the_future(self):
        project = Project(self)
        project.set("project.name", "x-project-name", "user, 2999-01-01")
        self.assertCheckFails(project, "Source date for project.name (2999-01-01) is in the future")

    def test_user_source_date_is_not_before_first_approval(self):
        # The sample is first approved on 2026-01-15.
        project = Project(self)
        project.set("project.name", "x-project-name", "user, 2026-01-14")
        self.assertCheckFails(project, "is before PRODUCT.md was first approved (2026-01-15)")

    def test_reapproval_keeps_earlier_decisions(self):
        # Reviewer's repro: re-approving PRODUCT.md on a later date gave 41 failures.
        project = Project(self)
        project.product = project.product.replace("- **Approved on**: 2026-01-15", "- **Approved on**: 2026-03-01")
        result = project.run("check")
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_collection_drift(self):
        project = Project(self)
        project.recorded["domain_sections"] = '[{"title":"Models","rules":["Pin checkpoints."]}]'
        self.assertCheckFails(project, "Recorded value for domain_sections must be the compact JSON")

    def test_value_sourced_from_section_that_contains_it(self):
        project = Project(self)
        project.set("runtime.version", "3.12.2", "PRODUCT.md § 6")
        result = project.run("check")
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_value_embedded_in_longer_token_is_not_evidence(self):
        # Section 6 says "Python 3.12.2"; "3.1" must not count as sourced.
        project = Project(self)
        project.set("runtime.version", "3.1", "PRODUCT.md § 6")
        self.assertCheckFails(project, "does not appear in the cited section")

    def test_domain_sections_require_user_source(self):
        project = Project(self)
        project.set(
            "domain_sections",
            [{"title": "Use Case", "rules": ["Upload"]}],
            "PRODUCT.md § Use Case",
        )
        self.assertCheckFails(project, "Source for domain_sections must be 'user, YYYY-MM-DD'")

    def test_collection_items_need_evidence(self):
        project = Project(self)
        project.set("quality.ci_gate_order", ["ruff check", "mypy", "pytest -q"], "PRODUCT.md § Governance")
        self.assertEqual(project.run("check").returncode, 0)
        project.set("quality.ci_gate_order", ["ruff check", "bandit", "pytest -q"], "PRODUCT.md § Governance")
        self.assertCheckFails(project, "'bandit'")


class AppearsInTest(unittest.TestCase):
    def test_token_boundaries(self):
        self.assertTrue(validate_config.appears_in("3.12", "Python 3.12."))
        self.assertTrue(validate_config.appears_in("main", "integration branch `main`;"))
        self.assertFalse(validate_config.appears_in("3.1", "Python 3.12.2"))
        self.assertFalse(validate_config.appears_in("main", "the domain model"))
        self.assertFalse(validate_config.appears_in("env", "copy .env.example"))


# Every key, kind, optional mark and item field the shipped template yields.
SHIPPED_SKELETON = """\
project:  # PRODUCT.md: Dev Environment Setup / Governance & Workflow
  name:  # value
  kind:  # value
  excluded_components: []  # list
  source_dir:  # value
  tests_dir:  # value
  integration_branch:  # value
runtime:  # PRODUCT.md: Tech Stack Selection / Dev Environment Setup
  language:  # value
  version:  # value
  package_manager:  # value
  lockfile:  # value
  dependency_manifest:  # value
project_structure:  # PRODUCT.md: Dev Environment Setup
  tests: {}  # map of <name>: <value>
  config: {}  # map of <name>: <value>
naming:  # PRODUCT.md: Use Cases / Functional Requirements
  mappings: {}  # map of <name>: <value>
ui:  # PRODUCT.md: Executive Summary & Vision
  has_interface:  # true or false
  kinds: []  # list (only when ui.has_interface is on) (accepted: interface kinds such as web pages, each once, without commas, backticks or |)
agent:  # PRODUCT.md: Governance & Workflow
  instruction_file:  # value
  must_exist:  # value
  tracked:  # value
  init_command_if_missing:  # value
  must_reference: []  # list
  destructive_history_boundary: {}  # map of <name>: <value>
  scope_expansion_requires_approval: []  # list
  leave_on_pr_branch:  # value
agents:
  enabled:  # true or false
  tiers:
    cheap:  # value (only when agents.enabled is on) (accepted: a model name without backticks or |)
    medium:  # value (only when agents.enabled is on) (accepted: a model name without backticks or |)
    strong:  # value (only when agents.enabled is on) (accepted: a model name without backticks or |)
long_running:  # PRODUCT.md: Dev Environment Setup
  progress_library:  # value (accepted: a library name without backticks, own code, or none)
commands:  # PRODUCT.md: Dev Environment Setup
  dependency_install:  # value
  test:  # value
  ci_test:  # value
  lint:  # value
  format_check:  # value
  type_check:  # value
  pre_commit:  # value
quality:  # PRODUCT.md: Governance & Workflow
  ci_file:  # value
  ci_gate_order: []  # list
  commit_hook:  # value
  secret_scanner:  # value
code_git:  # PRODUCT.md: Governance & Workflow
  direct_commits_to_integration_branch:  # value
  unrelated_work_on_inflight_pr:  # value
  commit_trailer:  # value (optional) (accepted: one full line without backticks, or empty for none)
  pr_trailer:  # value (optional) (accepted: one full line without backticks, or empty for none)
review:  # PRODUCT.md: Governance & Workflow
  min_rounds:  # value (accepted: an integer of 2 or more)
domain_sections: []  # list (optional) of {title, rules}; PRODUCT.md: Use Cases / Functional Requirements / ADRs
known_constraints: []  # list; PRODUCT.md: Risk Assessment / Architecture Decision Records
governance:  # PRODUCT.md: Governance & Workflow
  version:  # value
  ratified:  # value
  last_amended:  # value
  amendment_log_source:  # value
"""


class ShippedTemplateTest(unittest.TestCase):
    def test_shipped_template_switches(self):
        _, required = validate_config.load_template(TEMPLATE)
        self.assertEqual(
            [key for key, spec in required.items() if validate_config.is_switch(spec)],
            ["ui.has_interface", "agents.enabled"],
        )

    def test_shipped_template_contract(self):
        _, required = validate_config.load_template(TEMPLATE)
        self.assertEqual(validate_config.render_skeleton(validate_config.build_tree(required)) + "\n", SHIPPED_SKELETON)
        # Only these may be left out, and each domain section needs both fields.
        optional = ("code_git.commit_trailer", "code_git.pr_trailer", "domain_sections")
        # The models and the interface kinds are asked only when their switch is on.
        conditional = ("agents.tiers.cheap", "agents.tiers.medium", "agents.tiers.strong", "ui.kinds")
        switches = ("agents.enabled", "ui.has_interface")
        self.assertEqual(
            validate_config.check_required({}, required),
            [
                f"Missing key: {key}" + (" (accepted: true, false)" if key in switches else "")
                for key in sorted(required)
                if key not in optional + conditional
            ],
        )
        self.assertEqual(
            [i for i in validate_config.check_required({"domain_sections": [{}]}, required) if "domain_sections" in i],
            ["Missing field: domain_sections[0].title", "Missing field: domain_sections[0].rules"],
        )


class AgentTiersTest(unittest.TestCase):
    SWITCH = "agents.enabled"
    TIERS = ("agents.tiers.cheap", "agents.tiers.medium", "agents.tiers.strong")
    ACCEPTED = "a model name without backticks or |"

    def issues(self, enabled, **tiers):
        _, required = validate_config.load_template(TEMPLATE)
        config = {"agents": {"enabled": enabled, "tiers": tiers}}
        return [issue for issue in validate_config.check_required(config, required) if "agents." in issue]

    def failures(self, result):
        self.assertEqual(result.returncode, 1, result.stdout)
        return [line.split("] ", 1)[1] for line in result.stdout.splitlines() if line.startswith("[FAIL]")]

    def test_enabled_needs_every_model_and_its_row(self):
        for key in self.TIERS:
            with self.subTest(key=key, case="missing"):
                project = Project(self)
                del project.values[key]
                self.assertEqual(
                    self.failures(project.run("check")),
                    [f"Missing key: {key}", f"No Configuration Decisions row for: {key}"],
                )
            with self.subTest(key=key, case="empty"):
                project = Project(self)
                project.set(key, "")
                self.assertEqual(self.failures(project.run("check")), [f"Empty value: {key}"])
            with self.subTest(key=key, case="no row"):
                project = Project(self)
                project.write()
                rows = read(project.product_path).split("\n")
                write(project.product_path, "\n".join(r for r in rows if not r.startswith(f"| `{key}` |")))
                self.assertEqual(
                    self.failures(project.invoke("check")), [f"No Configuration Decisions row for: {key}"]
                )

    def test_disabled_needs_no_model(self):
        project = Project(self)
        project.set(self.SWITCH, "false")
        for key in self.TIERS:
            del project.values[key]
        for mode in ("check", "render"):
            result = project.run(mode)
            self.assertEqual(result.returncode, 0, result.stdout)

    def test_switch_is_exactly_true_or_false(self):
        for value in ("yes", "no", "True", ""):
            with self.subTest(value=value):
                self.assertEqual(
                    self.issues(value),
                    [f"Invalid value for {self.SWITCH}: {value!r} (accepted: true, false)"],
                )

    def test_rejected_models(self):
        rejected = (*validate_config.NOT_A_MODEL, "None", "`model-a`", "a|b", "model\na", " model-a", "model-a ")
        self.assertEqual(
            validate_config.NOT_A_MODEL,
            ("none", "no", "yes", "true", "false", "n/a", "cheap", "medium", "strong"),
        )
        for value in rejected:
            with self.subTest(value=value):
                self.assertEqual(
                    self.issues("true", cheap=value, medium=value, strong=value),
                    [f"Invalid value for {key}: {value!r} (accepted: {self.ACCEPTED})" for key in self.TIERS],
                )

    def test_accepted_models(self):
        # Two tiers may hold the same model.
        for value in ("model-a", "vendor/model-a:1.5", "Model A 1.5"):
            with self.subTest(value=value):
                self.assertEqual(self.issues("true", cheap=value, medium=value, strong=value), [])

    def test_existing_fork_fails_with_two_messages(self):
        project = Project(self)
        for key in (self.SWITCH, *self.TIERS):
            del project.values[key]
        self.assertEqual(
            self.failures(project.run("check")),
            [
                f"Missing key: {self.SWITCH} (accepted: true, false)",
                f"No Configuration Decisions row for: {self.SWITCH}",
            ],
        )


class ReviewRulesTest(unittest.TestCase):
    KEY = "review.min_rounds"

    def issues(self, config):
        _, required = validate_config.load_template(TEMPLATE)
        return [issue for issue in validate_config.check_required(config, required) if self.KEY in issue]

    def test_every_value_rule_names_a_shipped_key(self):
        _, required = validate_config.load_template(TEMPLATE)
        self.assertEqual(set(validate_config.VALUE_RULES) - set(required), set())

    def test_min_rounds_is_an_integer_of_2_or_more(self):
        for value in ("1", "0", "-2", "2.0", "two", "03", " 3", "+3", "3\n", "\u0663", "1\u0663"):
            with self.subTest(value=value):
                self.assertEqual(
                    self.issues({"review": {"min_rounds": value}}),
                    [f"Invalid value for {self.KEY}: {value!r} (accepted: an integer of 2 or more)"],
                )
        for value in ("2", "10"):
            with self.subTest(value=value):
                self.assertEqual(self.issues({"review": {"min_rounds": value}}), [])
        self.assertEqual(self.issues({}), [f"Missing key: {self.KEY}"])
        self.assertEqual(self.issues({"review": {"min_rounds": ""}}), [f"Empty value: {self.KEY}"])

    def test_min_rounds_has_no_digit_limit(self):
        # int() refuses strings over 4300 digits; the rule must not call it.
        self.assertEqual(self.issues({"review": {"min_rounds": "9" * 5000}}), [])

    def test_constitution_states_the_configured_rounds(self):
        project = Project(self)
        project.set(self.KEY, "3")
        result = project.run("render")
        self.assertEqual(result.returncode, 0, result.stdout)
        rendered = read(os.path.join(project.dir, ".sdd", "constitution.md"))
        self.assertIn("Every pull request gets at least 3 review rounds before merge.", rendered)

    def test_scaffold_comment_shows_the_accepted_values(self):
        project = Project(self)
        write(project.product_path, project.product)
        result = project.invoke("scaffold")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("  min_rounds:  # value (accepted: an integer of 2 or more)\n", read(project.config_path))


class LongRunningTest(unittest.TestCase):
    KEY = "long_running.progress_library"
    ACCEPTED = "a library name without backticks, own code, or none"
    LAST_BULLET = "- Progress library for long processes: `{}`. The value `none`"

    def issues(self, config):
        _, required = validate_config.load_template(TEMPLATE)
        return [issue for issue in validate_config.check_required(config, required) if self.KEY in issue]

    def test_accepted_values(self):
        for value in ("none", "own code", "tqdm", "rich.progress", "@scope/name"):
            with self.subTest(value=value):
                self.assertEqual(self.issues({"long_running": {"progress_library": value}}), [])

    def test_rejected_values(self):
        for value in ("None", "Own code", "no", "yes", "true", "false", "N/A", "`tqdm`", "tqdm\nrich", " tqdm", "tqdm "):
            with self.subTest(value=value):
                self.assertEqual(
                    self.issues({"long_running": {"progress_library": value}}),
                    [f"Invalid value for {self.KEY}: {value!r} (accepted: {self.ACCEPTED})"],
                )

    def test_missing_and_empty_values(self):
        self.assertEqual(self.issues({}), [f"Missing key: {self.KEY}"])
        self.assertEqual(self.issues({"long_running": {"progress_library": ""}}), [f"Empty value: {self.KEY}"])

    def test_every_rule_renders_with_the_value_in_the_last_bullet(self):
        with open(TEMPLATE, "r", encoding="utf-8") as f:
            lines = f.read().split("\n")
        start = next(i for i, line in enumerate(lines) if line.startswith("- A long process is a command"))
        others = lines[start:start + 9]
        for value in ("none", "tqdm"):
            with self.subTest(value=value):
                project = Project(self)
                project.set(self.KEY, value)
                result = project.run("render")
                self.assertEqual(result.returncode, 0, result.stdout)
                rendered = read(os.path.join(project.dir, ".sdd", "constitution.md"))
                self.assertIn("\n" + "\n".join(others) + "\n" + self.LAST_BULLET.format(value), rendered)

    def test_product_section_is_evidence_for_none_only(self):
        project = Project(self)
        project.set(self.KEY, "none", "PRODUCT.md § 6")
        result = project.run("check")
        self.assertEqual(result.returncode, 0, result.stdout)
        project.set(self.KEY, "tqdm", "PRODUCT.md § 6")
        result = project.run("check")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn(self.KEY, result.stdout)
        self.assertIn("does not appear in the cited section", result.stdout)

    def test_existing_fork_fails_with_two_messages(self):
        project = Project(self)
        del project.values[self.KEY]
        result = project.run("check")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertEqual(
            [line.split("] ", 1)[1] for line in result.stdout.splitlines() if line.startswith("[FAIL]")],
            [f"Missing key: {self.KEY}", f"No Configuration Decisions row for: {self.KEY}"],
        )


class InterfaceTest(unittest.TestCase):
    SWITCH = "ui.has_interface"
    KINDS = "ui.kinds"
    ACCEPTED = "interface kinds such as web pages, each once, without commas, backticks or |"
    PRODUCT_SOURCE = "PRODUCT.md § Executive Summary & Vision"

    def issues(self, enabled, kinds):
        _, required = validate_config.load_template(TEMPLATE)
        config = {"ui": {"has_interface": enabled, "kinds": kinds}}
        return [issue for issue in validate_config.check_required(config, required) if "ui." in issue]

    def failures(self, result):
        self.assertEqual(result.returncode, 1, result.stdout)
        return [line.split("] ", 1)[1] for line in result.stdout.splitlines() if line.startswith("[FAIL]")]

    def test_interface_needs_kinds_and_their_row(self):
        project = Project(self)
        del project.values[self.KINDS]
        self.assertEqual(
            self.failures(project.run("check")),
            [f"Missing key: {self.KINDS}", f"No Configuration Decisions row for: {self.KINDS}"],
        )
        project = Project(self)
        project.set(self.KINDS, [])
        self.assertEqual(self.failures(project.run("check")), [f"Empty value: {self.KINDS}"])
        project = Project(self)
        project.write()
        rows = read(project.product_path).split("\n")
        write(project.product_path, "\n".join(r for r in rows if not r.startswith(f"| `{self.KINDS}` |")))
        self.assertEqual(
            self.failures(project.invoke("check")), [f"No Configuration Decisions row for: {self.KINDS}"]
        )

    def test_no_interface_needs_no_kinds(self):
        project = Project(self)
        project.set(self.SWITCH, "false")
        del project.values[self.KINDS]
        for mode in ("check", "render"):
            result = project.run(mode)
            self.assertEqual(result.returncode, 0, result.stdout)

    def test_switch_is_exactly_true_or_false(self):
        for value in ("yes", "no", "True", ""):
            with self.subTest(value=value):
                self.assertEqual(
                    self.issues(value, []),
                    [f"Invalid value for {self.SWITCH}: {value!r} (accepted: true, false)"],
                )

    def test_kinds_are_a_list(self):
        self.assertEqual(self.issues("true", "web pages"), [f"Expected a list: {self.KINDS}"])

    def test_rejected_kinds(self):
        rejected = (
            ["none"], ["yes"], ["web pages, dashboard"], ["`web pages`"], [" web pages"], ["web pages "],
            ["web pages", "web pages"], ["web pages", "Web Pages"], ["web|pages"],
        )
        for value in rejected:
            with self.subTest(value=value):
                self.assertEqual(
                    self.issues("true", value),
                    [f"Invalid value for {self.KINDS}: {value!r} (accepted: {self.ACCEPTED})"],
                )

    def test_accepted_kinds(self):
        for value in (["web pages"], ["web pages", "dashboard"], ["kiosk screen"]):
            with self.subTest(value=value):
                self.assertEqual(self.issues("true", value), [])

    def test_product_line_is_evidence_for_the_kinds(self):
        project = Project(self)
        project.set(self.KINDS, ["web pages"], self.PRODUCT_SOURCE)
        result = project.run("check")
        self.assertEqual(result.returncode, 0, result.stdout)
        project.set(self.KINDS, ["mobile app"], self.PRODUCT_SOURCE)
        self.assertEqual(
            self.failures(project.run("check")),
            [
                f"Value of {self.KINDS} ('mobile app') does not appear in the cited section "
                f"{self.PRODUCT_SOURCE!r}; if the user decided it, use 'user, YYYY-MM-DD'"
            ],
        )

    def test_existing_fork_fails_with_two_messages(self):
        project = Project(self)
        del project.values[self.SWITCH]
        del project.values[self.KINDS]
        self.assertEqual(
            self.failures(project.run("check")),
            [
                f"Missing key: {self.SWITCH} (accepted: true, false)",
                f"No Configuration Decisions row for: {self.SWITCH}",
            ],
        )


class TrailerTest(unittest.TestCase):
    COMMIT = "code_git.commit_trailer"
    PR = "code_git.pr_trailer"
    LINES = {
        COMMIT: "- End every commit message with this line: `{}`",
        PR: "- End every pull request description with this line: `{}`",
    }

    def project(self, commit="", pr=""):
        project = Project(self)
        project.set(self.COMMIT, commit)
        project.set(self.PR, pr)
        return project

    def code_and_git(self, project):
        result = project.run("render")
        self.assertEqual(result.returncode, 0, result.stdout)
        rendered = read(os.path.join(project.dir, ".sdd", "constitution.md"))
        return rendered.split("## Code and Git\n\n")[1].split("\n## ")[0].rstrip()

    def test_unset_trailers_render_no_line_and_no_gap(self):
        section = self.code_and_git(self.project())
        self.assertNotIn("End every", section)
        self.assertNotIn("\n\n", section)

    def test_each_trailer_renders_its_own_line(self):
        for key, other in ((self.COMMIT, self.PR), (self.PR, self.COMMIT)):
            with self.subTest(key=key):
                project = self.project()
                project.set(key, "Made with care")
                section = self.code_and_git(project)
                self.assertIn("\n" + self.LINES[key].format("Made with care") + "\n- Leave the working tree", section)
                self.assertNotIn(self.LINES[other].split("`")[0], section)

    def test_trailer_needs_a_full_line(self):
        for key in (self.COMMIT, self.PR):
            for value in ("no", "none", "yes"):
                with self.subTest(key=key, value=value):
                    project = self.project()
                    project.set(key, value)
                    result = project.run("check")
                    self.assertEqual(result.returncode, 1, result.stdout)
                    self.assertIn(
                        f"Invalid value for {key}: {value!r} (accepted: one full line without backticks, or empty for none)",
                        result.stdout,
                    )

    def test_trailer_is_a_single_line(self):
        _, required = validate_config.load_template(TEMPLATE)
        for key in (self.COMMIT, self.PR):
            for value in ("two words\nmore", "two words\rmore", "two words\r\nmore", "two words\n",
                          "two words\u2028more", "two words\x0bmore", "two words\x1cmore", "two `words`"):
                with self.subTest(key=key, value=value):
                    config = {"code_git": {key.split(".")[1]: value}}
                    self.assertIn(
                        f"Invalid value for {key}: {value!r} (accepted: one full line without backticks, or empty for none)",
                        validate_config.check_required(config, required),
                    )

    def test_trailer_renders_unchanged(self):
        value = "Co-Authored-By: Some Agent <noreply@example.com>"
        section = self.code_and_git(self.project(commit=value, pr=value))
        for line in self.LINES.values():
            self.assertIn(line.format(value), section)

    def test_empty_trailer_still_needs_its_row(self):
        for key in (self.COMMIT, self.PR):
            with self.subTest(key=key):
                project = self.project()
                project.write()
                rows = [line for line in read(project.product_path).split("\n") if f"`{key}`" not in line]
                write(project.product_path, "\n".join(rows))
                result = project.invoke("check")
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn(f"No Configuration Decisions row for: {key}", result.stdout)


class ConditionalKeysTest(unittest.TestCase):
    """Keys inside an {{#if}} block are required only when the block is on."""

    def project(self, template, **values):
        project = Project(self)
        project.template_path = os.path.join(project.dir, "template.md")
        write(project.template_path, template)
        project.values, project.sources = {}, {}
        for key, value in values.items():
            project.set(key, value)
        return project

    def run_template(self, project, *mode):
        # The last --template wins over the shipped one.
        return project.run("--template", project.template_path, *mode)

    def assertPasses(self, project):
        result = self.run_template(project, "check")
        self.assertEqual(result.returncode, 0, result.stdout)

    def assertFails(self, project, message):
        result = self.run_template(project, "check")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn(message, result.stdout)

    def test_enabled_block_requires_its_keys(self):
        project = self.project("{{#if flag}}{{inner}}{{/if}}\n", flag="true")
        self.assertFails(project, "Missing key: inner")
        project.set("inner", "")
        self.assertFails(project, "Empty value: inner")

    def test_disabled_block_needs_no_value_or_source(self):
        self.assertPasses(self.project("{{#if flag}}{{inner}}{{/if}}\n", flag="false"))

    def test_enabled_block_requires_the_source_row(self):
        project = self.project("{{#if flag}}{{inner}}{{/if}}\n", flag="true", inner="x")
        project.write()
        rows = [line for line in read(project.product_path).split("\n") if "`inner`" not in line]
        write(project.product_path, "\n".join(rows))
        result = project.invoke("--template", project.template_path, "check")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("No Configuration Decisions row for: inner", result.stdout)

    def test_use_outside_a_block_requires_the_key_in_either_order(self):
        for template in ("{{#if flag}}{{inner}}{{/if}} {{inner}}\n", "{{inner}} {{#if flag}}{{inner}}{{/if}}\n"):
            with self.subTest(template=template):
                self.assertFails(self.project(template, flag="false"), "Missing key: inner")

    def test_nested_blocks_need_both_conditions(self):
        template = "{{#if a}}{{#if b}}{{inner}}{{/if}}{{/if}}\n"
        self.assertFails(self.project(template, a="true", b="true"), "Missing key: inner")
        self.assertPasses(self.project(template, a="true", b="false"))
        self.assertPasses(self.project(template, a="false"))

    def test_key_in_two_blocks_needs_either_condition(self):
        template = "{{#if a}}{{inner}}{{/if}} {{#if b}}{{inner}}{{/if}}\n"
        self.assertFails(self.project(template, a="true", b="false"), "Missing key: inner")
        self.assertFails(self.project(template, a="false", b="true"), "Missing key: inner")
        self.assertPasses(self.project(template, a="false", b="false"))

    def test_empty_self_testing_collection_still_needs_its_row(self):
        template = "{{#if domain_sections}}{{#each domain_sections}}{{this.title}}{{/each}}{{/if}}\n"
        project = self.project(template, domain_sections=[])
        self.assertPasses(project)
        del project.values["domain_sections"]
        self.assertFails(project, "No Configuration Decisions row for: domain_sections")

    def test_disabled_key_ignores_leftover_value_and_bad_row(self):
        project = self.project("{{#if flag}}{{inner}}{{/if}}\n", flag="false")
        project.set("inner", ["leftover"], "nonsense")
        self.assertPasses(project)

    def test_item_condition_check_and_render_agree(self):
        template = "{{#each items}}{{this.name}}{{#if this.on}}+{{this.extra}}{{/if}};{{/each}}\n"
        self.assertFails(
            self.project(template, items=[{"name": "a", "on": "true"}]), "Missing field: items[0].extra"
        )
        project = self.project(
            template,
            items=[{"name": "a", "on": "true", "extra": "x"}, {"name": "b", "on": "false"}, {"name": "c"}],
        )
        self.assertPasses(project)
        result = self.run_template(project, "render")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(read(os.path.join(project.dir, ".sdd", "constitution.md")), "a+x;b;c;\n")

    def test_item_condition_does_not_make_a_root_key_optional(self):
        template = "{{#each items}}{{this.name}}{{#if this.on}}{{inner}}{{/if}}{{/each}}\n"
        project = self.project(template, items=[{"name": "a", "on": "false"}])
        self.assertFails(project, "Missing key: inner")

    def test_item_condition_is_ignored_beside_a_root_condition(self):
        template = "{{#each items}}{{#if this.on}}{{#if flag}}{{inner}}{{/if}}{{/if}}{{/each}}\n"
        items = [{"on": "false"}]
        self.assertFails(self.project(template, items=items, flag="true"), "Missing key: inner")
        self.assertPasses(self.project(template, items=items, flag="false"))

    def test_boolean_false_turns_a_block_off(self):
        # YAML is read as text, so a real False only reaches the functions directly.
        required = validate_config.scan(validate_config.parse("{{#if flag}}{{inner}}{{/if}}"))
        self.assertEqual(validate_config.check_required({"flag": False}, required), [])

    def test_disabled_item_field_ignores_an_invalid_value(self):
        template = "{{#each items}}{{#if this.on}}{{#each this.extra}}{{this}}{{/each}}{{/if}}{{/each}}\n"
        self.assertPasses(self.project(template, items=[{"on": "false", "extra": "not-a-list"}]))

    def test_key_also_used_outside_a_block_gets_no_condition_label(self):
        project = self.project("{{inner}} {{#if flag}}{{inner}}{{/if}}\n")
        write(project.product_path, project.product)
        result = project.invoke("--template", project.template_path, "scaffold")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("inner:  # value\n", read(project.config_path))

    def test_bare_this_condition_does_not_make_a_root_key_optional(self):
        template = "{{#each xs}}{{#if this}}{{root}}{{/if}}{{/each}}\n"
        project = self.project(template, xs=["a"])
        self.assertFails(project, "Missing key: root")
        project.set("root", "x")
        project.write()
        rows = [line for line in read(project.product_path).split("\n") if "`root`" not in line]
        write(project.product_path, "\n".join(rows))
        result = project.invoke("--template", project.template_path, "check")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("No Configuration Decisions row for: root", result.stdout)

    def test_item_field_set_to_false_is_off(self):
        template = "{{#each items}}{{#if this.extra}}{{#each this.extra}}{{this}}{{/each}}{{/if}}{{/each}}\n"
        self.assertPasses(self.project(template, items=[{"extra": "false"}]))

    def test_switch_accepts_only_true_or_false(self):
        template = "{{#if flag}}{{inner}}{{/if}}\n"
        for value, shown in (("no", "'no'"), ("True", "'True'"), ("", "''"), (["x"], "['x']")):
            with self.subTest(value=value):
                result = self.run_template(self.project(template, flag=value), "check")
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn(f"Invalid value for flag: {shown} (accepted: true, false)", result.stdout)
                self.assertNotIn("inner", result.stdout)
        result = self.run_template(self.project(template), "check")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("Missing key: flag (accepted: true, false)", result.stdout)
        self.assertNotIn("inner", result.stdout)

    def test_printed_switch_renders_as_written(self):
        for value, rendered in (("true", "true:on\n"), ("false", "false:\n")):
            with self.subTest(value=value):
                project = self.project("{{flag}}:{{#if flag}}on{{/if}}\n", flag=value)
                result = self.run_template(project, "render")
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertEqual(read(os.path.join(project.dir, ".sdd", "constitution.md")), rendered)

    def test_switch_inside_an_off_block_is_not_asked(self):
        template = "{{#if a}}{{#if b}}{{inner}}{{/if}}{{/if}}\n"
        self.assertPasses(self.project(template, a="false"))
        result = self.run_template(self.project(template, a="no", b="no"), "check")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("Invalid value for a:", result.stdout)
        self.assertNotIn("for b", result.stdout)
        self.assertNotIn("inner", result.stdout)

    def test_presence_test_accepts_free_text(self):
        self.assertPasses(self.project("{{#if note}}{{note}}{{/if}}\n", note="no"))

    def test_item_condition_is_not_a_switch(self):
        self.assertPasses(self.project("{{#each items}}{{#if this.on}}y{{/if}}{{/each}}\n", items=[{"on": "maybe"}]))

    def test_key_used_inside_and_outside_its_own_block_is_a_template_error(self):
        for template in ("{{k}} {{#if k}}{{k}}{{/if}}\n", "{{#if k}}{{k}}{{/if}} {{k}}\n"):
            with self.subTest(template=template):
                self.assertFails(
                    self.project(template, k="x"), "'k' is used both inside and outside its own {{#if k}} block"
                )

    def test_bare_this_condition_records_no_key(self):
        self.assertPasses(self.project("{{#each xs}}{{#if this}}{{this}}{{/if}}{{/each}}\n", xs=["a"]))

    def test_value_rules_apply_to_active_values(self):
        required = validate_config.scan(validate_config.parse("{{#if flag}}{{rounds}}{{/if}}"))
        rule = (lambda value: value.isdigit() and int(value) >= 2, "an integer >= 2")
        with mock.patch.dict(validate_config.VALUE_RULES, {"rounds": rule}):
            for value in ("1", "two"):
                self.assertEqual(
                    validate_config.check_required({"flag": "true", "rounds": value}, required),
                    [f"Invalid value for rounds: {value!r} (accepted: an integer >= 2)"],
                )
            self.assertEqual(validate_config.check_required({"flag": "true", "rounds": "2"}, required), [])
            self.assertEqual(validate_config.check_required({"flag": "false", "rounds": "1"}, required), [])

    def test_value_rules_are_skipped_after_a_kind_error(self):
        required = validate_config.scan(validate_config.parse("{{#each items}}{{this}}{{/each}}"))
        rule = (lambda value: len(value) >= 2, "at least 2 items")
        with mock.patch.dict(validate_config.VALUE_RULES, {"items": rule}):
            self.assertEqual(validate_config.check_required({"items": "x"}, required), ["Expected a list: items"])

    def test_switch_that_is_not_a_scalar_is_a_template_error(self):
        for template in (
            "{{#each langs}}{{this}}{{/each}}{{#if langs}}note{{/if}}\n",
            "{{#if langs}}note{{/if}}{{#each langs}}{{this.name}}{{/each}}\n",
        ):
            with self.subTest(template=template):
                self.assertFails(self.project(template, langs="true"), "'langs' is a switch")

    def test_scaffold_labels_switches(self):
        project = self.project("{{#if flag}}{{inner}}{{#if other}}x{{/if}}{{/if}}\n")
        write(project.product_path, project.product)
        result = project.invoke("--template", project.template_path, "scaffold")
        self.assertEqual(result.returncode, 0, result.stdout)
        config = read(project.config_path)
        self.assertIn("flag:  # true or false\n", config)
        self.assertIn("other:  # true or false (only when flag is on)\n", config)

    def test_scaffold_labels_conditional_keys(self):
        template = (
            "{{#if flag}}{{inner}}{{#if other}}{{both}}{{/if}}{{/if}}\n"
            "{{#if note}}{{note}}{{/if}}\n"
        )
        project = self.project(template)
        write(project.product_path, project.product)
        result = project.invoke("--template", project.template_path, "scaffold")
        self.assertEqual(result.returncode, 0, result.stdout)
        config = read(project.config_path)
        for line in (
            "flag:  # true or false\n",
            "inner:  # value (only when flag is on)\n",
            "other:  # true or false (only when flag is on)\n",
            "both:  # value (only when flag and other are on)\n",
            "note:  # value (optional)\n",
        ):
            self.assertIn(line, config)
        for key in ("flag", "inner", "other", "both", "note"):
            self.assertIn(f"| `{key}` |  |  |", read(project.product_path))


class RenderTest(unittest.TestCase):
    def test_render_keeps_values_as_written_and_verifies(self):
        project = Project(self)
        result = project.run("render")
        self.assertEqual(result.returncode, 0, result.stdout)
        rendered = read(os.path.join(project.dir, ".sdd", "constitution.md"))
        self.assertNotIn("{{", rendered)
        self.assertIn("2026-01-15", rendered)
        self.assertIn("1.10", rendered)
        self.assertEqual(project.run("render", "--verify").returncode, 0)

    def test_constitution_states_the_ci_time_limit(self):
        project = Project(self)
        result = project.run("render")
        self.assertEqual(result.returncode, 0, result.stdout)
        rendered = read(os.path.join(project.dir, ".sdd", "constitution.md"))
        section = rendered.split("## Executable commands\n")[1].split("\n## ")[0]
        self.assertIn(
            "- A CI run takes no more than 5 minutes, measured from the start of its first job to the end of its last, excluding queue time. The agent checks the duration of the CI runs on its pushes and pull requests.\n",
            section,
        )
        self.assertIn(
            "- When a run takes longer, the agent tells the developer in the same session, with the measured time, the slowest jobs or steps, and at least two ways to shorten the run with what each costs. The developer chooses: the agent does not change CI, or remove, skip or weaken a test, on its own. Exceeding the limit does not by itself block a merge.\n",
            section,
        )

    def test_rendered_constitution_does_not_reference_the_skill(self):
        # The skill only starts the project; what it generates must stand alone.
        project = Project(self)
        self.assertEqual(project.run("render").returncode, 0)
        rendered = read(os.path.join(project.dir, ".sdd", "constitution.md"))
        for leak in ("skills/", "sdd-init", "SKILL", "validate_config", "validate_discovery"):
            self.assertNotIn(leak, rendered)

    def test_verify_detects_stale_render(self):
        project = Project(self)
        self.assertEqual(project.run("render").returncode, 0)
        project.set("project.name", "renamed")
        result = project.run("render", "--verify")
        self.assertEqual(result.returncode, 1)
        self.assertIn("out of date", result.stdout)

    def test_default_template_is_the_skills_memory_template(self):
        # Run from a directory outside the skill, without --template.
        project = Project(self)
        project.write()
        result = run(
            CONFIG_SCRIPT,
            "--config", project.config_path,
            "--product", project.product_path,
            "render",
            cwd=project.dir,
        )
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertTrue(os.path.isfile(TEMPLATE))
        self.assertTrue(os.path.isfile(os.path.join(project.dir, ".sdd", "constitution.md")))


if __name__ == "__main__":
    unittest.main()
