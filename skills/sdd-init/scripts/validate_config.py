#!/usr/bin/env python3
"""
Configuration Builder, Validator, and Constitution Renderer

The constitution template (memory/constitution.md in the skill) is the contract for
the root config.yaml: every {{key}}, {{#each key}}, and {{#if key}} placeholder
is a key the project must decide. Keys inside an {{#if}} that is off need no
value or source; an empty optional key still needs its row. A root key that is
tested and never used inside its own block is a switch: exactly true or false.
One that is used inside it is a presence test: any value, or empty to leave the
block out. Using it both inside and outside is a template error. Decisions come
from the approved docs/PRODUCT.md; the source of every value is recorded in its
"Configuration Decisions" table.

Usage (from the project root; $SKILL_DIR is the directory containing SKILL.md):
    uv run --with-requirements "$SKILL_DIR/scripts/requirements.txt" python "$SKILL_DIR/scripts/validate_config.py" scaffold [--force]
    uv run --with-requirements "$SKILL_DIR/scripts/requirements.txt" python "$SKILL_DIR/scripts/validate_config.py" check
    uv run --with-requirements "$SKILL_DIR/scripts/requirements.txt" python "$SKILL_DIR/scripts/validate_config.py" render [--verify]

Modes:
    scaffold  Write a config.yaml skeleton with every required key and the
              PRODUCT.md section each one usually comes from, and append an
              empty "## Configuration Decisions" table to docs/PRODUCT.md.
    check     Fail on missing or empty keys, missing item fields, keys without
              a verifiable recorded source (all only where the {{#if}} is on),
              and recorded values that differ from config.yaml (collections as
              compact JSON).
    render    Run check, then render .sdd/constitution.md. Fails if any
              placeholder is left. --verify only compares the rendered output
              with the existing file and fails when it is out of date.

Every mode first requires an approved docs/PRODUCT.md that passes
validate_discovery.py, which also provides the PRODUCT.md section parser.

Options (before the mode):
    --template PATH   default: memory/constitution.md next to the scripts
    --config PATH     default config.yaml
    --product PATH    default docs/PRODUCT.md
"""

import argparse
import copy
import datetime
import json
import os
import re
import sys

import validate_discovery

DEFAULT_TEMPLATE = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "memory", "constitution.md")
)
# Stable names for files written into the project, which must not embed this
# machine's install path.
RUN_COMMAND = (
    'uv run --with-requirements "$SKILL_DIR/scripts/requirements.txt" '
    'python "$SKILL_DIR/scripts/validate_config.py"'
)
DEFAULT_OUTPUT = os.path.join(".sdd", "constitution.md")
DECISIONS_HEADING = validate_discovery.DECISIONS_HEADING

COMMENT_PATTERN = re.compile(r"\{\{!--.*?--\}\}\n*", re.DOTALL)
TOKEN_PATTERN = re.compile(r"\{\{\s*([#/]?)\s*([^{}]*?)\s*\}\}")
KEY_PATTERN = re.compile(r"^[a-z_][a-z0-9_]*(?:\.[a-z_][a-z0-9_]*)*$")
SOURCE_PATTERN = re.compile(r"^(?:PRODUCT\.md\s*§\s*\S.*|user,\s*\d{4}-\d{2}-\d{2})$")

NULL_VALUES = ("", "null", "~")
ROW_SPLIT = re.compile(r"(?<!\\)\|")
# Synthesized by the agent (TASK-006), so they can't be quoted from PRODUCT.md
# and must be confirmed by the user.
USER_CONFIRMED_KEYS = ("domain_sections",)

SCALAR = "scalar"
LIST = "list"
MAP = "map"

