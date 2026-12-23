#!/usr/bin/env python3
"""Check a project's SDD objects. Standalone on purpose: forks copy this one file.

Usage: validate_sdd.py [--root DIR] tracking

tracking checks that .sdd/TASKS.md, .sdd/PLAN.md and .sdd/CHANGELOG.md agree on
which Work Items are open and which are closed. Exit code 1 means a [FAIL] line
was printed. Text inside code fences is never read.
"""

import argparse
import datetime
import os
import re
import sys

FILES = ("TASKS.md", "PLAN.md", "CHANGELOG.md")
STATUSES = ("pending", "in progress", "done")
HEADER = "**Completed Work Items:**"
HEADING = re.compile(r" {0,3}(#{1,6})[ \t]+(.*)")
# An opening fence is indented at most 3 spaces, or follows a list marker at any depth.
OPENING_FENCE = re.compile(r"( {0,3}|[ \t]*(?:(?:[-*+]|[0-9]{1,9}[.)])[ \t]+)+)(`{3,}|~{3,})(.*)")
CLOSING_FENCE = re.compile(r"( *)(`{3,}|~{3,})")
# An ID the heading text starts with, after any markup such as ** or [; prose that only mentions one is free.
LEADING_ID = re.compile(r"[\W_]*(WI|TASK)-[0-9]", re.IGNORECASE)
DONE_BOX = re.compile(r"- \[([ xX])\] \*\*Done\*\*")
WORK_ITEM_FIELD = re.compile(r"- \*\*Work Item:\*\*(.*)")
CHANGELOG_FIELD = re.compile(r"- \*\*([^*]+):\*\*(.*)")
STATUS = re.compile(r"\*\*Status:\*\*(.*)")


def comma_list(item):
    return re.compile(r"(?:%s)(?:, *(?:%s))*" % (item, item))


def is_date(value):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        return False
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True


LINKS = comma_list(r"#[0-9]+|https://[^\s,]+")
# name: (is the value valid, what was expected)
FIELDS = {
    "FR": (re.compile(r"FR-[0-9]{3}").fullmatch, "one FR-nnn"),
    "Tasks": (comma_list(r"TASK-[0-9]{3}").fullmatch, "TASK-nnn, comma separated"),
    "Acceptance criteria": (comma_list(r"AC-FR[0-9]{3}-[0-9]{2}").fullmatch, "AC-FRnnn-nn, comma separated"),
    "PRs": (LINKS.fullmatch, "#n or https:// links, comma separated; 'none' only for FR-001"),
    "Completed": (is_date, "a YYYY-MM-DD date"),
    "Evidence": (lambda value: value not in ("", "none"), "text other than 'none'"),
}


class Section:
    def __init__(self, ident, parent=None):
        self.ident, self.parent = ident, parent
        self.lines, self.tasks = [], []

    def values(self, pattern):
        """The stripped first group of every line of this section that matches."""
        return [m.group(1).strip() for m in map(pattern.match, self.lines) if m]


def visible_lines(name, text, errors):
    """(number, line) for every line outside code fences."""
    fence = opened = None
    deepest = 0  # the largest indent that still closes the open fence
    for number, line in enumerate(text.split("\n"), 1):
        line = line.rstrip()
        if fence:
            match = CLOSING_FENCE.fullmatch(line)
            if match and len(match.group(1)) <= deepest and match.group(2).startswith(fence):
                fence = None
            continue
        match = OPENING_FENCE.fullmatch(line)
        if match and not (match.group(2)[0] == "`" and "`" in match.group(3)):
            prefix, fence, opened = match.group(1), match.group(2), number
            # In a list item the closer is indented to the item's content.
            deepest = len(prefix) + 3 if prefix.strip() else 3
        else:
            yield number, line
    if fence:
        errors.append(".sdd/%s:%d: code fence is never closed" % (name, opened))


