# H4 — Threats to validity and protocol deviations

**Scope.** This page consolidates the H4 findings for the paper evaluation: what the pilot host
actually measured, where the protocol in [paper-eval-plan.md](../../docs/research/paper-eval-plan.md)
(§11–§12) and the frozen build could not be followed as written, and what the paper may and may not
claim. **Baseline:** product commit `bdc36cc23261f841cdbff7482137b613e576e67d` (`bdc36cc2`),
runtime `2.0.0-f1a8b66b1491`, protocol 3, `dirty=false`
(`receipts/x1b-build-2026-12-11.json`).

**How to read the evidence.** Receipt paths are relative to the project root and every one named
below is at commit `bdc36cc2`. Quoted numbers are receipt fields (named in `"…"`), not
recomputed. One finding (H4-3) rests on the plan rather than on a receipt; that is stated
explicitly, and its numbers are not presented as receipt measurements.

**Status vocabulary.** `product gap` — the product cannot do what the protocol assumed;
`protocol change` — the experiment design must change; `harness mitigation` — the harness can
compensate without changing the research question; `open` — unresolved, needs a decision or a
new measurement.

## Summary

| ID | Finding | Affects | Status |
| --- | --- | --- | --- |
| H4-1 | Unchanged-bytes writes publish no version; Cargo rebuilds 65 units (58–68 s); 3-unit floor 18–24 s vs 2.4 s non-FUSE | E2, E3, H1 | product gap |
| H4-2 | Cargo embeds the vendor/mount path in fingerprints; a new path is a 118-unit rebuild | E2, E3 | harness mitigation |
| H4-3 | No `DualPath` feature; E1's fourth system must be composed | E1 | open |
| H4-4 | No `Full`/`ParentPathOnly`/`NoDelta` toggles; E4's five systems became three, and the LayerFS arm is sqlite, not PG | E4 | protocol change |
| H4-5 | `store compact` refuses while mounted; after unmount the daemon holds the Store ~60 s (measured wait 60.2 s) | E5 | product gap + protocol change |
| H4-6 | dm-flakey `drop_writes` discards fsync'd writes; `error_writes` makes the FULL contract observable | E6/F5 | harness mitigation |
| H4-7 | `sandbox remove` is flaky (lost/broken sandbox, zombie processes); `project delete` reserves the name | E1, E2 | product gap |
| H4-8 | The LayerFS Store profile is fixed to `normal`; no FULL Store cell | E6/F5 | protocol change |
| H4-9 | `commit list` pages at 79 items even with `--limit 1000` | E2, E5, H1 | harness mitigation |
| H4-10 | E4 write amplification was measured on whole-host counters, one run per system | E4 | open |
| H4-11 | H1's totals are assumption-driven; the LayerFS cross-host transfer is emulated | H1 | open |
| H4-12 | E6 injection depth and verification scope are narrower than the labels suggest | E6 | open |
| H4-13 | E5 Part A ran on a non-quiet host and excludes retry-exhausted ops | E5 | open |
| H4-14 | E2 is single-host, warm-cache, N=2; no cross-host LayerFS claim | E2 | open |
| H4-15 | E3 case 1 has a sub-second (31.7 ms) mtime margin and one merge order in the smoke | E3 | harness mitigation |

---

## H4-1. LayerFS mtime semantics: an unchanged-bytes write publishes no version

**Observed.** LayerFS stores a file's mtime with its content version, not as independent metadata.
A write that leaves the bytes unchanged (`touch`, or Cargo rewriting a build-script `output` with
identical bytes) creates no new content version, so `workspace commit` answers
`"unchanged": true` and the next mount materialises the **old** committed mtime. Probe: `a.txt`
touched to 2020-01-01 came back as the import value 2026-12-10 20:40:07.853789068; `b.txt`
rewritten with the same bytes came back to the same old value; `sub/c.txt` rewritten with
different bytes kept its new mtime. FUSE granularity is not the cause: `project init` + mount
preserved **7199/7199** file mtimes to the nanosecond.

After a tree is built at the mount path, the compiled build-script binary has new content (debug
info embeds the mount path) and a new committed mtime, while the byte-identical `output` keeps the
old one. Cargo logs
`dependency on \`build_script_build\` is newer than we are 1796934989.545175471s > 1796934904.718060840s`
for 14 build-script packages and rebuilds **65 of 132** compilation units in **59.463 s** and
**63.699 s** (N=2), 14 warnings each. E2c's six LayerFS W1b Window-2 medians span
**57.708–68.395 s**, which is the 58–68 s anomaly.

