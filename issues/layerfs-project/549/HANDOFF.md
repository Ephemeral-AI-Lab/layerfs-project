# Agent handoff for LayerFS search · #549

3 January 2027 · [Parent issue](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/549) · [Design and cache policy](SPEC.md) · [Evidence and release gates](EVIDENCE.md)

**Resume with final phase 3 correctness checks and a controlled three-way benchmark.** Phase 1 is already on main through [#2063](https://github.com/Ephemeral-AI-Lab/layerfs/pull/2063). Phase 2 passed its scoped checks. Phase 3 and the benchmark driver were interrupted. The user requested a handoff before the final campaign. No release verdict or approval to merge is recorded.

## Starting points

Use these immutable commits to identify the work. The GitHub branches are snapshots of the corresponding LayerFS branches. Full working history remains in the Store. Engine baseline is [42784732b890](https://github.com/Ephemeral-AI-Lab/layerfs/commit/42784732b8904c9f498182fee3ce9b0df4e13435), LayerFS `dev/layerfs main` at `32cb07b697b801`.

| Work | GitHub branch and pinned snapshot | LayerFS branch and head | Parent |
| --- | --- | --- | --- |
| Cached directory listings | [handoff/549/phase-2](https://github.com/Ephemeral-AI-Lab/layerfs/tree/86cd48e468146c1d6522b5ab69af3a92d7c456e8) | `phase2-549-pass62` · `1274540d517647` | main |
| Listings and selective READDIRPLUS | [handoff/549/phase-3](https://github.com/Ephemeral-AI-Lab/layerfs/tree/526e6efa60f2b8895c2b6410e9d47e9ddfe93227) | `phase3-549-pass62` · `12cf6105ac5e6e` | Includes phase 2 |
| Measurement harness | [handoff/549/bench](https://github.com/Ephemeral-AI-Lab/layerfs/tree/a703b6585378db3998c67de595ee0e7608b68675) | `bench549-pass62` · `1247201dffd44a` | main, tests and perf tools only |

Use phase 3 directly for the combined case. Both implementation heads reject replay of a cached rewind before detaching the current listing. The earlier local integration attempt saw six merge conflicts because the Store chose main as the common base. Do not reapply phase 2 or start from `integ549-pass62`, which predates the final fix. Keep the benchmark changes separate from product branches.

Main and phase 2 use fuser `7393bca050fcbd0ed2a03f7e79bec0f8bd9755c4`. Only phase 3 requires [fuser #3](https://github.com/Ephemeral-AI-Lab/fuser/pull/3) for listing entries without lookup grants and separate name and attribute validity. The [tested tag](https://github.com/Ephemeral-AI-Lab/fuser/tree/v0.18.0-layerfs.12) resolves to `9f8c02261306f933590e57c3da291003263217bb`. Keep the lockfile and pin together. No fuser merge was authorized.

## What passed and what remains

- **Phase 2** reproduced a duplicate rewind discarding later pages, then fixed it. The agent reported formatting, workspace Clippy, 308 scoped Rust tests with five ignored, and 131 mounted tests passing. Stress ran 1,200 rounds with 1,802 merges and zero stale reader observations. The current production counter gives +69 engine lines over main. The physical source diff is +134/−42. These measures differ from the earlier planning snapshot in the spec.
- **Phase 3** passed two new mounted cases before the final rewind fix. A delayed PLUS reply preserved fresh size and mode on the next lookup, and find saw a renamed hard link after merge. The final focused custody test passed. The combined head reports 289,330 production lines versus 288,887 on main. Rerun full checks on this exact head. Do not carry forward an earlier build's result.
- **Baseline** on WSL2 Linux 6.6.87.2 had 287 failures in the saved mixed-environment run. All 480 selected baseline cases passed across appropriate environments after using private FUSE control mounts, a scratch ext4 volume, isolated PostgreSQL and the mounted source for documentation checks. The 395 tooling tests passed. Main and phase 2 shared 28 product-boundary findings. Compare exact findings on phase 3. Report pre-existing failures separately. The Git-based retired-name enumerator needs the full LayerFS file list in a checkout-free Sandbox.
- **Smoke evidence** is in [SMOKE.jsonl](SMOKE.jsonl). Group by `run` and retain event order. There are 19 completed native or main cases, including a changed root, a verified four-mount write and a fresh grep. Most used an earlier driver. Only `freshmain` records the final driver head. These small fixture runs validate harness behavior. There are no release-profile candidate comparisons in this file.
- **Open questions** include the final find regression verdict, peak and quiet RSS, Store trips and Commit costs. The separate NFS sync hang needs its own diagnosis. Keep it out of the FUSE patch. No Linux 6.8 or 6.12 qualification was completed here.

## Parallel assignments

1. **Correctness owner.** Fork phase 3, bring in current main, then run formatting, workspace Clippy, product-boundary checks, affected Rust suites, default and mounted suites and the ignored `random_merge::two_way_merges_under_readers` stress case. Exercise late replies, hard links, repeated rewinds, overlapping readers, FORGET, edits, merges, writeback and unmount. Compare against phase 2 independently. Publish a per-head pass, fail and skipped ledger.
2. **Measurement owner.** Fork three disposable measurement branches from main, phase 2 and phase 3. Merge the same benchmark branch into each. Build identical release profiles. Finish checking the paired report on real results. Run timing serially with other builds idle. Archive raw events, exact heads, controls, failures and summaries.
3. **Consistency owner.** Inspect `engine/crates/layerfs-fuse/src/session/invalidate.rs` and `request/mutation.rs`. A deferred append correction currently ignores queue and inode notification errors. Determine whether a live view can still serve stale bytes after a failed correction. Prove a safe failure path that cannot deadlock the reply. Keep the 60-second defaults until that gate passes. The fixed one-hour trial remains optional and unimplemented.
4. **Lead.** Resolve differences, review correctness before timing, and keep the changes independently reviewable. Repeat on SQLite Normal and isolated PostgreSQL with local and 10 ms round trips. Require the regression and memory gates in the evidence plan. Schedule fresh independent reviews before proposing delivery. No automatic merge.

## Running the comparison

Follow the workspace AGENTS instructions and Ubuntu develop-in-layerfs skill. Use one stable caller and a unique LayerFS branch per writer. Use the two-Store helper with `dev/layerfs` and `build/layerfs`. The local phase 3 mirror image is `layerfs-rust:1.85.1-fuser9f8c`. Use a task-local image choice and preserve the shared build. End each started task with `rb done`. Never use a checkout, clone, exported source copy or development Store as a test fixture.

Build each arm with `cargo test --release --locked -p layerfs-daemon --test mounted_commit --no-run` via the Rust helper. Identify the emitted executable from Cargo's build record and verify that it lists the ignored `agent_search::serve` test. Use a disposable FUSE environment, private mount namespaces, scratch Store, scratch LAYERFS_ROOT and no development credentials. Verify a real mount before timing. Keep each test invocation below 120 seconds.

The driver lives under `perf/layerfs-project-549` on the benchmark branch. Example invocations below assume a single scratch directory, absolute paths to the compiled probes and a mounted source tree. Set the variables to the actual binary, input tree, source identities and image digest. Use a fresh output directory per case.

```bash
D=perf/layerfs-project-549
python3 "$D/agent.py" "$FIXTURE" --binary "$MAIN_PROBE" prepare --tree "$INPUT"
python3 "$D/agent.py" "$FIXTURE" run "$NATIVE_OUT" native grep fresh \
  --profile release --source "$INPUT_DIGEST" --image "$IMAGE" --fuser none
python3 "$D/pairs.py" --pairs 5
python3 "$D/agent.py" "$FIXTURE" --binary "$PROBE" run "$RESULTS/$CASE" "$ARM" grep fresh \
  --profile release --source "$HEAD" --image "$IMAGE" --fuser "$PIN"
python3 "$D/pairs.py" "$RESULTS" --pairs 5
```

Repeat the single case command for each printed case and arm before running the report. The schedule has two main controls followed by five alternating triples. Use `main`, `phase2` and `combined` with separate binaries. Prepare the native answer first for each tool. Directory allocation and ownership require main references for mounted du and ls. Use one result directory per tool, scenario and mount count. Fresh runs include a priming mount. Retained runs keep one mount for five scans. Measure idle gaps independently if the gap plus work exceeds the invocation limit. The component driver does not cover the entire Sandbox startup, PostgreSQL or 100-call trace campaign.

Stop for stale results, silent loss, hangs, resource growth or new regressions. Treat noisy performance results as inconclusive. Profile phases 4 and 5 only after this comparison. Phase 4 needs demonstrable reconstruction or hashing cost. Phase 5 concerns direct file APIs and cannot accelerate mounted grep. Leave NFS phase 6 deferred.
