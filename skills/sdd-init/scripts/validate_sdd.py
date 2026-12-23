#!/usr/bin/env python3
"""Check a project's SDD objects. Standalone on purpose: forks copy this one file.

Usage: validate_sdd.py [--root DIR] {tracking,design}

tracking checks that .sdd/TASKS.md, .sdd/PLAN.md and .sdd/CHANGELOG.md agree on
which Work Items are open and which are closed.

design checks the pages in docs/design/ against .sdd/SPEC.md, .sdd/PLAN.md and
the approvals in docs/design/decisions.md. It checks nothing when the
constitution has no "Interface design" section.

Exit code 1 means a [FAIL] line was printed. Text inside code fences is never read.
"""

import argparse
import datetime
import os
import re
import sys
from html.parser import HTMLParser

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
# Only the constitution's "Interface design" section holds this text.
DESIGN_RULE = '<meta name="sdd-covers">'
DECISIONS = "docs/design/decisions.md"
CHOICES = "docs/design/design-choices.html"
INTERFACE = re.compile(r"\*\*Interface:\*\*(.*)")
INTERFACE_WORK = re.compile(r"\*\*Interface work:\*\*(.*)")
DEPENDS = re.compile(r"\*\*Depends on:\*\*(.*)")
COVERED = re.compile(r"\*\*(?:Parent|Also covers|Acceptance criteria):\*\*(.*)")
REQUIREMENT_HEADING = re.compile(r"[\W_]*(FR-[0-9]{3})(?![0-9])")
CRITERION = re.compile(r"\bAC-FR[0-9]{3}-[0-9]{2}\b")
APPROVAL_ROW = re.compile(r" {0,3}\|\s*`([^`]+)`\s*\|([^|]*)\|([^|]*)\|([^|]*)\|")
# Elements that never have an end tag.
VOID = frozenset("area base br col embed hr img input link meta source track wbr".split())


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


def visible_lines(path, text, errors):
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
        errors.append("%s:%d: code fence is never closed" % (path, opened))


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
    for number, line in visible_lines(".sdd/" + name, text, errors):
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


def read_text(root, path, errors):
    """The text of an existing file; "" and an error when it is not UTF-8."""
    with open(os.path.join(root, path), "rb") as handle:
        data = handle.read()
    try:
        return data.decode("utf-8").lstrip("\ufeff")
    except UnicodeDecodeError as error:
        errors.append("%s is not valid UTF-8 (byte %d)." % (path, error.start))
        return ""


def read_files(root, names, errors):
    texts = {}
    for name in names:
        if os.path.isfile(os.path.join(root, ".sdd", name)):
            texts[name] = read_text(root, ".sdd/" + name, errors)
        else:
            task = "TASK-009" if name == "constitution.md" else "TASK-010"
            errors.append(".sdd/%s not found. It is created in WI-003 (%s)." % (name, task))
    return texts


def tracking(root):
    """(failure messages, closed Work Item count, open Work Item count)."""
    errors = []
    texts = read_files(root, FILES, errors)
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


class Page(HTMLParser):
    """The IDs a page covers and its first unbalanced tag."""

    # Their content is text. Older Python versions read tags in the last two.
    CDATA_CONTENT_ELEMENTS = ("script", "style", "textarea", "title")

    def __init__(self, text):
        super().__init__()
        self.covers, self.open, self.error = [], [], None
        try:
            self.feed(text)
            self.close()
        except AssertionError as error:  # raised for a broken "<![" declaration
            self.fail(str(error))
        if self.open:
            self.fail("<%s> is never closed" % self.open[-1][0], self.open[-1][1])

    def fail(self, message, line=None):
        self.error = self.error or (line or self.getpos()[0], message)

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "meta" and values.get("name") == "sdd-covers":
            self.covers += (values.get("content") or "").split()
        if tag not in VOID:
            self.open.append((tag, self.getpos()[0]))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.open.pop()
            # Browsers ignore the slash, except inside a drawing.
            if tag not in ("svg", "math") and not any(name in ("svg", "math") for name, _ in self.open):
                self.fail("<%s/> does not close the element: write </%s>" % (tag, tag))

    def handle_endtag(self, tag):
        if self.open and self.open[-1][0] == tag:
            self.open.pop()
        else:
            inside = "<%s> from line %d is open" % self.open[-1] if self.open else "nothing is open"
            self.fail("unexpected </%s>: %s" % (tag, inside))


