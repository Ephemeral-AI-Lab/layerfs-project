# Paper evaluation results — issues #365–#371

Generated tables, figures, receipts and findings for the LayerFS OSDI/SOSP
benchmark plan (tracker #365, experiments #366–#371). Frozen baseline:
LayerFS commit `bdc36cc23261f841cdbff7482137b613e576e67d`, runtime
`2.0.0-f1a8b66b1491`, `dirty=false`. All runs on one 88-core host (see
`receipts/x1a-env-2026-12-11.json` and the per-run `notes`).

## Contents

| path | what |
|---|---|
| `tables/` | `e3-cells`, `e4-systems`, `e5-ops`, `e5-sharding`, `e5-pause`, `e6-contract`, `e2-window`, `e2-payload500`, `cost-model` (`.md` + `.csv`, one authoritative receipt per table) |
| `figures/` | `fig-e3-stale`, `fig-e4-wa`, `fig-e5-scaling`, `fig-e6-outcomes`, `fig-cost-model` (SVG) |
| `receipts/` | 37 JSON receipts (full + pilot) behind the tables |
| `findings/` | consolidated threats-to-validity / protocol deviations (15 findings + 10 open questions) and the cargo fingerprint write-up |
| `matrix.json` | 343 cells / 2,131 runs |

## Scale and caveats

- E3, E4, E5 Part B and E6 are full (N=5 per cell, E6 30+30 per point);
  E5 Part A is N=3 in `e5a-full.json` (N=5 rerun in `e5a-n5.json`);
  E2 is a single-host pilot (N=2) plus single-host dimensions (`e2-dims.json`);
  E1 has not been run.
- Cost model `cost-model.md` is a model over the planned matrix
  (198.7 NH / 11.4 days): only 29.4 NH (14.8%) is measured campaign wall;
  E1 is 162.4 NH (81.7%) and modelled.
- F5 (`e6-contract.md`) is a 128 MiB loop device and standalone SQLite DB, not
  the final dedicated block device and not a LayerFS Store; F4 is a PostgreSQL
  process crash, not power loss.
- E4 WA counters differ per system (host-wide cgroup `io.stat` for LayerFS/Git,
  `/sys/block/loop23` for Btrfs); E4 covers 3 of the 5 planned systems because
  CLI 2.0.0 has no Full/ParentPathOnly/NoDelta toggles.
- E2 cross-host and the 730-run matrix need a second host and are not run.

The GitHub issue comments (#365–#371) carry the same tables as summaries and
point here for the raw receipts. Provenance for every generated table is in
`receipts/a2-figures.json`.