SWITCH_VALUES = ("true", "false")
# {key: (predicate, accepted_text)} for keys whose active value is restricted.
# A trailer is a whole line, so a bare "no" or "none" is a mistake.
TRAILER_RULE = (
    lambda value: len(value.split()) >= 2 and value.isprintable() and "`" not in value,
    "one full line without backticks, or empty for none",
)
# Near misses of the two special values, and answers that name no library.
NOT_A_LIBRARY = ("none", "own code", "no", "yes", "true", "false", "n/a")
# Answers that name no model.
NOT_A_MODEL = ("none", "no", "yes", "true", "false", "n/a", "cheap", "medium", "strong")
MODEL_RULE = (
    lambda value: value == value.strip() and value.isprintable() and "`" not in value and "|" not in value
    and value.lower() not in NOT_A_MODEL,
    "a model name without backticks or |",
)
KINDS_RULE = (
    lambda value: all(isinstance(kind, str) and validate_discovery.is_interface_kind(kind)
                      and "|" not in kind for kind in value)
    and len({kind.lower() for kind in value}) == len(value),
    "interface kinds such as web pages, each once, without commas, backticks or |",
)
VALUE_RULES = {
    "code_git.commit_trailer": TRAILER_RULE,
    "code_git.pr_trailer": TRAILER_RULE,
    "review.min_rounds": (
        lambda value: re.fullmatch(r"[1-9][0-9]*", value) is not None and value != "1",
        "an integer of 2 or more",
    ),
    # The value renders inside backticks.
    "long_running.progress_library": (
        lambda value: value in ("none", "own code")
        or (value == value.strip() and value.isprintable() and "`" not in value
            and value.lower() not in NOT_A_LIBRARY),
        "a library name without backticks, own code, or none",
    ),
    "agents.tiers.cheap": MODEL_RULE,
    "agents.tiers.medium": MODEL_RULE,
    "agents.tiers.strong": MODEL_RULE,
    "ui.kinds": KINDS_RULE,
}

# What the row of an empty optional key may hold.
NO_VALUE = NULL_VALUES + ("none", "[]", "{}", '""', "''")

# Where the discovery workflow records each top-level decision.
SOURCE_HINTS = {
    "project": "Dev Environment Setup / Governance & Workflow",
    "runtime": "Tech Stack Selection / Dev Environment Setup",
    "project_structure": "Dev Environment Setup",
    "naming": "Use Cases / Functional Requirements",
    "agent": "Governance & Workflow",
    "long_running": "Dev Environment Setup",
    "ui": "Executive Summary & Vision",
    "commands": "Dev Environment Setup",
    "quality": "Governance & Workflow",
    "code_git": "Governance & Workflow",
    "review": "Governance & Workflow",
    "known_constraints": "Risk Assessment / Architecture Decision Records",
    "domain_sections": "Use Cases / Functional Requirements / ADRs",
    "governance": "Governance & Workflow",
}


class TemplateError(Exception):
    pass


# ---------------------------------------------------------------------------
# Template parsing
# ---------------------------------------------------------------------------

def tokenize(template: str):
    """Split the template into text and tag tokens.

    A block tag ({{#...}} or {{/...}}) alone on its line consumes the whole
    line, so blocks do not leave blank lines behind.
    """
    template = COMMENT_PATTERN.sub("", template)
    tokens = []
    position = 0
    for match in TOKEN_PATTERN.finditer(template):
        start, end = match.start(), match.end()
        prefix, body = match.group(1), match.group(2)
        if prefix:
            line_start = template.rfind("\n", 0, start) + 1
            line_end = template.find("\n", end)
            line_end = len(template) if line_end == -1 else line_end
            if (
                line_start >= position
                and not template[line_start:start].strip()
                and not template[end:line_end].strip()
            ):
                start, end = line_start, min(line_end + 1, len(template))
        tokens.append(("text", template[position:start]))
        tokens.append((prefix or "var", body))
        position = end
    tokens.append(("text", template[position:]))
    return tokens


def parse(template: str):
    """Return a node list: ("text", s) | ("var", name) | (block, name, children)."""
    root = []
    stack = [("root", None, root)]
    for kind, body in tokenize(template):
        if kind == "text":
            if body:
                stack[-1][2].append(("text", body))
        elif kind == "var":
            stack[-1][2].append(("var", body))
        elif kind == "#":
            block, _, name = body.partition(" ")
            if block not in ("each", "if") or not name.strip():
                raise TemplateError(f"Unsupported block: {{{{#{body}}}}}")
            node = (block, name.strip(), [])
            stack[-1][2].append(node)
            stack.append(node)
        else:
            if len(stack) == 1 or stack[-1][0] != body:
                raise TemplateError(f"Unexpected closing tag: {{{{/{body}}}}}")
            stack.pop()
    if len(stack) > 1:
        raise TemplateError(f"Unclosed block: {{{{#{stack[-1][0]} {stack[-1][1]}}}}}")
    return root