def read_pages(root, errors):
    """{path from the project root: Page} for every HTML file in docs/design/."""
    pages = {}
    for folder, _, names in os.walk(os.path.join(root, "docs", "design")):
        for name in names:
            if name.lower().endswith(".html"):
                path = os.path.relpath(os.path.join(folder, name), root).replace(os.sep, "/")
                page = pages[path] = Page(read_text(root, path, errors))
                if page.error:
                    errors.append("%s:%d: %s" % (path, *page.error))
    return dict(sorted(pages.items()))


def read_requirements(text, errors):
    """({FR ID: values of its Interface lines}, the acceptance-criteria IDs in the text)."""
    found, criteria, current, depth = {}, set(), None, 0
    for _, line in visible_lines(".sdd/SPEC.md", text, errors):
        criteria.update(CRITERION.findall(line))
        heading = HEADING.fullmatch(line)
        if heading:
            named = REQUIREMENT_HEADING.match(heading.group(2))
            if named:
                current, depth = named.group(1), len(heading.group(1))
                found.setdefault(current, [])
            elif len(heading.group(1)) <= depth:
                current = None
        match = INTERFACE.fullmatch(line)
        if match and current:
            found[current].append(match.group(1).strip())
    return found, criteria


def approved_pages(root, errors):
    """The pages whose one row in the Approval table holds a complete approval."""
    if not os.path.isfile(os.path.join(root, DECISIONS)):
        return set()
    rows, inside = {}, False
    for _, line in visible_lines(DECISIONS, read_text(root, DECISIONS, errors), errors):
        heading = HEADING.fullmatch(line)
        if heading:
            inside = heading.group(2).strip() == "Approval"
        row = APPROVAL_ROW.fullmatch(line)
        if inside and row:
            page, status, who, when = (value.strip() for value in row.groups())
            rows.setdefault("docs/design/" + page, []).append(
                status == "approved" and who not in ("", "N/A") and is_date(when)
            )
    return {page for page, complete in rows.items() if complete == [True]}


def covered(item):
    """The requirements that a Work Item of the plan names, also through its criteria."""
    return {"FR-" + number for value in item.values(COVERED) for number in re.findall(r"FR-?([0-9]{3})", value)}


def check_approvals(plan, kind, status, views, unplanned, approved, errors, notes):
    waiting = {}
    for ident, item in plan.items():
        if kind[ident] != "code" or status[ident] not in ("in progress", "done"):
            continue
        shown = [path for path, page in views.items() if covered(item) & set(page.covers)]
        if not shown:
            errors.append("%s is '%s' but no screen view covers its requirements" % (ident, status[ident]))
            continue
        for name in sorted(covered(item) & unplanned):
            errors.append("%s is '%s' but no screen view covers %s" % (ident, status[ident], name))
        depends = re.findall(r"WI-[0-9]{3}", " ".join(item.values(DEPENDS)))
        own = [other for other in depends if kind.get(other) == "design"]
        # A later design Work Item may have set approved pages back to pending.
        later = [i for i in plan if kind[i] == "design" and status[i] == "in progress" and i not in own]
        if not own or any(status[i] != "done" for i in own):
            later = []
        for path in [CHOICES] + shown:
            # design-choices.html names no requirement: it belongs to every design Work Item.
            excused = [i for i in later if path == CHOICES or covered(plan[i]) & set(views[path].covers)]
            if path not in approved:
                waiting.setdefault((path, ", ".join(excused)), []).append(ident)
    for (path, later), items in waiting.items():
        text = "%s is not approved, but interface code that depends on it has started (%s)" % (path, ", ".join(items))
        if later:
            notes.append("%s: allowed while %s is in progress" % (text, later))
        else:
            errors.append("%s: %s needs one row with 'approved', who, and a YYYY-MM-DD date" % (text, DECISIONS))


