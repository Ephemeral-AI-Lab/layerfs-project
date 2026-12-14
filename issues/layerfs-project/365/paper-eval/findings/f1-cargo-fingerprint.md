# F1 — Cargo warm-fingerprint anomaly after a LayerFS remount

**Node:** F1 (paper-eval plan §12; follows E2c).
**Date:** 2026-12-10. **Host:** pilot host `aluminium` (88 cores, Debian 12, kernel 7.0.0-44),
bare metal, root. **Frozen baseline:** product commit `bdc36cc2` (`bdc36cc23261f841cdbff7482137b613e576e67d`).
**LayerFS:** CLI `2.0.0-f1a8b66b1491`, dedicated home `/home/dell/lfs-work/f1`
(sqlite Store `f1`, Sandbox `f1sb` on `linux-host`). **Workload:** W1b Rust/Cargo
(`tools/paper/workloads/rust/`: 3 crates, 161 vendored packages, 511 MiB `target/debug`;
`cargo 1.85.1`, `rustc 1.85.1`, `CARGO_INCREMENTAL=0`, `-j88`).
Receipt: `tools/paper/receipts/f1-cargo-fingerprint.json`.

## Result

* **Root cause.** LayerFS stores a file's `mtime` **with its content version**, not as
  independent metadata. A write that leaves the bytes unchanged — `touch`, or Cargo
  rewriting a build-script `output` with identical bytes — creates no new content
  version, so `workspace commit` publishes **no mtime change** (it answers
  `"unchanged": true`), and the next mount materialises the old committed mtime.
  Cargo's freshness check is mtime-based. After the tree has been built *at the mount
  path*, the compiled build-script binary has new content (its debug info embeds the
  mount path) and therefore a new committed mtime, while the build-script run
  `output` is byte-identical to the host-imported version and keeps the old one.
  After a remount the dependency is "newer than we are", so Cargo rebuilds the
  dependents: **65 of 132 compilation units, 59.5–66.1 s, 14 build-script packages**,
  instead of the 3-unit warm rebuild.
* FUSE mtime granularity is **not** the cause: `project init` + mount preserved
  **7199/7199** file mtimes to the nanosecond, and `touch` works live inside the
  mount. Only the commit/remount drops mtime-only changes.
* **Workaround (a), per mount, cheap:** after every mount normalise `target/` to a
  *single* timestamp before building —
  `touch /tmp/ref && find target -type f -exec touch -r /tmp/ref {} +` —
  then the next build is fresh and a source-edit rebuild is exactly the 3 units
  (**18.0–18.6 s** on the mount), not 59–66 s.
* **Workaround (b), one-off, durable:** rebuild the 14 build-script packages once
  (`cargo clean -p …`, 287 files / 179.4 MiB removed, 65 units / 64 s, then commit);
  every later remount then starts fresh (0 units, 0.9–1.0 s) and a source edit stays
  3 units. Recommended as warm-branch setup for the E2/E3 harness.
* `CARGO_INCREMENTAL=1` / `CARGO_CACHE_RUSTC_INFO=1` do **not** avoid the check
  (65 units, 14 warnings, 66.1 s on an inverted tree).
* Residual cost, separate from the bug: writing the 511 MiB target through FUSE makes
  even the 3-unit rebuild 18–24 s, whereas the same build with
  `CARGO_TARGET_DIR=/tmp/...` (not FUSE) is **2.32 s**. The 2.7 s figure is a host-path
  number; on a committed LayerFS target the 3-unit floor is ~18 s.

## 1. Reproduction

    L=/home/dell/lfs-work/.layerfs/runtime/2.0.0-f1a8b66b1491/bin/layerfs
    export LAYERFS_ROOT=/home/dell/lfs-work/f1 LAYERFS_CALLER=f1 LC_ALL=C
    "$L" home init; "$L" store create f1
    python3 tools/paper/workloads/rust/vendor.py  /home/dell/lfs-work/f1/work/w1b --cargo-home /home/dell/.cargo
    python3 tools/paper/workloads/rust/generate.py /home/dell/lfs-work/f1/work/w1b
    # host-path baseline, tree = /home/dell/lfs-work/f1/work/w1b/tree
    cd tree && CARGO_HOME=$F1/work/cargo-home CARGO_INCREMENTAL=0 \
        cargo build --offline --locked -j88
    touch crates/shared/src/lib.rs           # the E2c "warm" edit
    CARGO_HOME=$F1/work/cargo-home CARGO_INCREMENTAL=0 cargo build --offline --locked -j88

    # LayerFS: import the tree, mount it, build at the mount path, commit, remount
    "$L" sandbox create f1sb
    "$L" project init f1/w1b /home/dell/lfs-work/f1/work/w1b/tree
    "$L" branch fork  f1/w1b work
    "$L" workspace mount f1/w1b work --sandbox f1sb --name ws      # /layerfs/workspaces/ws
    "$L" workspace exec f1sb:ws 'export PATH=/usr/local/cargo/bin:$PATH; \
        touch crates/shared/src/lib.rs; cargo build --offline --locked -j88'
    "$L" workspace commit f1sb:ws -m "warm target built at the mount path"
    "$L" workspace unmount f1sb:ws
    "$L" workspace mount f1/w1b work --sandbox f1sb --name ws
    "$L" workspace exec f1sb:ws 'export PATH=/usr/local/cargo/bin:$PATH; \
        CARGO_LOG=cargo::core::compiler::fingerprint=debug \
        cargo build --offline --locked -j88'