def parse(name, text, errors):
    """Work Item and task sections of one file, in order, plus the lines outside code fences.

    levels maps an ID kind to its heading level in this file. A section ends at the
    next heading of its own level or higher.
    """
    levels = {"WI": 3 if name == "PLAN.md" else 2}
    if name == "TASKS.md":
        levels["TASK"] = 3
    items, tasks, lines = [], [], []
    item = task = None
    for number, line in visible_lines(name, text, errors):
        lines.append(line)
        heading = HEADING.fullmatch(line)
        if not heading:
            current = task or item
            if current:
                current.lines.append(line)
            continue
        level = len(heading.group(1))
        if level <= levels["WI"]:
            item = task = None
        elif level <= levels.get("TASK", 0):
            task = None
        found = LEADING_ID.match(heading.group(2))
        if not found:
            continue
        kind = found.group(1).upper()
        kind = kind if kind in levels else "WI"
        shape = "%s %s-nnn — Title" % ("#" * levels[kind], kind)
        match = re.fullmatch(r"%s (%s-[0-9]{3}) — \S.*" % ("#" * levels[kind], kind), line)
        if not match:
            errors.append(".sdd/%s:%d: malformed heading '%s' (expected '%s')" % (name, number, line, shape))
        elif kind == "WI":
            item, task = Section(match.group(1)), None
            items.append(item)
        else:
            task = Section(match.group(1), item)
            tasks.append(task)
            if item:
                item.tasks.append(task)
    return items, tasks, lines


def by_id(sections, name, errors):
    """The first section of each ID; a second heading for an ID is an error."""
    found, repeated = {}, set()
    for section in sections:
        if section.ident not in found:
            found[section.ident] = section
        elif section.ident not in repeated:
            repeated.add(section.ident)
            errors.append("%s is defined twice in .sdd/%s" % (section.ident, name))
    return found


def done_state(section, errors):
    """True or False from the section's one Done box; None when it has not exactly one."""
    boxes = section.values(DONE_BOX)
    if len(boxes) != 1:
        errors.append("%s needs exactly one '- [ ] **Done**' line" % section.ident)
        return None
    # values() strips the group, so an empty box is "".
    return boxes[0] != ""


def check_header(lines, closed, errors):
    values = [line[len(HEADER):].strip() for line in lines if line.startswith(HEADER)]
    if len(values) != 1 or not (values[0] == "none" or comma_list(r"WI-[0-9]{3}").fullmatch(values[0])):
        errors.append(".sdd/TASKS.md needs exactly one line '%s WI-nnn, ...' or 'none'" % HEADER)
        return
    listed = re.findall(r"WI-[0-9]{3}", values[0])
    differences = [
        "%s %s" % (label, ", ".join(sorted(ids)))
        for label, ids in (
            ("missing", set(closed) - set(listed)),
            ("not in the changelog:", set(listed) - set(closed)),
            ("repeated", {i for i in listed if listed.count(i) > 1}),
        )
        if ids
    ]
    if differences:
        errors.append("Completed Work Items line differs from .sdd/CHANGELOG.md: " + "; ".join(differences))


def check_open(items, tasks, closed, errors):
    for ident, item in items.items():
        done = done_state(item, errors)
        states = {task.ident: done_state(tasks[task.ident], errors) for task in item.tasks if tasks[task.ident] is task}
        if ident in closed:
            errors.append(
                "%s is in .sdd/CHANGELOG.md but still has a section in .sdd/TASKS.md: remove the section" % ident
            )
        elif states and all(states.values()):
            errors.append("Every task of %s is checked: move it to .sdd/CHANGELOG.md" % ident)
        elif done and not item.tasks:
            errors.append("%s is checked but has no tasks" % ident)
        elif done:
            errors.extend("%s is checked but %s is not" % (ident, t) for t, state in states.items() if state is False)
    for task in tasks.values():
        if task.parent is None:
            done_state(task, errors)
            errors.append("%s is not under a Work Item" % task.ident)
            continue
        named = task.values(WORK_ITEM_FIELD)
        if named != [task.parent.ident]:
            errors.append(
                "%s is under %s but its Work Item field says '%s'"
                % (task.ident, task.parent.ident, ", ".join(named))
            )