def design(root):
    """(failure messages, notes, summary)."""
    errors, notes = [], []
    constitution = read_files(root, ("constitution.md",), errors)
    if errors:
        return errors, notes, ""
    if DESIGN_RULE not in constitution["constitution.md"]:
        return errors, notes, "Interface design: nothing to check, the constitution has no such section."
    texts = read_files(root, ("SPEC.md", "PLAN.md"), errors)
    if errors:
        return errors, notes, ""
    requirements, criteria = read_requirements(texts["SPEC.md"], errors)
    plan = by_id(parse("PLAN.md", texts["PLAN.md"], errors)[0], "PLAN.md", errors)
    pages = read_pages(root, errors)
    views = {path: page for path, page in pages.items() if path.startswith("docs/design/screens/")}

    for ident, values in requirements.items():
        if ident != "FR-001" and values not in (["yes"], ["no"]):
            errors.append("%s in .sdd/SPEC.md needs one line '**Interface:** yes' or '**Interface:** no'" % ident)
    kind, status, earlier = {}, {}, []
    for ident, item in plan.items():
        values = item.values(INTERFACE_WORK)
        kind[ident], status[ident] = "".join(values), "".join(item.values(STATUS))
        started = status[ident] in ("in progress", "done")
        initial = covered(item) == {"FR-001"}
        if (values == ["earlier"] and started) or (not values and status[ident] == "done" and not initial):
            earlier.append(ident)
        elif values not in (["design"], ["code"], ["none"]) and (values or not initial):
            errors.append(
                "%s in .sdd/PLAN.md needs one line '**Interface work:**' with design, code, or none "
                "(earlier only if it started before the Interface design section was turned on)" % ident
            )
    if earlier:
        notes.append(
            "Not checked, right only if started before the Interface design section was turned on: " + ", ".join(earlier)
        )

    for path, page in views.items():
        if not any(re.fullmatch(r"FR-[0-9]{3}", ident) for ident in page.covers):
            errors.append("%s names no requirement in its sdd-covers element" % path)
        for ident in page.covers:
            if not (ident in requirements or ident in criteria or re.fullmatch(r"US-[0-9]{3}", ident)):
                errors.append("%s covers '%s', which .sdd/SPEC.md does not have" % (path, ident))

    seen = {ident for page in views.values() for ident in page.covers}
    designs = {ident: covered(plan[ident]) for ident in plan if kind[ident] == "design"}
    unplanned = set()  # an interface, but no screen view and no design Work Item
    for ident in sorted(set(requirements) - seen):
        if requirements[ident] != ["yes"]:
            continue
        owners = [item for item, names in designs.items() if ident in names]
        finished = [item for item in owners if status[item] == "done"]
        if finished:
            errors.append("%s has an interface and %s is done, but no screen view covers it" % (ident, finished[0]))
        elif not owners:
            unplanned.add(ident)
            notes.append(
                "%s has an interface but no screen view and no design Work Item: "
                "right only if its screens are older than the Interface design section and unchanged" % ident
            )
    check_approvals(plan, kind, status, views, unplanned, approved_pages(root, errors), errors, notes)
    return errors, notes, "Interface design: %d pages, %d of them screen views." % (len(pages), len(views))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check a project's SDD objects.")
    parser.add_argument("--root", default=".", help="project root (default: current directory)")
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("tracking", help="Work Item tracking in TASKS.md, PLAN.md and CHANGELOG.md")
    modes.add_parser("design", help="the pages in docs/design/ and their approvals")
    args = parser.parse_args(argv)
    # Messages quote headings, which a Windows console code page may not encode.
    sys.stdout.reconfigure(encoding="utf-8")
    if args.mode == "design":
        errors, notes, summary = design(args.root)
    else:
        errors, closed, open_count = tracking(args.root)
        notes, summary = [], "Work Item tracking: %d closed, %d open." % (closed, open_count)
    for message in notes:
        print("[SKIP] " + message)
    for message in errors:
        print("[FAIL] " + message)
    if errors:
        return 1
    print("[PASS] " + summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