Workarounds, both measured on W1b: (a) per mount, normalise `target/` to one timestamp
(`touch /tmp/ref && find target -type f -exec touch -r /tmp/ref {} +`) → next build 0 units,
0.35–0.56 s (0.795 s / 1.148 s in the controlled runs), then a source-edit rebuild of exactly
**3 units** in **18.554 s** and **18.045 s**; the touch itself is mtime-only and is not committed,
so it must be repeated after every remount. (b) one-off `cargo clean -p` of the 14 build-script
packages → `Removed 287 files, 179.4MiB`, rebuild **65 units / 67.429 s**, then every remount
starts fresh (0 units, 0.97 s / 0.947 s) and a source edit stays 3 units (**24.624 s**).
Residual cost is separate from the bug: even a correct 3-unit build on a committed FUSE target
is **18.0–18.6 s** (and 18–24 s in the receipt's summary), because ~74 MB of binaries/rlibs are
written through FUSE; the same build with `CARGO_TARGET_DIR` on non-FUSE `/tmp` is **2.419 s**
(2.32 s Cargo time). The **2.573 s** host warm figure is a host-path number and must not be
promised for a LayerFS tree.

**Evidence.** `tools/paper/receipts/f1-cargo-fingerprint.json` (commit `bdc36cc2`; fields
`"baseline_s"`, `"mount_warm_s"`, `"remount_rebuild_s"`, `"warning"`, `"root_cause"`, `"notes"`),
`tools/paper/findings/f1-cargo-fingerprint.md`, and
`tools/paper/receipts/e2c-pilot.json` (`"window2_s"`).

**Impact.** E2c's LayerFS W1b Window 2 is dominated by this rebuild: 57.7–68.4 s versus
2.5–2.9 s for the identical tree built at the host receiver path (E2c notes). Any E2/E3 claim of
"warm build" on LayerFS, and H1's E2/E3 per-run walls, must use the 18–24 s floor unless the
workaround is in place. The paper cannot claim the 2.7 s host warm number for LayerFS.

**Recommended protocol change.** Make workaround (b) part of warm-branch setup (one 67 s rebuild
per branch) and/or workaround (a) a mount hook; quote warm LayerFS builds against the 18–24 s
floor; report the 65-unit cascade separately as a product finding, not as build time. A real
product fix (publish mtime-only changes) is not available in 2.0.0 — see the open questions.

**Status.** product gap (with a deterministic harness mitigation).

---

## H4-2. Cargo embeds the vendor/mount path in fingerprints; a new path is a full rebuild

**Observed.** The target imported by `project init` had been built at the host path. Cargo's
dep-info and `root-output` contain absolute paths, so the first build inside the mount
recompiled **118 packages in 74.561 s** even with all mtimes intact — separate from the mtime
bug. E3c2 hit the same mechanism for the vendored Rust workload: "cargo's fingerprint for a
directory source embeds the vendor path, so a tree built at one path is a full rebuild at
another." The harness mitigation was one **shared vendor directory** `/tmp/e3c2/vendor-shared`,
identical on the host and in the Sandbox, passed as
`--config source.vendored-sources.directory=/tmp/e3c2/vendor-shared`; the base tree is built with
the same flag. With that, E3c2 ran **90/90 pass, 0 stale, oracle match rate 1.0** on the real
workloads (18 cells, 6,880.315 s total = 114.7 min; C mean 71.067 s/run, Rust mean 81.829 s/run).

**Evidence.** `tools/paper/receipts/f1-cargo-fingerprint.json` (commit `bdc36cc2`; notes:
74.561 s, 118 units); `tools/paper/receipts/e3c2-real.json` (commit `bdc36cc2`; notes item (2),
`"runs"`, `"passed"`, `"wall"`).

**Impact.** E3's Rust warm-build semantics (the 90/90 pass depends on the shared vendor path) and
E2c's W1b comparison, where different systems materialise at different paths. It also creates a
deviation from "build the tree as materialised": the vendor directory used for the warm build is
outside the tree. Any path change between a baseline and a remount silently adds a 118-unit
rebuild; if a run's mount path differs from the base build path, its warm-build cell is not
comparable.

**Recommended protocol change.** Pre-register one shared vendor directory and its identical path
on every system and in the base build; use the same `--config` flag everywhere; record the
one-time 74.6 s path-relocation cost separately or exclude it from the measured window; never
change the mount path between the baseline build and the measured remount.

**Status.** harness mitigation (Cargo behaviour, not a LayerFS defect); open whether the product
can promise a stable mount path.

---

## H4-3. No `DualPath` feature: E1's fourth system must be composed

**Observed.** `DualPath` is not a named feature of the tree. The plan records it as **absent** —
"no reference outside this plan; compose it from SDK file calls plus a slot-borrowed shell" — and
states that "E1's fourth system must be built from the in-process SDK file calls over a PG Store
plus a slot-borrowed shell". The E1 matrix nevertheless lists `LayerFS-DualPath` among its
60 cells.
There is no receipt for the composed system; nothing has been run.

**Evidence.** `docs/research/paper-eval-plan.md` §7 (open decisions) and §8 (capability table,
`DualPath as a named feature | absent`); `tools/paper/matrix.json` (E1 systems). No receipt.

**Impact.** E1's fourth rate and G3's "four rates anchored to one baseline". If the paper presents
`LayerFS-DualPath` as a product configuration, that claim is unsupported; if it is presented as a
harness composition, the composition itself must be described and pre-registered.

**Recommended protocol change.** Define `LayerFS-DualPath` as a harness-composed system: an
in-process SDK adapter over a PostgreSQL Store, driven by a slot-borrowed shell; record the exact
SDK calls, sidecar/daemon versions and the composition in the protocol; do not call it a CLI
feature. Add it to E1 only after the composition passes the same oracle as the other systems.

**Status.** open (capability gap; protocol change required before E1c).

---

## H4-4. No delta-mode toggles; E4's five-system ablation reduced to three

**Observed.** CLI 2.0.0 exposes **no** `Full` / `ParentPathOnly` / `NoDelta` switch:
`store create` takes only `--machine`, no environment variable, and `store get --with format`
reports the schema version only. LayerFS therefore ran its default profile only. E4b measured
**three** systems — LayerFS (sqlite Store, engine 3.53.2, profile `normal`), btrfs on a 20 GiB
loop, git — not the matrix's five (`Btrfs send/recv`, `Btrfs+rsync`, `Git`, `LayerFS+PG17`,
`NFSv4.2`), and the LayerFS arm is a **sqlite** Store rather than the planned PG Store. Results
(n=100 churn steps, one run per system; the matrix asks N=5): LayerFS commit p50 **24.041 ms**,
write amplification **101.88×** (an earlier identical run measured 35.07×), compact on retained
history 0.4411 s / freed 0, after branch removal 0.3254 s with 43,172 dead bytes
(8.056e-05 = 0.008% of the Store, below the 10% gate), threshold control at 16.4% dead →
3.5265 s, freed 106,479,616 B; btrfs snapshot p50 4.659 ms, WA 99.96×, reclaim 24.2959 s
(delete 0.2733 s + `subvolume sync` 24.0226 s); git commit p50 20.198 ms, WA 11.08×, `gc`
4.4119 s.

