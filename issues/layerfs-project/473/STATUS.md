# Store lifecycle simplification · #473

**30 December 2026** · [#473](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/473) remains open for final migration review and the remaining cross-cutting checks. The ownership, move and engine-control work is complete for process interruption while the operating system stays up. Power loss is outside this qualification.

[Store recovery](https://github.com/Ephemeral-AI-Lab/layerfs/pull/1796), [maintenance guards](https://github.com/Ephemeral-AI-Lab/layerfs/pull/1824), [restore lock checks](https://github.com/Ephemeral-AI-Lab/layerfs/pull/1828) and [move residue simplification](https://github.com/Ephemeral-AI-Lab/layerfs/pull/1830) are on main.

## Outcome by issue

| Issue | Outcome |
| --- | --- |
| [#513](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/513) | Local readers and worker caches hold lifetime locks. Keep the close fence and compatibility leases to protect handoff across generations. If the final record cannot be written, the caller receives settlement details. Other processes can still see the owner until it exits. |
| [#514](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/514) | The original copy stays authoritative until installation is verified and the home record switches placement. Deletion requires proof of the original copy. Keep send and install distinct so a partial transfer cannot authorize deleting a Store. Failure to prove ownership can require manual cleanup. |
| [#515](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/515) | Upgrade recovery reads the installed format. Compaction uses engine evidence. Ordinary reads leave pending evidence untouched. Keep the pre-dispatch marker and PostgreSQL `gc_op`. Engine work remains under [#471](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/471), including [foreign-host Init liveness after disconnect](https://github.com/Ephemeral-AI-Lab/layerfs/issues/1685). |
| [#516](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/516) and [#517](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/517) | Closed. Backup and restore use their own publication evidence. Project initialization publishes the Stack with its initial main branch. Delete retries check the original Stack. |
| [#518](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/518) | Open. Complete the downstream reader and migration audit before removing compatibility fields. |

## Why 26 cases remain

The [recovery inventory](https://github.com/Ephemeral-AI-Lab/layerfs/blob/main/docs/architecture/control/stores-and-projects/explicit-recovery.md#which-evidence-must-survive-an-interruption) maps each retained case to its evidence. Five of the original 31 cases were retired. The latest change removes a temporary copy of the Store record, a one-item vector and 37 production lines. It does not retire a separate recovery case.

The Store status API still reports `last_op` and leftovers. A backup uses its link to establish upload state. Old `incoming_on` and transfer hints supply locations only. A worker's unknown response cannot be evicted like a committed answer whose delivery failed.

## Checks and limits

- **Ownership.** Twelve lease and warm-worker combinations exercised pre- and post-#1824 binaries. Both generations completed 12 compactions during continuous read arrivals. The removal tests check reader admission during the close gap, before deletion and after completion.
- **Moves.** Thirteen scenarios on each build exercised both directions, staged-write failures, bounded out-of-space conditions and forced termination. A normal move made five Store record writes. A 300 MiB interrupted send left 8 MiB of staging and zero after explicit retry. Heads and payload digests matched. Incompatible workers refused the tested moves safely. The upgrade from home layout 4 to 5 is one-way.
- **Upgrade and compact.** SQLite interruption and live PostgreSQL 18.7 tests covered lost replies, conversion and swap outcomes, accounting, and standby loss before publication. The primary and streaming standby used separate data directories in one sandbox. These runs did not simulate independent host failures.
- **Integrated checks.** Formatting and Clippy passed. The regular selection passed 899 tests with seven ignored, excluding the known thread-limit fixtures. The separate fault-enabled runs passed 46 interruption and 27 Store fault cases. These are targeted results.
- **Performance.** [Paired measurements and controls](https://github.com/Ephemeral-AI-Lab/layerfs/pull/1830) found no repeatable speed or RSS regression. The 30 and 300 MiB move medians were 1.63% and 1.54% faster. Paired worker peak RSS changes were +186 KiB and zero against control differences of 384 and 382 KiB. Median peak daemon RSS was flat in the parallel execution matrix through 16 Workspaces with four execs each. These results are specific to the measured Linux workloads.

## Remaining work

1. Finish [#518](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/518) by checking downstream plugins, scripts and dsh-layerfs against legacy records, response fields and repeated deletion. Document the supported migration boundary. Preserve unknown outcomes and refuse unproved deletion.
2. Reconcile the remaining [#373 items routed to the parent](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/473) with current CLI, SDK and platform support. Record the disposition of each item before closing the parent.
3. Document any remaining gaps in the original measurement matrix, including delayed PostgreSQL traffic, larger manual transfers and macOS interruption coverage. The Linux results above do not cover those configurations.

Historical evidence includes the [initial merge report](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/473#issuecomment-8180674545) and local research on `dev/layerfs-project` branch `plan473-review29`.
