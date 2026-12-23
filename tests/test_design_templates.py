"""The starting files of docs/design/ and the guide that explains them.

Nothing renders or checks these files in a fork, so the tests protect their
structure, their links, and the text agents follow.
"""

import os
import re
import unittest
from html.parser import HTMLParser

from fixtures import ROOT, TEMPLATES, read
from test_conduct_rules import section

SKILL_DIR = os.path.join(ROOT, "skills", "sdd-init")
SKILL = os.path.join(SKILL_DIR, "SKILL.md")
GUIDE = os.path.join(SKILL_DIR, "references", "07-ux-ui-design.md")
DESIGN = os.path.join(TEMPLATES, "design")

FILES = [
    "decisions.md", "design-choices.html", "design.css", "index.html",
    "screens/screen.html", "ux-stories.md",
]
PAGES = [name for name in FILES if name.endswith(".html")]
STATES = ["filled", "empty", "loading", "error"]
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}

UX_STORIES = """# UX stories

> Template for `docs/design/ux-stories.md`. Repeat the block for every story that has an interface, and delete this note.

## `US-001` — [Story title]

- **Card**: As a [persona], I want [goal], so that [benefit].
- **Requirements**: `FR-002`
- **Acceptance criteria**: `AC-FR002-01`
- **Main flow**: [What the person does and sees, step by step]
- **When something goes wrong**: [What can fail, and what the person sees and can do then]
- **Screens**: [File names in `screens/`, or `pending` until they exist]
"""

PREPARE = """

1. Copy into `docs/design/` every file of [`templates/design/`](../templates/design/) that does not exist there yet, except `screens/screen.html`. Never copy over an existing file: it holds the user's answers, choices, or approvals.
2. Write one block for every story in `docs/PRODUCT.md` whose `Interface` line names a requirement. Keep the story's `US-nnn` ID and add the acceptance-criteria IDs from `.sdd/SPEC.md`. When `docs/PRODUCT.md` has no `Interface` lines, use the stories of the requirements marked `**Interface:** yes` in `.sdd/SPEC.md`.
3. A story found later takes the next free `US-nnn` ID, counting both files. It names an existing requirement; when there is none, the user first decides whether to add one to `.sdd/SPEC.md`.

---

"""

BUILD = """

Fill in the files in `docs/design/`, replacing every `[...]` placeholder and example ID. For each new screen, copy `screens/screen.html` from `templates/design/` to `docs/design/screens/<name>.html`, never over an existing file.

| File | Content |
| :--- | :--- |
| `index.html` | A link to every screen view, and each main flow as an ordered list of links to a screen and its state |
| `screens/<name>.html` | One screen with the sections `filled`, `empty`, `loading`, and `error` |
| `design-choices.html` | The colours, type, spacing, and components |
| `design.css` | The values behind `design-choices.html`, used by every page |
| `decisions.md` | The user's answers, and one approval row for every HTML page |

- In the approval table of `decisions.md`, give each new screen view its own `pending` row in place of the `screens/screen.html` row. Keep no row for a page that does not exist.
- Each screen view lists the story, requirement, and acceptance-criteria IDs it covers in its `sdd-covers` element, separated by spaces.
- Write the end tag of every element, also where HTML makes it optional, such as `</p>` and `</li>`. `validate_sdd.py design` fails on a page whose tags do not balance.
- When a screen cannot have a state, keep its section and write the reason in it.
- Pages open from the disk without a build step or a network connection: no remote fonts, scripts, or images. The data in them is invented.
- For a text interface, draw each state inside a `<pre>` element. For a mobile or desktop app, draw the screen at its real size.
- When something to draw is not settled by an answer, ask; do not invent it.

---

"""

SESSION = """

Tell the user at the start that the session is long, and that it can stop and continue on another day because every answer is written down.

- Ask one decision at a time. Show a text sketch or a draft page with the question when it helps the user to react.
- Recommend an option when there is a reason for it, but do not use it until the user chooses it.
- Write each answer in `decisions.md`, with its date, before the next question.
- Do not ask again what `docs/PRODUCT.md` or an earlier answer already states: show it and ask only about the gap.

Ask about all of these:

- [ ] Who the users are, what they want to do, and how often.
- [ ] The devices and screen sizes.
- [ ] The main flows, step by step, and what happens when something goes wrong.
- [ ] What each screen shows, and its empty, loading, and error states.
- [ ] Wording, language, tone, and any branding that exists.
- [ ] Colours, type, spacing, and components.
- [ ] Accessibility needs.
- [ ] What the user dislikes in tools they already use.

---

"""

APPROVAL = """

1. Give the user the path of `index.html` and ask them to open it and follow each flow.
2. Ask for a decision on each page, or on all of them at once. "Looks good" about one page approves only that page.
3. Change what the user rejects, record the answer, and show the page again.
4. When the user approves, fill the page's row in `decisions.md`: `approved`, the name or role the user gave, and the date.

---

"""