**Evidence.** `tools/paper/receipts/e4b-ablation.json` (commit `bdc36cc2`;
`"systems".layerfs.delta_modes`, `"profile"`, `"engine"`, `"per_commit_ms"`, `"wa"`,
`"compact"`, notes); `tools/paper/matrix.json` (E4 systems).

**Impact.** E4's five-system ablation, the delta-mode hypothesis, and the LayerFS/PG cell. The
compact result is a no-op under the 10% gate, so "reclaim" cannot be claimed without
reclaimable churn. One run per system cannot support the matrix's N=5.

**Recommended protocol change.** Redesign E4 as `LayerFS default (sqlite, normal)` + btrfs + git,
or add the missing systems; delete the Full/ParentPathOnly/NoDelta hypotheses from the protocol
(they are untestable on this build); require churn that creates reclaimable (GC/expired) versions
so dead bytes exceed the 10% gate; run N=5; if the LayerFS+PG17 arm is required, add it.

**Status.** protocol change.

---

## H4-5. `store compact` needs no mount holders; the daemon then holds the Store

**Observed.** In E5b Part B the always-mounted cell scheduled 4 maintenance cycles. All 4
`store compact` calls were refused **`InUse`** while the Workspace stayed mounted; the drains
took p50 **17.279 ms** and each refused compact attempt p50 **30.716 ms** (freed `null`).
Physical bytes still grew **110,415,872 → 321,671,168 B** over the 300 s window with zero
reclaim. Post-window unmounted controls: **93.552 ms** (40 MiB dead, freed 42,545,152 B),
**182.142 ms** (300 MiB dead, freed 319,193,088 B), **215.143 ms** (319,266,816 B). E5b's notes
state the rule: "`store compact` requires no live mount holders, and for host workspaces also no
daemon still attached to the store; `churn.py` drains but never unmounts before compacting." A
failed mount also stayed bound, blocked compact and left one live Branch unremovable until its
holders were released with `store repair-mount-holders`.