def check_changelog(closed, errors):
    for ident, item in closed.items():
        where = "%s in .sdd/CHANGELOG.md: " % ident
        values = {name: [] for name in FIELDS}
        for match in filter(None, map(CHANGELOG_FIELD.match, item.lines)):
            if match.group(1) in values:
                values[match.group(1)].append(match.group(2).strip())
        for name, (valid, expected) in FIELDS.items():
            if not values[name]:
                errors.append(where + "missing field '%s'" % name)
            elif len(values[name]) > 1:
                errors.append(where + "repeated field '%s'" % name)
            else:
                value = values[name][0]
                # A missing or bad FR is already reported, so it does not also reject 'none'.
                exempt = name == "PRs" and value == "none" and (
                    values["FR"] == ["FR-001"] or len(values["FR"]) != 1 or not FIELDS["FR"][0](values["FR"][0])
                )
                if not (exempt or valid(value)):
                    errors.append(where + "invalid %s '%s' (expected %s)" % (name, value, expected))


def check_plan(plan, open_items, closed, errors):
    for ident in sorted(set(open_items) | set(closed)):
        if ident not in plan:
            errors.append("%s has no section in .sdd/PLAN.md" % ident)
    for ident, item in plan.items():
        statuses = item.values(STATUS)
        if len(statuses) != 1 or statuses[0] not in STATUSES:
            errors.append("%s in .sdd/PLAN.md needs one Status: pending, in progress, or done" % ident)
        elif ident in closed and statuses[0] != "done":
            errors.append(
                "%s is in .sdd/CHANGELOG.md but its Status in .sdd/PLAN.md is '%s'" % (ident, statuses[0])
            )
        elif ident not in closed and statuses[0] == "done":
            errors.append("%s is 'done' in .sdd/PLAN.md but is not in .sdd/CHANGELOG.md" % ident)


def read_files(root, errors):
    texts = {}
    for name in FILES:
        path = os.path.join(root, ".sdd", name)
        if not os.path.isfile(path):
            errors.append(".sdd/%s not found. It is created in WI-003 (TASK-010)." % name)
            continue
        with open(path, "rb") as handle:
            data = handle.read()
        try:
            texts[name] = data.decode("utf-8").lstrip("\ufeff")
        except UnicodeDecodeError as error:
            errors.append(".sdd/%s is not valid UTF-8 (byte %d)." % (name, error.start))
    return texts


def tracking(root):
    """(failure messages, closed Work Item count, open Work Item count)."""
    errors = []
    texts = read_files(root, errors)
    if errors:
        return errors, 0, 0
    parsed = {name: parse(name, texts[name], errors) for name in FILES}
    open_items = by_id(parsed["TASKS.md"][0], "TASKS.md", errors)
    tasks = by_id(parsed["TASKS.md"][1], "TASKS.md", errors)
    plan = by_id(parsed["PLAN.md"][0], "PLAN.md", errors)
    closed = by_id(parsed["CHANGELOG.md"][0], "CHANGELOG.md", errors)
    check_header(parsed["TASKS.md"][2], closed, errors)
    check_open(open_items, tasks, closed, errors)
    check_changelog(closed, errors)
    check_plan(plan, open_items, closed, errors)
    return errors, len(closed), len(open_items)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check a project's SDD objects.")
    parser.add_argument("--root", default=".", help="project root (default: current directory)")
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("tracking", help="Work Item tracking in TASKS.md, PLAN.md and CHANGELOG.md")
    args = parser.parse_args(argv)
    # Messages quote headings, which a Windows console code page may not encode.
    sys.stdout.reconfigure(encoding="utf-8")
    errors, closed, open_count = tracking(args.root)
    for message in errors:
        print("[FAIL] " + message)
    if errors:
        return 1
    print("[PASS] Work Item tracking: %d closed, %d open." % (closed, open_count))
    return 0


if __name__ == "__main__":
    sys.exit(main())
