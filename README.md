# LayerFS project

Issue tracking for LayerFS, organized around **Engine**, **API**, **Connect**, and **Core**.

[Project board](https://github.com/orgs/Ephemeral-AI-Lab/projects/2/views/2) · [Create an issue](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/new/choose) · [Product source](https://github.com/Ephemeral-AI-Lab/layerfs) · [Benchmarks](https://github.com/Ephemeral-AI-Lab/layerfs-benchmark)

## Structure

One project has four lanes. Each layer can have a **workstream issue** in this repository; assignable tasks are its real GitHub sub-issues. Small steps stay as Markdown checklists in each task. A task has one primary lane even when other layers contribute.

| Lane | Owns |
| --- | --- |
| Engine | Store persistence, Store operations, project Init, overlays, Workspaces, Commit, kernel routes and daemon |
| API | Public calls, SDK/CLI contracts, home records, control and routing |
| Connect | Machine platforms, sandbox execution, network setup and bucket backups |
| Core | Objects, files/trees, history model, compare/merge, encoding and telemetry |

Connect means the infrastructure layer, not the former LayerFS Connect UI.

## Templates

| Form | Use it for |
| --- | --- |
| Layer workstream | Define a layer’s scope and collect child tasks; title it Engine, API, Connect or Core |
| Task | Implementation, documentation or maintenance with concrete acceptance criteria |
| Verification / benchmark | Backend comparisons, SDK/CLI matrices, backup/restore and Store transfers |
| Bug report | Expected versus actual behavior, reproduction, environment and evidence |

## Creating and organizing work

1. Choose a form and select its primary **Lane**.
2. Create a workstream issue if that layer does not already have one. Create tasks from its **Create sub-issue** control, or attach an existing issue afterward. A parent link written in the form is only a reference; it does not establish GitHub’s native hierarchy.
3. The forms target organization project `Ephemeral-AI-Lab/2`. Automatic project addition requires the issue author to have project write access; add the issue manually if it is absent.
4. Set the project’s **Lane** to the form’s selection, **Status** to Todo, and **Task type** appropriately. The form’s dropdown is stored in the issue body; GitHub does not automatically synchronize it to project fields.
5. Apply the matching `lane:engine`, `lane:api`, `lane:connect` or `lane:core` label. Form-specific labels are applied automatically.
6. Assign an owner when execution starts. Link implementation PRs, results and defects from the task. Close it when its acceptance criteria are satisfied.

Project-only draft cards remain supported for early planning. Convert or replace one only when a repository issue or real sub-issue hierarchy is wanted; avoid duplicate active tasks.

## Where work lands

- **This repository:** planning issues and issue templates.
- **layerfs:** product implementation and architecture documentation.
- **layerfs-benchmark:** harnesses, versioned case matrices, prepared fixtures, append-only receipts and reports.

Verification follows the current product measurement policy: explicit profiles and identities, comparable cache conditions, independent correctness proof, one sample per case/arm, no automatic retry/replay, and visible failed/unrun selections. `fs-bench-pro` remains frozen. Do not turn a missing host or credential into PASS.

The templates establish structure; they do not select a release commit, assign owners or authorize new persistence profiles. The initial Core, API, Engine and Connect parent issues organize the verification tasks carried over from the project drafts.