Stages and wall times (all measured with `date +%s%N` around the command; Cargo's own
"Finished" time in parentheses):

| Stage | Units compiled | Time |
| --- | --- | --- |
| host clean build (fresh `target/`) | 118 | **17.274 s** (17.20) |
| host no-op build | 0 | 0.171 s (0.13) |
| host warm build (touch `crates/shared`) | 3 | **2.573 s** (2.51) |
| first build inside the mount | 118 | 74.561 s (1m14) — path relocation, see §3.5 |
| warm build inside the mount (touch `crates/shared`) | 3 | **18.853 s** (18.74) |
| build after commit + remount #1, no source change | **65** | **63.699 s** (63.59), 14 warnings |
| build after commit + remount #2, no source change | **65** | **59.463 s** (59.35), 14 warnings |
| workaround (a): uniform touch, then build | 0 | 0.795 s / 1.148 s |
| workaround (a): + touch `crates/shared`, build | 3 | **18.554 s** / **18.045 s** |
| workaround (b): `cargo clean -p` 14 pkgs, rebuild, commit, remount | 65 → 0 | 67.429 s one-off; later 0.97 s, 0.947 s |
| workaround (b): after clean-p, touch `crates/shared`, build | 3 | 24.624 s (24.51) |
| workaround (c): `CARGO_INCREMENTAL=1 CARGO_CACHE_RUSTC_INFO=1` on an inverted remount | 65 | 66.124 s (1m06), 14 warnings |
| target on non-FUSE `/tmp` (same mount sources): clean / warm | 118 / 3 | 20.838 s / **2.419 s** (2.32) |

`project init` took 8.725 s (7199 files, 799,294,430 B logical); the first commit after a
full build 5.004 s, later commits 1.1 s; unmount 0.325 s.

## 2. What Cargo compares, and what LayerFS commits

Cargo's fingerprint check for a unit compares the newest dependency mtime in the
unit's dep-info with the newest output mtime. On the inverted tree, with
`CARGO_LOG=cargo::core::compiler::fingerprint=debug`:

    max output mtime for "/layerfs/workspaces/ws/vendor/anyhow" is
      "/layerfs/workspaces/ws/target/debug/build/anyhow-b0ee8464b77bf08e/output" 1796934904.718060840s
    max dep mtime for "/layerfs/workspaces/ws/vendor/anyhow" is
      "/layerfs/workspaces/ws/target/debug/build/anyhow-9a65b513824fb241/build_script_build-9a65b513824fb241" 1796934989.545175471s
    dependency on `build_script_build` is newer than we are 1796934989.545175471s > 1796934904.718060840s "/layerfs/workspaces/ws/vendor/anyhow"

`1796934904.718060840` = 2026-12-10 20:35:04.718 (the value the host-imported tree had);
`1796934989.545175471` = 2026-12-10 20:36:29.545 (when the build script was recompiled at
the mount path). The same 14 pairs (anyhow, proc-macro2, quote, libc, zerocopy,
crossbeam-utils, rayon-core, generic-array, serde, serde_json, num-traits,
icu_normalizer_data, icu_properties_data, getrandom) appear in both remount runs.
Cargo's normal output does not print the sentence; it only shows the 65 `Compiling`
lines and `Finished … in 1m 03s` (reproduce with `CARGO_LOG` above).

LayerFS's commit rule is visible directly. In the workspace:

    touch a.txt                       # mtime-only
    layerfs workspace status          -> {"changes":[{"path":"/a.txt","change":"modified"}]}
    layerfs workspace commit -m ...   -> {"commit":"1260ea0f…","unchanged":true}   # nothing published
    # after unmount + remount: a.txt mtime is the original import mtime again.

A rewrite with identical content behaves the same; only a content change publishes a
new mtime. Probe (project `f1/probe`, same CLI):

| file | live mtime before commit | after commit + remount |
| --- | --- | --- |
| `a.txt` touched with `touch -d 2020-01-01` | 2020-01-01 00:00:00.000000000 | **2026-12-10 20:40:07.853789068** (import value) |
| `b.txt` rewritten with the *same* bytes | 2026-12-10 20:40:09.202237099 | **2026-12-10 20:40:07.853789068** (import value) |
| `sub/c.txt` rewritten with *different* bytes | 2026-12-10 20:40:07.996070486 | 2026-12-10 20:40:07.996070486 (kept) |