**Observed (E5b2).** After a clean unmount (`workspace list` empty and
`store repair-mount-holders … list` empty) compact still fails
`Conflict: Store sidecar remains after seal`, because the host sandbox daemon keeps
`store.sqlite`, `-wal` and `-shm` open; `machine stop` refuses (`holders: Sandbox host`),
`sandbox remove host` is refused, and no CLI call detaches the daemon. In the faithful
`daemon-idle-wait` variant, 2/2 compactions sealed: per cycle drain 39.999 / 40.574 ms,
wait **60,198.413 / 60,284.211 ms**, compact 539.160 / 790.484 ms, remount 245.572 / 248.958 ms,
pause **61,112.328 / 61,275.043 ms**, freed 129,847,296 / 85,090,304 B (214,937,600 B total).
The operator control `daemon-detach` (SIGTERM first) sealed 2/2 with wait 17.197 / 44.702 ms and
pause 917.937 / 1,561.788 ms. The idle pattern (no mount held) sealed 4/4 compactions, p50
531.526 ms (525.016–555.397), freed 172,404,736 B. At the 120 s cadence the mount was absent
about 40% of the 300 s window. A failed host mount leaks the daemon permanently (it never idles
out), leaves a mount holder on its Branch and blocks every compact and Branch removal until
`store repair-mount-holders … settle/release`; this happened twice and was repaired each time.
The E5b pilot's idle cell recorded 0 compactions: E5b2 identifies that as a `churn.py` scheduling
bug (`next_compact` was set only for always-mounted), so the pilot's idle physical growth is not
evidence either way; E5b2's idle cell fixes it.

**Evidence.** `tools/paper/receipts/e5b2-pilot.json` (commit `bdc36cc2`;
`"patterns"."always-mounted"."primary"` and `"control"`, `"patterns"."idle"`, notes);
`tools/paper/receipts/e5b-pilot.json` (commit `bdc36cc2`; the earlier `"InUse"` refusals,
`"in_window_compactions_ok": 0`, `"pause_controls"`); `tools/paper/e5/churn.py` (the two
variants).

**Impact.** E5 Part B's sawtooth is now measured, but only two cycles per 300 s window
(E5b2), and the pause is dominated by the wait: ~61.1–61.3 s versus 0.54–0.79 s compact and
~0.25 s remount, about two orders of magnitude. The operator control is 0.9–1.6 s, so a claim
must say which path it used. At the 120 s cadence the mount is absent ~40% of the window, which
changes what "always-mounted" means. Formal E5b (430 runs / 52.54 NH in H1b) must adopt the new
order and cadence; the pilot's 0/4 idle result is a harness bug, not a product result.

**Recommended protocol change.** Redefine the maintenance cell as **unmount → bounded
daemon-idle wait (or daemon-detach control) → compact → remount**, recording wait, compact,
remount and freed bytes separately; report the wait inside the pause; drop or redefine the
"compact while mounted" cell. Never compact with a mount held. Record which path (idle wait or
detach) each run used, and make `--compact-every` longer than the wait.

**Status.** product gap (compact refuses mounts; the daemon holds the Store) + protocol change;
open whether the ~60 s idle TTL generalises across hosts/builds, and whether `daemon-detach` is
admissible.

---

## H4-6. dm-flakey `drop_writes` silently discards fsync'd writes

**Observed.** With `dm-flakey ... drop_writes` (1 s up / 120 s down), both SQLite
`synchronous=NORMAL` and `synchronous=FULL` lost the ACKed commit: **3/3** ACKed commits came back
`10_10` after restore for NORMAL and **3/3** for FULL; controls were 20_20; 0 mixed, 0 integrity
failures, 0 duplicates. The same happened to the LayerFS sqlite Store copied onto the device:
**3/3** ACKed then lost after the daemon was killed. `drop_writes` accepts and discards even
fsync'd writes, so the FULL "ACK ⇒ 20_20" invariant is not testable with it.

