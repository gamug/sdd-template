# Changelog

Closed Work Items, newest first. The change that finishes a Work Item's last task moves it here from `TASKS.md`, in this shape, with each field once, on one line (more bullets or text may follow):

```text
## WI-007 — Title

- **FR:** FR-002
- **Tasks:** TASK-017, TASK-018
- **Acceptance criteria:** AC-FR002-01, AC-FR002-02
- **PRs:** #12, #15
- **Completed:** YYYY-MM-DD
- **Evidence:** test counts, report files, or real-run results
```

`PRs` may be `none` only for `FR-001` Work Items. Open the last pull request first, then add its number here in a follow-up commit. `validate_sdd.py tracking` fails on the commit before the number is added; only the head of the pull request has to pass. A closed Work Item is not reopened: further work gets a new one.
