# Store lifecycle simplification · #473

**30 December 2026** · [#473](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/473) and [#518](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/518) complete the Store lifecycle implementation for process interruption and reported I/O failures while the OS stays up. Five of 31 recovery cases were retired. The remaining 26 protect distinct outcomes. [#533](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/533) tracks additional verification. Power loss is outside this scope.

[Store recovery](https://github.com/Ephemeral-AI-Lab/layerfs/pull/1796), [maintenance guards](https://github.com/Ephemeral-AI-Lab/layerfs/pull/1824), [restore lock checks](https://github.com/Ephemeral-AI-Lab/layerfs/pull/1828) and [move residue simplification](https://github.com/Ephemeral-AI-Lab/layerfs/pull/1830) are on main.

## Outcome by issue

| Issue | Outcome |
| --- | --- |
| [#513](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/513) | Local readers and worker caches hold lifetime locks. Keep the close fence and compatibility leases to protect handoff across generations. If the final record cannot be written, the caller receives settlement details. Other processes can still see the owner until it exits. |
| [#514](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/514) | The original copy stays authoritative until installation is verified and the home record switches placement. Deletion requires proof of the original copy. Keep send and install distinct so a partial transfer cannot authorize deleting a Store. Failure to prove ownership can require manual cleanup. |
| [#515](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/515) | Upgrade recovery reads the installed format. Compaction uses engine evidence. Ordinary reads leave pending evidence untouched. Keep the pre-dispatch marker and PostgreSQL `gc_op`. Engine work remains under [#471](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/471), including [foreign-host Init liveness after disconnect](https://github.com/Ephemeral-AI-Lab/layerfs/issues/1685). |
| [#516](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/516) and [#517](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/517) | Closed. Backup and restore use their own publication evidence. Project initialization publishes the Stack with its initial main branch. Delete retries check the original Stack. |
| [#518](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/518) | Closed. [Recovery tests and migration guide](https://github.com/Ephemeral-AI-Lab/layerfs/pull/1868), [simpler upgrade and compact results](https://github.com/Ephemeral-AI-Lab/layerfs/pull/1872) and [host worker guidance](https://github.com/Ephemeral-AI-Lab/layerfs/pull/1877) landed. Retain compatibility readers, receipts and shared Machine and Sandbox logic. |

## Why 26 cases remain

The [recovery inventory](https://github.com/Ephemeral-AI-Lab/layerfs/blob/4fd233cf279812a4de25496bd84c36017ecb6be6/docs/architecture/control/stores-and-projects/explicit-recovery.md#which-evidence-must-survive-an-interruption) maps each retained case to its evidence. New writes no longer create separate backup, restore or compaction leftovers (9–11), a Stack without main (23) or a final delete marker (26). The original target of ten would discard evidence still in use. Engine changes under [#471](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/471) and planned removals under [#528](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/528) have separate scopes.

The [last refactor](https://github.com/Ephemeral-AI-Lab/layerfs/pull/1876) removed **1,015 net production lines** (297,722 to 296,707) without retiring another case. This count covers that PR alone.

## What callers can rely on

- Reads do not finish earlier maintenance. Store status still reports `last_op` and leftovers. Backup uses its link and attempt to decide the transfer. An older `incoming_on` hint identifies a location and gives no proof of ownership. Preserve unknown fields and verify exact identities before cleanup.
- An unknown reply and a proven commit whose delivery failed have different eviction rules. A stopped call can report a commit and a separate settlement error. Keep the progress sequence, `detail.recorded` and `detail.settle`. A clean local doctor report says nothing about host worker receipts.
- Compatible layout 4 homes can advance to 5. The older CLI refused the upgraded home. Mixed-worker moves either verified the payload or refused without deleting the source. No reverse migration is promised.
- After the project and receipt disappear, a repeat delete returns `NotFound`. A reused name can now refer to another Stack. Check its identity before any new request.

## Downstream checks on the merged implementation

The audit covered CLI, API, Node, MCP, plugins, scripts, doctor and dsh-layerfs. The live runs used isolated Linux Stores and the code at [4fd233cf](https://github.com/Ephemeral-AI-Lab/layerfs/commit/4fd233cf279812a4de25496bd84c36017ecb6be6).

- **Node 22.22.1.** Nine tests passed across events, doctor and native panic. Concurrent exports on the same and separate Stores let one stop while its sibling completed. A panic returned `Unknown`. Store and Branch lookup and a file read preserved a seeded dead move record byte for byte. A repeat delete returned `NotFound`.
- **Worker recovery.** The direct doctor probe and three worker-fault tests passed. Both full public doctor calls preserved two seeded local receipts. After a real fault returned `Unknown` and the Branch advanced, SDK `commit.get` with the original attempt and `detail: true` resolved the exact prior Commit without replay. A miss is inconclusive.
- **[dsh-layerfs at 7aa9eaa](https://github.com/Ephemeral-AI-Lab/dsh-layerfs/tree/7aa9eaa050440d6f39289774661fa749f4d0c5f9).** On Node 24.22.3, 33 upstream tests and a live recovery check passed. The router returned 200 then 404 with one removal callback and an empty list. React rendered a live SQLite `compact · mark` phase and cleared it after the two-second cache expired. Server rendering used the project's UI stubs. Browser interaction remains unverified.

## Earlier Linux checks through PR #1830

- **Ownership.** Twelve lease and warm-worker combinations exercised pre- and post-#1824 binaries. Both generations completed 12 compactions during continuous read arrivals. The removal tests check reader admission during the close gap, before deletion and after completion.
- **Moves.** Thirteen scenarios on each build exercised both directions, staged-write failures, bounded out-of-space conditions and forced termination. A normal move made five Store record writes. A 300 MiB interrupted send left 8 MiB of staging and zero after explicit retry. Heads and payload digests matched. Incompatible workers refused the tested moves safely. The upgrade from home layout 4 to 5 is one-way.
- **Upgrade and compact.** SQLite interruption and live PostgreSQL 18.7 tests covered lost replies, conversion and swap outcomes, accounting, and standby loss before publication. The primary and streaming standby used separate data directories in one sandbox. These runs did not simulate independent host failures.
- **Integrated checks.** Formatting and Clippy passed. The regular selection passed 899 tests with seven ignored, excluding the known thread-limit fixtures. The separate fault-enabled runs passed 46 interruption and 27 Store fault cases. These are targeted results.
- **Performance.** [Paired measurements and controls](https://github.com/Ephemeral-AI-Lab/layerfs/pull/1830) found no repeatable speed or RSS regression. The 30 and 300 MiB move medians were 1.63% and 1.54% faster. Paired worker peak RSS changes were +186 KiB and zero against control differences of 384 and 382 KiB. Median peak daemon RSS was flat in the parallel execution matrix through 16 Workspaces with four execs each. These results are specific to the measured Linux workloads.

## Later measurements and limits

- [Recovery qualification](https://github.com/Ephemeral-AI-Lab/layerfs/pull/1868) covered 135 stage-stop and 28 process cases on Linux across separate fixtures. There were 27 Store fault, two export-race and 19 worker fault passes in separate selections. These selections overlap. Root and remote fixtures that reported `NOT_RUN` receive no credit.
- Store record replacements were unchanged in the [recovery comparison](https://github.com/Ephemeral-AI-Lab/layerfs/pull/1872). Store and Branch get made zero, each move direction five, upgrade three and compact two. Delayed PostgreSQL init, compact and delete repeated at approximately 91, 107 and 65 transport exchanges on both builds. Direct worker request counts remain outstanding.
- The same comparison included 1 GiB transfers. The fresh move median rose 1.93% with 224 KiB more peak RSS. Three same-Store pairs took 22.78% longer. The four-Workspace delayed PostgreSQL median rose 2.95% across 15 pairs against 11.25% control variation. The shared host leaves causality unresolved.
- In [PR #1876](https://github.com/Ephemeral-AI-Lab/layerfs/pull/1876) the 30 MiB move took 2.71% longer with 4.46% more CPU and 80 KiB more peak RSS. The 300 MiB move took 3.07% less time with 392 KiB less peak RSS. Four-Workspace p95 readiness rose 18.44% with substantial variation. The owner accepted the tradeoff for that merge. The results do not establish performance parity.
- The full Linux helper run at 4fd233cf reported 6,242 passes, 276 failures and 64 ignored tests across 301 programs before classification. The saved failure list held 272. The one newly flagged [unmount assertion](https://github.com/Ephemeral-AI-Lab/layerfs/issues/1869) also failed before this change. The test and corresponding status implementation matched the previous main byte for byte.

## Disposition of [#373](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/373)

The superseded issue remains closed as a duplicate. Its routing table assigns the other 21 entries to #513–#517. The 15 entries assigned to #518 and #473 are accounted for below.

| Items | Evidence or disposition |
| --- | --- |
| 09, 14 | [Signal tests](https://github.com/Ephemeral-AI-Lab/layerfs/blob/4fd233cf279812a4de25496bd84c36017ecb6be6/api/crates/layerfs-cli/tests/stage_stop/answer_stages.rs) cover a written answer and failed waits. The [CLI reference](https://github.com/Ephemeral-AI-Lab/layerfs/blob/4fd233cf279812a4de25496bd84c36017ecb6be6/docs/architecture/api/front-ends/README.md#L145) lists exit 3. |
| 12, 20 | Unavailable backup and doctor fixtures report `NOT_RUN`. The [Store fault lane](https://github.com/Ephemeral-AI-Lab/layerfs/blob/4fd233cf279812a4de25496bd84c36017ecb6be6/tools/ci_tests.py#L193) selects export races. Both cases also passed directly. |
| 21, 22 | The [SDK guide](https://github.com/Ephemeral-AI-Lab/layerfs/blob/4fd233cf279812a4de25496bd84c36017ecb6be6/docs/versioned/2.0.0/sdk.md#L178-L193) describes export totals. The [cleanup guide](https://github.com/Ephemeral-AI-Lab/layerfs/blob/4fd233cf279812a4de25496bd84c36017ecb6be6/docs/architecture/control/stores-and-projects/README.md#L218-L220) distinguishes a busy cleanup entry from refusal of Store admission. |
| 24 | [Sandbox tests](https://github.com/Ephemeral-AI-Lab/layerfs/blob/4fd233cf279812a4de25496bd84c36017ecb6be6/api/crates/layerfs-api/tests/sandbox/records.rs#L193-L239) preserve the dead uncertain intent on Unavailable and Unsupported. |
| 29, 30 | All 18 inspect tests passed on the earlier selection. Isolated thread-limit checks remain in [#533](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/533). [Concurrent Node cancellation](https://github.com/Ephemeral-AI-Lab/layerfs/blob/4fd233cf279812a4de25496bd84c36017ecb6be6/api/node/test/calls/events.test.mjs#L189-L228) passed live. |
| 31, 32 | Native macOS interruption tests remain in #533. Defer Python cancellation until a Python binding exists. |
| 33, 34 | The [response contract](https://github.com/Ephemeral-AI-Lab/layerfs/blob/4fd233cf279812a4de25496bd84c36017ecb6be6/api/crates/layerfs-api/tests/calls/contract.rs#L1352-L1375) preserves committed effects and settlement errors. The targeted checks above do not prove every historical failure before and after its fix. Track missing cases in #533. |
| 35 | Keep the J5 review of engine cleanup of abandoned Init rows and GC intents with #471. The cross-host liveness check remains open. |
| 36 | Ordinary reads preserve evidence. Keep the [public phase descriptor](https://github.com/Ephemeral-AI-Lab/layerfs/blob/4fd233cf279812a4de25496bd84c36017ecb6be6/docs/architecture/api/calls/errors-and-events.md#L276) and PostgreSQL runtime phases distinct. |

## Follow-up

[#533](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/533) owns native macOS, independent host failure, the full maintenance overlap matrix, direct worker request counts and outstanding verification above. Separate issues cover [PostgreSQL upgrade stop handling](https://github.com/Ephemeral-AI-Lab/layerfs/issues/1712) and [legacy owner identity](https://github.com/Ephemeral-AI-Lab/layerfs/issues/1843).

See the [baseline](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/473#issuecomment-8157212397) and [initial merge report](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/473#issuecomment-8180674545). The live downstream reproducer is on `dev/layerfs-project` branch `dsh518live30` at `121e34a5ec7a86`.
