# LayerFS project

Issue templates for LayerFS tasks. [Project board](https://github.com/orgs/Ephemeral-AI-Lab/projects/2/views/2) · [Create an issue](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/new/choose)

## Parent tasks and lanes

**Core, API, Engine and Connect are project-only parent task cards, not repository issues.** The project’s Lane field identifies ownership. Its custom Parent task field groups the work under the corresponding parent card; links in each card connect the tasks.

GitHub native parent/sub-issue relationships require repository issues. This project grouping does not create that relationship or automatic sub-issue progress. Use checklists for small steps. Keep the parent cards as drafts.

| Lane / parent task | Owns |
| --- | --- |
| Core | Objects, files/trees, history model, compare/merge, encoding and telemetry |
| API | Public calls, SDK/CLI contracts, home records, control and routing |
| Engine | Store persistence, Store operations, project Init, overlays, Workspaces, Commit, kernel routes and daemon |
| Connect | Machine platforms, sandbox execution, network setup and bucket backups |

Connect means the infrastructure layer, not the former LayerFS Connect UI.

## Templates

| Form | Use it for |
| --- | --- |
| Task | Implementation, documentation or maintenance with concrete acceptance criteria |
| Verification / benchmark | Backend comparisons, SDK/CLI matrices, backup/restore and Store transfers |
| Bug report | Expected versus actual behavior, reproduction, environment and retained evidence |

## Creating work

1. Create a project-only draft for planning, or use an issue form here when a repository issue is wanted. Do not create a second copy of an existing task.
2. Select the primary Lane and link its parent project card in the form.
3. Forms target organization project `Ephemeral-AI-Lab/2`. Automatic project addition requires the author to have project write access; add the issue manually if absent.
4. In the project, set **Lane**, **Parent task**, **Status** and **Task type**. Form dropdowns are stored in the issue body; they do not automatically update project fields.
5. For repository issues, apply the matching `lane:core`, `lane:api`, `lane:engine` or `lane:connect` label. The form’s task/verification/bug labels apply automatically.
6. Link the task from its parent project card and record acceptance criteria, implementation PRs and evidence in the task.

## Implementation and evidence

- [layerfs](https://github.com/Ephemeral-AI-Lab/layerfs): product implementation and architecture.
- [layerfs-benchmark](https://github.com/Ephemeral-AI-Lab/layerfs-benchmark): harnesses, case matrices, prepared fixtures, append-only receipts and reports.
- This repository: task issues and issue templates.

Verification follows the current product measurement policy: explicit profiles and identities, comparable cache conditions, independent correctness proof, one performance sample per case/arm, no automatic retry/replay, and visible failed/unrun selections. `fs-bench-pro` remains frozen. A missing host or credential is NOT_RUN, not PASS.
