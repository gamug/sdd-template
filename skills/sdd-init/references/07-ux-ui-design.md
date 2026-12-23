# UX and UI Design Guide

## Overview

This guide is for the design Work Item, which exists only when the project has an interface. The user and the agent design the screens together. The result is a set of static HTML pages in `docs/design/` that the user approves before any interface code is written. The "Interface design" section of `.sdd/constitution.md` holds the rules; this guide explains how to do the work.

---

## 1. Prepare

1. Copy into `docs/design/` every file of [`templates/design/`](../templates/design/) that does not exist there yet, except `screens/screen.html`. Never copy over an existing file: it holds the user's answers, choices, or approvals.
2. Write one block for every story in `docs/PRODUCT.md` whose `Interface` line names a requirement. Keep the story's `US-nnn` ID and add the acceptance-criteria IDs from `.sdd/SPEC.md`. When `docs/PRODUCT.md` has no `Interface` lines, use the stories of the requirements marked `**Interface:** yes` in `.sdd/SPEC.md`.
3. A story found later takes the next free `US-nnn` ID, counting both files. It names an existing requirement; when there is none, the user first decides whether to add one to `.sdd/SPEC.md`.

---

## 2. Hold the Session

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

## 3. Build the Pages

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

## 4. Get the Approval

1. Give the user the path of `index.html` and ask them to open it and follow each flow.
2. Ask for a decision on each page, or on all of them at once. "Looks good" about one page approves only that page.
3. Change what the user rejects, record the answer, and show the page again.
4. When the user approves, fill the page's row in `decisions.md`: `approved`, the name or role the user gave, and the date.

---

## Checklist

- [ ] Every requirement marked `**Interface:** yes` in `.sdd/SPEC.md` is covered by a screen view, unless all its screens existed before the constitution got its "Interface design" section and are not being changed.
- [ ] Every ID in the pages exists.
- [ ] Every screen view has its four states and is reachable from `index.html`.
- [ ] Every page has a row in `decisions.md`, and every row is `approved`.
