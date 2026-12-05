# LayerFS project

Maintainers file internal implementation, verification and planning work here.
Direct public bug reports and feature requests to
[LayerFS Issues](https://github.com/Ephemeral-AI-Lab/layerfs/issues).
If a public report needs a private task, link to the original report from the task
and post progress and the outcome on the public issue.

[Create a task](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/new/choose)
· [LayerFS project](https://github.com/orgs/Ephemeral-AI-Lab/projects/2)

## Project views

| View | Use |
| --- | --- |
| [Now](https://github.com/orgs/Ephemeral-AI-Lab/projects/2/views/18) | Daily Kanban for Todo and In Progress sprint tasks |
| [Staging](https://github.com/orgs/Ephemeral-AI-Lab/projects/2/views/10) | Internal tasks awaiting a sprint decision |
| [Needs triage](https://github.com/orgs/Ephemeral-AI-Lab/projects/2/views/19) | Open planning issues on the board with a blank Track |
| [Sprint 2](https://github.com/orgs/Ephemeral-AI-Lab/projects/2/views/16) | Work planned for LayerFS 2.0 |
| [Sprint 3](https://github.com/orgs/Ephemeral-AI-Lab/projects/2/views/17) | Work planned for LayerFS 3.0 |
| [Done](https://github.com/orgs/Ephemeral-AI-Lab/projects/2/views/11) | Issues closed as completed |

**Track** records the sprint. **Lane** records the owning area. Use **DSH**
for work on the `dsh-layerfs` UI and plugin, and **Others** for skills,
standalone documentation, CI, and website work. **Status** records progress. Use `workstream` for parent issues, real sub-issues for
independently owned work, and checklists for smaller steps. The Now view
shows the actionable cards.

## Templates

- **Task:** implementation, documentation or maintenance with concrete acceptance criteria.
- **Verification / benchmark:** a fixed case matrix, expected behavior, conditions and evidence.
- **Bug report:** expected/actual behavior, reproduction, environment and retained evidence.

## Creating a task

1. Choose a form, give the task a concrete outcome and select the owning Lane.
2. Confirm the issue appears in the project. Set **Track**, **Lane**, **Status**,
   and **Task type** during triage. Form choices are recorded in the issue body.
3. Use **Staging** for unscheduled work. Apply `v2.0.0` for **Sprint 2** and
   `v3.0.0` for **Sprint 3**. When moving between those tracks, update the version
   label with the Track. Set one issue priority and the relevant topic and type.
4. Assign one accountable owner and record the outcome and its acceptance
   criteria before starting. Use **Todo** for queued work and tasks waiting on a
   dependency, **In Progress** for active work, and **Done** for completed work.
   Record dependencies on the issue and review changes on the pull request.
5. Link implementation PRs and verification evidence. Close completed work
   with its result, including any failed or unrun campaign cases. Link the
   replacement task when closing superseded work.

## Closing a workstream

When you close an issue as completed or merge a PR that closes one, verify
the issue's GitHub closure state and check its immediate parent before
handing off.

Close an open `workstream` parent as **completed** when it has at least one
GitHub sub-issue, every issue in its sub-issue tree is closed as completed,
and any acceptance criteria or verification tracked on the parent are
satisfied.

Check nested workstreams from the bottom up. After closing a parent, verify
its GitHub state and check its immediate parent. Leave the parent open if
a child is open, was closed for another reason, or has unverified
completion. Report the blocking issue number or outstanding check.

## Implementation and evidence

- [layerfs](https://github.com/Ephemeral-AI-Lab/layerfs): product implementation, architecture and setup guides.
- [layerfs-benchmark](https://github.com/Ephemeral-AI-Lab/layerfs-benchmark): harnesses, case matrices, fixtures and receipts.
- This repository: task issues, templates, and [supporting issue documents](issues/README.md).

Follow the current product verification/measurement rules. Preserve exact identities and failed/unrun results; do not automatically retry or replay uncertain operations. `fs-bench-pro` stays frozen.