The `error_writes` instrument makes the contract observable: SQLite NORMAL ACK **6/6**, error 0,
ACKed-but-lost **3/3** (recovery 0.754 s); SQLite FULL ACK **3/6**, error **3/6**,
ACKed-but-lost **0** (recovery 0.287 s); 0 mixed, 0 duplicates, 0 corruptions; controls 6/6 ACK
20_20; `PRAGMA integrity_check` ok in all 12 runs. The FULL faulted commits returned
`OperationalError: disk I/O error` inside the down window. Final F5 protocol: **NORMAL with
`drop_writes`** (observed loss) + **FULL with `error_writes`** (ACK ⇒ 20_20).

**Evidence.** `tools/paper/receipts/e6b-pilot.json` (commit `bdc36cc2`; F5 points,
`"acked_but_lost"`, notes); `tools/paper/receipts/e6b3-f5-errorwrites.json` (commit `bdc36cc2`;
`"configs"`, notes).

**Impact.** E6/F5's FULL invariant and any claim that `synchronous=FULL` under `drop_writes`
prevents ACKed loss is false. All F5 numbers are pilot only, on a 128 MiB file-backed loop device
that E6a says does not qualify (page cache and filesystem change the failure).

**Recommended protocol change.** Use `error_writes` for the FULL contract and `drop_writes` for
the NORMAL loss observation; label the instrument per cell; keep the loop-device caveat; a real
block device or power cut remains the only way to claim the general FULL result.

**Status.** harness mitigation (instrument choice); open (qualifying block device / power cut).

---

## H4-7. `sandbox remove` flakiness threatens E1/E2 denominators

**Observed.** In E2s, `sandbox remove` had a median of **2.38 s**, but rep 1 needed **2
attempts**: the first failed with `runtime protocol: a process of the namespaces Sandbox runs
after cgroup.kill; nothing was sent`; an earlier run failed **4 attempts** with `runtime I/O: a
process of the namespaces Sandbox still runs after SIGKILL`, and the sandbox went **broken/lost
before removal succeeded**. Defunct `layerfs-sandbox` processes accumulate. `project delete` also
keeps the name reserved: re-init was refused `Exists` with `detail.holder.state=deleted`, so each
rep used a new project name. E2c records the same flakiness ("retried until ok"). E5b adds a
related lifecycle failure: a failed mount stayed bound, blocked compact and left one live Branch
unremovable until holders were released with `store repair-mount-holders`. E5b2 hit this twice
(once in setup, once while probing) and notes that a failed host mount leaks the daemon
permanently (it never idles out), leaving a mount holder that blocks every compact and Branch
removal until `store repair-mount-holders … settle/release` and a SIGTERM of the leaked daemon.

**Evidence.** `tools/paper/receipts/e2s-smoke.json` (commit `bdc36cc2`; notes);
`tools/paper/receipts/e2c-pilot.json` (commit `bdc36cc2`; notes item (d));
`tools/paper/receipts/e5b-pilot.json` (commit `bdc36cc2`; notes);
`tools/paper/receipts/e5b2-pilot.json` (commit `bdc36cc2`; notes).

**Impact.** E1 and E2 denominators: which runs count, whether a "lost" sandbox silently drops a
run, whether runs are independent, and the teardown wall. A retried run is not the same run. If
sandboxes are reused, a suspect sandbox can contaminate the next cell.

**Recommended protocol change.** Use one fresh sandbox per run (creation is 0.094–0.106 s after
the first cold rep at 4.259 s, so this is affordable) or a supervised pool with a liveness check
before and after every run; record create/remove attempts and outcomes per run; retry-and-recreate
on failure and count only completed runs in the denominator; never reuse a sandbox after a
failed removal. Add a teardown assertion (no defunct helper processes, no mounts, no holders).
Use unique project names per rep, since `project delete` reserves the name.

**Status.** product gap + harness mitigation.

---

## H4-8. The LayerFS Store profile is fixed to `normal`; no FULL Store cell

