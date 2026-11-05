# LayerFS project

Task issues for LayerFS. [Create a task](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/new/choose) · [All tasks](https://github.com/orgs/Ephemeral-AI-Lab/projects/2/views/2) · [Overview](https://github.com/orgs/Ephemeral-AI-Lab/projects/2/views/3)

## Task boards

**Lane** selects the board. **Status** selects its Todo, In Progress or Done column. All five boards are views of the same project; tasks are not duplicated.

| Board | Responsibility |
| --- | --- |
| [Core](https://github.com/orgs/Ephemeral-AI-Lab/projects/2/views/4) | Objects, files/trees, history, compare/merge, encoding and telemetry |
| [Engine](https://github.com/orgs/Ephemeral-AI-Lab/projects/2/views/5) | Store persistence, project Init, overlays, Workspaces, Commit, kernel routes and daemon |
| [API](https://github.com/orgs/Ephemeral-AI-Lab/projects/2/views/6) | Public calls, SDK/CLI contracts, home records, control and routing |
| [Connect](https://github.com/orgs/Ephemeral-AI-Lab/projects/2/views/7) | Machine platforms, sandbox execution, network setup and bucket backups |
| [Benchmark](https://github.com/orgs/Ephemeral-AI-Lab/projects/2/views/8) | Cross-layer benchmark suites, verification matrices and performance/storage evidence |

The Overview view contains four product-layer description cards and a Benchmark workstream card. They are not parent issues and do not appear on task boards. There is no custom Parent task field. Use checklists inside tasks for smaller steps.

Benchmark is a project workstream; the product dependency layers remain Core, Engine, Connect and API. Benchmark suites and reports live in `layerfs-benchmark`.

## Templates

- **Task:** implementation, documentation or maintenance with concrete acceptance criteria.
- **Verification / benchmark:** a fixed case matrix, expected behavior, conditions and evidence.
- **Bug report:** expected/actual behavior, reproduction, environment and retained evidence.

## Creating a task

1. Choose a form, write a concrete title, and select the owning Lane.
2. Forms target organization project `Ephemeral-AI-Lab/2`. Automatic addition requires the author to have project write access; add the issue manually if absent.
3. Set the project’s **Lane**, **Status** and **Task type**. Form selections are stored in the body and do not automatically synchronize project fields.
4. Apply the matching `lane:core`, `lane:engine`, `lane:api` or `lane:connect` or `lane:benchmark` label. Task/verification/bug labels apply from the form.
5. Track steps and acceptance criteria in the task checklist. Link implementation PRs, receipts and defects from that issue.

Boards and All tasks show repository issues; draft cards are reserved for the Overview view.

## Implementation and evidence

- [layerfs](https://github.com/Ephemeral-AI-Lab/layerfs): product implementation, architecture and setup guides.
- [layerfs-benchmark](https://github.com/Ephemeral-AI-Lab/layerfs-benchmark): harnesses, case matrices, fixtures and receipts.
- This repository: task issues and their templates.

Follow the current product verification/measurement rules. Preserve exact identities and failed/unrun results; do not automatically retry or replay uncertain operations. `fs-bench-pro` stays frozen.