def new_spec(kind):
    """uses and tests hold one guard tuple per occurrence: the enclosing {{#if}} keys."""
    return {"kind": kind, "fields": {}, "uses": [], "tests": [], "switch": False}


def is_switch(spec) -> bool:
    return spec["switch"]


def classify(required):
    """Mark the switches: tested root keys never used inside their own block."""
    for key, spec in required.items():
        if not spec["tests"]:
            continue
        inside = [key in guards for guards in spec["uses"]]
        if any(inside) and not all(inside):
            raise TemplateError(f"'{key}' is used both inside and outside its own {{{{#if {key}}}}} block")
        spec["switch"] = not any(inside)
        if spec["switch"] and spec["kind"] != SCALAR:
            raise TemplateError(
                f"'{key}' is a switch (true or false), so it cannot also be a list or mapping; "
                f"use it inside its own {{{{#if {key}}}}} block"
            )


def root_guards(guards):
    """Drop this and this.* guards: they only mean something inside their own {{#each}}."""
    return tuple(guard for guard in guards if guard != "this" and not guard.startswith("this."))


def scan(nodes, required=None, item=None, guards=()):
    """Collect {key: spec} for every root key the template uses.

    item is the spec of the enclosing {{#each}} (its "fields" receive
    {{this.field}} and {{#each this.field}} names). guards are the enclosing
    {{#if}} keys. Each occurrence records them, as a use ({{key}} and
    {{#each key}}) or a test ({{#if key}}), so that a key is needed only when
    every guard of one of its occurrences is on.

    A this or this.* guard is ignored for a root key, even when the key also has a root
    guard: we over-ask on purpose, so the key is needed although every item
    turns that block off.

    A tested root key is a presence test when it is used inside its own block
    and a switch (exactly true or false) otherwise; both is a TemplateError, and
    so is a switch used as a list or mapping.
    The switch rule applies to root keys only: {{#if this.field}} is always a
    presence test (empty or false turns it off; any other text, including "no",
    turns it on). A bare {{#if this}} records no key.
    """
    top = required is None
    if top:
        required = {}
    for node in nodes:
        kind, name = node[0], node[1]
        if kind == "text":
            continue
        if kind == "var":
            if name == "@key":
                if item is not None:
                    item["kind"] = MAP
            elif name.startswith("this."):
                if item is not None:
                    spec = item["fields"].setdefault(name[len("this."):], new_spec(SCALAR))
                    spec["uses"].append(guards)
            elif name != "this":
                if not KEY_PATTERN.match(name):
                    raise TemplateError(f"Invalid placeholder: {{{{{name}}}}}")
                required.setdefault(name, new_spec(SCALAR))["uses"].append(root_guards(guards))
            continue
        if kind == "if" and name == "this":
            scan(node[2], required, item, guards + (name,))
            continue
        default = LIST if kind == "each" else SCALAR
        if name.startswith("this."):
            if item is None:
                raise TemplateError(f"{{{{#{kind} {name}}}}} outside an each block")
            spec = item["fields"].setdefault(name[len("this."):], new_spec(default))
            own_guards = guards
        else:
            if not KEY_PATTERN.match(name):
                raise TemplateError(f"Invalid block key: {name}")
            spec = required.setdefault(name, new_spec(default))
            own_guards = root_guards(guards)
        if kind == "each":
            spec["uses"].append(own_guards)
            if spec["kind"] == SCALAR:
                spec["kind"] = LIST
            scan(node[2], required, spec, root_guards(guards))
        else:
            spec["tests"].append(own_guards)
            scan(node[2], required, item, guards + (name,))
    for spec in required.values():
        if spec["kind"] == SCALAR and spec["fields"]:
            spec["kind"] = LIST
    if top:
        classify(required)
    return required