INDEX_LINES = (
    "- [07-ux-ui-design.md](references/07-ux-ui-design.md): The design session, the HTML pages, and their approval. Used by the design Work Item after initialization, not by a discovery phase.",
    "- [design/](templates/design/): Starting files for `docs/design/`: UX stories, decisions and approvals, index, one screen view, design choices, and the shared style sheet. Used only when the project has an interface.",
)


class Page(HTMLParser):
    """The elements of one page, and every tag that does not balance."""

    def __init__(self, text):
        super().__init__()
        self.elements, self.open, self.errors, self.title = [], [], [], ""
        self.feed(text)
        self.close()
        self.errors += [f"<{tag}> is not closed" for tag in self.open]

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))
        if tag not in VOID:
            self.open.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))

    def handle_endtag(self, tag):
        if not self.open or self.open[-1] != tag:
            self.errors.append(f"</{tag}> closes nothing open here")
        else:
            self.open.pop()

    def handle_data(self, data):
        if self.open and self.open[-1] == "title":
            self.title += data

    def ids(self):
        return [attrs["id"] for _, attrs in self.elements if "id" in attrs]


def path_of(name):
    return os.path.join(DESIGN, *name.split("/"))


def page(name):
    return Page(read(path_of(name)))


class DesignTemplatesTest(unittest.TestCase):
    def test_folder_holds_exactly_these_files(self):
        found = [
            os.path.relpath(os.path.join(folder, name), DESIGN).replace(os.sep, "/")
            for folder, _, names in os.walk(DESIGN) for name in names
        ]
        self.assertEqual(sorted(found), FILES)

    def test_pages_are_well_formed_and_self_contained(self):
        for name in PAGES:
            with self.subTest(name):
                parsed = page(name)
                self.assertEqual(parsed.errors, [])
                self.assertTrue(parsed.title.strip())
                self.assertNotIn("script", [tag for tag, _ in parsed.elements])
        for name in PAGES + ["design.css"]:
            with self.subTest(name):
                self.assertIsNone(re.search(r"https?:|(?<![\w:])//", read(path_of(name)), re.IGNORECASE))

    def test_relative_links_resolve_inside_the_folder(self):
        for name in PAGES:
            links = [
                attrs[key] for _, attrs in page(name).elements
                for key in ("href", "src") if key in attrs
            ]
            self.assertTrue(links, name)
            for link in links:
                with self.subTest(page=name, link=link):
                    file, _, state = link.partition("#")
                    target = os.path.normpath(os.path.join(os.path.dirname(path_of(name)), file)) if file else path_of(name)
                    relative = os.path.relpath(target, DESIGN).replace(os.sep, "/")
                    self.assertIn(relative, FILES)
                    if state:
                        self.assertIn(state, page(relative).ids())

    def test_only_the_screen_view_covers_ids_and_it_has_four_states(self):
        covers = {
            name: [attrs.get("content", "") for tag, attrs in page(name).elements if attrs.get("name") == "sdd-covers"]
            for name in PAGES
        }
        self.assertEqual({name: len(values) for name, values in covers.items() if values}, {"screens/screen.html": 1})
        ids = covers["screens/screen.html"][0].split()
        for pattern in (r"US-\d{3}", r"FR-\d{3}", r"AC-FR\d{3}-\d{2}"):
            self.assertTrue(any(re.fullmatch(pattern, value) for value in ids), pattern)
        screen = page("screens/screen.html")
        self.assertEqual([attrs.get("id") for tag, attrs in screen.elements if tag == "section"], STATES)

    def test_every_page_has_a_pending_approval_row(self):
        text = section(read(path_of("decisions.md")), "## Approval")
        rows = [line for line in text.split("\n") if line.startswith("| `")]
        self.assertEqual(sorted(rows), [f"| `{name}` | pending | N/A | N/A |" for name in sorted(PAGES)])

    def test_ux_stories_template(self):
        self.assertEqual(read(path_of("ux-stories.md")), UX_STORIES)

    def test_guide_never_copies_over_the_users_files(self):
        guide = read(GUIDE)
        self.assertEqual(section(guide, "## 1. Prepare"), PREPARE)
        self.assertEqual(section(guide, "## 3. Build the Pages"), BUILD)

    def test_guide_session_and_approval(self):
        guide = read(GUIDE)
        self.assertEqual(section(guide, "## 2. Hold the Session"), SESSION)
        self.assertEqual(section(guide, "## 4. Get the Approval"), APPROVAL)

    def test_guide_checklist_exempts_earlier_unchanged_screens(self):
        line = (
            "- [ ] Every requirement marked `**Interface:** yes` in `.sdd/SPEC.md` is covered by a screen view, "
            "unless all its screens existed before the constitution got its \"Interface design\" section "
            "and are not being changed."
        )
        self.assertEqual(section(read(GUIDE), "## Checklist").count("\n" + line + "\n"), 1)

    def test_skill_indexes_the_guide_and_the_folder(self):
        skill = read(SKILL)
        for line in INDEX_LINES:
            self.assertEqual(skill.count("\n" + line + "\n"), 1, line)


if __name__ == "__main__":
    unittest.main()
