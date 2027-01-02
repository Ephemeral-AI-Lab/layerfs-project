# Search in short-lived agent workspaces

Draft for [layerfs-project #549](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/549) · 3 January 2027 · Linux FUSE, default mounts without writeback

[Implementation handoff](HANDOFF.md) · Current code snapshots, checks, unfinished work and agent assignments. The local line counts below describe the earlier planning baseline.

**Decision requested.** Optimize the common case where a tool gets a fresh mount in an existing Sandbox. Preserve an explicit option to keep using the same live Workspace. Keep the existing cache sizes and caller-controlled unmount. Evaluate a fixed one-hour attribute lifetime separately for retained mounts. Measure first, then ship each numbered step separately in the parent issue's order.

**Five phases and one optional experiment.** Phase 1 is in main. Validate and ship the local changes for phases 2 and 3 separately, starting with directory caching on the existing fuser revision. Only phase 3 needs the fuser fork changes. Run the consistency checks before trying the optional one-hour lifetime in 3b. Proceed with phases 4 and 5 only where profiles show avoidable work. Phase 5 covers direct file calls. The parent roadmap's NFS work (step 6) stays deferred. Baseline measurement and correctness checks apply across phases.

**What to expect.** Plan for a modest first-scan improvement and a larger benefit on repeated walks of a retained mount. For capacity planning, assume **zero end-to-end speedup and unchanged daemon RSS** until the production comparison runs. A new mount starts with empty kernel caches. A surviving Store daemon can save storage work but the kernel must still request the data.

## 1. Which view does the next tool see?

| Caller needs | Caller action | What may carry over |
| --- | --- | --- |
| Current Branch at the start of a tool call (primary case) | Mount afresh in the surviving Sandbox. Record the mounted Commit and verify it if a particular revision is required. | Verified immutable objects in the same live Store binding. New kernel view and overlay. |
| Live edits, watcher, build or server | Pass the existing Workspace identity explicitly to each command. Keep every dependency mounted. | Same installed base plus private edits, valid kernel pages, names and attributes. |
| New isolation boundary | Start a separate Sandbox and mount. | No assumption of shared kernel view or daemon cache. Host backing pages may still be warm. |
| Search committed content only | Use the existing file API with an explicit revision when supported. | Process-local Store state can survive only with its owner. Live overlay changes are outside this view. |

A Branch can advance while a Workspace stays on its installed base. A status check detects movement at that instant. It cannot guarantee the next command sees the head. Never silently merge, refresh, replace a Workspace by name or reuse it for a different principal. An ordinary recursive search is a series of filesystem operations, with no atomic snapshot guarantee during edits.

### Concurrent work and teardown

- A Sandbox can contain a compiler, server, watcher, external process and several tool calls. A process launched from A can use a descriptor, mapping or working directory in B. Treat visibility and permissions as part of deployment. Separate mutually untrusted users. Cache membership never grants access.
- The caller owns lifetimes. A returned exec, empty command list, clean status or quiet timer cannot establish idleness. Preserve the mounts that active work depends on. No idle lease, automatic LRU unmount, background reaper or implicit Commit.
- For disposable calls, use a dedicated Workspace with known users. End dependencies explicitly. To preserve edits, quiesce writers including descendants and external users, Commit, confirm the outcome and check for later edits. A successful capture can precede another write. Keep the Workspace on conflicts, failed drain, uncertain publication or unknown usage. Destroy only on explicit owner intent after resolving what to preserve.
- On target main, unmount revokes the view, can stop commands and can lose dirty work. Use the target's lifecycle contract. The installed 2.0.1 CLI still advertises older unmount flags. Command completion and unmount are separate events.

## 2. Cache policy matrix

| Data | Owner and identity | Retention and budget | Change or eviction |
| --- | --- | --- | --- |
| File bytes and mappings | Linux inode in one live FUSE view | Kernel-managed page cache | Kernel handles local writes. Invalidate affected pages on a changed install. Let Linux reclaim clean pages. |
| Listings (step 2) | Directory inode in that view | While valid and resident | Detect local changes. After merge, invalidate names before directory pages. Preserve rewind, overlap and open handle rules. |
| Existing names | Parent and name in that view | Ordinary positive names up to one year | Expire or invalidate changed bindings and replacements. Retain special rules for outgoing files. |
| File and directory attributes | Inode in the live view | Baseline 60 s. Step 3b tests a fixed hour for ordinary attributes against 60 s and 5 min. | Refresh on demand after expiry or earlier invalidation. Preserve special handling for CREATE, outgoing entries and writeback. |
| Absent names | Parent and missing name | Keep 60 s during the attribute trial. Test an hour separately only if repeated misses matter. | Creation replaces the negative entry. Invalidate added names on merge. |
| Verified objects, lengths and portable metadata | One live daemon Store binding within one authorization context | 64 MiB charged LRU. Speculative small-file reads use FIFO probation within it. | Admit by immutable identity. Evict under budget pressure. Never cache errors or unpublished mutable state here. |
| Decoded tree pages and inode values | Same binding, immutable page ID or table root plus serial | Separate decoded LRU up to 16 MiB. Fixed inode memo up to 4,096 slots and 1 MiB at this setting. | Recheck context on reuse. Replace memo slots on collision. |
| Workspace changes | Private overlay for each Workspace | SQLite pager target 4 MiB per Sandbox Workspace | Commit captures a frontier. Reclaim through existing lifecycle only. No eviction of unsaved edits. |
| Direct file queries (step 5) | Process that opens the Store, scoped to the authorization context | Existing StoreService object allowance 16 MiB. Audit decoded-page reuse within existing budgets. | Check snapshot, visibility and parent context on every use. No cross-process hit assumed. |

**Keep kernel caches private to the view.** Two Workspaces can write different contents under the same inode serial. Share the immutable inputs below them. A full remount loses kernel reuse even with a very long TTL. A different daemon has a different cache. No machine-wide cache or shared writable kernel inode.

**Correctness precedes expiry.** Retain the 60-second default until the following checks pass and a policy change is approved. Audit deferred append invalidation, which currently ignores queue and notification errors. Distinguish harmless absence and terminal teardown from an unconfirmed invalidation on a live mount. Require a tested failure path that prevents serving a known stale view without deadlocking the reply path. Do not depend on expiry to repair it. A longer TTL cannot prevent kernel-driven access-time invalidation.

**Step 3b candidate.** Start a fixed hour when Linux accepts fresh ordinary file or directory attributes from LOOKUP, GETATTR, SETATTR, other eligible entry replies or READDIRPLUS on default mounts. A cache hit at minute 59 leaves one minute. With no intervening update, a stat at minute 61 fetches fresh attributes and starts another hour. Expiry alone sends no request. No sliding renewal, timer thread or periodic sweep. Invalidation or eviction can end reuse earlier. Daemon LRU activity cannot extend kernel validity.

Keep name lifetimes independent. The shared 60-second constant also covers missing names and writeback replies. Changing it globally would expand the experiment. Keep the long positive lifetime on default mounts because a lookup triggered by age can race with a merge and restore a removed name. A missed attribute invalidation could leave stale size or mode visible for up to an hour. Verify immediate visibility before extending the lifetime. See the [expiry experiment](EVIDENCE.md#fixed-one-hour-attribute-experiment).

## 3. Delivery sequence and expectations

Use [the evidence and test plan](EVIDENCE.md) for the assumptions, baselines and acceptance gates. Targets below are proposals. Effects overlap and must not be added or multiplied across fixtures.

| Step and state | What changes | Speed expectation or decision rule | Memory expectation |
| --- | --- | --- | --- |
| 0 · Measure agent calls first | Record a production baseline with unchanged code. Separate mount, command, Commit and teardown. | No speed credit. Determine whether startup, FUSE or storage dominates. | Establish idle and peak RSS for one and four Workspaces. |
| 1 · [Merged #2063](https://github.com/Ephemeral-AI-Lab/layerfs/pull/2063) | Skip per-file OPEN and RELEASE on eligible mounts. | 43.2% fewer requests and 22.5% lower elapsed time in the synthetic probe. Already in main. | Already in baseline. Check deleted-open files and bounded digest state. |
| 2 · Local | Keep directory listings. Validate independently on the original fuser pin. | Target at least 90% fewer repeated directory reads on an unchanged, resident tree. No listing reuse credit after remount. | More kernel directory pages and retained positions possible. Check rewind and FORGET release. |
| 3 · Local | Selective READDIRPLUS with [fuser #3](https://github.com/Ephemeral-AI-Lab/fuser/pull/3). Reuse safe inline directory facts. | Seek at least 10% fewer first-scan FUSE requests vs step 2 on the npm tree. Require a repeatable command gain without more remote trips. | Extra lookup references may raise peak RSS. Measure release after FORGET and unmount. |
| Consistency check · before shipping affected changes | Cover late replies, aliasing, outgoing names, deferred invalidation errors and eviction. | No speed credit or TTL change. Track existing independent faults separately. | No new standing cache. |
| 3b · Separate experiment after consistency checks | Compare 60 s, 5 min and 1 hour for ordinary file and directory attributes on retained mounts. | An hour can save GETATTRs over five minutes only when unchanged attributes survive past minute 5 and are reused before minute 60. No benefit assumed after remount or immediate access-time invalidation. | Same configured budgets. Measure actual residency. |
| 4 · Profile first | Locate repeated reconstruction or hashing. Check overlap with [#1573](https://github.com/Ephemeral-AI-Lab/layerfs/pull/1573). | Only storage misses with redundant CPU work can benefit. If 10% of elapsed time is removable work and half is saved, expect 5% less time at most in that example. | No new cache for reconstructed bases. Verify demanded objects and retain full Store verification. |
| 5 · Measure API separately | Count repeated decodes in file grep, glob and list. Reuse existing checked pages in a surviving process only where missing. | Zero mounted grep gain. Compare same-process repeats with fresh clients. Skip if already served or outside the hot path. | Stay within the existing decoded-page budget, at most 16 MiB. No extra per-call pool. |
| 6 · Deferred | Prove equivalent NFS behavior before removing redundant open and directory bookkeeping. | Assume neutral FUSE timing. Report NFS and code-size deltas separately. | Expect flat or lower bookkeeping. Prove bounded live state and cleanup before claiming savings. |

## 4. Engineering budget

Count net lines of LayerFS production Rust beyond phase 1. Local counts include integration work. Forecasts include only the changes needed if each experiment succeeds. Track tests, documentation, benchmark tooling and the external fuser changes separately.

| Phase | Net production lines | Net test lines | Basis |
| --- | ---: | ---: | --- |
| 2 · Directory caching | +89 | +207 | Local diff against the benchmark baseline |
| 3 · Selective READDIRPLUS | +432 | +282 | Increment over phase 2, including the revised traversal |
| **2 and 3 together** | **+521** | **+489** | **Measured local diff** |
| 3b · Attribute lifetime and invalidation handling | 50–150 | Pending | Estimate including failure handling |
| 4 · Reconstruction and hashing | 100–250 | Pending | Estimate if profiling justifies a change |
| 5 · Direct file calls | 50–150 | Pending | Estimate if repeated decoding remains |
| **Total beyond phase 1 if all proceed** | **721–1,071** | Pending | **521 local plus 200–550 estimated** |

Aim for fewer than 1,000 net production lines. If the forecast crosses that target, revisit the lowest-value optional work first. Keep correctness fixes and test coverage intact. See the [line counts and revisions](EVIDENCE.md#code-size-baseline).

## 5. Expected elapsed time by workload

The ranges below are hypotheses for comparison with main including phase 1. Use matched cache state and the same lifecycle in both runs. Lower elapsed time is better. Each row stands alone. The 64 MiB production campaign still needs to establish whether the gains survive setup, concurrent work and teardown.

| Workload | Estimated reduction | What must hold |
| --- | ---: | --- |
| Small command on a fresh mount, including setup and teardown | 0–3% | Little of the call involves walking directories. |
| Large first recursive search on a fresh mount, command only | 5–15% | Phases 2 and 3 together reduce first-scan requests. No kernel reuse across mounts. |
| Repeated search on a retained mount, command only | 15–40% | Listings and pages remain resident. Measure the second and later searches separately. |
| Search after 5–60 minutes idle on a retained mount, command only | 20–60% | Optimistic scenario including 3b. Attributes must still be valid when reused before the hour expires. Eviction, access-time changes or remount can erase the gain. |
| Whole agent session with frequent remounts | 1–8% | Include the priming call, mounting, commands, required Commits and teardown. Compare total active time across the same trace. |

Phase 4 could cut elapsed time by **0–10%** on scans with redundant reconstruction or hashing. Bound this estimate by the CPU work actually removable from the critical path. Phase 5 could save **0–15%** on repeated direct file API calls within one process. Expect **zero** phase 5 benefit for mounted grep. Do not add these estimates to the table.

**Release decision.** Compare the [historical probes and production test plan](EVIDENCE.md) before making a speed claim. The revised cold grep probe saved 6.3% of elapsed time. The larger repeated-search gains came from an earlier implementation. Neither establishes production performance or closes the native filesystem gap. Target zero additional configured cache capacity and roughly flat idle daemon RSS. Investigate and hold unexplained peak or quiet RSS growth above 5% beyond control noise.

**Scope limits.** No new thread, lock, connection, mutable mirror, Store format, command, cache tier or larger budget. No speculative file-content pushes into writable mounts. Preserve permissions, hard links, writeback behavior and Commit costs. Keep the Linux NFS sync fix independent. The design review is separate from implementation PR reviews.