def load_template(path: str):
    try:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
    except OSError as error:
        fail(f"cannot read template '{path}': {error}")
    try:
        nodes = parse(text)
        return nodes, scan(nodes)
    except TemplateError as error:
        fail(f"{path}: {error}")


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

def lookup(config, key):
    node = config
    for part in key.split("."):
        if not isinstance(node, dict) or part not in node:
            return False, None
        node = node[part]
    return True, node


def format_value(value, name):
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (str, int, float)) and value != "":
        return str(value)
    raise TemplateError(f"{{{{{name}}}}} needs a non-empty scalar value, got {value!r}")


def resolve(name, config, scope):
    if name == "this":
        return scope["item"]
    if name == "@key":
        return scope["key"]
    if name.startswith("this."):
        item = scope["item"]
        field = name[len("this."):]
        if not isinstance(item, dict) or field not in item:
            raise TemplateError(f"Missing field '{field}' in {scope['path']}")
        return item[field]
    found, value = lookup(config, name)
    if not found:
        raise TemplateError(f"Missing key: {name}")
    return value


def render_nodes(nodes, config, scope):
    output = []
    for node in nodes:
        kind = node[0]
        if kind == "text":
            output.append(node[1])
        elif kind == "var":
            output.append(format_value(resolve(node[1], config, scope), node[1]))
        elif kind == "if":
            if is_on(node[1], config, scope["item"]):
                output.append(render_nodes(node[2], config, scope))
        else:
            collection = resolve(node[1], config, scope)
            if isinstance(collection, dict):
                entries = list(collection.items())
            elif isinstance(collection, list):
                entries = list(enumerate(collection))
            else:
                raise TemplateError(f"{{{{#each {node[1]}}}}} needs a list or mapping")
            for key, item in entries:
                child = {"item": item, "key": key, "path": f"{node[1]}[{key}]"}
                output.append(render_nodes(node[2], config, child))
    return "".join(output)


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------

def is_empty(value) -> bool:
    if isinstance(value, str):
        return value.strip() in NULL_VALUES
    return value is None or (isinstance(value, (list, dict)) and len(value) == 0)


def is_absent(value) -> bool:
    """A value that turns its {{#if}} block off: keys inside it need no value or source.

    This does not judge switches: guard_view is what turns an invalid switch off.
    """
    return is_empty(value) or value is False or (isinstance(value, str) and value.strip() == "false")


def is_on(guard, config, item=None) -> bool:
    """Whether {{#if guard}} is on. A missing key or item field is off."""
    if guard == "this":
        value = item
    elif guard.startswith("this."):
        value = item.get(guard[len("this."):]) if isinstance(item, dict) else None
    else:
        value = lookup(config, guard)[1]
    return not is_absent(value)


def is_active(occurrences, config, item=None) -> bool:
    """Whether any occurrence has all its guards on."""
    return any(all(is_on(guard, config, item) for guard in guards) for guards in occurrences)


def needs_value(spec, config, item=None) -> bool:
    return is_active(spec["uses"], config, item)


def is_asked(spec, config, item=None) -> bool:
    """An asked key is used or tested by an active part of the template."""
    return is_active(spec["uses"] + spec["tests"], config, item)


def is_switch_value(value) -> bool:
    return isinstance(value, bool) or value in SWITCH_VALUES


def guard_view(config, required):
    """config as the guards see it: an asked, invalid switch is off.

    Its error is then the only one reported for its block. Repeats so that a
    switch inside an invalid switch's block stops being asked.
    """
    switches = [key for key, spec in required.items() if is_switch(spec)]
    view = config
    for _ in switches:
        invalid = [
            key for key in switches
            if is_asked(required[key], view) and not is_switch_value(lookup(config, key)[1])
        ]
        view = copy.deepcopy(config)
        for key in invalid:
            found, _value = lookup(view, key)
            if found:
                *parents, name = key.split(".")
                node = view
                for part in parents:
                    node = node[part]
                node[name] = "false"
    return view


