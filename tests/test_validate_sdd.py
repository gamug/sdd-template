"""Regression tests for validate_sdd.py, run as a subprocess on small invented projects."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from fixtures import ROOT, SCRIPTS, Project, read, run, write

SCRIPT = os.path.join(SCRIPTS, "validate_sdd.py")
MEMORY = os.path.join(ROOT, "skills", "sdd-init", "memory")
NAMES = ("TASKS.md", "PLAN.md", "CHANGELOG.md")
FIELDS = {
    "FR": "FR-001",
    "Tasks": "TASK-001",
    "Acceptance criteria": "AC-FR001-01",
    "PRs": "#1",
    "Completed": "2026-01-15",
    "Evidence": "3 tests passed",
}


def box(done):
    return "- [%s] **Done**\n" % ("x" if done else " ")


def task(number, done=False, parent="WI-002"):
    return "### TASK-%s — Task\n\n%s- **Work Item:** %s\n\n" % (number, box(done), parent)


def work_item(number, tasks="", done=False):
    return "## WI-%s — Open\n\n%s\n%s" % (number, box(done), tasks)


def planned(number, status):
    return "### WI-%s — Planned\n\n**Status:** %s\n\n" % (number, status)


def closed(number="001", **override):
    values = dict(FIELDS, **override)
    lines = "".join("- **%s:** %s\n" % (k, v) for k, v in values.items() if v is not None)
    return "## WI-%s — Closed\n\n%s\n" % (number, lines)


def take_section(text, number):
    """Split one Work Item section off a TASKS.md text: (rest, section)."""
    start = text.index("## WI-%s " % number)
    end = text.find("\n## WI-", start + 1)
    end = len(text) if end < 0 else end + 1
    return text[:start] + text[end:], text[start:end]


def tasks_file(sections, header="WI-001"):
    return "# Tasks\n\n**Completed Work Items:** %s\n\n%s" % (header, sections)


OPEN = work_item("002", task("002", done=True) + task("003"))
PLAN = "# Plan\n\n## FR-001 — Start\n\n" + planned("001", "done") + planned("002", "in progress")
CHANGELOG = "# Changelog\n\n" + closed()


class TrackingTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        os.mkdir(os.path.join(self.root, ".sdd"))

    def path(self, name):
        return os.path.join(self.root, ".sdd", name)

    def write(self, tasks=None, plan=PLAN, changelog=CHANGELOG, bom=False, newline="\n"):
        tasks = tasks_file(OPEN) if tasks is None else tasks
        for name, text in zip(NAMES, (tasks, plan, changelog)):
            with open(self.path(name), "w", encoding="utf-8-sig" if bom else "utf-8", newline=newline) as handle:
                handle.write(text)

    def invoke(self):
        return subprocess.run(
            [sys.executable, SCRIPT, "--root", self.root, "tracking"], capture_output=True, encoding="utf-8"
        )

    def assert_passes(self, closed_count, open_count):
        result = self.invoke()
        self.assertEqual(
            result.stdout,
            "[PASS] Work Item tracking: %d closed, %d open.\n" % (closed_count, open_count),
            result.stderr,
        )
        self.assertEqual(result.returncode, 0)

    def assert_fails(self, *messages):
        result = self.invoke()
        self.assertEqual(result.stdout.splitlines(), ["[FAIL] " + m for m in messages], result.stderr)
        self.assertEqual(result.returncode, 1)

    # 1
    def test_shipped_memory_files_pass(self):
        for name in NAMES:
            shutil.copyfile(os.path.join(MEMORY, name), self.path(name))
        self.assert_passes(0, 6)

    # 2
    def test_valid_project(self):
        for kwargs in ({}, {"bom": True, "newline": "\r\n"}):
            with self.subTest(**kwargs):
                self.write(**kwargs)
                self.assert_passes(1, 1)

    def test_agent_tier_task_lines_pass(self):
        lines = "- **Tier:** medium; one-line reason\n- **Trivial:** no; one-line reason\n\n"
        self.write(tasks=tasks_file(work_item("002", task("002", done=True) + lines + task("003") + lines)))
        self.assert_passes(1, 1)

    def test_default_root_is_current_directory(self):
        self.write()
        result = subprocess.run([sys.executable, SCRIPT, "tracking"], cwd=self.root, capture_output=True)
        self.assertEqual(result.returncode, 0)

    # 3
    def test_rule_01_missing_files(self):
        self.write()
        for name in NAMES:
            os.remove(self.path(name))
        self.assert_fails(*(".sdd/%s not found. It is created in WI-003 (TASK-010)." % n for n in NAMES))

    def test_rule_02_not_utf8(self):
        self.write()
        with open(self.path("TASKS.md"), "wb") as handle:
            handle.write(b"\xef\xbb\xbfab\xff")
        self.assert_fails(".sdd/TASKS.md is not valid UTF-8 (byte 5).")

    def test_rule_03_malformed_headings(self):
        self.write(
            tasks=tasks_file(OPEN + "## WI-4: Colon\n\n#### TASK-9 — Deep\n"),
            plan=PLAN + "## WI-003 — Wrong level\n",
            changelog=CHANGELOG + "## WI-009 - Hyphen\n",
        )
        self.assert_fails(
            ".sdd/TASKS.md:19: malformed heading '## WI-4: Colon' (expected '## WI-nnn — Title')",
            ".sdd/TASKS.md:21: malformed heading '#### TASK-9 — Deep' (expected '### TASK-nnn — Title')",
            ".sdd/PLAN.md:13: malformed heading '## WI-003 — Wrong level' (expected '### WI-nnn — Title')",
            ".sdd/CHANGELOG.md:12: malformed heading '## WI-009 - Hyphen' (expected '## WI-nnn — Title')",
        )

    def test_rule_04_defined_twice(self):
        self.write(tasks=tasks_file(OPEN + task("003")), plan=PLAN + planned("002", "pending"))
        self.assert_fails(
            "TASK-003 is defined twice in .sdd/TASKS.md",
            "WI-002 is defined twice in .sdd/PLAN.md",
        )

    def test_rule_05_header_line(self):
        good = tasks_file(OPEN)
        line = "**Completed Work Items:** WI-001\n"
        cases = {
            "missing": good.replace(line, ""),
            "repeated": good.replace(line, line + "\n" + line),
            "malformed": good.replace(line, "**Completed Work Items:** WI-001 and more\n"),
            "empty": good.replace(line, "**Completed Work Items:**\n"),
        }
        for label, text in cases.items():
            with self.subTest(label):
                self.write(tasks=text)
                self.assert_fails(
                    ".sdd/TASKS.md needs exactly one line '**Completed Work Items:** WI-nnn, ...' or 'none'"
                )

    def test_rule_06_header_differs_from_changelog(self):
        prefix = "Completed Work Items line differs from .sdd/CHANGELOG.md: "
        for header, difference in (
            ("WI-009", "missing WI-001; not in the changelog: WI-009"),
            ("none", "missing WI-001"),
            ("WI-001, WI-001", "repeated WI-001"),
        ):
            with self.subTest(header):
                self.write(tasks=tasks_file(OPEN, header))
                self.assert_fails(prefix + difference)

    def test_rule_07_in_both_files_skips_rules_8_and_9(self):
        leftover = work_item("001", task("001", done=True, parent="WI-001"), done=True)
        self.write(tasks=tasks_file(OPEN + leftover))
        self.assert_fails("WI-001 is in .sdd/CHANGELOG.md but still has a section in .sdd/TASKS.md: remove the section")

    def test_rule_08_every_task_checked(self):
        tasks = task("002", done=True) + task("003", done=True)
        for done in (False, True):
            with self.subTest(work_item_checked=done):
                self.write(tasks=tasks_file(work_item("002", tasks, done)))
                self.assert_fails("Every task of WI-002 is checked: move it to .sdd/CHANGELOG.md")

    def test_rule_09_checked_work_item(self):
        self.write(tasks=tasks_file(work_item("002", task("002", done=True) + task("003"), done=True)))
        self.assert_fails("WI-002 is checked but TASK-003 is not")
        self.write(tasks=tasks_file(work_item("002", done=True)))
        self.assert_fails("WI-002 is checked but has no tasks")

    def test_rule_10_done_box(self):
        self.write(tasks=tasks_file(OPEN.replace(box(False), "", 1)))
        self.assert_fails("WI-002 needs exactly one '- [ ] **Done**' line")
        self.write(tasks=tasks_file(work_item("002", task("002") + task("003").replace(box(False), box(False) * 2))))
        self.assert_fails("TASK-003 needs exactly one '- [ ] **Done**' line")

    def test_rule_11_task_placement(self):
        self.write(tasks=tasks_file(task("004") + work_item("002", task("003", parent="WI-001"))))
        self.assert_fails(
            "TASK-004 is not under a Work Item",
            "TASK-003 is under WI-002 but its Work Item field says 'WI-001'",
        )
        self.write(tasks=tasks_file(work_item("002", task("003").replace("- **Work Item:** WI-002\n", ""))))
        self.assert_fails("TASK-003 is under WI-002 but its Work Item field says ''")

    def test_rule_12_changelog_fields(self):
        where = "WI-001 in .sdd/CHANGELOG.md: "
        for name in FIELDS:
            with self.subTest(missing=name):
                self.write(changelog=closed(**{name: None}))
                self.assert_fails(where + "missing field '%s'" % name)
            with self.subTest(repeated=name):
                self.write(changelog=closed() + "- **%s:** %s\n" % (name, FIELDS[name]))
                self.assert_fails(where + "repeated field '%s'" % name)
        links = "#n or https:// links, comma separated; 'none' only for FR-001"
        for name, value, expected in (
            ("FR", "FR-1", "one FR-nnn"),
            ("Tasks", "TASK-001 TASK-002", "TASK-nnn, comma separated"),
            ("Acceptance criteria", "AC-1", "AC-FRnnn-nn, comma separated"),
            ("PRs", "12", links),
            ("Completed", "2026-13-01", "a YYYY-MM-DD date"),
            ("Completed", "20260115", "a YYYY-MM-DD date"),
            ("Evidence", "none", "text other than 'none'"),
            ("Evidence", "", "text other than 'none'"),
        ):
            with self.subTest(field=name, value=value):
                self.write(changelog=closed(**{name: value}))
                self.assert_fails(where + "invalid %s '%s' (expected %s)" % (name, value, expected))
        with self.subTest("PRs none with FR-002"):
            self.write(changelog=closed(FR="FR-002", PRs="none"))
            self.assert_fails(where + "invalid PRs 'none' (expected %s)" % links)
        for prs in ("none", "#1, https://example.test/pull/2"):
            with self.subTest(valid=prs):
                self.write(changelog=closed(PRs=prs))
                self.assert_passes(1, 1)

    def test_rule_13_not_in_plan(self):
        self.write(plan="# Plan\n")
        self.assert_fails("WI-001 has no section in .sdd/PLAN.md", "WI-002 has no section in .sdd/PLAN.md")

    def test_rule_14_plan_status(self):
        good = "**Status:** in progress\n"
        for label, line in (("missing", ""), ("repeated", good * 2), ("unknown", "**Status:** started\n")):
            with self.subTest(label):
                self.write(plan=PLAN.replace(good, line))
                self.assert_fails("WI-002 in .sdd/PLAN.md needs one Status: pending, in progress, or done")

    def test_rule_15_status_matches_changelog(self):
        self.write(plan=PLAN.replace("** done", "** pending").replace("** in progress", "** done"))
        self.assert_fails(
            "WI-001 is in .sdd/CHANGELOG.md but its Status in .sdd/PLAN.md is 'pending'",
            "WI-002 is 'done' in .sdd/PLAN.md but is not in .sdd/CHANGELOG.md",
        )

    # 4
    def test_work_item_without_tasks_passes(self):
        self.write(tasks=tasks_file(work_item("002")))
        self.assert_passes(1, 1)

    def test_work_item_only_in_plan_passes(self):
        for status in ("pending", "in progress"):
            with self.subTest(status):
                self.write(plan=PLAN + planned("003", status))
                self.assert_passes(1, 1)

    def test_no_open_work_items_passes(self):
        self.write(tasks=tasks_file(""), plan=planned("001", "done"))
        self.assert_passes(1, 0)

    def test_nothing_closed_passes(self):
        self.write(tasks=tasks_file(OPEN, "none"), plan=planned("002", "pending"), changelog="# Changelog\n")
        self.assert_passes(0, 1)

    # 5
    def test_code_fences_are_ignored(self):
        example = work_item("009", task("009", done=True), done=True) + "**Completed Work Items:** WI-009\n"
        for fence, inner in (("```", "~~~"), ("~~~~", "~~~")):
            with self.subTest(fence):
                block = "%stext\n%s\n%s%s\n" % (fence, inner, example, fence)
                self.write(tasks=tasks_file(OPEN + block), plan=PLAN + block, changelog=CHANGELOG + block)
                self.assert_passes(1, 1)

    def test_indented_backticks_are_not_a_fence(self):
        self.write(tasks=tasks_file(OPEN + "    ```\n\n" + work_item("003", task("004", done=True, parent="WI-003"))),
                   plan=PLAN + planned("003", "pending"))
        self.assert_fails("Every task of WI-003 is checked: move it to .sdd/CHANGELOG.md")

    def test_unclosed_fence_fails(self):
        self.write(plan=PLAN + "   ```text\nhidden\n")
        self.assert_fails(".sdd/PLAN.md:13: code fence is never closed")

    def test_headings_that_only_mention_an_id_pass(self):
        self.write(tasks=tasks_file(OPEN + "#### Follow-up for TASK-002\n"), plan=PLAN + "## Notes on WI-002\n")
        self.assert_passes(1, 1)

    def test_lowercase_and_decorated_ids_are_malformed(self):
        self.write(plan=PLAN + "### wi-003 — Lower\n\n### **WI-004** — Bold\n")
        self.assert_fails(*(
            ".sdd/PLAN.md:%d: malformed heading '%s' (expected '### WI-nnn — Title')" % case
            for case in ((13, "### wi-003 — Lower"), (15, "### **WI-004** — Bold"))
        ))

    def test_only_ascii_digits_count(self):
        digits = "\u0660\u0660\u0663"
        self.write(plan=PLAN + "### WI-%s — Other digits\n" % digits)
        self.assert_passes(1, 1)
        self.write(changelog=closed(PRs="#\u0661"))
        self.assert_fails(
            "WI-001 in .sdd/CHANGELOG.md: invalid PRs '#\u0661' "
            "(expected #n or https:// links, comma separated; 'none' only for FR-001)"
        )

    def test_fences_opened_on_list_lines(self):
        finished = work_item("003", task("004", done=True, parent="WI-003"))
        for marker, pad, mark in (("- ", "  ", "```"), ("1. ", "   ", "~~~"), ("    * ", "      ", "```")):
            with self.subTest(marker):
                block = "%s%sbash\n%s- [x] **Done**\n%s%s\n" % (marker, mark, pad, pad, mark)
                self.write(tasks=tasks_file(OPEN + block))
                self.assert_passes(1, 1)
                self.write(tasks=tasks_file(OPEN + block + "\n" + finished + block), plan=PLAN + planned("003", "pending"))
                self.assert_fails("Every task of WI-003 is checked: move it to .sdd/CHANGELOG.md")

    def test_backticks_in_the_info_string_do_not_open_a_fence(self):
        self.write(tasks=tasks_file(OPEN + "``` `inline` ```\n"))
        self.assert_passes(1, 1)

    def test_heading_without_id_ends_the_task_section(self):
        self.write(tasks=tasks_file(OPEN + "### Notes\n\n- **Work Item:** WI-009\n"))
        self.assert_passes(1, 1)

    # 6
    def test_independent_mistakes_are_all_reported(self):
        self.write(tasks=tasks_file(work_item("002", task("003", done=True))), changelog=closed(Evidence=None))
        self.assert_fails(
            "Every task of WI-002 is checked: move it to .sdd/CHANGELOG.md",
            "WI-001 in .sdd/CHANGELOG.md: missing field 'Evidence'",
        )


SECTION = (
    "# Constitution\n\n## Interface design\n\n"
    '- Every screen view names what it covers in its `<meta name="sdd-covers">` element.\n'
)
SPEC = "# Specification\n\n" + "".join(
    "### FR-00%d — Requirement\n\n%s- **AC-FR00%d-01:** it works\n\n"
    % (number, "**Interface:** %s\n\n" % line if line else "", number)
    for number, line in ((1, ""), (2, "yes"), (3, "no"))
)


def design_item(number, work=None, status="done", parent="FR-002", depends="none", more=""):
    line = "**Interface work:** %s\n" % work if work else ""
    return "### WI-%s — Item\n\n**Parent:** %s\n%s**Depends on:** %s\n%s**Status:** %s\n\n" % (
        number, parent, more, depends, line, status
    )


def design_plan(design="done", code="done", depends="WI-007", extra=""):
    return (
        "# Plan\n\n"
        + design_item("006", parent="FR-001", status="pending")
        + design_item("007", "design", design)
        + design_item("008", "code", code, depends=depends)
        + extra
    )


def html(body="", covers=None):
    meta = "" if covers is None else '<meta name="sdd-covers" content="%s">\n' % covers
    return "<!DOCTYPE html>\n<html>\n<head>\n%s</head>\n<body>\n%s\n</body>\n</html>\n" % (meta, body)


PAGE_A = "docs/design/screens/a.html"
PAGE_B = "docs/design/screens/b.html"
INDEX = "docs/design/index.html"
CHOICES = "docs/design/design-choices.html"
DECISIONS = "docs/design/decisions.md"


def row(page, status="approved", who="Product owner", when="2026-01-15"):
    return "| `%s` | %s | %s | %s |\n" % (page, status, who, when)


def decisions(*rows):
    return "# Decisions\n\n## Approval\n\n| Page | Status | Approved by | Approved on |\n| :- | :- | :- | :- |\n" + "".join(rows)


INDEX_ROW, CHOICES_ROW, A_ROW = row("index.html"), row("design-choices.html"), row("screens/a.html")
PENDING_A = row("screens/a.html", "pending", "N/A", "N/A")
PASSED = "[PASS] Interface design: 3 pages, 1 of them screen views."
NOTHING = "[PASS] Interface design: nothing to check, the constitution has no such section."


def unapproved(page, items="WI-008"):
    return "%s is not approved, but interface code that depends on it has started (%s)" % (page, items)


def needs_approval(page, items="WI-008"):
    return "%s: %s needs one row with 'approved', who, and a YYYY-MM-DD date" % (unapproved(page, items), DECISIONS)


def not_covered(page, ident):
    return "%s covers '%s', which .sdd/SPEC.md does not have" % (page, ident)


def no_requirement(page):
    return "%s names no requirement in its sdd-covers element" % page


class DesignTest(unittest.TestCase):
    def setUp(self):
        self.reset()

    def reset(self):
        """A new valid project."""
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        for name, text in (
            (".sdd/constitution.md", SECTION),
            (".sdd/SPEC.md", SPEC),
            (".sdd/PLAN.md", design_plan()),
            (INDEX, html("<p>Screens</p>")),
            (CHOICES, html("<p>Colours</p>")),
            (PAGE_A, html("<p>A</p>", "US-001 FR-002 AC-FR002-01")),
            (DECISIONS, decisions(INDEX_ROW, CHOICES_ROW, A_ROW)),
        ):
            self.put(name, text)

    def path(self, name):
        return os.path.join(self.root, *name.split("/"))

    def put(self, name, text):
        write(self.path(name), text)

    def check(self, *lines, code=0):
        result = run(SCRIPT, "--root", self.root, "design")
        self.assertEqual(result.stdout.splitlines(), list(lines), result.stderr)
        self.assertEqual(result.returncode, code, result.stderr)

    def fails(self, *messages):
        self.check(*("[FAIL] " + m for m in messages), code=1)

    # 1
    def test_valid_project_passes(self):
        self.check(PASSED)
        for folder, _, names in os.walk(self.root):
            for name in names:
                path = os.path.join(folder, name)
                text = read(path)
                with open(path, "w", encoding="utf-8-sig", newline="\r\n") as handle:
                    handle.write(text)
        self.check(PASSED)

    # 2
    def test_constitution_without_the_section(self):
        shutil.rmtree(self.root)
        os.mkdir(self.root)
        for text in ("# Constitution\n", "# Constitution\n\n## Interface design\n\nOur own rules.\n"):
            with self.subTest(text):
                self.put(".sdd/constitution.md", text)
                self.check(NOTHING)

    def test_missing_files(self):
        os.remove(self.path(".sdd/SPEC.md"))
        os.remove(self.path(".sdd/PLAN.md"))
        self.fails(*(".sdd/%s not found. It is created in WI-003 (TASK-010)." % n for n in ("SPEC.md", "PLAN.md")))
        os.remove(self.path(".sdd/constitution.md"))
        self.fails(".sdd/constitution.md not found. It is created in WI-003 (TASK-009).")

    # 3
    def test_screen_views_name_known_ids(self):
        for covers, messages in (
            ("US-001 AC-FR002-01", [no_requirement(PAGE_B)]),
            (None, [no_requirement(PAGE_B)]),
            ("FR-009", [not_covered(PAGE_B, "FR-009")]),
            ("FR-003 AC-FR009-01", [not_covered(PAGE_B, "AC-FR009-01")]),
            ("FR-2", [no_requirement(PAGE_B), not_covered(PAGE_B, "FR-2")]),
        ):
            with self.subTest(covers=covers):
                self.put(PAGE_B, html("<p>B</p>", covers))
                self.fails(*messages)

    # 4
    def test_requirement_needs_a_view_once_its_design_is_done(self):
        self.put(".sdd/PLAN.md", design_plan(code="pending"))
        os.remove(self.path(PAGE_A))
        self.fails("FR-002 has an interface and WI-007 is done, but no screen view covers it")
        shutil.rmtree(self.path("docs"))
        for status in ("pending", "in progress"):
            with self.subTest(status):
                self.put(".sdd/PLAN.md", design_plan(design=status, code="pending"))
                self.check("[PASS] Interface design: 0 pages, 0 of them screen views.")

    # 5
    def test_malformed_pages(self):
        for text, message in (
            ("<body>\n<p>a\n</body>\n", "3: unexpected </body>: <p> from line 2 is open"),
            ("<ul>\n<li>a</ul>\n", "2: unexpected </ul>: <li> from line 2 is open"),
            ("<p>a</p>\n</p>\n", "2: unexpected </p>: nothing is open"),
            ("<b><i>x</b></i>\n", "1: unexpected </b>: <i> from line 1 is open"),
            ("<body>\n<div/>\n</body>\n", "2: <div/> does not close the element: write </div>"),
            ("<main>\n<p>a</p>\n", "1: <main> is never closed"),
        ):
            for name in (CHOICES, INDEX):
                with self.subTest(text=text, name=name):
                    self.reset()
                    self.put(name, text)
                    self.fails("%s:%s" % (name, message))

    def test_unfinished_markup(self):
        # The line and the wording depend on the Python version.
        for text in ("<p>a</p>\n<!-- open\n", "<p>a</p>\n<![x[\n"):
            with self.subTest(text):
                self.put(INDEX, "<body>\n" + text)
                result = run(SCRIPT, "--root", self.root, "design")
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertTrue(result.stdout.startswith("[FAIL] %s:" % INDEX), result.stdout + result.stderr)

    def test_accepted_markup(self):
        body = (
            '<br><br/><img src="a.png"><hr />\n'
            '<svg viewBox="0 0 1 1"><g><path/></g><rect/></svg><svg/>\n'
            "<script>var a = '</p>';</script>\n"
            "<!-- <p> -->\n"
            "<textarea><p></textarea><title>a <b> c</title>\n"
            "<DIV><P>a</p></Div>"
        )
        self.put(INDEX, html(body))
        self.check(PASSED)

    # 6
    def test_started_code_needs_approved_pages(self):
        a, choices = needs_approval(PAGE_A), needs_approval(CHOICES)
        base = (INDEX_ROW, CHOICES_ROW)
        cases = {
            "pending": (decisions(*base, PENDING_A), [a]),
            "no choices row": (decisions(INDEX_ROW, A_ROW), [choices]),
            "no decisions": (None, [choices, a]),
            "approver N/A": (decisions(*base, row("screens/a.html", who="N/A")), [a]),
            "approver empty": (decisions(*base, row("screens/a.html", who="")), [a]),
            "no such date": (decisions(*base, row("screens/a.html", when="2026-02-30")), [a]),
            "two rows": (decisions(*base, A_ROW, A_ROW), [a]),
            "fenced": (decisions(*base) + "```text\n" + A_ROW + "```\n", [a]),
            "other section": (decisions(*base) + "\n## Answers\n\n" + A_ROW, [a]),
        }
        for status in ("in progress", "done"):
            for label, (text, messages) in cases.items():
                with self.subTest(label, status=status):
                    self.reset()
                    self.put(".sdd/PLAN.md", design_plan(code=status))
                    if text is None:
                        os.remove(self.path(DECISIONS))
                    else:
                        self.put(DECISIONS, text)
                    self.fails(*messages)

    def test_approval_row_indented_up_to_three_spaces(self):
        self.put(DECISIONS, decisions(INDEX_ROW, CHOICES_ROW, "   " + A_ROW))
        self.check(PASSED)
        self.put(DECISIONS, decisions(INDEX_ROW, CHOICES_ROW, "    " + A_ROW))
        self.fails(needs_approval(PAGE_A))

    def test_pending_code_needs_no_approval(self):
        self.put(".sdd/PLAN.md", design_plan(code="pending"))
        self.put(DECISIONS, decisions(INDEX_ROW, CHOICES_ROW, PENDING_A))
        self.check(PASSED)

    def test_one_message_per_page(self):
        self.put(".sdd/PLAN.md", design_plan(extra=design_item("009", "code", "in progress", depends="WI-007")))
        self.put(DECISIONS, decisions(INDEX_ROW, CHOICES_ROW, PENDING_A))
        self.fails(needs_approval(PAGE_A, "WI-008, WI-009"))

    # 7
    def test_code_started_before_its_design_is_done(self):
        self.put(DECISIONS, decisions(INDEX_ROW, CHOICES_ROW, PENDING_A))
        for depends in ("WI-007", "none"):
            with self.subTest(depends=depends):
                self.put(".sdd/PLAN.md", design_plan("in progress", "in progress", depends))
                self.fails(needs_approval(PAGE_A))

    # 8
    def test_redesign_allows_pages_set_back_to_pending(self):
        self.put(DECISIONS, decisions(INDEX_ROW, CHOICES_ROW, PENDING_A))
        self.put(".sdd/PLAN.md", design_plan(extra=design_item("012", "design", "in progress")))
        self.check("[SKIP] %s: allowed while WI-012 is in progress" % unapproved(PAGE_A), PASSED)
        self.put(".sdd/PLAN.md", design_plan(extra=design_item("012", "design", "done")))
        self.fails(needs_approval(PAGE_A))

    def test_redesign_excuses_only_the_pages_of_its_requirements(self):
        self.put(DECISIONS, decisions(INDEX_ROW, row("design-choices.html", "pending", "N/A", "N/A"), PENDING_A))
        skip = "[SKIP] %s: allowed while WI-012 is in progress"
        other = design_item("012", "design", "in progress", "FR-003")
        self.put(".sdd/PLAN.md", design_plan(extra=other))
        self.check(skip % unapproved(CHOICES), "[FAIL] " + needs_approval(PAGE_A), code=1)
        also = design_item("012", "design", "in progress", "FR-003", more="**Also covers:** FR-002\n")
        self.put(".sdd/PLAN.md", design_plan(extra=also))
        self.check(skip % unapproved(CHOICES), skip % unapproved(PAGE_A), PASSED)

    # 9
    def test_screens_older_than_the_section(self):
        self.put(".sdd/SPEC.md", SPEC + "### FR-004 — Old\n\n**Interface:** yes\n")
        note = (
            "[SKIP] FR-004 has an interface but no screen view and no design Work Item: "
            "right only if its screens are older than the Interface design section and unchanged"
        )
        self.check(note, PASSED)
        self.put(".sdd/PLAN.md", design_plan(extra=design_item("009", "code", "in progress", "FR-004")))
        self.check(note, "[FAIL] WI-009 is 'in progress' but no screen view covers its requirements", code=1)

    def test_started_code_needs_a_view_for_each_requirement_without_design(self):
        self.put(".sdd/SPEC.md", SPEC + "### FR-004 — Old\n\n**Interface:** yes\n")
        note = (
            "[SKIP] FR-004 has an interface but no screen view and no design Work Item: "
            "right only if its screens are older than the Interface design section and unchanged"
        )
        item = design_item("009", "code", "in progress", depends="WI-007", more="**Also covers:** FR-004\n")
        self.put(".sdd/PLAN.md", design_plan(extra=item))
        self.check(note, "[FAIL] WI-009 is 'in progress' but no screen view covers FR-004", code=1)

    def test_pending_design_does_not_excuse_unapproved_pages(self):
        self.put(DECISIONS, decisions(INDEX_ROW, CHOICES_ROW, PENDING_A))
        self.put(".sdd/PLAN.md", design_plan(extra=design_item("012", "design", "pending")))
        self.fails(needs_approval(PAGE_A))

    # 10
    def test_requirement_lines(self):
        line = ".sdd/SPEC.md needs one line '**Interface:** yes' or '**Interface:** no'"
        for label, old, new in (
            ("missing", "**Interface:** no\n", ""),
            ("invalid", "**Interface:** no", "**Interface:** maybe"),
            ("repeated", "**Interface:** no\n", "**Interface:** no\n**Interface:** no\n"),
        ):
            with self.subTest(label):
                self.put(".sdd/SPEC.md", SPEC.replace(old, new))
                self.fails("FR-003 in " + line)

    def test_work_item_lines(self):
        line = (
            "WI-009 in .sdd/PLAN.md needs one line '**Interface work:**' with design, code, or none "
            "(earlier only if it started before the Interface design section was turned on)"
        )
        cited = "**Acceptance criteria:** AC-FR001-01\n"
        for work, status, more in (
            (None, "pending", ""),
            (None, "in progress", ""),
            (None, "pending", cited),
            (None, "in progress", cited),
            ("ui", "pending", ""),
            ("ui", "done", ""),
            ("earlier", "pending", ""),
        ):
            with self.subTest(work=work, status=status, more=more):
                self.put(".sdd/PLAN.md", design_plan(extra=design_item("009", work, status, more=more)))
                self.fails(line)

    def test_work_items_that_are_not_checked_are_listed(self):
        note = "[SKIP] Not checked, right only if started before the Interface design section was turned on: "
        for work, status in ((None, "done"), ("earlier", "in progress"), ("earlier", "done")):
            with self.subTest(work=work, status=status):
                self.put(".sdd/PLAN.md", design_plan(extra=design_item("009", work, status)))
                self.check(note + "WI-009", PASSED)
        two = design_item("009", None, "done") + design_item("010", "earlier", "in progress")
        self.put(".sdd/PLAN.md", design_plan(extra=two))
        self.check(note + "WI-009, WI-010", PASSED)

    # 11
    def test_page_that_is_not_utf8(self):
        with open(self.path(INDEX), "wb") as handle:
            handle.write(b"\xff")
        self.fails(INDEX + " is not valid UTF-8 (byte 0).")


class FreshForkTest(unittest.TestCase):
    """The shipped memory files after TASK-010, checked by the copy TASK-015 installs."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        texts = {name: read(os.path.join(MEMORY, name)) for name in NAMES}
        tasks = texts["TASKS.md"]
        for number in ("001", "002", "003"):
            tasks, _ = take_section(tasks, number)
            texts["CHANGELOG.md"] += "\n" + closed(number, PRs="none")
            head, tail = texts["PLAN.md"].split("### WI-%s " % number)
            texts["PLAN.md"] = head + "### WI-%s " % number + tail.replace("**Status:** pending", "**Status:** done", 1)
        texts["TASKS.md"] = tasks.replace("**Completed Work Items:** none", "**Completed Work Items:** WI-001, WI-002, WI-003", 1)
        for name, text in texts.items():
            write(os.path.join(self.root, ".sdd", name), text)
        self.script = os.path.join(self.root, "scripts", "validate_sdd.py")
        os.mkdir(os.path.dirname(self.script))
        shutil.copy(SCRIPT, self.script)

    def check(self, expected, code):
        result = run(self.script, "tracking", cwd=self.root)
        self.assertEqual(result.stdout, expected + "\n", result.stderr)
        self.assertEqual(result.returncode, code)

    def test_copy_passes_then_enforces_closing(self):
        self.check("[PASS] Work Item tracking: 3 closed, 3 open.", 0)
        path = os.path.join(self.root, ".sdd", "TASKS.md")
        rest, section = take_section(read(path), "004")
        # Check every task box; the Work Item box, which comes first, stays open.
        first, others = section.split("- [ ] **Done**", 1)
        section = first + "- [ ] **Done**" + others.replace("- [ ] **Done**", "- [x] **Done**")
        write(path, rest.replace("## WI-005 ", section + "## WI-005 ", 1))
        self.check("[FAIL] Every task of WI-004 is checked: move it to .sdd/CHANGELOG.md", 1)

        tasks, _ = take_section(read(path), "004")
        write(path, tasks.replace("WI-001, WI-002, WI-003", "WI-001, WI-002, WI-003, WI-004", 1))
        changelog = os.path.join(self.root, ".sdd", "CHANGELOG.md")
        write(changelog, read(changelog) + "\n" + closed("004"))
        plan = os.path.join(self.root, ".sdd", "PLAN.md")
        head, tail = read(plan).split("### WI-004 ")
        write(plan, head + "### WI-004 " + tail.replace("**Status:** pending", "**Status:** done", 1))
        self.check("[PASS] Work Item tracking: 4 closed, 2 open.", 0)

    def filled_design_project(self, interface):
        """A fork after TASK-010, with two product requirements that have an interface."""
        project = Project(self)
        project.set("ui.has_interface", interface)
        result = project.run("render")
        self.assertEqual(result.returncode, 0, result.stdout)
        shutil.copy(os.path.join(project.dir, ".sdd", "constitution.md"), os.path.join(self.root, ".sdd"))
        requirements = "".join(
            "\n### FR-%s — Product\n\n**Interface:** yes\n\n- **AC-FR%s-01:** it works\n" % (n, n) for n in ("002", "004")
        )
        write(os.path.join(self.root, ".sdd", "SPEC.md"), read(os.path.join(MEMORY, "SPEC.md")) + requirements)
        self.fill_interface_design_shapes()

    def check_design(self, expected):
        result = run(self.script, "design", cwd=self.root)
        self.assertEqual(result.stdout, expected + "\n", result.stderr)
        self.assertEqual(result.returncode, 0)

    def test_design_passes_with_the_section_and_the_shipped_pages(self):
        self.filled_design_project("true")
        self.check_design("[PASS] Interface design: 0 pages, 0 of them screen views.")
        shutil.copytree(os.path.join(SKILL_DIR, "templates", "design"), os.path.join(self.root, "docs", "design"))
        self.check_design("[PASS] Interface design: 3 pages, 1 of them screen views.")

    def test_design_checks_nothing_without_the_section(self):
        self.filled_design_project("false")
        self.check_design(NOTHING)

    def test_filled_interface_design_shapes_pass(self):
        self.fill_interface_design_shapes()
        self.check("[PASS] Work Item tracking: 3 closed, 4 open.", 0)

    def fill_interface_design_shapes(self):
        # TASK-010 replaces each template section with its fenced Work Item.
        for name, end in (("PLAN.md", "\n## Planning rules\n"), ("TASKS.md", None)):
            path = os.path.join(self.root, ".sdd", name)
            text = read(path)
            start = text.index("\n## Interface design Work Item\n")
            stop = len(text) if end is None else text.index(end)
            shape = text[start:stop].split("\n```text\n")[1].split("\n```\n")[0]
            write(path, text[:start] + "\n" + shape + "\n" + text[stop:])

    def test_rendered_constitution_names_the_check(self):
        project = Project(self)
        result = project.run("render")
        self.assertEqual(result.returncode, 0, result.stdout)
        rendered = read(os.path.join(project.dir, ".sdd", "constitution.md"))
        self.assertIn("`scripts/validate_sdd.py tracking`", rendered)


