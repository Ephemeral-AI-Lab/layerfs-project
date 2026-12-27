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

**Track** records the sprint. **Goal** records what gets better and is the lane in
the Sprint 3 view. **Lane** records the owning area. Use **DSH**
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
   label first and set the Track last. Set one issue priority and the relevant topic and type.
4. Assign one accountable owner and record the outcome and its acceptance
   criteria before starting. Use **Todo** for queued work and tasks waiting on a
   dependency, **In Progress** for active work, and **Done** for completed work.
   Record dependencies on the issue and review changes on the pull request.
5. Link implementation PRs and verification evidence. Close completed work
   with its result, including any failed or unrun campaign cases. Link the
   replacement task when closing superseded work.

## Labels that set the board

The [board workflow](.github/workflows/board.yml) runs when an issue is opened,
reopened, closed, labeled or unlabeled, and sets two fields on the project board:

| The issue has | The workflow sets |
| --- | --- |
| `v3.0.0` | the issue on the board, **Track** = Sprint 3 |
| one `goal:` label | **Goal** = that lane |
| no `goal:` label, but a parent | **Goal** = the lane of its parent |
| `v3.0.0`, and no Goal from any of these | nothing; it comments once to ask for a label |
| two `goal:` labels, or an unknown one | nothing; it comments once to ask for one label |

**Goal** is the lane in the Sprint 3 view, named by what gets better:

| Label | Use it when |
| --- | --- |
| `goal:refactor` | it works, and the code gets simpler |
| `goal:correctness` | an answer is wrong, or a failure spreads |
| `goal:speed` | the same work takes less time |
| `goal:storage` | a Store takes less disk space |
| `goal:memory` | LayerFS needs less RAM |
| `goal:platforms` | LayerFS runs in one more place |
| `goal:benchmarks` | it measures LayerFS, and is not about one change |

- It never touches a closed issue, or one whose Status is **Done**: the board
  closes a Done issue as soon as one of its fields is edited. An archived issue
  comes back only with `v3.0.0`.
- Removing `v3.0.0` does not clear the Track: set it by hand. While an issue has
  two version labels, its Track is left alone.
- A Goal set by hand stays only while the issue has no `goal:` label and no parent
  with a Goal. Removing the `goal:` label gives the issue the lane of its parent.
- Adding a parent starts no run. Run the workflow by hand from the Actions tab
  to bring one issue, or every open issue, up to date; it starts as a dry run.
- A new lane needs its option in the Goal field and its label, no code.
- Check a change with `python3 -m unittest discover -s tools`.

It needs the secret `BOARD_TOKEN`: a fine-grained token of the organization with
**Projects: read and write**, and **Issues: read-only** on this repository. Keep it
in the environment `board`, limited to the branch `main`, never as a repository
secret: an environment gives it only to workflows on `main`. Without the secret a
run only prints a warning. When the token
expires, the runs fail until it is replaced.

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