def check_value(key, value, spec, config, issues):
    kind = spec["kind"]
    if kind == LIST and not isinstance(value, list):
        issues.append(f"Expected a list: {key}")
        return
    if kind == MAP and not isinstance(value, dict):
        issues.append(f"Expected a mapping: {key}")
        return
    if kind == SCALAR and isinstance(value, (list, dict)):
        issues.append(f"Expected a scalar value: {key}")
        return
    if not spec["fields"]:
        return
    items = value.items() if isinstance(value, dict) else enumerate(value)
    for item_name, item in items:
        for field, field_spec in spec["fields"].items():
            field_key = f"{key}[{item_name}].{field}"
            if not is_asked(field_spec, config, item):
                continue
            field_value = item.get(field) if isinstance(item, dict) else None
            if not needs_value(field_spec, config, item) and is_absent(field_value):
                continue
            if is_empty(field_value):
                issues.append(f"Missing field: {field_key}")
                continue
            check_value(field_key, field_value, field_spec, config, issues)


def check_required(config, required) -> list:
    issues = []
    guards = guard_view(config, required)
    for key, spec in sorted(required.items()):
        if not is_asked(spec, guards):
            continue
        found, value = lookup(config, key)
        if is_switch(spec):
            accepted = f"(accepted: {', '.join(SWITCH_VALUES)})"
            if not found:
                issues.append(f"Missing key: {key} {accepted}")
            elif not is_switch_value(value):
                issues.append(f"Invalid value for {key}: {value!r} {accepted}")
            continue
        if not needs_value(spec, guards) and (not found or is_absent(value)):
            continue
        if not found:
            issues.append(f"Missing key: {key}")
        elif is_empty(value):
            issues.append(f"Empty value: {key}")
        else:
            before = len(issues)
            check_value(key, value, spec, guards, issues)
            if key in VALUE_RULES and len(issues) == before:
                predicate, accepted_text = VALUE_RULES[key]
                if not predicate(value):
                    issues.append(f"Invalid value for {key}: {value!r} (accepted: {accepted_text})")
    return issues


# ---------------------------------------------------------------------------
# PRODUCT.md: discovery gate and Configuration Decisions table
# ---------------------------------------------------------------------------

def require_approved_product(product_path: str):
    if not os.path.isfile(product_path):
        fail(f"'{product_path}' not found. Complete WI-001 (discovery) before configuring the project.")
    with open(product_path, "r", encoding="utf-8") as f:
        product = f.read()
    failures = validate_discovery.failures(validate_discovery.validate(product))
    if failures:
        detail = "\n  ".join(f"[FAIL] {failure}" for failure in failures)
        fail(f"'{product_path}' is not an approved discovery package (WI-001):\n  {detail}")
    return product


def decisions_section(product: str):
    product = product.replace("\r\n", "\n")
    for heading, text, start, _ in validate_discovery.get_sections(product):
        if validate_discovery.is_decisions_section(product, heading, start):
            return text
    return None


def parse_decisions(product: str):
    """Return ({key: (value, source)}, [malformed-row issues]) or (None, [])."""
    section = decisions_section(product)
    if section is None:
        return None, []
    rows, issues = {}, []
    for number, line in enumerate(section.splitlines(), 1):
        stripped = line.strip()
        if not stripped.startswith("|") or re.match(r"^\|[\s:|-]+\|?$", stripped):
            continue
        cells = [cell.strip().replace("\\|", "|") for cell in ROW_SPLIT.split(stripped.strip("|"))]
        key = cells[0].strip("`")
        if key.lower() == "key":
            continue
        if len(cells) != 3 or not KEY_PATTERN.match(key):
            issues.append(
                f"Malformed {DECISIONS_HEADING} row {number}: {stripped!r} "
                "(expected | key | value | source |; escape '|' in values as '\\|')"
            )
            continue
        rows[key] = (strip_code(cells[1]), cells[2])
    return rows, issues


def strip_code(text: str) -> str:
    return text[1:-1] if len(text) >= 2 and text[0] == text[-1] == "`" else text