**Observed.** The LayerFS sqlite Store profile is fixed to `normal` in CLI 2.0.0: `store create`
has no `--profile`, and `record.json` reports `profile=normal`. The E6b supplementary
`layerfs-store-normal` cell and E6b3 both state that a FULL Store cell cannot be produced; the F5
FULL number is the **standalone SQLite** fixture only. E4b's LayerFS Store is also `profile:
normal`.

**Evidence.** `tools/paper/receipts/e6b-pilot.json` (commit `bdc36cc2`; notes);
`tools/paper/receipts/e6b3-f5-errorwrites.json` (commit `bdc36cc2`; notes);
`tools/paper/receipts/e4b-ablation.json` (commit `bdc36cc2`; `"profile"`).

**Impact.** E6/F5's LayerFS FULL cell and any per-system durability claim that assumes a FULL
Store. The paper may state "LayerFS Store = NORMAL" and "standalone SQLite = FULL", never
"LayerFS FULL".

**Recommended protocol change.** Put the Store profile in the matrix as a fixed property
(`normal`); mark the LayerFS FULL cell N/A; keep the standalone FULL cell as the instrument
validation only; do not generalise it to the Store.

**Status.** protocol change (product gap: no option to change it).

---

## H4-9. `commit list` paginates at 79 items even with `--limit 1000`

**Observed.** On a branch with 138 commits, `commit list` paginated at **79 items per page** even
with `--limit 1000`; counting needs cursors. E3a case 6 also notes that `commit list` pages the
60 written commits, so the 50th-ago commit is `items[50]`.

**Evidence.** `tools/paper/receipts/p4c-random-commit.json` (commit `bdc36cc2`; notes);
`tools/paper/receipts/e3a-cases.json` (commit `bdc36cc2`; case 6 notes).

**Impact.** E2/E5/H1 commit counts, per-run history assertions and denominators (100+ commits per
E4/E5 run; 138 commits in the P4c health check).

**Recommended protocol change.** Always page with cursors and record the count from the final
page; use `commit get`/history APIs where a count matters; add a self-test that a >79-commit
branch counts correctly.

**Status.** harness mitigation.

---

## H4-10. E4 write amplification was measured on whole-host counters, one run per system

**Observed.** LayerFS and git WA used the root cgroup `io.stat` `wbytes` for `8:0` — the whole
host disk, **shared with dsh** — minus a 3 s idle baseline (12,288 B and 28,672 B). Two identical
LayerFS runs measured **35.07×** and **101.88×**, so the WA is checkpoint-timing dependent. btrfs
used `/sys/block/loop23/stat` on a **20 GiB file-backed loop** (the only clean per-device
counter), with cgroup `7:23` accounting for about half of loop23's bytes. Each system had **one
run**, while the matrix asks N=5.

**Evidence.** `tools/paper/receipts/e4b-ablation.json` (commit `bdc36cc2`; `"wa"` notes,
`"earlier_identical_run_wa_ratio"`, notes).

**Impact.** E4's write-amplification claim is an order-of-magnitude statement at best; a point
estimate or a cross-system comparison on these instruments is not supportable. btrfs WA is tied
to the loop device.

**Recommended protocol change.** Give each system its own device/cgroup counter (or at least a
device not shared with dsh), run N=5, and report WA as a range with the device named. Do not
compare WA point estimates across different counters.

**Status.** open.

---

## H4-11. H1's totals are assumption-driven; the LayerFS cross-host transfer is emulated

**Observed.** H1b's matrix is 343 cells / 2,131 runs and totals **260.0 NH / 14.39 days**. E1 is
**162.36 NH (62%)**; E2 **5.57**, E3 **2.96**, E4 **0.57**, E5 **52.54**, E6 **36.0 (13.8%)**.
E6's 36.0 NH rests on an assumed **150 s/run** (+60 s = +14.4 NH). The plan has since added
E6c (scaled E6 full, 10 hits + 10 controls per point); H1b predates it, so 36.0 NH is not E6c's
estimate. E1's 15/10-minute track windows are protocol-defined, not measured. E2's LayerFS
cross-host transfer is **emulated** from E2r/E2s walls — "no LayerFS cross-host number is
claimed". E2s's local floor is 6.97 s
(`"estimated_window1_s"`) / ~7.16 s in components, against the prior 4.5 min (270 s) per-run
assumption (38×). H1b summarises E2r's 500 MiB walls at 0.5/5/15/30 ms as rsync
1.0/8.5/3.4/21.6 s and NFS 1.3/4.3/11.6/23.4 s.

**Evidence.** `tools/paper/receipts/h1b-estimate.json` (`"totals"`, `"checks"`,
`"parameters"."e2_build_s"`, `"notes"`); `tools/paper/receipts/e2s-smoke.json` (commit `bdc36cc2`);
`tools/paper/receipts/e2r-netem.json` (commit `bdc36cc2`); `tools/paper/matrix.json` (E2 cells).

**Impact.** H1's 260.0 NH and the "E1 dominates" claim; E6 is the largest single assumption; the
E2 cross-host claim is unsupported. E2 is also understated: H1b's `e2_build_s = 2.7` s assumption
(the host warm figure) is used for the post-transfer continuation, but on a committed LayerFS
target the measured floor is 18–24 s (H4-1). Across E2's 135 LayerFS+PG17 runs
(27 cells × 5 reps) that adds roughly **0.6–0.8 NH** (derived: 135 × 15–21 s), so E2's 5.57 NH
is not final. Any scheduling or budget figure derived from H1 inherits these.

**Recommended protocol change.** Publish the assumption table with the sensitivity already in
H1b; tag emulated cells as emulated; measure the cross-host LayerFS gap before any E2 cross-host
claim; after the pilot, re-run H1 with the measured 18–24 s warm Rust build and the E5 wait
(H4-1, H4-5) instead of the older parameters.

**Status.** open.

---

## H4-12. E6 injection depth and verification scope are narrower than the labels

**Observed.** F1 on PostgreSQL records `kill_latency_ms` **722.823 / 731.381 / 731.890 ms**
(the notes say the publisher was killed 1.2–1.3 ms after the proxy observed the held COMMIT),
whereas the SQLite F1 cell records **4.465–4.776 ms**. F4 is a PostgreSQL **process crash** under
`synchronous_commit=local`, `fsync=on`, explicitly "NOT a power loss": 14/14 ACKed commits
survive, all 4 un-ACKed ones are `10_10`, recovery 0.117–0.121 s. PostgreSQL `store verify` is
`not_checked` / structural-content only because `amcheck` is unavailable; SQLite
`PRAGMA integrity_check` is ok. The E6b2 proxy needed three fixes: SSLRequest refusal, mount-time
COMMIT arming, and counting **two** COMMITs per workspace commit (pack persistence, then the
branch-head update).

**Evidence.** `tools/paper/receipts/e6b2-pilot.json` (commit `bdc36cc2`; F1 PG `"kill_latency_ms"`,
F4 runs, `"store_verify"`, notes); `tools/paper/receipts/e6b-pilot.json` (commit `bdc36cc2`;
notes: F1/F2/F4 not run there).

**Impact.** The F1 PG cell's injection window; F4's scope (process crash, not power loss); PG
corruption claims limited to structural/content; F2's two-COMMIT semantics must be documented or
a proxy that counts one commit will mis-arm.

**Recommended protocol change.** Record injection latency and the exact window per run; label
F4 "process crash, not power loss"; state the PG verification limitation in the paper; document
the proxy's two-COMMIT arming; add a real Store-crash/reply-drop cell for SQLite if F1 needs it.

**Status.** open.

---

## H4-13. E5 Part A ran on a non-quiet host and excludes retry-exhausted ops

**Observed.** Part A (N=3 reps, 10 s windows): distinct-branches scaled **42.384 → 123.482 →
185.385 ops/s** at K=1/4/8 (4.4× at K=8), zero Busy; same-branch-disjoint stayed
**42.482 / 38.174 / 40.853 ops/s** with p50 **23.619 / 106.274 / 205.061 ms**; same-hot-file
goodput was flat at 41–42 ops/s, with **31/452 (6.9%)** started ops failing at K=4 and
**114/542 (21.0%)** at K=8 after the 5-retry budget (conflicts **644** / **1416**, retries
**613** / **1305**), while `ops_lost` and `ops_duplicated` stayed 0. The host was **not quiet**:
other agents' E6b sqlite/PostgreSQL daemons ran during the whole pilot; no cgroup isolation; the
numbers are medians of 3 reps.

**Evidence.** `tools/paper/receipts/e5b-pilot.json` (commit `bdc36cc2`; `"part_a"`, `"notes"`).

**Impact.** E5's concurrency and scaling claims; failed ops are excluded from ops/s, so a
throughput number alone hides a failure rate; absolute rates are load-affected.

**Recommended protocol change.** Report the failure rate alongside ops/s; run the formal E5 on a
quiet, cgroup-isolated host; record host load; use longer windows and N=5; keep
`ops_lost=0, ops_duplicated=0` as the reliability claim, not the throughput alone.

**Status.** open.

---

## H4-14. E2 is single-host, warm-cache, N=2; no cross-host LayerFS claim

**Observed.** E2c is a **single-host, N=2 pilot**: 72/72 cells, every system on the pilot host, no
netem, page cache warm; NFSv4.2 is loopback, btrfs a 20 GiB loop. The NFS wire counters read
**~10–12 MB for an 800 MB rsync read** because the page cache serves the export, so they are not a
payload proxy. No cross-host LayerFS: "two network namespaces cannot run two LayerFS machine
workers", so E2r records LayerFS cross-host as out of scope. E2r's rsync at 30 ms RTT ranged
**6.6–45.9 s** across repeated sweeps (NFS ±2%). E2c's LayerFS W1b Window 2 is the H4-1 anomaly
(57.7–68.4 s), and E2c's notes say the same path is used for all receivers "so warm cargo
fingerprints are not invalidated by the path change alone" — true for the receivers, but the
LayerFS build at its mount path is still the H4-1/H4-2 case.

**Evidence.** `tools/paper/receipts/e2c-pilot.json` (commit `bdc36cc2`; notes, `"cells"`,
`"window2_s"`); `tools/paper/receipts/e2r-netem.json` (commit `bdc36cc2`; notes).

**Impact.** E2's transfer and cross-host claims; the 730-run E2 matrix is not measured; E2's
5.57 NH in H1 rests on this pilot plus emulation.

**Recommended protocol change.** Run the cross-host LayerFS claim on two hosts (not two netns);
add the cold-cache sub-sweep and N=5; drop NFS wire bytes as payload; report rsync spread rather
than a median alone; keep the single-host pilot labelled as a pilot.

**Status.** open.

---

## H4-15. E3 case 1's mtime margin is sub-second and merge-order dependent

**Observed.** In the E3s host smoke the merged tree materialised `common.h` at
17:34:54.761111010 and the stale `mod_2.o` at 17:34:54.729437379 — a **31.7 ms** margin. The
warm `make` recompiled exactly `mod_1.o` and `mod_2.o`, did not touch `main.o`, relinked `app`,
and `./app` printed `OUT=20_20`; the stale artifact printed `OUT=10_10` before the build; the
clean oracle was byte-identical and the negative control rejected the un-rebuilt artifact. Only
**one** merge order was exercised; post-merge mtimes come from merge materialisation, not from
the branches' original mtimes. E3r case 1 and E3a case 2 also used one order; E3c/E3c2 ran both.

**Evidence.** `tools/paper/receipts/e3s-host-smoke.json` (commit `bdc36cc2`; `"recompiled"`,
`"fingerprint"`, notes); `tools/paper/receipts/e3a-cases.json` and `e3r-cases.json` (commit
`bdc36cc2`; case 1/2 notes).

**Impact.** E3's "stale artifacts are rejected by the warm build" claim rests on a ns-resolution
mtime comparison and a 31.7 ms margin; a different merge order, a coarser timestamp or a
different materialisation order could flip case 1. The byte-identity oracle applies only when
the warm build does not relink an imported rlib (E3r case 2 records a per-check N/A).

**Recommended protocol change.** Always run both case-1 orders (E3c/E3c2 do) and report the
measured margin; require nanosecond timestamps; define the stale/fresh pair by the oracle, not by
a fixed margin; record the per-check N/A instead of forcing byte identity across paths.

**Status.** harness mitigation.

---

## Open questions

1. **mtime commit.** 2.0.0 has no supported metadata/mtime commit (`workspace commit` accepts
   only `-m`, `--expected`, `--force`). Will a later build expose it, making H4-1's workarounds
   unnecessary? (F1 §4(d))
2. **Stable mount path.** H4-2's shared vendor dir fixes the fingerprint path, but the mount
   path still changes; is a stable mount path a product promise or a harness convention? Not
   tested.
3. **Compact with mounts.** Is unmount → compact → remount the intended product path, or is a
   mount-tolerant compact planned? No receipt or doc says.
4. **Daemon idle TTL.** E5b2 measured 60,198.413 and 60,284.211 ms over two cycles (N=1 per
   pattern): is the ~60 s TTL stable across hosts and builds, and is the 0.9–1.6 s
   `--daemon-detach` pause an admissible product claim or only an operator control?
5. **FULL Store profile.** Is there any supported way (CLI or SDK) to get a FULL Store, or is
   `normal` permanent?
6. **Real power cut.** Does a qualifying block device / power cut preserve the FULL invariant
   that `error_writes` suggests? Not tested.
7. **F1 PG latency.** Why does the PG F1 cell need 722–732 ms from commit start to kill (versus
   4.5–4.8 ms for SQLite), and does that weaken the F1 PG cell or only the proxy arming?
8. **E4 device counter.** Can the evaluation host give the LayerFS Store a per-device counter
   that is not the whole host disk (the pilot could not)?
9. **E1 DualPath composition.** Which exact SDK calls and which shell slot are the composed
   system, and which oracle certifies it? Not yet specified.
10. **E5 Part A failure budget.** Should retry-exhausted ops count as failures in the E5 claim, or
    is the 5-retry budget part of the system under test?
