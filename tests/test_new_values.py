"""Every value that v2.0.0 added: it renders, and a missing one fails with a clear message."""

import os
import re
import unittest

from fixtures import Project, read, write

# key: (value, text in the rendered constitution)
ALWAYS = {
    "review.min_rounds": ("7", "at least 7 review rounds"),
    "code_git.commit_trailer": ("Trailer-A: x", "End every commit message with this line: `Trailer-A: x`"),
    "code_git.pr_trailer": ("Trailer-B: x", "End every pull request description with this line: `Trailer-B: x`"),
    "long_running.progress_library": ("lib-x", "Progress library for long processes: `lib-x`."),
}
SWITCHES = {"agents.enabled": "## Agent tiers", "ui.has_interface": "## Interface design"}
SWITCHED = {
    "agents.tiers.cheap": ("model-c", "| `cheap` | `model-c` |"),
    "agents.tiers.medium": ("model-m", "| `medium` | `model-m` |"),
    "agents.tiers.strong": ("model-s", "| `strong` | `model-s` |"),
    "ui.kinds": (["kind-x"], "\n  - kind-x"),
}
# Both may be empty, but then the row must be empty too.
OPTIONAL = {"code_git.commit_trailer", "code_git.pr_trailer"}
OPTIONAL_MISSING = "Recorded value for %s ('Trailer-"


class NewValuesTest(unittest.TestCase):
    def project(self, switch):
        project = Project(self)
        for key, (value, _) in {**ALWAYS, **SWITCHED}.items():
            project.set(key, value)
        for key in SWITCHES:
            project.set(key, switch)
        return project

    def rendered(self, switch):
        project = self.project(switch)
        result = project.run("render")
        self.assertEqual(result.returncode, 0, result.stdout)
        return read(os.path.join(project.dir, ".sdd", "constitution.md"))

    def test_values_render_with_features_on(self):
        text = self.rendered("true")
        for expected in [t for _, t in {**ALWAYS, **SWITCHED}.values()] + list(SWITCHES.values()):
            with self.subTest(expected=expected):
                self.assertEqual(text.count(expected), 1)

    def test_values_render_with_features_off(self):
        text = self.rendered("false")
        for _, expected in ALWAYS.values():
            with self.subTest(expected=expected):
                self.assertEqual(text.count(expected), 1)
        for expected in [t for _, t in SWITCHED.values()] + list(SWITCHES.values()):
            with self.subTest(absent=expected):
                self.assertNotIn(expected, text)

    def test_each_missing_value_and_row_fails_and_is_named(self):
        project = self.project("true")
        project.write()
        config, product = read(project.config_path), read(project.product_path)
        for key in [*ALWAYS, *SWITCHES, *SWITCHED]:
            name = key.rpartition(".")[2]
            text, count = re.subn(r"(?m)^ +%s: .*\n" % name, "", config)
            self.assertEqual(count, 1, key)
            write(project.config_path, text)
            self.assert_named(project, key, (OPTIONAL_MISSING if key in OPTIONAL else "Missing key: %s") % key)
            write(project.config_path, config)
            write(project.product_path, re.sub(r"(?m)^\| `%s` \|.*\n" % re.escape(key), "", product))
            self.assert_named(project, key, "No Configuration Decisions row for: %s" % key)
            write(project.product_path, product)

    def test_empty_trailers_need_no_key(self):
        project = self.project("false")
        for key in sorted(OPTIONAL):
            project.values[key] = ""
        for recorded in ("", "none"):
            project.recorded = dict.fromkeys(OPTIONAL, recorded)
            project.write()
            text = read(project.config_path)
            write(project.config_path, re.sub(r"(?m)^ +(commit|pr)_trailer: .*\n", "", text))
            with self.subTest(recorded=recorded):
                result = project.invoke("check")
                self.assertEqual(result.returncode, 0, result.stdout)

    def test_empty_trailers_accept_each_empty_spelling(self):
        project = self.project("false")
        for value in ("", "null", "~"):
            project.values.update(dict.fromkeys(OPTIONAL, value))
            for recorded in ("", "null", "~", "none", "None", "[]", "{}", '""', "''"):
                project.recorded = dict.fromkeys(OPTIONAL, recorded)
                with self.subTest(value=value, recorded=recorded):
                    result = project.run("check")
                    self.assertEqual(result.returncode, 0, result.stdout)

    def test_empty_domain_sections_accept_a_quoted_empty_row(self):
        project = self.project("false")
        project.values["domain_sections"] = []
        for recorded in ('""', "''"):
            project.recorded = {"domain_sections": recorded}
            with self.subTest(recorded=recorded):
                result = project.run("check")
                self.assertEqual(result.returncode, 0, result.stdout)

    def test_row_with_a_value_for_an_empty_trailer_says_what_to_write(self):
        project = self.project("false")
        for key in sorted(OPTIONAL):
            project.values[key] = ""
            project.recorded[key] = "Trailer-C: x"
        project.write()
        for key in sorted(OPTIONAL):
            self.assert_named(
                project, key,
                "Recorded value for %s ('Trailer-C: x') differs from config.yaml (no value); "
                "for no value, write none in the row" % key,
            )

    def test_missing_switch_is_reported_once(self):
        project = self.project("false")
        project.write()
        text = read(project.config_path)
        write(project.config_path, re.sub(r"(?m)^ +has_interface: .*\n", "", text))
        result = project.invoke("check")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertEqual(result.stdout.count("ui.has_interface"), 1, result.stdout)

    def assert_named(self, project, key, message):
        with self.subTest(key=key, message=message):
            result = project.invoke("check")
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn(message, result.stdout)


if __name__ == "__main__":
    unittest.main()