def evidence_sections(product: str):
    """Return [(heading, text, is_leaf)] for the approved content of PRODUCT.md.

    The Approval and Configuration Decisions sections are removed first, so a
    citation can never reach the recorded values themselves.
    """
    content = validate_discovery.strip_unapproved(product)
    sections = validate_discovery.get_sections(content)
    leaves = validate_discovery.most_specific(sections)
    return [
        (heading, f"{heading}\n{text}", (heading, text, start, end) in leaves)
        for heading, text, start, end in sections
    ]


def cited_sections(product: str, reference: str):
    """Return (every matching section, the leaf ones) as text.

    A section matches when its heading is, starts with the number of, or
    contains the reference. Only leaf sections (no subsections) are evidence,
    so a broad heading such as the document title cannot vouch for a value.
    """
    wanted = re.sub(r"[`*]", "", reference).strip().lower().rstrip(".")
    matches, leaves = [], []
    for title, text, is_leaf in evidence_sections(product):
        heading = re.sub(r"[`*]", "", title).strip().lower()
        number = re.match(r"^(\d+(?:\.\d+)*)\.?\s", heading)
        if heading == wanted or (number and number.group(1) == wanted) or (len(wanted) >= 3 and wanted in heading):
            matches.append(text)
            if is_leaf:
                leaves.append(text)
    return matches, leaves


def appears_in(value: str, text: str) -> bool:
    """True when value occurs in text as a whole token, not inside a longer one.

    "3.1" does not match "3.12.2" and "main" does not match "domain"; a value
    may still end a sentence ("Python 3.12.").
    """
    pattern = rf"(?<![\w.]){re.escape(value.strip())}(?!\w|\.\w)"
    return re.search(pattern, text, re.IGNORECASE) is not None


def scalar_items(value):
    if isinstance(value, dict):
        for item in value.values():
            yield from scalar_items(item)
    elif isinstance(value, list):
        for item in value:
            yield from scalar_items(item)
    elif isinstance(value, str) and not is_empty(value):
        yield value


def collection_text(value) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def normalize_collection(value):
    """Make recorded JSON comparable with BaseLoader output (all scalars text)."""
    if isinstance(value, dict):
        return {str(k): normalize_collection(v) for k, v in value.items()}
    if isinstance(value, list):
        return [normalize_collection(v) for v in value]
    if isinstance(value, bool):
        return "true" if value else "false"
    return "" if value is None else str(value)


def check_user_date(key, source, first_approved_on) -> list:
    """A user decision is dated with a real date, not in the future and not
    before PRODUCT.md's first approval (re-approvals keep earlier decisions)."""
    text = source.split(",", 1)[1].strip()
    try:
        decided = datetime.date.fromisoformat(text)
    except ValueError:
        return [f"Source date for {key} is not a valid date: {text!r}"]
    if decided > datetime.date.today():
        return [f"Source date for {key} ({text}) is in the future"]
    if first_approved_on and decided < first_approved_on:
        return [
            f"Source date for {key} ({text}) is before PRODUCT.md was first approved "
            f"({first_approved_on}); configuration decisions follow approval"
        ]
    return []


