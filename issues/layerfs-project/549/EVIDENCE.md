# Evidence and acceptance plan for agent search

Companion to [the #549 draft](SPEC.md). Measurements below are historical. Proposed thresholds are review criteria, not promises or measured production outcomes.

## What the probes establish

The release probes timed the search command on an already mounted Linux 6.6 WSL2 filesystem with SQLite Normal. The first scan used an evicted SQLite fixture. A cold Store file does not imply cold native directory metadata. Each test harness used a **2 MiB immutable-object allowance** versus **64 MiB** in the production Sandbox. This falls below the 4 MiB sibling-prefetch and 16 MiB stream read-ahead thresholds. Both arms used the same harness. Do not rescale these times by the cache ratio.

| Workload and candidate | Reference → candidate seconds | Change in time | Median FUSE requests |
| --- | --- | --- | --- |
| Step 1, synthetic cold grep, 43,324 files | 12.801 → 9.921 | −22.5% | 200,428 → 113,779 |
| Steps 2+3, npm cold grep, initial | 12.992 → 10.714 | −17.5% | 129,304 → 106,238 |
| Same mount, second grep | 7.995 → 6.443 | −19.4% | 74,827 → 65,577 |
| Same mount, third grep | 2.256 → 1.228 | −45.6% | 22,786 → 9,082 |
| Steps 2+3, initial cold rg -j6 | 6.568 → 4.893 | −25.5% | 137,312 → 107,812 |
| Steps 2+3, initial cold find | 1.538 → 1.650 | +7.3% | 22,814 → 23,068 |
| First find fix, cold | 1.880 → 2.245 | +19.4% | 22,814 → 23,068 |
| Revised walk, cold find | 1.763 → 1.794 | +1.7% | 22,814 → 20,296 |
| Revised walk, original CPUs, cold find | 1.970 → 1.697 | −13.9% | 22,814 → 20,296 |
| Revised walk, cold grep | 15.050 → 14.108 | −6.3% | 129,298 → 105,871 |

Three alternating pairs per row, controls excluded. The npm tree has 52,137 files and 4,482 directories. Its reference already includes step 1. Separate candidate iterations, CPU sets and fixtures must stay separate. The revised walk cut cold grep LOOKUPs from 56,644 to 32,806. Both revised find medians came within the 5% guard, but main controls varied by more than 5%. The timing verdict is inconclusive. No step 2 or 3 timing in isolation and no final-walk repeat grep series are available here.

In one earlier continuous run, second grep issued 56,495 GETATTRs and zero file READs. The third needed only directory opens and closes. After 70 seconds, grep again issued 56,619 GETATTRs, zero READs and took 6.360 s. Immediate repeats and post-expiry repeats exercise different costs. The kernel can mark access time stale on reads even before expiry. Expiry and eviction are different.

### How to forecast a tool call

Use elapsed time from the caller. For a sequential call with unchanged overhead, total saving equals the fraction spent searching times the reduction in search time. For example, a 6.3% reduction in scan time saves about **4.4%** when search takes 70% of the call, or **0.6%** when it takes 10%. This example illustrates sensitivity. No measured 64 MiB remount speedup follows from it. Budget for single-digit gains on scan-heavy fresh calls as a hypothesis, little gain on startup-heavy calls, and evaluate repeated retained scans separately. Do not credit the 45.6% third-scan result to ephemeral calls.

## Code size baseline

The local engine counts in the [specification](SPEC.md) use three revisions of `dev/layerfs`. The starting point is the historical benchmark main with phase 1 already included. Recount after integrating current main.

| Comparison | From | To | Production added / removed | Tests added / removed |
| --- | --- | --- | ---: | ---: |
| Phase 2 | `32dd359bfb209b` | `121e9639b7ba3a` | 131 / 42 | 217 / 10 |
| Phase 3 and integration | `121e9639b7ba3a` | `127d534e623a5c` | 499 / 67 | 316 / 34 |
| Combined | `32dd359bfb209b` | `127d534e623a5c` | 624 / 103 | 530 / 41 |

Compare changed Rust files under `engine/` with LayerFS commit diff and file read at each endpoint. Count physical lines, including comments and blanks, using Python SequenceMatcher with autojunk disabled. Classify paths containing `/tests/` as tests and the other engine Rust files as production. Ignore timestamp-only changes. Changes to the same lines in both phases explain why gross additions and removals differ from the combined diff. Net totals agree. This method excludes the fuser repository, scripts, manifests and prose.

## Memory model

Configured allowances for one surviving Sandbox daemon serving one Store, in MiB. Assume the default pager target and one overlay connection per mounted Workspace. The memo column is an upper allowance. Prefetch probation is included in the 64 MiB.

| Deployment | Objects | Decoded | Inode memo | Pager targets | Illustrative sum |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 Workspace | 64 | 16 | ≤1 | 4 | 85 |
| 4 Workspaces on one daemon | 64 | 16 | ≤1 | 16 | 97 |
| 4 separate daemons, one Workspace each | 256 | 64 | ≤4 | 16 | 340 |

**None of these sums is RSS or an RSS ceiling.** A single shared daemon has 12 MiB more configured pager targets going from one to four mounts. It also owns per-mount overlays, inode references, cookies, native allocations, buffers and transient Commit state. A target can remain mostly unused or be exceeded. Linux may retain separate copies of file pages across views. A compiler and a watcher have their own memory. Do not add daemon RSS to a cgroup total that already includes it.

**Planning gate.** Add 0 MiB to configured cache budgets. Expect roughly flat daemon idle RSS relative to matched main, with possible extra live references during scans. Investigate and hold an unexplained increase above 5% in matched peak or quiet RSS beyond control noise. Example only, if four-Workspace main peaks at 200 MiB, the review line is 210 MiB. Treat unstable baselines as inconclusive. Require no continuing growth in retained references, mount count or quiet memory across equivalent remount cycles after warm-up.

Sample the daemon separately before mount, at mounted idle, through each command and Commit, after unmount, and again after a fixed 30 s quiet interval. Record RSS, RssAnon, phase-local sampled peak and lifetime high-water separately. Record tool process-tree PSS and cgroup memory.current, peak, file and slab charges separately where available. Use equivalent cgroup scopes. Report measurement interval and blind spots. Keep the daemon alive when comparing post-unmount samples. Confirm PID and start time. Mark unavailable counters unknown.

## Campaign before a release claim

1. **Freeze inputs.** Production release binaries with the 64 MiB Sandbox profile and default FUSE settings. Record exact commits, fuser revisions, image, kernel, CPU affinity, limits, Store identity, tree digest, command, expected output and starting cache state. Check the installed daemon identity for every arm. Use isolated disposable Stores. Record a native control on the same tree with comparable residency. Never use machine-wide cache drops.
2. **Separate the arms.** Current main with step 1, step 2 rebased onto that baseline, then steps 2+3 on that step 2. Compare adjacent arms and the combined candidate against main. Run two main controls and five predeclared alternating pairs per primary case. Independently prepare each arm. Keep all observations including failed runs. Report paired differences, median, spread (control range divided by the smaller control), FUSE opcode counts, daemon cache hits/misses where available and Store trips. Mark a result inconclusive if control spread exceeds the claimed effect or the applicable regression tolerance. Do not repeat for a favorable sample.
3. **Primary lifecycle.** First run a prescribed priming call, unmount, and verify the same daemon survives. Time a new mount → exec → optional verified Commit → unmount. Test the same root, a changed root and a working set larger than cache. Separate read-only commands and write-bearing calls. Include small metadata queries. Record each phase and total, including any necessary drain. Count primer cost in the whole-session result. Label deliberately warm repeats as such.
4. **Controls.** Separately time a fresh Sandbox including creation and teardown, and a retained mount with scans 1–5 plus a repeat after a 70 s idle gap. Keep each test invocation within 120 s, including the PostgreSQL runs. Record any timeout as a hang. Use separate timed calls on a retained mount with the pause outside the invocation. Track a 100-call agent trace including tiny reads, search, edits, builds and deliberate idle gaps. Report per-operation median and p95, failures and total active time. Do not infer p95 from five pairs.
5. **Coverage.** Run grep -r and rg -j6 on SQLite Normal and PostgreSQL, including 10 ms round-trip latency. Verify output against the expected snapshot outside timing. Run Linux 6.8 and 6.12, including CREATE and RELEASE behavior. Check one and four Workspaces, multiple readers on one mount, a concurrent writer, and competing sibling builds. Test the default and writeback correctness paths separately. Keep API, NFS and mounted FUSE timings separate.
6. **Release gates.** No more than 5% median slowdown for find -name, du -s, ls -lR, tar, git status or 1,000 single-file operations. No increase in Commit elapsed time or CPU, or step 3 remote Store trips. Check both tiny calls and whole-session time. Treat a measurable regression as a blocker and noise as unresolved. Only ship a change after its intended gain and resource costs are demonstrated. Keep each PR's review and evidence independent.

## Fixed one-hour attribute experiment

Compare 60, 300 and 3,600 seconds on the same step 3 revision and workload. Vary only the ordinary attribute lifetime on default mounts. Run each delay on an independently primed mount. Confirm a fresh attribute reply at time zero and use its timestamp, not the last tool exit. Keep the pause outside timed invocations.

- Check an unchanged resident file and directory with ordinary stat. At 30 s expect all three lifetimes to give hits. At 70 s expect hits for five minutes and one hour. At 310 s and 3,540 s expect hits only for one hour. At 3,610 s expect all three to require a refresh. Use a separate one-hour run to confirm a hit at minute 59 leaves a refresh due at minute 61. Verify no background refresh and a hit immediately after the fresh reply.
- Repeat with real searches, an intervening edit or merge, memory pressure and a fresh mount. Count GETATTR, LOOKUP and READ separately. Attribute-only checks isolate expiry. Record kernel invalidations and eviction where observable. Require immediate visibility of changes throughout the hour.
- If repeated missing paths account for significant LOOKUP traffic, compare 60 s and one hour for negative entries separately with attributes held constant. Check immediate visibility after create, link, rename into a missing name and merge, including a concurrent late negative reply. Reject any stale absence.
- Adopt only with repeatable retained-mount latency and request gains, unchanged safety and resource gates, and explicit approval of the policy change. Require a measurable gain over five minutes to justify one hour. Keep 60 s if remounts or invalidations erase the benefit.

## Stop cases

- Verify names, bytes, size, links, mode, mtime and deleted-open contents across WRITE, mmap, truncate/regrow, append, hard links, replacement, rename, unlink, Commit and merge. Force a late LOOKUP or READDIRPLUS answer across an install, busy directory rewind and overlapping open. Test immediately, after expiry and after eviction. No duplicate names on a stable scan. Check documented stale-descriptor behavior. Never wait for expiry to hide a failure.
- Launch a redirected background child from A with an open file, mapping or working directory in B. Exit the parent. Add an external process with no exec record. Verify neither quiet workspace is silently reclaimed. Check that a new mount sees an external Branch advance while the original live view retains its own base until an explicit operation changes it.
- Exercise writes after capture, failed writeback drain, conflict markers, a lost Commit reply and failed invalidation. Preserve unresolved work. Compare a confirmed, quiescent Commit with a fresh mount. Reject wrong answers, silent loss, hangs, stale state after a successful invalidation boundary or serving data outside the authorized view. During concurrent edits check allowed outcomes, then compare after quiescence.

## Evidence trail

- Local LayerFS project `dev/layerfs`, reference main `32cb07b697b801` (upstream `42784732b890`). See engine agent rules on lifetimes, Sandbox `lifecycle/serve.rs`, VFS `base/cache.rs`, `inode_memo.rs`, `ahead.rs` and `streams.rs`, Content `tree/pages/decoded.rs`, FUSE `request/reply.rs` and `session/invalidate.rs`, StoreService `families/file/list.rs` and SDK Workspace unmount documentation.
- Step 1 evidence in `perf/layerfs-project-549/README.md` and `results.txt`. The historical npm baseline is `32dd359bfb209b`. The combined implementation after test-only cleanup is `find549-fast62` at `127d534e623a5c`. Evidence branch `find549-probe62` at `12d85fede9ac6c` holds `dependency.tsv`, `find-followup.tsv` and their companion reports in the same directory. Verify the cache parameter in `engine/crates/layerfs-daemon/tests/support/mounted_commit.rs` lines 62–69.
- Independent design reviews covered cross-Workspace process ownership and measurement validity. Their constraints are incorporated above. No production campaign ran for this draft.