This is documented behaviour, not an accident: `docs/architecture/engine/commit/construction.md:63`
("Base inode whose only change is mtime | Base row kept; live row carried past install
(`keep_live_row`)"), `docs/architecture/engine/commit/README.md:105` ("An mtime-only change
keeps the base row and carries its live row into G+1 … until a write, that row is not dirty
and `active_inodes` (Dirty check, `workspace status`) leaves it out") and
`docs/architecture/engine/workspace/operations.md:89` (ctime not stored; portable metadata
reports mtime as ctime). The 2.0.0 CLI has no metadata/mtime commit option:
`workspace commit` accepts only `-m`, `--expected`, `--force`, so there is no supported way
to publish an mtime-only change.

## 3. Evidence

### 3.1 Import/mount preserves nanoseconds; commit+remount rolls them back

A fresh branch at the import Commit `3222214` was mounted and every file compared with the
host tree; **7199/7199 files had the identical mtime string, to the nanosecond**
(inodes differ: host `crates/shared/src/lib.rs` ino 50281577 vs mount ino 1534; on the
mount ctime == mtime because ctime is not stored, on ext4 it is a separate value).

Key files before commit and after commit+remount (same workspace, same mount path
`/layerfs/workspaces/ws`):

| path | live before commit | after remount |
| --- | --- | --- |
| `crates/shared/src/lib.rs` (touched, bytes unchanged) | 20:43:05.780447947 | **20:35:23.958096613** |
| `target/debug/build/serde-441b3daadc48cbff/output` (rewritten identical) | 20:42:53.134929097 | **20:35:04.667061065** |
| `target/debug/build/serde-d8192c128407b2cc/build-script-build` (recompiled) | 20:42:53.134929097 | 20:36:28.987914737 |
| `target/debug/.fingerprint/serde-d8192c128407b2cc/build-script-build-script-build` | 20:42:53.134929097 | 20:36:29.069591993 |
| `target/debug/.fingerprint/shared-18a0814de213d05f/lib-shared` | 20:43:06.307577362 | 20:37:37.829870681 |

The Cargo fingerprint pair for the first warning (anyhow), as the pristine import
materialised it and as it stood after the mount-path rebuild:

| path | imported / old | after mount-path rebuild |
| --- | --- | --- |
| `target/debug/build/anyhow-b0ee8464b77bf08e/output` | 20:35:04.718060840 | 20:35:04.718060840 (unchanged bytes) |
| `target/debug/build/anyhow-9a65b513824fb241/build-script-build` | 20:35:04.705060897 | 20:36:29.545175471 |
| `.fingerprint/anyhow-9a65b513824fb241/build-script-build-script-build` | 20:35:04.717060844 | 20:36:29.069591993 |

The build-script fingerprint is `CheckDepInfo` with `"checksum": false`, i.e. mtime-based:

    .fingerprint/anyhow-9a65b513824fb241/build-script-build-script-build.json
    {"rustc":8750902384292223123,"features":"[\"default\", \"std\"]", …,
     "local":[{"CheckDepInfo":{"dep_info":"debug/.fingerprint/anyhow-9a65b513824fb241/dep-build-script-build-script-build","checksum":false}}],
     "rustflags":[],"config":2069994364910194474,"compile_kind":0}
    .fingerprint/anyhow-9a65b513824fb241/build-script-build-script-build   (16 B: f76048a8666d0b11)
    .fingerprint/anyhow-9a65b513824fb241/invoked.timestamp                   ("This file has an mtime of when this was started.")
    build/anyhow-b0ee8464b77bf08e/output                                    (cargo:rerun-if-changed=src/nightly.rs, …)
    build/anyhow-9a65b513824fb241/build_script_build-9a65b513824fb241.d      (…/vendor/anyhow/build.rs)

### 3.2 Why the first build at the mount path is a full rebuild (path relocation)

The target imported by `project init` was built at `/home/dell/lfs-work/f1/work/w1b/tree`.
Cargo's dep-info and `root-output` contain **absolute paths** (`…/build/anyhow-…/out`), and
the mount path is `/layerfs/workspaces/ws`. The first build inside the mount therefore
recompiled all 118 packages (74.5 s) even with all mtimes intact. This is separate from
the mtime bug: E2c's warm branches build the warm target *at* the sandbox path for the same
reason. A warm target is only usable at the path where it was built.

### 3.3 Cargo's verdict after remount

* no source change, no `touch`: 65 units, 14 warnings, 59.5–63.7 s (two remounts, two
  different commits; both `ok`);
* with `CARGO_INCREMENTAL=1 CARGO_CACHE_RUSTC_INFO=1`: 65 units, 14 warnings, 66.1 s;
* `CARGO_CACHE_RUSTC_INFO` is not referenced by the cargo 1.85.1 binary
  (`strings cargo | grep CACHE_RUSTC_INFO` empty); `CARGO_INCREMENTAL=1` only changes the
  fingerprint profile (on an already-consistent tree it caused a 3-unit workspace rebuild
  by itself) and does not bypass the mtime comparison.

## 4. Workarounds, each measured on W1b

### (a) Uniform mtime normalisation of `target/` after every mount — restores 3 units

    # inside the mounted workspace, before cargo build
    touch /tmp/ref
    find target -type f -exec touch -r /tmp/ref {} +

One timestamp must be used for **all** files; a plain `find -exec touch {} +` writes a
different time per file (in traversal order) and itself creates 23 new "newer than we
are" inversions (measured: still 71 units). With `touch -r`:

* next build: **0 units, 0.35–0.56 s** (`Finished`), no warnings;
* `touch crates/shared/src/lib.rs` + build: **3 units, 18.554 s and 18.045 s**
  (N=2), no warnings — the warm rebuild is restored (the extra ~16 s vs the host 2.57 s
  is FUSE write cost, see §5).

Caveat: the touch is an mtime-only change, so it is not committed; after the next
commit+remount it is rolled back and the procedure must be repeated. It is cheap
(sub-second) and deterministic, suitable as a mount hook in the harness.

### (b) `cargo clean -p` the build-script packages once — durable

    cargo clean -p anyhow -p proc-macro2 -p quote -p libc -p zerocopy \
        -p crossbeam-utils -p rayon-core -p generic-array -p serde -p serde_json \
        -p num-traits -p icu_normalizer_data -p icu_properties_data -p getrandom
    cargo build --offline --locked -j88

`cargo clean` removes the affected build dirs; the rebuild re-creates those outputs as
**new inodes**, so their fresh mtimes are committed (no longer an mtime-only change).
Measured: `Removed 287 files, 179.4MiB total`, 65 units, 67.4 s, 0 warnings. After
commit + remount: **0 units, 0.97 s**; a source edit then rebuilds **3 units (24.5 s)**;
after the next commit + remount: **0 units, 0.86 s**. This is the recommended one-off
setup fix: one 67 s rebuild at warm-branch creation, then every E2c/E3 cell gets the
3-unit build instead of the 59–66 s cascade.

### (c) `CARGO_INCREMENTAL` / `CARGO_CACHE_RUSTC_INFO` — no effect

See §3.3: on an inverted tree the same 14 warnings and 65 units, 66.1 s.
`CARGO_CACHE_RUSTC_INFO` is not a cargo variable in 1.85.1.

### (d) Documented LayerFS behaviour — no supported metadata commit in 2.0.0

The product documents that an mtime-only change keeps the base row and is not published
(quotes in §2), and the 2.0.0 CLI exposes no `--metadata`/mtime commit option. A
metadata commit (`CommitOptions`, `metadata_fields: ["mtime"]`) exists only in the SDK
docs/`commit diff` surface of this build, not in `workspace commit`. Until such an
option is exposed, (a) or (b) is the workaround.

### Extra: target on a non-FUSE filesystem (not a fix, a cost measurement)

With the same mount and sources but `CARGO_TARGET_DIR=/tmp/host-target-ws`:
clean build 20.838 s (118 units), warm 3-unit rebuild **2.419 s**. This shows the
residual gap between 2.7 s (host) and 18 s (mounted) is the cost of writing ~74 MB of
binaries/rlibs through FUSE, not Cargo. It is not the F1 fix because the benchmark's
point is to build the materialised tree; it is recorded so no paper figure promises
2.7 s on a committed LayerFS target.

## 5. Conclusion for the paper

* The E2c "LayerFS Rust W2 = 58–68 s" is the mtime-version semantics of §2, amplified by
  the FUSE write cost. It reproduces exactly: 59.5 s / 63.7 s / 66.1 s, 65 units, 14
  build-script packages.
* The warm-build floor on a committed LayerFS tree is **~18 s for 3 units** (18.0–18.6 s,
  N=2), not 2.7 s; 2.7 s is reachable only when `target/` is outside FUSE (2.32 s
  measured). Any harness expectation should use 18 s for a LayerFS warm build.
* To eliminate the cascade, use (b) once when the warm branch is made (67 s), or (a)
  after every mount (sub-second). Both are deterministic and preserve the 3-unit rebuild
  set; neither changes the product.

## 6. Cleanup

The F1 home `/home/dell/lfs-work/f1` (Store `f1`, projects `w1b`/`probe`, branches
`work`/`inversion`/`pristine`), Sandbox `f1sb`, all Workspace mounts and the workload
trees were removed after the measurements; no product file was modified.
