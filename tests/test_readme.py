"""The README's rules, file descriptions and v1 to v2 upgrade steps."""

import os
import re
import unittest

from fixtures import ROOT, Project, read

README = os.path.join(ROOT, "README.md")
RULES = (
    "The task is the unit of delivery.",
    "Tests are proven, not assumed.",
    "Finished work is closed in the same change.",
    "Small choices belong to the agent, all others to the user.",
    "Permissions are narrow.",
    "Generated data is reproducible.",
    "Long processes can stop and resume.",
    "CI stays under 5 minutes.",
    "Screens are designed before they are coded.",
    "Agent tiers are optional.",
)
# Every key that v1.0.0 did not have.
NEW_KEYS = {
    "review.min_rounds", "code_git.commit_trailer", "code_git.pr_trailer", "long_running.progress_library",
    "agents.enabled", "agents.tiers.cheap", "agents.tiers.medium", "agents.tiers.strong",
    "ui.has_interface", "ui.kinds",
}
V1_KEY_COUNT = 41


def part(text, heading):
    """The text of one section, up to the next heading of its level or higher."""
    level = len(heading) - len(heading.lstrip("#"))
    body = text.split("\n" + heading + "\n")[1]
    return re.split(r"(?m)^#{1,%d} " % level, body)[0]


class ReadmeTest(unittest.TestCase):
    def setUp(self):
        self.text = read(README)

    def test_philosophy_has_one_line_for_each_rule(self):
        lines = part(self.text, "## Repository philosophy").splitlines()
        for rule in RULES:
            with self.subTest(rule=rule):
                self.assertEqual(sum(line.startswith("- **%s** " % rule) for line in lines), 1)

    def test_file_list_describes_the_encoding_files(self):
        listing = part(self.text, "## What this repository contains")
        for name in (".gitattributes", ".editorconfig"):
            with self.subTest(name=name):
                self.assertRegex(listing, r"(?m)^├── %s +# \S" % re.escape(name))

    def test_upgrade_table_names_the_keys_a_v1_fork_lacks(self):
        project = Project(self)
        self.assertEqual(len(set(project.required) - NEW_KEYS), V1_KEY_COUNT)
        for key in NEW_KEYS:
            del project.values[key]
        named = re.findall(r"No Configuration Decisions row for: (\S+)", project.run("check").stdout)
        steps = part(self.text, "### Upgrading a v1 fork to v2")
        self.assertEqual(sorted(re.findall(r"(?m)^ +\| `([^`]+)` \|", steps)), sorted(named))
        self.assertEqual(len(named), 6)

    def test_upgrade_takes_a_release_and_adds_both_gates(self):
        steps = part(self.text, "### Upgrading a v1 fork to v2")
        for phrase in (
            "git fetch https://github.com/gamug/sdd-template refs/tags/v2.0.0\n",
            "git checkout FETCH_HEAD -- skills/sdd-init\n",
            "Never run `scaffold --force`",
            "- `quality.ci_gate_order`: add `python scripts/validate_sdd.py tracking` and `python scripts/validate_sdd.py design`.",
        ):
            with self.subTest(phrase=phrase):
                self.assertEqual(steps.count(phrase), 1)


if __name__ == "__main__":
    unittest.main()