def check_decisions(config, required, product) -> list:
    rows, issues = parse_decisions(product)
    if rows is None:
        return [f"docs/PRODUCT.md has no '## {DECISIONS_HEADING}' table. Run scaffold."]
    first_approved_on = validate_discovery.first_approval_date(product)
    guards = guard_view(config, required)
    for key, spec in sorted(required.items()):
        if not is_asked(spec, guards):
            continue
        if key not in rows:
            issues.append(f"No {DECISIONS_HEADING} row for: {key}")
            continue
        recorded, source = rows[key]
        found, value = lookup(config, key)
        if not SOURCE_PATTERN.match(source):
            issues.append(
                f"Invalid source for {key}: {source!r} "
                "(use 'PRODUCT.md § <section>' or 'user, YYYY-MM-DD')"
            )
        elif key in USER_CONFIRMED_KEYS and source.startswith("PRODUCT.md"):
            issues.append(
                f"Source for {key} must be 'user, YYYY-MM-DD': it is proposed from PRODUCT.md "
                "and confirmed by the user, not quoted from it"
            )
        elif source.startswith("PRODUCT.md"):
            reference = source.split("§", 1)[1]
            matches, sections = cited_sections(product, reference)
            if not matches:
                issues.append(f"Source for {key} cites a section PRODUCT.md does not have: {source!r}")
            elif not sections:
                issues.append(
                    f"Source for {key} cites a section with subsections: {source!r}. "
                    "Cite the specific subsection that states the value"
                )
            elif found:
                unsupported = [
                    item for item in scalar_items(value)
                    if not any(appears_in(item, text) for text in sections)
                ]
                if unsupported:
                    issues.append(
                        f"Value of {key} ({', '.join(map(repr, unsupported))}) does not appear in "
                        f"the cited section {source!r}; if the user decided it, use 'user, YYYY-MM-DD'"
                    )
        else:
            issues.extend(check_user_date(key, source, first_approved_on))
        if not found or is_empty(value):
            # A required key is already reported; an optional one would silently leave its text out.
            if not (needs_value(spec, guards) or is_switch(spec)) and recorded.lower() not in NO_VALUE:
                issues.append(f"Recorded value for {key} ({recorded!r}) differs from config.yaml (no value); for no value, write none in the row")
            continue
        if isinstance(value, (list, dict)):
            try:
                matches = normalize_collection(json.loads(recorded)) == value
            except ValueError:
                matches = False
            if not matches:
                issues.append(
                    f"Recorded value for {key} must be the compact JSON of config.yaml: {collection_text(value)}"
                )
        elif recorded != str(value):
            issues.append(f"Recorded value for {key} ({recorded!r}) differs from config.yaml ({value!r})")
    return issues


# ---------------------------------------------------------------------------
# Modes
# ---------------------------------------------------------------------------

def build_tree(required):
    tree = {}
    for key, spec in required.items():
        node = tree
        parts = key.split(".")
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        node[parts[-1]] = spec
    return tree


def is_spec(node) -> bool:
    return isinstance(node, dict) and "kind" in node and "uses" in node


def describe(key, spec) -> str:
    optional = ""
    # Tested, and only ever used inside its own block: it may be left empty.
    if spec["tests"] and not is_switch(spec):
        optional += " (optional)"
    conditions = [tuple(g for g in guards if g != key) for guards in spec["uses"] + spec["tests"]]
    if all(conditions):
        optional += " (only when " + " or ".join(
            " and ".join(guards) + (" is on" if len(guards) == 1 else " are on")
            for guards in dict.fromkeys(conditions)
        ) + ")"
    if is_switch(spec):
        return " or ".join(SWITCH_VALUES) + optional
    if key in VALUE_RULES:
        optional += f" (accepted: {VALUE_RULES[key][1]})"
    if spec["kind"] == SCALAR:
        return f"value{optional}"
    fields = ", ".join(spec["fields"])
    if spec["kind"] == LIST:
        return f"list{optional}" + (f" of {{{fields}}}" if fields else "")
    return f"map{optional} of <name>: " + (f"{{{fields}}}" if fields else "<value>")


def render_skeleton(tree, indent=0, prefix="") -> str:
    lines = []
    pad = "  " * indent
    for name, node in tree.items():
        hint = SOURCE_HINTS.get(name) if indent == 0 else None
        if is_spec(node):
            empty = {SCALAR: "", LIST: " []", MAP: " {}"}[node["kind"]]
            source = f"; PRODUCT.md: {hint}" if hint else ""
            lines.append(f"{pad}{name}:{empty}  # {describe(prefix + name, node)}{source}")
        else:
            lines.append(f"{pad}{name}:" + (f"  # PRODUCT.md: {hint}" if hint else ""))
            lines.append(render_skeleton(node, indent + 1, f"{prefix}{name}."))
    return "\n".join(lines)


def load_config(path: str):
    try:
        import yaml
    except ImportError:
        fail(f"PyYAML is required. Run with `{RUN_COMMAND} ...`.")
    try:
        with open(path, "r", encoding="utf-8") as f:
            # BaseLoader keeps every scalar as written: dates stay ISO text and
            # versions such as 1.10 are not turned into floats.
            return yaml.load(f, Loader=yaml.BaseLoader) or {}
    except OSError as error:
        fail(f"cannot read '{path}': {error}")
    except yaml.YAMLError as error:
        fail(f"'{path}' is not valid YAML: {error}")