SKILL_DIR = os.path.dirname(MEMORY)
TRIGGERS = ("on pull requests", "on pushes to the integration branch")
PYTHON_SETUP = "a CI job that runs it sets up Python 3.10 or later if it does not already have it"
# (file, start of the one line that carries the instruction, what that line must say)
WIRING = (
    ("memory/TASKS.md", "- **Action:** During initialization, this task is the only place configuration questions", (
        "Propose `python scripts/validate_sdd.py tracking` and `python scripts/validate_sdd.py design` as two of the gates",
    )),
    ("memory/TASKS.md", "- **Action:** Create or update `.sdd/SPEC.md`", (
        "record all three in `.sdd/CHANGELOG.md`",
        '`python "$SKILL_DIR/scripts/validate_sdd.py" tracking`, and `python "$SKILL_DIR/scripts/validate_sdd.py" design`; all three must pass',
    )),
    ("memory/TASKS.md", "- **Action:** Create `scripts/init.sh`", (
        "Copy `$SKILL_DIR/scripts/validate_sdd.py` to `scripts/validate_sdd.py`",
        "run `python scripts/validate_sdd.py tracking` and `python scripts/validate_sdd.py design` as CI steps",
        PYTHON_SETUP,
    ) + TRIGGERS),
    ("memory/PLAN.md", "Create the automation needed", (
        "Copy `validate_sdd.py` from the skill to `scripts/`",
        "run `python scripts/validate_sdd.py tracking` and `python scripts/validate_sdd.py design` in CI",
    ) + TRIGGERS),
    ("SKILL.md", "Create the approved folders", (
        "copy `validate_sdd.py` to `scripts/`",
        "run its `tracking` and `design` modes in CI",
        PYTHON_SETUP,
    ) + TRIGGERS),
    ("../../README.md", "Create the approved folders", (
        "copy `validate_sdd.py` to `scripts/`",
        "run its `tracking` and `design` modes in CI",
        PYTHON_SETUP,
    ) + TRIGGERS),
)


class WiringInstructionsTest(unittest.TestCase):
    """The agent wires the check into a fork from these lines alone."""

    def test_instructions_copy_the_script_and_run_it_in_ci(self):
        for name, start, phrases in WIRING:
            lines = [line for line in read(os.path.join(SKILL_DIR, name)).splitlines() if line.startswith(start)]
            self.assertEqual(len(lines), 1, (name, start))
            for phrase in phrases:
                with self.subTest(file=name, phrase=phrase):
                    self.assertIn(phrase, lines[0])


if __name__ == "__main__":
    unittest.main()
