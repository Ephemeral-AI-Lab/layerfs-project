# Store lifecycle simplification · #473

**Status at 29 December 2026** — [PR #1796](https://github.com/Ephemeral-AI-Lab/layerfs/pull/1796) merged into GitHub main at [9b69065982bd](https://github.com/Ephemeral-AI-Lab/layerfs/commit/9b69065982bdbc142f881bab830017e064eb0ad6). The published tree matched the staged candidate. [#473](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/473) and all six implementation issues remain open.

The goal is for ordinary callers to use the authoritative Store immediately after an interruption. Maintenance must be able to establish what happened without guessing whether to replay an operation or delete a copy. The main remaining risk is retiring the only usable copy before its replacement is durable.

## What shipped

The following is cumulative across the workstream. The final PR tightened recovery decisions within the remaining cases.

- **Ordinary access.** Ordinary Store admission no longer runs generic maintenance settlement. Explicit maintenance still handles unresolved operations. Project writes retain project-specific repair.
- **Moves.** The receiver checks copy generation and physical identity before deletion. Returning from A to B and back to A cannot authorize an old cleanup request against the replacement. Retirement is derived from matching source evidence. Incomplete identity yields an unknown result. Older readers still receive a derived flag.
- **Maintenance.** Removal and compaction refuse to overwrite unsettled intent under the Store lock. This eliminates saving and restoring the previous operation on failure. Ordinary leases still respect live owners.
- **Backup and restore.** Backup checks its planned Store binding and location again at admission. Backup, restore and compaction no longer need separate leftover records for their staging work.
- **Projects.** SQLite and PostgreSQL publish the LayerStack and initial main branch in one transaction. Imported bytes stay outside that transaction. New Init claims use ownership in place of a separate uncertainty flag. Failed deletion preserves legacy evidence. Unresolved Init no longer suggests destructive cleanup.
- **Worker replies.** Classification and eviction use the same evidence. A refused response cannot be evicted as a success.

## What the numbers mean

```text
Original inventory                                      31
  Backup, restore and compaction leftover records       -3
  LayerStack visible without main                       -1
  Project deletion Done marker                          -1
                                                        --
Remaining recovery and compatibility cases              26
```

Five of 31 cases retired cumulatively (16.1%). PR #1796 removed redundant decisions inside retained cases and retired zero additional whole rows. The inventory counts recovery situations, including old formats. It does not measure the number of enum variants or the number of writes on a successful call.

The final PR changed 76 files (+3,038 / −1,705 lines including docs and tests). Production code went from 299,602 to 299,600 lines. Core was unchanged, engine grew by 16, control shrank by 20 and API grew by 2.

An earlier Option A review counted eight home-record writes before and five after on a clean move, with seven progress events preserved. That count excludes handoff, backlog, worker fingerprints and SQLite writes. It is not a latency measurement. No new per-chunk sync was added.

## Why stop at 26

| Interruption | Evidence still needed | Risk if collapsed |
| --- | --- | --- |
| Worker or caller dies before the answer arrives | Publication result and request identity, if known | A missing lookup can lead to replay of completed work |
| Cleanup arrives after a replacement | Exact copy identity, authority and staging location | Deletion of live data or loss of the only usable copy |
| Project delete is retried | Whether admission is pending or ownership has been released | A retry can target a newly created project with the same name |
| Old and new binaries overlap | Legacy lease and record semantics | A maintainer can bypass a live reader |

Reaching 16 would require ten further cases to have equivalent evidence elsewhere. For each proposed removal, identify the authoritative record, specify the safe action when it is missing, and test interruption, lost replies, replacement and legacy readers. A process-kill test cannot prove that writes survive power loss.

## Remaining work and suggested order

| Issue | Next work | Evidence needed to close |
| --- | --- | --- |
| [#513](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/513) · ownership | Complete lifetime protection and verify old leases alongside new locks before removing the close fence | Kill caller and worker separately. Show incompatible work is refused, protection releases after death and maintenance progresses under continuous arrivals |
| [#517](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/517) · projects | In parallel, resolve dead owners, incomplete entries, stale indexes and delete retries | Interrupt publication and index updates, recreate names, and verify list, lookup and delete across machines while independent imports overlap |
| [#514](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/514) · moves | Establish durability ordering before source retirement and finish phase reduction | Test power loss, full disks, delayed cleanup, mixed builds and dropped replies. Verify one authoritative copy and measure residual bytes |
| [#515](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/515) · upgrade and compact | Use format and swap evidence to resolve interrupted operations. Coordinate engine recovery with #471 | Interrupt before and after publication. Confirm format, heads, contents and accounting without generic settlement |
| [#516](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/516) · backups | Replace legacy unchanged checks and reconcile upload, install and index publication | Lose replies, roll back bucket objects and replace destinations between attempts. Prove retries preserve unrelated work |
| [#518](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/518) · migration | Finish after #514–#517. Audit consumers and retire obsolete fields only when all supported readers can recover | Run the mixed-version rollout, crash matrix and matched release benchmarks. Explain every retained case |

**Priority** — Start ownership testing and move durability research together. Run project recovery independently. Keep the durability decision explicit before allowing source retirement. Reserve final field removal for the migration review.

[#373](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/373) closed as a duplicate tracker. All 32 findings and decisions plus four shared acceptance criteria were transferred and verified. The routing table on #473 preserves the original order. CLI, SDK, platform and documentation follow-ups remain on the parent.

## Verification and limitations

| Checkpoint | Results |
| --- | --- |
| Final integrated candidate, dev/layerfs branch publish473h at 12354fc87ad604 | Formatting, workspace Clippy, commit attribution and retired-name checks passed. Eleven focused programs yielded 448 passes, two failures and five ignored. Both thread-limit failures reproduced on unchanged main with Linux EBUSY |
| Earlier targeted checks | 273/273 privileged mount cases, 200/200 concurrency repetitions, 16/16 read-only cases on each CLI generation and 8/8 codec checks. Four extra rotations yielded 3,262 passes and 36 not run |
| Earlier default suite | 5,862 passed, nine failed, 156 not run. Eight failures reproduced on main. The remaining fixture passed in a clean build directory |
| Earlier unprivileged shared runner | 6,078 passes and 280 raw failures, 272 outstanding after classification. Of 30 newly flagged failures, 28 required privileged FUSE and two reproduced on the immediate baseline |

The broader suites were not rerun in full after the last upstream integration. Compatibility samples do not establish a live mixed-version rollout.

[Earlier paired measurements](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/473#issuecomment-8157965188) showed the 300 MiB round trip rising from 2,203 to 2,329 ms (+5.7%) and worker peak RSS rising from 33,024 to 33,792 KiB (+0.75 MiB). These results predate the final merge. Speed and RSS improvements remain unproven. Repeat matched main and candidate runs with the same durability settings, workload, isolation and concurrency. Report throughput, CPU, p50/p95 latency, idle and peak RSS, record writes, round trips and staging bytes.

## Evidence

- [GitHub merge report and stopping rationale](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/473#issuecomment-8180674545)
- Local research records in `dev/layerfs-project` on `plan473-review29` include `OPTION-A.md`, `SIMPLIFICATION-MERGE.md` and `SIMPLIFICATION-REVIEW.md` alongside this document.