def scaffold(args):
    product = require_approved_product(args.product)
    _, required = load_template(args.template)
    if os.path.exists(args.config) and not args.force:
        fail(f"'{args.config}' already exists. Use --force to overwrite it.")
    header = (
        f"# Project configuration. Every value comes from {args.product}; its source\n"
        f"# is recorded in the '{DECISIONS_HEADING}' table there.\n"
    )
    with open(args.config, "w", encoding="utf-8") as f:
        f.write(header + render_skeleton(build_tree(required)) + "\n")
    print(f"[PASS] Wrote {len(required)} required key(s) to {args.config}.")
    print(f"Fill each value, asking the user for anything {args.product} does not state, then run: {RUN_COMMAND} check")

    if decisions_section(product) is None:
        rows = "\n".join(f"| `{key}` |  |  |" for key in sorted(required))
        with open(args.product, "a", encoding="utf-8") as f:
            f.write(
                f"\n## {DECISIONS_HEADING}\n\n"
                "Source is `PRODUCT.md § <section>` (an existing heading, or its number, with no\n"
                "subsections and whose text contains the value) or `user, YYYY-MM-DD` for\n"
                "values the user decided or confirmed. Lists and maps are recorded as compact JSON; escape `|` as `\\|`.\n\n"
                "| Key | Value | Source |\n| :--- | :--- | :--- |\n" + rows + "\n"
            )
        print(f"[PASS] Appended an empty '{DECISIONS_HEADING}' table to {args.product}.")


def run_check(args):
    """Load the inputs once and check them; render reuses the loaded template and config."""
    product = require_approved_product(args.product)
    nodes, required = load_template(args.template)
    config = load_config(args.config)
    issues = check_required(config, required) + check_decisions(config, required, product)
    report(issues, args.config)
    return nodes, config, required


def check(args):
    _, _, required = run_check(args)
    print(f"[PASS] {args.config} defines all {len(required)} template key(s) with recorded sources.")


def render(args):
    nodes, config, _ = run_check(args)
    try:
        rendered = render_nodes(nodes, config, {"item": None, "key": None, "path": ""})
    except TemplateError as error:
        fail(f"render failed: {error}")
    leftover = sorted(set(re.findall(r"\{\{[^}]*\}\}", rendered)))
    if leftover:
        fail(f"rendered output still contains placeholders: {', '.join(leftover)}")

    if args.verify:
        try:
            with open(args.output, "r", encoding="utf-8") as f:
                current = f.read()
        except OSError:
            fail(f"'{args.output}' does not exist. Run render.")
        if current != rendered:
            fail(f"'{args.output}' is out of date with {args.config}. Run render.")
        print(f"[PASS] {args.output} is up to date.")
        return
    os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as f:
        f.write(rendered)
    print(f"[PASS] Rendered {args.output} from {args.config}.")


def report(issues, config_path):
    for issue in issues:
        print(f"[FAIL] {issue}")
    if issues:
        print(f"\n{len(issues)} pending key(s) or inconsistencies in {config_path}.")
        sys.exit(1)


def fail(message: str):
    print(f"Error: {message}")
    sys.exit(1)


def main():
    validate_discovery.use_utf8_output()
    parser = argparse.ArgumentParser(description="Build, validate, and render the project configuration.")
    parser.add_argument("--template", default=DEFAULT_TEMPLATE)
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--product", default=os.path.join("docs", "PRODUCT.md"))
    modes = parser.add_subparsers(dest="mode", required=True)
    scaffold_parser = modes.add_parser("scaffold")
    scaffold_parser.add_argument("--force", action="store_true")
    modes.add_parser("check")
    render_parser = modes.add_parser("render")
    render_parser.add_argument("--output", default=DEFAULT_OUTPUT)
    render_parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    {"scaffold": scaffold, "check": check, "render": render}[args.mode](args)


if __name__ == "__main__":
    main()
