# `cloudflare` Store kind: Durable Object, R2 and machine caches

> **Status:** Proposal; target LayerFS 3.0.0; not a released contract.

| | |
| --- | --- |
| Issue | [layerfs-project#294](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/294), parent [layerfs-project#293](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/293) |
| Builds on | [layerfs#758](https://github.com/Ephemeral-AI-Lab/layerfs/issues/758) (ancestor lists, group-ranged reads), [layerfs#759](https://github.com/Ephemeral-AI-Lab/layerfs/issues/759) (closed; quarry-v2 data, pack lanes, write order) |
| Source pins | LayerFS `main` at `1a8d46c24d` (2.0.0) |
| Prices | Cloudflare docs read 2026-12-12 |
| Number tags | **[code]** source constant, **[measured]** quarry-v2 or a doc's measurement, **[list]** Cloudflare list price or limit, **[est]** arithmetic from those, **[proposed]** a choice this proposal makes |

## Summary

- **`cloudflare` is the third Store kind**, after `sqlite` and `postgresql`. A Store is one Durable Object (DO) for authority and one R2 bucket for bytes. It attaches to every machine the way PostgreSQL does, and its calls run in the caller, daemon included.
- **The split follows mutability.** Everything that changes or must be checked atomically lives in the DO: heads, Commits, lineage, the object catalog, counters, the change log, leases and GC state. Every immutable byte lives in R2: packs of every lane, named by their SHA-256.
- **Nothing FUSE waits on crosses the network once a project is warm.** Each machine keeps, per Store, a **catalog replica**, a **hot pool** of every metadata and small-file pack of the projects it mounts, and one **shared chunk pool** of large-file pieces. These are shared by every Sandbox's daemon on the machine.
- **Mount, unmount and exec stay as they are.** A warm mount makes no network call; an unmount throws nothing away; exec does not touch the Store. Many short Workspaces of different projects on one daemon cost almost nothing beyond their overlays.
- **A Commit is one parallel PUT wave plus one DO request.** The DO's single thread is the one writer: head check-and-swap and the catalog rows in one `transactionSync`.
- **Money is small; latency and rows written are the costs.** One quarry-sized project costs the $5/month Workers Paid fee and nothing more. At the DO's 10 GB limit (about 50 such projects) usage is about $55/month, of which $40 is DO rows written; storing locators per pack would bring that to about $15.

## Goals and non-goals

Goals:
- A Store usable from any machine (`native`, `docker`, `lima`, `apple_container`, later `unkernel`) with no database server to run.
- FUSE latency of a warm Workspace equal to 2.0 within the pass criteria (§ Phases).
- Fast per-tool-call Workspaces across many projects on one machine.
- Every LayerFS rule kept, or named as an owner decision (§ How it fits LayerFS).

Non-goals:
- Changing the `sqlite` or `postgresql` kinds, the pack format, CDC or delta encoding.
- Cloudflare Containers as a machine (deferred in #294).
- Moving an existing Store into this kind (a later offline conversion, if wanted).

## Architecture

### The three places

```text
Cloudflare
┌───────── Durable Object: authority ──────────┐    ┌────────────── R2 bucket: bytes ──────────────┐
│ one per Store, behind a LayerFS Worker       │    │ one per Store, write-once objects            │
│ heads, Branches, Commits, Layers, lineage    │    │ packs/<digest>     every lane, ≤ 256 KiB     │
│ pack rows + directories, id counters         │    │ snapshots/<seq>    catalog snapshots         │
│ object_location + ancestor lists             │    │ transfer/<digest>  optional, 16-64 MiB,      │
│ inode value blocks, binding hints            │    │                    packs concatenated        │
│ change log: seq, rows, attempt token         │    └───────┬──────▲─────────────────────────────┬─┘
│ machine leases: heads mounted per machine    │   snapshot │      │                             │
│ GC state: generation, mark steps             │    GET for │      │ 1. PUT packs                │
└──▲──────────────────────────┬─────────▲──────┘  bootstrap │      │ as they seal                │
   │                 seq push │         │                   │      │                             │
   │                WebSocket │         │ lease heartbeat:  │      │           GET whole packs,  │
   │ 2. publish (HTTPS):      │         │ mounted heads     │      │           ranged GET Chunk  │
   │ expected head, token,    │         │                   │      │                             │
   │ rows; answer: seq        │         │                   │      │                             │
┌──┼─── One machine ──────────┼─────────┼───────────────────┼──────┼─────────────────────────────┼─┐
│  │                          │         │                   │      │                             │ │
│  │ ┌─ mount registry ─┐  ┌──▼─────────┴─ catalog replica ─▼┐     │  ┌─────── hot pool ───────┐ │ │
│  │ │ one file per     │  │ whole Store catalog in SQLite   │     │  │ Ordinary + WholeFile   │ │ │
│  │ │ daemon: heads    ├──► follows the change log          │     │  │ whole packs, kept per  ◄─┤ │
│  │ │ it has mounted   │  │ one writer: the applier (flock) │     │  │ subscribed project     │ │ │
│  │ └──────────────────┘  │ records applied_seq             │     │  └────────────────────────┘ │ │
│  │                       │ locate, locate_chains run here  │     │  ┌────── chunk pool ──────┐ │ │
│  │                       └─────────────────────────────────┘     │  │ Chunk packs, one copy, │ │ │
│  │                                                               │  │ sparse file per pack,  ◄─┘ │
│  │  per-Store pieces of Store S, shared by every daemon here;    │  │ probation / protected, │   │
│  │  daemon side only: commands in the Sandboxes never see them   │  │ the applier evicts     │   │
│  │                                                               │  └────────────────────────┘   │
│ ┌┴───────────────── Sandbox a: daemon for Store S ───────────────┴───┐  ┌─ Sandbox b: daemon ──┐ │
│ │ Workspaces ws1, ws2, each with its overlay                         │  │ Workspace ws3        │ │
│ │ object cache 64 MiB; fetch queue (single-flight GETs)              │  │ object cache 64 MiB  │ │
│ │ Commit: Save seals packs, 1. PUT each as it seals, 2. publish      │  │ fetch queue          │ │
│ │ holds the flock, so it is the applier: writes the replica          │  │ applier if a dies    │ │
│ └────────────────────────────────────────────────────────────────────┘  └──────────────────────┘ │
└──────────────────────────────────────────────────────────────────────────────────────────────────┘
```

One Store spans a Durable Object (authority for every row that changes), an R2 bucket (write-once pack bytes and catalog snapshots) and, on each machine, daemon-side pieces shared by every daemon on that Store. A Commit PUTs its packs to R2 as they seal (1) and then sends one publish request to the DO (2); the DO pushes the new seq to each machine's applier, which also sends the lease heartbeat and bootstraps the replica from a snapshot.

### Why the DO and R2 split completely

Packs never change and are named by their digest, so a PUT can be repeated harmlessly, a cached copy never needs invalidating, and any machine can fetch them in parallel. That is what R2 is good at. Publication needs several rows in one atomic step, first-writer-wins inserts, an ordered change log, leases and alarms. That is what a DO is good at.

| | Durable Object | R2 |
| --- | --- | --- |
| Good at | multi-row transactions, one writer, ordering, alarms, WebSocket push | cheap immutable bytes, parallel ranged GETs, free egress |
| Storage [list] | $0.20/GB-month | $0.0185/GB-month (11× less) |
| Size [list] | 10 GB per object | unlimited |
| Throughput [list] | one thread, soft limit 1,000 requests/s | scales out per key |
| Reached from a daemon | through the Worker, one round trip (10–150 ms) | S3 API directly, 64–256 GETs in flight |
| Atomic across rows | yes (`transactionSync`) | one object only (conditional PUT) |

[layerfs#759](https://github.com/Ephemeral-AI-Lab/layerfs/issues/759) kept metadata and WholeFile packs in SQL, because its catalog sat close to the machines and WholeFile chains are deep (p90 depth 14 [measured]). A DO is as far away as R2, so bodies in it buy no latency, cost 11× more to store, and squeeze the 10 GB limit and the single thread. The hot pool solves #759's concern instead: every machine keeps those lanes locally.

R2 alone could hold a head with a conditional PUT, but publication also needs multi-row atomicity, insert-if-absent locators, an ordered log, leases and GC. Building those on single-object compare-and-swap is writing a database; the DO already is one, and it runs SQLite, the dialect LayerFS's history SQL is written in.

### Where each kind of data lives

```text
Authority (decides)                Durable copy                      Machine-local copy, rebuildable
Catalog rows, leases, GC state
┌────── Durable Object ───────┐    ┌──────── DO storage ────────┐    ┌────── catalog replica ──────┐
│ heads, Branches, Commits,   │    │ the same object: the DO    │    │ the DO's catalog rows in    │
│ Layers, lineage             │    │ keeps its rows durably     │    │ SQLite, one per machine     │
│ pack rows + directories     │    └────────────────────────────┘    │ and Store                   │
│ object_location + ancestor  │     change-log push                  │ the applier applies each    │
│ lists                       ├──────────────────────────────────────► change-log seq; applied_seq │
│ inode value blocks,         │    ┌──── R2 snapshots/<seq> ────┐    │ starts from a snapshot      │
│ binding hints, id counters  ├───►│ the catalog at one seq,    │    │ serves locate and           │
│ change log: seq, rows,      │    │ to bootstrap a replica     ├───►│ locate_chains               │
│ attempt token               │    └────────────────────────────┘    └─────────────────────────────┘
│ machine leases: heads       │     lease heartbeat (applier)        ┌────── mount registry ───────┐
│ mounted per machine         ◄──────────────────────────────────────┤ one file per daemon:        │
│ GC: generation, mark steps  │                                      │ heads it has mounted        │
└─────────────────────────────┘                                      └─────────────────────────────┘

Pack bytes
┌─── pack rows (in the DO) ───┐    ┌──── R2 packs/<digest> ─────┐    ┌───────── hot pool ──────────┐
│ the DO's pack rows and      │    │ every lane, write-once:    │    │ Ordinary + WholeFile packs, │
│ object_location say which   │    │ Ordinary   trees, metadata ├───►│ whole, per project          │
│ packs exist and what they   │    │            inode pages,    │    └─────────────────────────────┘
│ hold; a pack's bytes are    │    │            extent pages    │    ┌──────── chunk pool ─────────┐
│ fixed by its SHA-256 name   │    │ WholeFile  files < 128 KiB │    │ Chunk packs, one sparse     │
└─────────────────────────────┘    │ Chunk      pieces of files ├───►│ file per pack; groups       │
                                   │            ≥ 128 KiB       │    │ fetched as read             │
                                   │ Singleton  one big record  │    └─────────────────────────────┘
                                   └────────────────────────────┘    ┌───────── Singleton ─────────┐
                                                                     │ hot pool, with WholeFile:   │
                                                                     │ whole pack, SHA-256 checked │
                                                                     └─────────────────────────────┘

Workspace changes not yet committed
┌──── the overlay itself ─────┐    ┌─────────── none ───────────┐    ┌─── overlay per Workspace ───┐
│ holds a Workspace's changes │    │ an overlay is never        │    │ SQLite MEMORY/OFF/EXCLUSIVE │
│ until a Commit publishes    │    │ uploaded or copied         │    │ copied from a template at   │
│ them as packs + DO rows     │    │                            │    │ mount, deleted at unmount   │
└─────────────────────────────┘    └────────────────────────────┘    └─────────────────────────────┘
```

Each row is one kind of data; the columns say who decides it, what survives the loss of every machine, and what each machine keeps as a rebuildable copy. Catalog rows reach a machine through a snapshot plus the change log, pack bytes through GETs into the hot pool or the chunk pool, and an overlay never leaves its machine until a Commit turns it into packs and DO rows.

| Data | Authority | Durable bytes | On each machine | quarry-v2 size |
| --- | --- | --- | --- | --- |
| Heads, Commits, Layers, lineage | DO | DO | replica | small |
| `object_location`, ancestor lists, `pack` rows and directories | DO | DO | replica | ~173 MB catalog [measured] |
| Inode value blocks, binding hints, file digests, signature ring | DO | DO | replica | in the catalog |
| Ordinary packs (trees, inode pages, extent pages) | — | R2 | hot pool, all of a subscribed project | 88 MB [measured] |
| WholeFile packs (files < 128 KiB) | — | R2 | hot pool, all of a subscribed project | 103 MB [measured] |
| Chunk packs (files ≥ 128 KiB) | — | R2 | chunk pool, on demand | 4.56 GB [measured] |
| Singleton packs | — | R2 | hot pool | rare (cutoff > 128 KiB only) |
| Workspace overlays | daemon | never uploaded | daemon | per Workspace |
| Machine leases, lane leases, GC generation and mark state | DO | DO | — | small |
| Catalog snapshots | — | R2 | bootstrap of a new replica | ~173 MB each |

### One machine, many Sandboxes and projects

```text
┌─── One machine ──────────────────────────────────────────────────────────────────────────────────┐
│ ┌──────── Sandbox a ────────┐ ┌──────── Sandbox b ────────┐     ┌───────── Sandbox c ──────────┐ │
│ │ commands (bash, builds)   │ │ commands (bash, builds)   │     │ commands (bash, builds)      │ │
│ │ see only /ws1 and /ws2    │ │ see only /ws3 and /ws4    │     │ see only /ws5 and /ws6       │ │
│ │ ┌─── daemon, Store S ───┐ │ │ ┌─── daemon, Store S ───┐ │     │ ┌──── daemon, Store S ─────┐ │ │
│ │ │ ws1  P @ H5  overlay  │ │ │ │ ws3  P @ H5  overlay  │ │     │ │ ws5  P @ H7  overlay     │ │ │
│ │ │ ws2  Q @ H9  overlay  │ │ │ │ ws4  R @ H2  overlay  │ │ ┌───┼─┤ object cache 64 MiB      │ │ │
│ │ │ object cache 64 MiB,  │ │ │ │ object cache 64 MiB,  │ │ │   │ │ fetch queue              │ │ │
│ │ │ shared by ws1, ws2    │ │ │ │ shared by ws3, ws4    │ │ │   │ └──────────────────────────┘ │ │
│ │ │ fetch queue           │ │ │ │ fetch queue           │ │ │   │ ┌──── daemon, Store T ─────┐ │ │
│ │ └───────────┬───────────┘ │ │ └───────────┬───────────┘ │ │   │ │ ws6  V @ H1  overlay     │ │ │
│ └─────────────┼─────────────┘ └─────────────┼─────────────┘ │   │ │ object cache 64 MiB      │ │ │
│               │                             │               │   │ │ fetch queue              │ │ │
│               │                             │               │   │ └─────────────────────┬────┘ │ │
│               │                             │               │   └───────────────────────┼──────┘ │
│               │                             │               │                           │        │
│ ┌─────────────┴──── Store S pieces ─────────┴───────────────┴─┐ ┌─── Store T pieces ────┴──────┐ │
│ │ shared by the Store S daemons of Sandboxes a, b and c       │ │ catalog replica + applier    │ │
│ │ catalog replica: one SQLite; applier = the daemon           │ │ hot pool (project V)         │ │
│ │   holding the flock, the others read (WAL)                  │ │ chunk pool                   │ │
│ │ hot pool: Ordinary + WholeFile packs of P, Q, R             │ │ mount registry               │ │
│ │ chunk pool: one copy of each Chunk pack, all projects       │ │ lease to Store T's DO        │ │
│ │ mount registry: a: P@H5 Q@H9   b: P@H5 R@H2   c: P@H7       │ │ nothing shared with S        │ │
│ │ machine lease to Store S's DO: P@H5 P@H7 Q@H9 R@H2          │ └──────────────────────────────┘ │
│ └─────────────────────────────────────────────────────────────┘                                  │
│                                                                                                  │
│ commands see only their Workspace mounts: never a daemon, overlay, replica,                      │
│ pool or Store. Each Sandbox runs one daemon per Store, up to 16 Workspaces.                      │
└──────────────────────────────────────────────────────────────────────────────────────────────────┘
```

Three Sandboxes run one Store S daemon each, serving Workspaces of projects P, Q and R at different heads; every daemon has its own object cache and fetch queue, and all three share one set of Store S pieces (P@H5, mounted in two Sandboxes, is one lease entry and one copy of its packs). Sandbox c also runs a daemon for Store T, whose pieces are separate; commands in a Sandbox see only their mounts, never the daemon side.

A Sandbox runs one daemon per Store, serving every project of that Store mounted in it, up to 16 Workspaces [code]. A machine may run several Sandboxes, so several daemons on one Store. The per-Store pieces below them are shared by those daemons and by nothing else: a second Store on the same machine has its own. Commands in a Sandbox never see them, as they never see the Store today.

## How it fits LayerFS

### Where the code goes

| Piece | Place | Notes |
| --- | --- | --- |
| Port | core `layerfs-storage` `PackPersistence`, unchanged | `batched_chain_reads` true, as PostgreSQL |
| Backend | engine `layerfs-persistence`, `backend/cloudflare/`, beside `sqlite` and `postgresql` | its own schema and version; any other kind refused at open |
| Replica and applier | engine `layerfs-persistence` (a SQLite file, today's SQLite statements) | kernel-guarded local file, one writer |
| Hot pool, chunk pool, fetch queue | engine, next to the reader (`layerfs-store-service`) | the only new caches |
| DO and Worker | new deployable; language is an owner decision | serves publication, change log, leases, GC; never file reads |
| S3/SigV4 client | today in control (`layerfs-store/src/backup/s3_api`) | engine may not depend on control: owner decision |
| Records, `store.connect`, `store.attach` | control `layerfs-store/src/cloudflare/` | never imports `sqlite/` or `postgresql/` |
| Support table | `layerfs-machine` `table/support.rs`, `control/SUPPORT.json` | rows for `cloudflare` × each machine kind |

### The port, call by call

| `PackPersistence` / `HistoryCatalog` call | Served by | Network |
| --- | --- | --- |
| `policy`, `locate`, `locate_chains`, `inode_values`, `signatures` | replica | none |
| `read_groups`, `read_packs`, `read_scoped_pack`, `read_pack_selection` | hot pool or chunk pool, R2 on a miss | GET on a miss |
| `reserve` | DO: one id block, kept on the handle between Commits as #768 does | one request per 4,096 packs |
| `publish` (a Save's batches) | PUT each sealed pack; rows held for the final DO request | PUTs |
| `commit_branch`, fused Commit | one DO request with the held rows | 1 round trip |
| `fork`, `merge_branch`, `add_layer`, `reserve_inodes`, `record_bindings`, `remove_layerstack`, `initialize_layerstack` | one DO request each | 1 round trip |
| History reads (`branch_snapshot`, lineage, ancestry) | replica | none |

### A Workspace's life

**Mount.** As today: find the Branch, copy the overlay template, open a reader, attach. The reader is a pooled read-only connection to the replica, so a warm mount makes no network call. `after_seq` makes the mount wait (a readiness wait, not a retry) until the replica has applied that change-log seq; a Commit returns its seq, so an orchestrator gets read-your-writes on any machine. The mount's GC registration rides the machine lease (§ GC).

```text
 Sandbox machine                                                      Cloudflare, over the network
 ┌───────┐   ┌──── daemon ─────┐   ┌────── machine pieces ───────┐    ┌───── DO ─────┐ ┌─── R2 ────┐
 │ caller│   │ object cache    │   │ catalog replica             │    │ one per Store│ │ one bucket│
 └───┬───┘   │ fetch queue     │   │   applier, applied_seq      │    └──────┬───────┘ │ per Store │
     │       └────────┬────────┘   │ hot pool, chunk pool        │           │         └─────┬─────┘
     │                │            │ mount registry              │           │               │
     │                │            └──────────────┬──────────────┘           │               │
     │                │                           │                          │               │
─────┼────────────────┼─ (a) warm project ────────┼──────────────────────────┼───────────────┼──────
     │ 1. mount P     │                           │                          │               │
     ├───────────────►│                           │                          │               │
     │                │ 2. bind Branch head       │                          │               │
     │                ├──────────────────────────►│                          │               │
     │                │ root at head H (replica)  │                          │               │
     │                │◄──────────────────────────┤                          │               │
     │                │ 3. copy overlay template  │                          │               │
     │                │ 4. attach FUSE (Linux)    │                          │               │
     │                │    or NFS (macOS)         │                          │               │
     │                │ 5. head H into registry   │                          │               │
     │                ├──────────────────────────►│                          │               │
     │ 6. Ready       │                           │                          │               │
     │◄───────────────┤                           │                          │               │
     │                │ network calls: 0          │                          │               │
     │                │                           │                          │               │
─────┼────────────────┼─ (b) with after_seq ──────┼──────────────────────────┼───────────────┼──────
     │ 1. mount P     │                           │                          │               │
     ├───────────────►│                           │                          │               │
     │    after_seq=S │                           │                          │               │
     │                │ 2. read applied_seq       │                          │               │
     │                ├──────────────────────────►│                          │               │
     │                │                           │ applied_seq < S: wait,   │               │
     │                │                           │ readiness, not retry;    │               │
     │                │                           │ nothing is resent        │               │
     │                │                           │ 3. seq push, WebSocket   │               │
     │                │                           │◄─────────────────────────┤               │
     │                │                           │ NET, already running,    │               │
     │                │                           │ not caused by the mount  │               │
     │                │                           │ 4. applier applies rows  │               │
     │                │ 5. applied_seq >= S       │                          │               │
     │                │◄──────────────────────────┤                          │               │
     │                │ 6. continue as (a) 2-6    │                          │               │
     │                │ network calls: 0          │                          │               │
     │                │ S = seq a Commit returned:│                          │               │
     │                │ read-your-writes anywhere │                          │               │
     │                │                           │                          │               │
─────┼────────────────┼─ (c) cold project ────────┼──────────────────────────┼───────────────┼──────
     │ 1. mount Q     │                           │                          │               │
     ├───────────────►│                           │                          │               │
     │                │ 2. subscribe project Q    │                          │               │
     │                ├──────────────────────────►│                          │               │
     │                │ 3. bind Branch head       │                          │               │
     │                ├──────────────────────────►│                          │               │
     │                │ 4. root metadata on demand│ NET: 1-3 GET waves       │               │
     │                ├───────────────────────────┼──────────────────────────┼──────────────►│
     │                │                           │ NET: Ordinary packs      │               │
     │                │◄──────────────────────────┼──────────────────────────┼───────────────┤
     │                │ 5. write through, hot pool│                          │               │
     │                ├──────────────────────────►│                          │               │
     │                │ 6. copy overlay template, │                          │               │
     │                │    attach FUSE / NFS      │                          │               │
     │                │ 7. head into registry     │                          │               │
     │                ├──────────────────────────►│                          │               │
     │ 8. Ready       │                           │                          │               │
     │◄───────────────┤                           │                          │               │
     │                │    background, priority 2:│                          │               │
     │                │ 9. hot-pool sync          │ NET: GET hot packs of Q  │               │
     │                ├───────────────────────────┼──────────────────────────┼──────────────►│
     │                │                           │ NET: whole packs         │               │
     │                │                           │◄─────────────────────────┼───────────────┤
     │                │                           │ checked against SHA-256, │               │
     │                │                           │ kept in the hot pool     │               │
     │                │                           │                          │               │
     │                │                           │ no DO call in (a)-(c):   │               │
     │                │                           │ registration rides the   │               │
     │                │                           │ machine lease heartbeat  │               │
```

A mount on a warm project reads only the machine's catalog replica and writes the mount registry: no network call. With `after_seq` the mount waits (readiness, not retry) until the applier has applied that seq, which gives read-your-writes on any machine; a cold project subscribes, fetches its root metadata in 1-3 GET waves, answers Ready and syncs the hot pool in the background. Arrows labelled NET cross the network; none of the three cases calls the DO.

**Exec and file access.** Unchanged: `bash -c` through the Sandbox runtime; the daemon serves only filesystem requests, each one short overlay job. Base content comes through the caches.

```text
 Sandbox a: what a command sees         same machine, daemon side: commands never see it
 ┌──── Sandbox runtime ────┐
 │ exec: bash -c "cmd"     │
 │ owns launch, streams,   │
 │ exit status, cancel     │
 └────────────┬────────────┘
              │ 1. launch;
              │ no daemon call
              │                         ┌─────── daemon, one per Store ────────┐
 ┌────────────▼────────────┐            │ launches and supervises no command   │
 │ process: cat src/a.rs   │            │                                      │
 └────────────┬────────────┘            │ 4. overlay job: one lock, short      │
              │ 2. read(),              │    changed path? answer from overlay │
              │ ordinary syscall        │    else base content at head H;      │
              │                         │    no lock held across Store I/O     │
 ┌────────────▼────────────┐ 3. request │ 5. object cache, 64 MiB: hit answers │ 8. GET ┌─── R2 ───┐
 │ kernel: FUSE (Linux)    ├───────────►│ 8. fetch queue: one fetch per        ├───────►│ packs/   │
 │ or NFS (macOS)          │            │    (pack, range), demand reads first │        │ <digest> │
 │                         │◄───────────┤ 9. decode + hash every object        │◄───────┤          │
 │                         │ 10. bytes  │    against its id, then answer       │ bytes  └──────────┘
 └─────────────────────────┘            └───┬─────────────────────────────▲────┘
                                            │ 6. locate,                  │ bytes; after a
 Steps 3-10 run once per FUSE               │ 7. read pool                │ GET: 8. pwrite
 request. The command's exit                │                             │ groups, set bits
 status goes to the runtime,            ┌───▼─── machine pieces, shared ──┴────┐
 never through the daemon.              │ 6. catalog replica: locate_chains    │  R2 is reached only
                                        │    -> pack, group, chain bases       │  on a pool miss:
                                        │ 7. hot pool: Ordinary, WholeFile     │  one ranged GET,
                                        │    chunk pool: Chunk, group bits     │  adjacent groups
                                        │    + CRC32C; mismatch = miss         │  merged
                                        └──────────────────────────────────────┘
```

The Sandbox runtime launches and owns the command; the process reaches the daemon only through ordinary syscalls that the kernel turns into FUSE (or NFS) requests. For base content the daemon tries its object cache, then locates the chain in the replica, reads the hot or chunk pool, and only on a pool miss issues a ranged GET to R2 before decoding and hashing every object against its id.

**Commit.** Capture, construction, the Save and install are 2.0's. What changes is where the Save's bytes and rows go: packs to R2 as they seal, rows in one DO request at the end.

```text
┌─────────┐        ┌───────────────┐    ┌─────────────┐    ┌──────┐      ┌──────┐
│ overlay │        │ Commit thread │    │ local pools │    │  R2  │      │  DO  │
└────┬────┘        │    (daemon)   │    │  + replica  │    └───┬──┘      └───┬──┘
     │             └───────┬───────┘    └──────┬──────┘        │             │
     │                     │                   │               │             │
     │ 1. capture          │                   │               │             │
     │◄────────────────────┤                   │               │             │
     │ seals G; G+1        │                   │               │             │
     │ open for live       │                   │               │             │
     │ writes              │                   │               │             │
     │                     │ 2. one producer   │               │             │
     │                     │    constructs the │               │             │
     │                     │    candidate root │               │             │
     │                     │                   │               │             │
     │                     │ 3. Save seals     │ repeat 3.-4.  │             │
     │                     │    packs by lane  │ for each pack │             │
     │                     │                   │ as it seals,  │             │
     │                     │ 4a. write through │ while 2. runs │             │
     │                     ├──────────────────►│               │             │
     │                     │ 4b. PUT the pack  │               │             │
     │                     ├──────────────────────────────────►│             │
     │                     │                   │               │             │
     │                     │ 5. after the last │               │             │
     │                     │    PUT: publish   │               │             │
     │                     ├────────────────────────────────────────────────►│
     │                     │    expected head, │               │             │ 6. transactionSync:
     │                     │    attempt token, │               │             │    generation check
     │                     │    generation,    │               │             │    head CAS
     │                     │    rows           │               │             │    insert rows
     │                     │                   │               │             │    append change log
     │                     │                   │               │             │    answer seq N
     │                     │ 7. seq N          │               │             │
     │                     │◄────────────────────────────────────────────────┤
     │ 8. install new base │                   │               │             │
     │◄────────────────────┤                   │               │             │
     │ rows written after  │                   │               │             │
     │ capture stay on top │                   │               │             │
     │                     │ 9. reply to the   │               │             │
     │                     │    caller: seq N  │               │             │
```

One Commit from capture to reply. Packs go to R2 as the Save seals them, while construction continues, and are written through to the machine's pools; the only call to the DO is the one publish request after the last PUT, and its answer seq N is what the caller gets back.

**Unmount.** Drops the overlay, returns the reader, and cancels that Workspace's queued prefetches. No cache is touched.

```text
                              ┌──────────────────────────────────────┐
                              │ terminal unmount of ws1 (P@H5)       │
                              │ no network call, no DO call          │
                              └─────────┬────────────────┬───────────┘
                                        │                │
                                        │                │
                                        │                │
 ┌───────────── dropped with ws1 ───────▼──────┐   ┌─────▼──── stays for the next mount ───────────┐
 │ overlay of ws1: connection closed,          │   │ object cache, 64 MiB (daemon)                 │
 │   file deleted                              │   │ hot pool (machine)                            │
 │ replica reader: back to the reader pool     │   │ chunk pool (machine), shared by projects      │
 │ kernel state: FUSE / NFS attachment,        │   │ catalog replica (machine): the applier        │
 │   open files, kernel references             │   │   keeps following the change log              │
 │ queued prefetches of ws1: cancelled         │   │ subscription of P: linger of 24 h starts      │
 │   (closure prefetch included)               │   │   if ws1 was P's last Workspace here          │
 └─────────────────────────────────────────────┘   │ head H5 in the mount registry: leaves         │
                                                   │   at the next lease heartbeat; until then     │
                                                   │   the lease keeps it a GC root                │
                                                   └───────────────────────────────────────────────┘
 A later mount of P@H5 on this machine finds the right side in place and makes no network call.
```

Terminal unmount drops only what belongs to the Workspace (overlay file, replica reader, kernel state, its queued prefetches) and makes no network or DO call. The shared caches, the replica and the subscription stay; the head leaves the mount registry at the next heartbeat and stays a GC root until then.

### Many Workspaces, many projects

The expensive state is per machine and per Store, never per Workspace:

| State | Scope | Lives |
| --- | --- | --- |
| Overlay, kernel state, Workspace lock | Workspace | mount to unmount |
| Object cache, fetch queue, R2 connections | daemon (one per Sandbox per Store) | daemon's life |
| Hot pool subscription | project, on this machine | first mount to linger end (24 h after last unmount) [proposed] |
| Replica, hot pool, chunk pool, mount registry | Store, on this machine | machine's life |

```text
      one daemon, one Store               project P          project Q           network
 ──── ─────────────────────────────────── ────────────────── ─────────────────── ────────────────
 t1 ┬ mount ws1 P@H5 (P warm)             in use: ws1        not subscribed      none
    │ ws1 reads                           hot pool, chunk                        chunk misses only
    │                                     pool fill
 t2 ┼ unmount ws1: caches untouched       linger starts                          none
 t3 ┼ mount ws2 Q@H9 (Q cold)             lingering,         subscribe Q;        1-3 GET waves
    │                                     still subscribed   in use: ws2
    │                                                        hot-pool sync in    GETs, priority 2
    │                                                        the background
 t4 ┼ mount ws3 P@H5 again (P warm)       in use: ws3                            none
 t5 ┼ ws2 has lived N s: closure                             closure prefetch    GETs, priority 4
    │ prefetch for ws2 starts                                for ws2
 t6 ┼ unmount ws2: its queued prefetch                       linger starts       prefetch stops
    │ is cancelled
 t7 ┼ unmount ws3                         linger starts      lingering           none
    │
 t8 ┼ Q's linger ends (t6 + 24 h)         lingering          unsubscribed        none
 t9 ┴ P's linger ends (t7 + 24 h)         unsubscribed                           none

 ws1 and ws3 share the object cache and both pools; neither mount of P waited for the
 network. An unsubscribed project's packs are the first the applier evicts.
```

One daemon serves short Workspaces of two projects: unmount leaves every cache in place and starts the project's linger, so mounting P@H5 again is warm and makes no network call. Closure prefetch starts only after a Workspace has lived N s and is cancelled at its unmount; each project stays subscribed until its own linger ends.

### LayerFS rules

| Rule | Status |
| --- | --- |
| One database per Store, one writer | Kept. The DO is the one database; its single thread is the one writer. The replica is a cache of it with no authority: it never answers a head check or a publication. |
| One attempted operation | Kept. A lost DO reply or PUT makes the Commit `Uncertain`; settle reads the change log for its attempt token; nothing is resent. Hedged GETs of immutable packs: owner decision. |
| Store calls run in the caller | Kept. The daemon talks to the DO and R2 itself. |
| Engine never depends on control | Owner decision: where the S3 client lives. |
| No server adapter in the data path | Owner decision: the DO's Worker is on the publication path, never on the read path. |
| Mount is cheap; the only file it creates is the overlay | Kept: a warm mount reads the replica and makes no network call. |
| Workspaces share nothing mutable | Kept: the pools hold immutable bytes; each entry is checked (SHA-256 for whole packs, the object hash on every decode). |
| No artificial caps | Kept: the DO's 10 GB is a platform limit; pool budgets are cache sizes, not limits on Workspaces. |
| Secrets resolved in the caller | Kept: the Worker token and R2 keys travel like the PostgreSQL password. |
| Commit producer count | Unchanged: one producer per Commit. |
| Keep task Branches | Unaffected. |

## Data structures

### DO tables

```text
                             LayerFS Worker (HTTPS): publish, │  seq push, hibernated       ▲
                                lane lease, heartbeat, settle │  WebSocket, to appliers     │
┌── Durable Object, one per Store: one SQLite database ───────▼─────────────────────────────┴──────┐
│ ┌─────────── history  [copied 1:1] ───────────┐  ┌───────────── change log  [new] ─────────────┐ │
│ │ layer_stack, layer                          │  │ change_log(seq, attempt, branch,            │ │
│ │ branch (heads)                              │  │            head_before, head_after,         │ │
│ │ Commits                                     │  │            rows blob)                       │ │
│ │ layer_lineage, commit_lineage,              │  │   one row per publication; attempt =        │ │
│ │ absorbed, reach                             │  │   the Commit's attempt token, read to       │ │
│ │ project_epoch, path_removed                 │  │   settle an Uncertain reply                 │ │
│ └─────────────────────────────────────────────┘  │ catalog snapshots: seq + digest of each     │ │
│ ┌────── objects and packs  [copied 1:1] ──────┐  │   snapshots/<seq>/catalog in R2             │ │
│ │ object_location + ancestor lists (#758)     │  └─────────────────────────────────────────────┘ │
│ │ pack + directory (R2 key packs/<digest>)    │  ┌─────────────── leases  [new] ───────────────┐ │
│ │   + transfer object, offset [new, optional] │  │ machine_lease(machine, expires, heads blob) │ │
│ │ content_signature, file_digest              │  │   heads mounted on the machine: GC roots    │ │
│ └─────────────────────────────────────────────┘  │ lane_lease(branch, holder, expires)         │ │
│ ┌─────── metadata blocks  [copied 1:1] ───────┐  │   short; taken after a `moved` answer       │ │
│ │ inode_value_block                           │  └─────────────────────────────────────────────┘ │
│ │ binding_hint_block                          │  ┌──────────────────── GC ─────────────────────┐ │
│ └─────────────────────────────────────────────┘  │ gc_intent, gc_op, gc_dead,                  │ │
│ ┌────────── counters  [copied 1:1] ───────────┐  │ kept_node                   [copied 1:1]    │ │
│ │ scope_allocator (id counters)               │  │ generation: publication fence,              │ │
│ │ store_policy, store_totals                  │  │   bumped by sweep           [new]           │ │
│ └─────────────────────────────────────────────┘  │ mark state: steps on alarms [new]           │ │
│                                                  └─────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────────────────────────────────────────────┘
 [copied 1:1] = same table as today's SQLite Store schema; [new] = only in the cloudflare kind.
 One publication = one transactionSync: generation check, head CAS, insert rows, append change_log.
```

The Durable Object's one SQLite database, grouped by purpose. History, objects and packs, metadata blocks, counters and the old GC tables are copied 1:1 from today's SQLite Store schema. The change log, the leases, the GC generation and mark state, the snapshot records and the pack row's optional transfer columns are new for the `cloudflare` kind.

The history, object and metadata tables are today's SQLite schema text; the DO runs SQLite, so they move with only the reshaping its limits force: at most 100 bound parameters and 100 KB per statement [list], so the 4,096-id batches become several statements inside one `transactionSync`.

### R2 key layout

```text
R2 bucket, one per Store
├── packs/
│   └── <digest>              every lane: Ordinary, WholeFile, Chunk (≤ 256 KiB each)
│                             and Singleton (one record, larger than a pack)
│                             key = SHA-256 of the pack bytes; write-once, never rewritten
│                             PUT by the committing daemon as each pack seals;
│                             read by ranged GET (adjacent groups merged)
├── snapshots/
│   └── <seq>/
│       └── catalog           the whole catalog as of change-log seq <seq>
│                             written by a machine; the DO records seq + digest
│                             a new replica starts here, then applies the log after <seq>
└── transfer/                 optional
    └── <digest>              16-64 MiB: the packs of one big Save, concatenated
                              the DO pack row stores (transfer object, offset);
                              cuts PUTs about 64x for large writes
```

The Store's one R2 bucket. Every lane's packs live under `packs/<digest>`, write-once. `snapshots/<seq>/catalog` bootstraps a new replica, and optional `transfer/<digest>` objects cut the PUT count of a large Save.

### Machine folder layout

```text
<cache root>/
└── <store id>/                    one subtree per Store; shared by every daemon
    │                              (Sandbox) of that Store on this machine
    ├── budget                     per-Store budget config: chunk pool size, project floors
    ├── replica.sqlite             catalog replica: the whole Store's catalog
    ├── replica.sqlite-wal         WAL: one writer (the applier), many readers
    ├── applier.lock               flock; held by the applier daemon, released by
    │                              the kernel if it dies, then another daemon takes it
    ├── applied_seq                last change-log seq applied to the replica
    ├── registry/
    │   └── <daemon id>            heads this daemon has mounted (one file per daemon);
    │                              the applier sends them in the machine lease heartbeat
    ├── hot/                       whole Ordinary + WholeFile packs, checked against
    │   │                          their SHA-256 name; one copy per pack, any project
    │   ├── <2-hex>/<digest>       a pack stays while any subscribed project wants it
    │   └── want/<project>         packs this project's heads reach; dropped 24 h
    │                              after the project's last unmount on this machine
    └── chunk/                     Chunk lane packs, one sparse file per pack, one copy
        ├── probation/
        │   └── <2-hex>/
        │       └── <digest>       first fetch lands here
        ├── protected/
        │   └── <2-hex>/
        │       └── <digest>       second hit, or a ghost hit
        └── ghost                  digests of recently evicted packs
```

What one machine keeps for one Store, on the daemon side only (commands in a Sandbox never see it). Every daemon of that Store on the machine shares this subtree. The hot pool keeps one copy of each pack whatever the number of projects that want it; each subscribed project has a want list.

### A chunk pool file

```text
 chunk/probation/<2-hex>/<digest>  or  chunk/protected/<2-hex>/<digest>: one sparse file per pack

 Header (file offsets, LE; sizes are a sketch)
 0         8     12         16       20             84                 132     136   4096
 ┌─────────┬─────┬──────────┬────────┬──────────────┬──────────────────┬───────┬────────┐
 │ magic   │ ver │ pack len │ bitmap │ CRC32C x 16  │ 4 project slots  │ flags │ pad    │
 └─────────┴─────┴──────────┴────────┴──────────────┴──────────────────┴───────┴────────┘
   bitmap: low 16 bits, bit i set = group i present and its CRC32C valid
   CRC32C x 16: 4 B per group, over that group's bytes as fetched
   project slot: project id + coarse touch time (up to 4 projects that read the pack)
   pack len: the file is sized (ftruncate) to 4096 + len at creation; holes take no disk
   pad to 4096 so the body keeps the pack's own 4 KiB alignment

 Body: offsets are 4096 + pack offset; s0..s15 = group starts, from the pack directory
 +0            +s0         +s1         +s2         +s3                  +s15     +len
 ┌─────────────┬───────────┬───────────┬───────────┬───────────┬────────┬────────────┐
 │ control +   │ group 0   │ group 1   │ group 2   │ group 3   │ ...    │ group 15   │
 │ directory   │ present   │ hole      │ present   │ hole      │        │ present    │
 └─────────────┴───────────┴───────────┴───────────┴───────────┴────────┴────────────┘

   this file: bitmap = 1000 0000 0000 0101 (bits 15..0): groups 0, 2 and 15 present
   control + directory: usually a hole; the replica's pack row holds the directory
   a group (about 48 KiB) is written only when read: pwrite the bytes, then set its bit
   adjacent missing groups are fetched in one ranged GET; a CRC32C mismatch is a cache miss
```

One sparse cache file per Chunk pack: a 4 KiB header (bitmap of present groups, CRC32C per group, project slots), then the pack's bytes at their own offsets, with holes for groups never read. The header field sizes are a sketch; the group offsets come from the pack directory in the replica.

Whole packs in the hot pool are checked against their SHA-256 name. Ranges in the chunk pool cannot be (the digest covers the whole pack), so each group carries a CRC32C that catches local damage, such as a group torn by a crash: the cache is never synchronized to disk. A mismatch is a cache miss. Correctness never rests on the pools: core hashes every object it decodes against its id, as it does today.

## Algorithms

### Reads

```text
 FUSE request, path not changed in the overlay: read the base at head H
   │
   ├─ lookup, getattr, readdir ──► trees, inode pages (Ordinary) ──► hot pool          local
   │
   ├─ small file, < 128 KiB ──► WholeFile pack ──► hot pool                            local
   │
   └─ large file, ≥ 128 KiB
        │
        ├─ offset ──► chunk mapping:                                                   local
        │    FileState ──► extent branch pages ──► extent leaf pages (≤ 8 KiB)
        │    all Ordinary, all in the hot pool
        │
        └─ chunk bytes (Chunk, CDC 8/16/32 KiB) ──► chunk pool
             │
             ├─ group bits set, CRC32C ok ──► decode + hash ──► bytes                  local
             │
             └─ miss ──► replica locate_chains: the ancestor list (#758) names
                         the chunk's delta bases, Chunk chains ≤ 8 deep
                           │
                           ▼
                         ONE GET wave: the chunk and its bases, in parallel          network
                         (one wave per reference level, not one per delta step)
                           │
                           ▼
                         pwrite groups, set bits ──► decode + hash ──► bytes

 Sequential reads of a large file add read-ahead (fetch queue priority 3, after demand reads):

   read 1          read 2          read 3                          read n
   128 KiB ──────► larger ───────► larger ───────► ... ──────────► 8 MiB, the most

 "local" assumes the project is subscribed and its hot pool is synced; a hot-pool miss
 (history no current head reaches) is one GET of the whole pack.
```

Metadata requests, small files and the offset-to-chunk mapping of large files are served from the hot pool; only chunk bytes can miss, and then the ancestor lists let one parallel GET wave fetch the chunk with its delta bases. Sequential reads of a large file add read-ahead that grows from 128 KiB to at most 8 MiB, queued behind demand reads.

| Read | Cost |
| --- | --- |
| lookup, getattr, readdir, small file | local: replica + hot pool + object cache |
| Large file, offset to chunk | local: extent pages are Ordinary, in the hot pool |
| Large file, chunk cached | local |
| Large file, chunk not cached | one GET wave: the ancestor lists name the chunk's delta bases up front, so they come in the same wave |
| Large file, sequential and cold | read-ahead window grows 128 KiB → 8 MiB [proposed]; 128 GETs in flight × 170 KB / 75 ms ≈ 290 MB/s [est], link-bound |

### Commit and publication

```text
    publish request from a daemon, through the LayerFS Worker:
    expected head, attempt token, generation, rows (+ lane lease if held)
     │
 ┌───▼───── DO, one per Store: one transactionSync ─────────┐           ┌────── StaleStore ───────┐
 │ 1. generation check                                      ├── no ────►│ generation moved (a GC  │
 │    request's generation == the Store's?                  │           │ sweep); nothing written │
 │                                                          │           └─────────────────────────┘
 │                                                          │           ┌───────── moved ─────────┐
 │ 2. head CAS                                              ├── no ────►│ head moved; answers the │
 │    Branch head == expected head?                         │           │ current seq; nothing    │
 │                                                          │           │ written                 │
 │                                                          │           └─────────────────────────┘
 │ 3. insert the rows                                       │
 │    Commit, Layers, lineage, pack rows + directories,     │
 │    object_location + ancestor lists,                     │
 │    inode value blocks, binding hints                     │
 │ 4. append to the change log                              │           ┌──────── answer ─────────┐
 │    seq N -> those rows + the attempt token               │           │ seq N to the daemon,    │
 │ 5. advance the Branch head, answer seq N                 ├── yes ───►│ rows inserted           │
 └───┬──────────────────────────────────────────────────────┘           └─────────────────────────┘
     │ after the transaction commits
     │
 ┌───▼──────────────────────────────────────────────────────┐
 │ WebSocket push (hibernated) of seq N                     │
 │ to every connected applier, one per machine and Store    │
 └──────────────────────────────────────────────────────────┘
```

The DO handles a publish in one transactionSync: a moved generation refuses it with StaleStore and a moved head answers `moved` with the current seq, both writing nothing; otherwise the rows go in, the change log gets seq N with the attempt token, and after the transaction the seq is pushed to every connected applier.

Write order, as #759 and #294: PUT the packs first (outside any transaction; a repeated PUT of a digest-named object is harmless), then one DO request. Nothing ever points to bytes that are not stored. PUTs start as each pack seals, so a Commit takes about the longer of construction and upload, not their sum.

### Concurrency

```text
 time          ───────────────────────────────────────────────────────────────────────────────►

 DO head       H0 ──────────────────────────────── H1 ─────────────────────────────────── H2
                                                   ▲                                      ▲
                                                   │ 1. publish(expect H0): ok, seq 101   │
 machine A     base H0: capture, Save, PUT packs ──┘                                      │
                                                                                          │
 machine B     base H0: capture, Save, PUT packs ───── 2. publish(expect H0)              │
                                                         │ answer: moved, seq 101         │
                                                         ▼                                │
                                                       3. short lane lease from the DO    │
                                                       4. pull the log gap H0..H1         │
                                                          into the replica                │
                                                       5. merge onto H1                   │
                                                       6. publish(expect H1, lease) ──────┘
                                                          ok, seq 102; the lease ends

 machine C     mounts and reads from its own replica and pools the whole time;
               never takes the lane, never waits on A or B

 2.-6. is the documented race path: the refused publish wrote nothing, and
 6. publishes new work merged onto H1. It is not a retry and resends nothing.
```

A and B both start from H0; A publishes first. B's publish is refused as `moved`, so B takes a short lane lease, brings its replica up to H1, merges and publishes on H1, while C keeps reading from its own replica and never waits.

| Level | Who contends | Rule |
| --- | --- | --- |
| Inside a daemon | Workspaces of any project | Shared object cache and fetch queue; one fetch per (pack, range); fair across Workspaces; each Workspace's overlay lock held only for short jobs, never across Store I/O. |
| Across daemons on a machine | Sandboxes on one Store | Replica: one writer (the applier, chosen by `flock`; the kernel frees it if the holder dies), readers on WAL snapshots never block. Pool files: digest-named, written by temp file and rename or by `pwrite` of identical bytes; a lost bitmap bit only costs a refetch; no locks. Only the applier evicts; unlinking an open file is safe. |
| Across machines | Commits | Saves and PUTs in parallel. The DO's single thread orders publications; the lane is held for milliseconds of DO time, never across a WAN round trip. quarry averages 0.094 Commits/s [measured] against 1,000 requests/s [list]. |
| Head moved | two Commits on one Branch | The DO answers `moved` with the current seq. The daemon takes a short lane lease, pulls the gap into its replica, merges, and publishes with the lease. This is the documented race path, as 2.0's one-message Commit falls back on a race, not a retry. One Workspace per Branch makes it rare. |
| Mount and Commit | read-your-writes | Commit returns its seq; mount `after_seq` waits for the replica. On the committing machine the applier learns the seq from the daemon directly. |
| GC and readers | deletes and mounts | Machine leases name mounted heads; deletes wait for leases and a grace period. |

### Lost replies

```text
   ┌──────────────────┐                                     ┌───────┐
   │ machine B daemon │                                     │   DO  │
   └─────────┬────────┘                                     └───┬───┘
             │                                                  │
             │ Commit k: publish(expect H1, attempt token X)    │
             ├─────────────────────────────────────────────────►│ transactionSync:
             │                                                  │ may have committed
             │                                                  │ seq N, or not;
             │◄─ ─ ─ ─ ─ ─ ─ ─ ─ reply lost  ─ ─ ─ ─ ─ ─ ─ ─ ─ ─┤ machine B cannot
             │                                                  │ tell which
             │                                                  │
             │ Commit k answers Uncertain:                      │
             │ the Workspace keeps custody of                   │
             │ the captured generation G;                       │
             │ nothing is resent                                │
             │                                                  │
             │ next Commit on the Workspace:                    │
             │ 1. settle first, once: is X in the change log?   │
             ├─────────────────────────────────────────────────►│ reads its log and closes X:
             │   answer: seq N, or absent                       │ a late copy of the lost
             │◄─────────────────────────────────────────────────┤ publish is then refused
             │   │                                              │
             │   ├─ X at seq N ──► installed: install the base  │
             │   │                 at seq N; G is in history    │
             │   │                                              │
             │   └─ X absent ────► folded back: G's rows return │
             │                     to the live frontier and go  │
             │                     into this Commit             │
             │                                                  │
             │ 2. then the ordinary Commit                      │
```

A lost publish reply leaves the Commit Uncertain and the Workspace in custody of what it captured. The next Commit settles it once by asking the DO about the attempt token, then installs it or folds it back; the lost request is never sent again. Answering the settle query closes X in the DO, so a copy of the lost request that arrives late is refused rather than published after the fold-back.

The DO keeps the attempt tokens it has answered a settle query about (a small `closed_attempt` table beside the change log, pruned after the grace period). A publish carrying a closed token is refused before the head check, so the lost request cannot land after the Workspace folded its capture back.

### Replication to every machine

```text
 Machine A (committed seq N)
 ┌─ committing daemon ──┐                                   ┌───────── DO, one per Store ─────────┐
 │ 1. Commit answers    │         ┌─── applier of A ────┐   │ 1. the publish commits; the change  │
 │    seq N to its      │ seq N   │ pulls and applies   │   │    log appends seq N: rows +        │
 │    caller            ├────────►│ up to seq N at once,│   │    attempt token                    │
 │                      │         │ as on B below       │   │ one hibernated WebSocket per        │
 └──────────────────────┘         └─────────────────────┘   │ machine's applier                   │
   A's other Workspaces see seq N                           └──┬────▲─────────────────────────────┘
   without waiting for the push                 2. push seq N  │    │ 3. pull rows
                                                  (WebSocket)  │    │ of seqs it lacks
                                                               │    │
 Machine B (and every machine on this Store)                   │    │
 ┌─────────────────────────────────────────────────────────────┼────┼─────┐
 │  ┌────────────── applier (one per machine and Store) ───────▼────┴──┐  │
 │  │ 3. pull the rows of every seq it lacks                           │  │
 │  │ 4. apply them to the replica in seq order (one writer)           │  │
 │  │ 5. raise applied_seq                                             │  │ GET ┌────── R2 ───────┐
 │  │ 6. subscribed projects: fetch the new hot-lane packs             ├──┼────►│ packs/<digest>  │
 │  └──┬───────────────────────────────────┬───────────────────────────┘  │     └─────────────────┘
 │     │ 4. rows                           │ 6. new packs                 │
 │     │                                   │                              │
 │  ┌──▼── catalog replica ──────┐      ┌──▼──── hot pool ───────┐        │
 │  │ SQLite, WAL readers        │      │ Ordinary + WholeFile   │        │
 │  │ applied_seq = N            │      │ packs, per project     │        │
 │  └──┬─────────────────────────┘      └────────────────────────┘        │
 │     │ 7. applied_seq >= after_seq                                      │
 │     │                                                                  │
 │  ┌──▼───── daemons (one per Sandbox) ─────────┐                        │
 │  │ mounts waiting with after_seq wake         │                        │
 │  │ new mounts bind the new head locally       │                        │
 │  └────────────────────────────────────────────┘                        │
 └────────────────────────────────────────────────────────────────────────┘
```

Each new seq reaches every machine as a WebSocket push to its applier, which pulls the missing rows, applies them in seq order and raises `applied_seq`, then fetches new hot-lane packs for subscribed projects; mounts waiting with `after_seq` wake. The committing machine also hands its own seq to its applier, so its other Workspaces need not wait for the push.

The DO pushes each publication's rows over a hibernated WebSocket: outgoing messages are free and a hibernated DO bills no duration [list]. The machine lease heartbeat goes back over the same socket, where incoming messages are billed at 20:1 [list]. An applier that missed seqs (a reconnect, a restart) asks the DO for the gap in one request. A new machine starts from the newest `snapshots/<seq>` in R2 and applies the log tail.

### Cache

```text
                                                                                      scope
        ┌────────────────────── FUSE request from a command ───────────────────────┐
        │ lookup, getattr, readdir, read on a Workspace mount                      │  any process
        │ metadata and offset to chunk mapping never leave the machine             │  with the mount
        └─────┬─────────────────────────────────────────────────────────────▲──────┘
              │ request                                                     │ answer
              │                                                             │
        ┌─────▼──────────────────── daemon object cache ────────────────────┴──────┐
        │ 64 MiB, keyed by object id: decoded objects of every Workspace,          │  one daemon
        │ Branch and project the daemon serves; probation share 1/4,               │  (one per Store
        │ ghost list of recently evicted ids                                       │  per Sandbox)
        └─────┬─────────────────────────────────────────────────────────────▲──────┘
              │ miss                                                        │ hit
              │                                                             │
        ┌─────▼────────────────── per-operation pack cache ─────────────────┴──────┐
        │ 2 MiB: pack groups this one read already loaded                          │  one read
        └─▲─────────────────────────┬───────────────────────────────────────▲──────┘
          │                         │ miss: locate_chains in the            │
          │                         │ catalog replica (local SQLite):       │
          │                         │ pack, range, ancestor list            │
          │                         │                                       │
          │   ┌─────────────────────┴───────────────────┐                   │
          │   │ Ordinary, WholeFile                     │ Chunk             │
        ┌─┴───▼────── hot pool ─────────────┐  ┌────────▼── chunk pool ─────┴──────┐
        │ whole Ordinary + WholeFile packs  │  │ Chunk packs, one sparse file per  │  one machine,
        │ per subscribed project, fetched   │  │ pack: group bitmap + CRC32C,      │  one Store,
        │ at first mount, then by change-   │  │ holes for groups never read;      │  every daemon
        │ log pushes; kept 24 h after the   │  │ probation then protected;         │  (local disk)
        │ last unmount; LRU by project;     │  │ per-project floors; a CRC         │
        │ checked against SHA-256 names     │  │ mismatch counts as a miss         │
        └─▲───┬─────────────────────────────┘  └────────┬───────────────────▲──────┘
          │   │ miss: GET the pack                      │ miss: ranged GET, │ pwrite groups,
          │   │                                         │ adjacent groups   │ set bits
          │   │                                         │ merged            │
          │   │                                         │                   │
        ┌─┴───▼───────────────────────── R2 bucket ─────▼───────────────────┴──────┐
        │ packs/<digest>, every lane, write-once, one bucket per Store             │  global
        │ reached by each daemon's fetch queue: one fetch per (pack, range),       │
        │ demand reads first; 64-256 ranged GETs in flight                         │
        └──────────────────────────────────────────────────────────────────────────┘
        ▼ a miss goes one tier down.  ▲ bytes come back up: each object is decoded and
          hashed against its id, and fills the tiers above on the way.
```

A FUSE read falls through four tiers, from the 64 MiB object cache of one daemon, to a 2 MiB cache for one read, to the per-machine, per-Store hot pool or chunk pool on disk, to R2; the replica's locate_chains, which names the pack and range, is local. A hit at any tier answers upward; a miss goes one tier down, and the fetched bytes are hashed against their ids and fill the tiers above.

**Hot pool.** Per project. A project's first mount on a machine subscribes it: the applier fetches the Ordinary and WholeFile packs its current heads reach, chain bases included, in the background (115 MB for quarry's head [measured]). Each later publication of that project brings its new hot packs (p50 a few per Commit). Mounting an old Commit fetches what is missing on demand. After the last unmount the project stays subscribed for a linger period; under pressure the least recently used project is unsubscribed and its packs join the eviction order, unless another subscribed project still reaches them.

**Chunk pool.** One per Store per machine, shared by every project.

```text
       CRC32C mismatch on read: a cache miss (daemon); fetched again from R2
    ┌──────────────────────────────────────────────────────┬────────────────────────────────────┐
    │                                                      │                                    │
    │                   first fetch                        │   second hit:                      │
    │                   daemon: miss,                      │   daemon renames                   │
 ┌──▼── absent ──────┐                  ┌───── probation ──┴──┐              ┌───── protected ──┴──┐
 │ no file, no ghost ├─────────────────►│ chunk/probation/    ├─────────────►│ chunk/protected/    │
 │ (not cached)      │  ranged GET,     │ ≤ 1/4 of the budget │              │ hit: touch time set │
 └─────────▲─────────┘  pwrite groups   └──┬──────────────────┘              └────────┬───────▲────┘
           │                               │                                          │       │
           │                               │ applier: evict,                          │       │
           │                               │ probation first                          │       │
           │                               │                                          │       │
           │                               │                                          │       │
           │ ghost list forgets            │                      applier: evict at   │       │
           │ it (applier)               ┌──▼─── evicted ──────┐   90 %, down to 80 %  │       │
           │                            │ file deleted;       │◄──────────────────────┘       │
           └────────────────────────────┤ ghost list has it   ├───────────────────────────────┘
                                        └─────────────────────┘ ghost hit: the daemon fetches it
                                                                again; it lands in protected
```

How a Chunk pack moves through the pool, and who moves it. Daemons move packs on hits and misses; only the applier evicts. A CRC32C mismatch counts as a cache miss and sends the pack back to absent.

```text
 Chunk pool of one Store on one machine, budget 10 GB (example numbers)

              0     1     2     3     4     5     6     7     8     9     10 GB
              ├───────────────────────────────────────────────┼─────┼─────┤
                                                              │     │
                                               low 80 %: stop ┘     └ high 90 %: applier starts

 pool usage   ├──────────────────────────────────────────────────────┤ 9.2 GB: over 90 %
                                                              ◄──────┘ evict 1.2 GB

 project P  subscribed, above its floor
   floor      ├─────────────────┤
   usage      ├─────────────────────────────┤ 5.0 GB: 2.0 GB above floor

 project Q  subscribed, under its floor
   floor      ├───────────┤
   usage      ├───────┤ 1.4 GB: every pack Q touched stays,
                        even one that P or R touched too

 project R  unsubscribed (last unmount over 24 h ago)
   floor      ├─────┤ unsubscribed: goes first, whatever its floor
   usage      ├────────────────┤ 2.8 GB

 ┌──────────────────────── applier: victim order, from 90 % down to 80 % ─────────────────────────┐
 │ 1. packs of unsubscribed projects (R), least recently touched first                            │
 │ 2. then packs of projects above their floor (P), down to the floor                             │
 │ 3. then plain LRU over the rest                                                                │
 │ Inside each step probation goes before protected (probation is capped at 1/4 of the budget).   │
 │ A pack stays while any project in its slots is under its floor (Q's packs here); no hard pins. │
 │ Here no pack is shared (5.0 + 1.4 + 2.8 = 9.2 GB); step 1 frees 1.2 GB from R alone.           │
 └────────────────────────────────────────────────────────────────────────────────────────────────┘
```

An example eviction pass from 90 % down to 80 % of the budget. Unsubscribed projects lose packs first, then projects above their floor, then plain LRU. A pack stays while any project that touched it is under its floor.

**Fetch queue.** One per daemon.

```text
 Sandbox: one daemon for Store S    1. each Workspace's reads submit (pack digest, range, class)
   ┌────── ws1 ───────┐   ┌────── ws2 ───────┐   ┌────── ws3 ───────┐   ┌────── ws4 ───────┐
   │ read miss        │   │ sequential read  │   │ same pack as ws1 │   │ alive > N s      │
   └────────┬─────────┘   └────────┬─────────┘   └────────┬─────────┘   └────────┬─────────┘
            │                      │                      │                      │
            │                      │                      │                      │
 ┌──────────▼──────────────────────▼───── fetch queue ────▼──────────────────────▼────────────┐
 │ single-flight map, key (pack digest, range): one fetch, many waiters                       │
 │   (pack A, groups 2-3) ──► fetch 17    waiters: ws1, ws3                                   │
 │                                                                                            │
 │ class 1  demand reads         ws1, ws3                                                     │
 │ class 2  hot-pool sync        the daemon itself: subscription, change-log push             │
 │ class 3  read-ahead           ws2: window grows 128 KiB -> 8 MiB on sequential reads       │
 │ class 4  closure prefetch     ws4: only Workspaces alive > N s; cancelled at unmount       │
 │                                                                                            │
 │ dispatch: lowest class first; inside a class, round-robin across Workspaces                │
 └───┬────────────────────────────────────────────────────────────────────────────────────────┘
     │ 2. ranged GETs, adjacent groups merged;
     │    64-256 in flight, R2 connection pool
     │
     │
 ┌───▼──── R2 ────────┐            ┌── chunk pool / hot pool ───┐         ┌──── every waiter ────┐
 │ packs/<digest>     ├───────────►│ Chunk: pwrite groups,      ├────────►│ ws1 and ws3 decode   │
 │ (every lane)       │  3. bytes  │   set bits + CRC32C        │ 4. wake │ and hash each object │
 └────────────────────┘            │ Ordinary, WholeFile: whole │         │ against its id       │
                                   │   pack, SHA-256 checked    │         └──────────────────────┘
                                   └────────────────────────────┘
```

Inside one daemon, every Workspace's misses go through one fetch queue. Each (pack digest, range) is fetched once (single-flight) and handed to every waiter. Requests are served by class and round-robin across Workspaces within a class, with 64-256 ranged GETs in flight to R2.

**Prefetch.** Mount does not prefetch the head's closure (3.04 GB on quarry [measured]); that would be wasted on a Workspace that lives seconds. Read-ahead follows sequential reads within a file; closure prefetch starts only for a Workspace alive past N seconds or asked for by the caller, and is cancelled at unmount unless another Workspace on the same head wants it.

### Large files

A file of 128 KiB or more is a FileState over extent pages (Ordinary lane, in the hot pool) over CDC chunks (Chunk lane). A 10 GB file is about 610k chunks, 59k Chunk packs, 200k groups and 20–30 MB of extent pages [est].

| Case | Cost |
| --- | --- |
| `stat`, `ls`, finding an offset | local |
| Edit inside the file | only changed chunks and their extent path are new: a few PUTs, whatever the size |
| New or rewritten 10 GB file | ~59k PUTs, $0.27; 64 in flight × ~100 ms ≈ 92 s, bound by requests, not bandwidth [est] |
| One pass over a file larger than the chunk pool | churns only probation; other Workspaces' protected entries survive |

For large writes this proposes PUTs as packs seal (above), and, as an owner decision, **transfer objects** for Saves above a threshold: sealed packs concatenated into 16–64 MiB R2 objects, each pack row recording (object, offset). Ranged GETs work unchanged and PUTs fall about 64×. It is the third row of #294's layout table, declined there as a second remote format; large files are the case for it.

### GC

```text
 ┌───────────────────── 1. roots ─────────────────────┐        ┌─── machine leases, in the DO ────┐
 │ Branch heads                                       │        │ each lists the heads mounted on  │
 │ kept nodes                                         │        │ that machine; the applier renews │
 │ heads named by live machine leases                 │◄───────┤ it with every heartbeat          │
 └──┬─────────────────────────────────────────────────┘        └──────────────────────────────────┘
    │
 ┌──▼────────────────── 2. mark ──────────────────────┐
 │ today's algorithm over a catalog replica at        │
 │ seq S with the Ordinary packs: on a GC runner      │
 │ machine, or in steps on DO alarms reading R2       │
 │ through its binding (open decision)                │
 └──┬─────────────────────────────────────────────────┘
    │
 ┌──▼───────────── 3. dead pack list ─────────────────┐
 │ packs no root reaches at seq S                     │
 └──┬─────────────────────────────────────────────────┘
    │
 ┌──▼───────── 4. DO bumps the generation ────────────┐
 │ a publication read at an older generation is       │
 │ refused (StaleStore), so no Commit can reuse       │
 │ a dead pack it saw before the sweep                │
 └──┬─────────────────────────────────────────────────┘
    │
 ┌──▼── 5. wait out the grace, then check leases ─────┐
 │ grace >= 24 h, much longer than the heartbeat      │
 │ no live machine lease names a head that            │
 │ reaches a dead pack                                │
 └──┬─────────────────────────────────────────────────┘
    │                                                          ┌───────── machine pools ──────────┐
 ┌──▼───────────── 6. delete from R2 ─────────────────┐        │ a hot or chunk pool may still    │
 │ DeleteObject packs/<digest> (free)                 │        │ hold a deleted pack: harmless,   │
 └────────────────────────────────────────────────────┘        │ nothing live refers to it; it    │
                                                               │ goes at its next eviction        │
                                                               └──────────────────────────────────┘
```

Roots include the heads that live machine leases name, so a mounted head is never collected. The generation bump refuses publications based on an older view, and deletes from R2 wait out a grace much longer than the heartbeat; packs left in machine pools are harmless until evicted.

Roots are Branch heads, kept nodes and the heads named in live machine leases. The mark is today's algorithm; it needs the Ordinary packs, which a replica machine with a full hot pool has locally. Where it runs is an owner decision: on a machine (a Store call in the caller, the DO fencing the result) or in the DO in alarm steps reading R2 through its binding (30 s of CPU per step by default [list]). The sweep bumps the generation, so a publication prepared before it is refused, as PostgreSQL's generation fence refuses one today. R2 deletes (free [list]) wait for the grace period (≥ 24 h [proposed], far longer than the heartbeat) and for no lease naming the packs.

## Cost model

### Prices and limits (Cloudflare docs, read 2026-12-12)

| Item | Included | Then |
| --- | --- | --- |
| Workers Paid | — | $5/month minimum |
| Worker requests | 10M/month | $0.30/M |
| DO requests (HTTP, RPC session, alarm; WebSocket incoming at 20:1, outgoing free) | 1M/month | $0.15/M |
| DO duration (128 MB per DO; none while hibernated) | 400k GB-s/month | $12.50/M GB-s |
| DO rows read | 25B/month | $0.001/M |
| DO rows written (deletes and `setAlarm` count) | 50M/month | $1.00/M |
| DO storage | 5 GB-month | $0.20/GB-month |
| R2 Standard storage | 10 GB-month | $0.0185/GB-month (new accounts from 2027-01-01; $0.015 for existing ones until 2027-03-15) |
| R2 Class A (PUT, list, multipart) | 1M/month | $4.50/M |
| R2 Class B (GET, HEAD) | 10M/month | $0.36/M |
| R2 egress, DeleteObject | — | free |

Limits: 10 GB per DO; one thread, soft limit 1,000 requests/s; 30 s CPU per request (5 min configurable); 100 bound parameters and 100 KB per SQL statement; 8 MB per row. The Free plan allows 100k DO rows written per day and 1 GB per DO, so it cannot hold a quarry-sized run: Workers Paid is required.

### Workload (quarry-v2, measured)

4,514 Commits in 13 h 22 m (0.094/s); 1,693,320 objects; 38,680 packs (Chunk 26,873, WholeFile 5,954, Ordinary 5,850); 4.75 GB of packs; packs per Commit p50 4, p90 35, p99 182; head closure 249k objects, 15,545 Chunk packs, 3.04 GB.

### Formulas

| Quantity | Formula |
| --- | --- |
| R2 Class A per Commit | new packs (transfer objects: new transfer objects) |
| DO rows written per Commit | new locators + new packs + value and hint blocks + ~6 history rows ≈ 400 average on quarry [est] |
| DO requests per Commit | 1 (moved head: 3, with the lease) |
| R2 Class B for a cold project on a machine | hot packs its heads reach + chunk ranges read |
| Commit wall | max(construction, ⌈packs ÷ in-flight⌉ × t_PUT) + t_DO |
| Cold chunk read | t_GET (one wave per reference level; extents are local) |
| Cold sequential read | min(link, in-flight × range ÷ t_GET) |
| Replica lag | push latency + apply time |

With t_DO = 10–150 ms, t_GET ≈ 70–80 ms p50 (third party, in-region), t_PUT ≈ 100 ms (unmeasured): a p50 Commit (4 packs, one PUT wave) adds about 110–250 ms to today's 283 ms [est].

### One quarry-sized project

| Item | Amount | Cost/month |
| --- | --- | ---: |
| R2 storage | 4.75 GB | $0 (free tier) |
| R2 PUTs | 38.7k | $0 (free tier) |
| R2 GETs, a new machine (hot packs + head closure) | 11.8k + 15.5k | $0 (free tier) |
| DO rows written | ~1.8M [est] | $0 (included) |
| DO storage | ~0.17 GB | $0 (included) |
| DO requests and duration | ~4.5k publishes, heartbeats over WebSocket | $0 (included) |
| Workers Paid | | $5 |
| **Total** | | **$5** |

### 50 projects at the DO's 10 GB limit, 10 machines, one quarry-sized run each per month [est]

| Item | Amount | Cost/month |
| --- | --- | ---: |
| R2 storage | 237 GB added | $4.20, accumulating until GC removes data |
| R2 PUTs | 1.93M | $4.20 |
| R2 GETs (every machine cold on every project: an upper bound) | 13.7M | $1.30 |
| **DO rows written** | **~90M** | **$40** |
| DO storage | 8.7 GB | $0.70 |
| DO and Worker requests | ~250k | $0 |
| Workers Paid | | $5 |
| **Total** | | **≈ $55** |

**The only line that grows fast is DO rows written**: one `object_location` row per object. Storing each pack's locator list as one row, and building the per-object index only in each replica, cuts rows to ~3.5M and the total to about $15. The cost of that: first-writer-wins moves from an insert-if-absent in the DO to an "earliest seq wins" rule in the replica, and the GC mark reads the lists. Owner decision, after measuring.

### Per operation (above the included amounts)

| Operation | Cost |
| --- | --- |
| p50 Commit (4 packs, ~400 rows) | $0.00042, 95 % of it rows written [est] |
| Warm mount, unmount, exec, warm read | $0 |
| A cold machine on a quarry-sized project | 27.3k GETs ≈ $0.01; 3.2 GB of free egress |
| Keeping 1 GB for a month | $0.0185 in R2, $0.20 in the DO |

### Machine resources

| Resource | Size |
| --- | --- |
| Replica | the whole Store's catalog: ~173 MB per quarry-sized project in the Store [measured] |
| Hot pool | ~191 MB per subscribed quarry-sized project (115 MB for its head) [measured] |
| Chunk pool | budget per Store per machine, ≥ 100 GB suggested (#759) [proposed] |
| Object cache | 64 MiB per daemon [code], so per Sandbox per Store |

## Owner decisions

| # | Decision | Recommendation |
| --- | --- | --- |
| 1 | Where the S3/SigV4 client lives (engine may not depend on control) | move it to engine beside `layerfs-persistence`'s PostgreSQL client |
| 2 | The DO's Worker as shipped server code on the publication path (`layerfs-server` retirement) | allow, publication, change log, leases and GC only; never reads |
| 3 | Language of the DO and Worker | Rust (`workers-rs`), reusing the SQLite statement text |
| 4 | Hedged GETs, and repeating an idempotent PUT, against the one-attempt rule | allow hedged GETs of digest-named packs; keep PUTs one attempt |
| 5 | Mount freshness: replica head with `after_seq`, or a DO round trip per mount | replica with `after_seq` |
| 6 | Mount registration in the machine lease heartbeat instead of per mount | yes, with grace ≫ heartbeat |
| 7 | Lane lease for a moved head | yes |
| 8 | A pool checksum mismatch counts as a cache miss | yes |
| 9 | Where the GC mark runs | a replica machine, the DO fencing the sweep |
| 10 | Transfer objects for large Saves | measure first; adopt if large Saves miss their bound |
| 11 | Per-pack locator rows in the DO | measure first; adopt if rows written dominate |
| 12 | Defaults: linger 24 h, chunk pool budget, per-project floors | as proposed, revisited after the benchmark |

## Local development and testing

Checked against Cloudflare's docs on 2026-12-12. Everything in the first table runs offline, with no Cloudflare account and no charges.

| Piece | Tool | What it gives |
| --- | --- | --- |
| Worker and DO | `npx wrangler dev` (Miniflare, running the real `workerd` runtime) | SQLite DOs (`ctx.storage.sql`), alarms and hibernatable WebSockets. DOs always run locally: `remote: true` does not apply to them. State lives in `.wrangler/state` (`--persist-to` moves it). The Worker answers at `http://localhost:8787`. |
| R2 binding | Miniflare's local bucket | Starts empty, separate from real buckets, no billing. Seed with `npx wrangler r2 object put <bucket>/<key> --file=<path> --local`. |
| R2 through the S3 API (the daemon's path) | Opt in with `local_dev.experimental_s3_credentials` (`accessKeyId`, `secretAccessKey`) on the bucket binding | Endpoint `http://localhost:8787/cdn-cgi/local/r2/s3`, SigV4 (header or presigned), region `auto`, path-style addressing. The keys are any strings you choose; they are not R2 tokens. Needs Wrangler ≥ 4.115.0 and is **experimental**. Supports List, Head, Get, Put, Copy, Delete(Objects) and multipart; `STANDARD` class only; SSE-C refused. |
| DO unit tests | `@cloudflare/vitest-plugin` with Vitest ^4.1 (it replaces `@cloudflare/vitest-pool-workers`) | `cloudflareTest({ wrangler: { configPath } })` in `vitest.config.ts`. `cloudflare:test` helpers: `runInDurableObject`, `runDurableObjectAlarm`, `evictDurableObject` (sockets `hibernate` or `close`), `evictAllDurableObjects`, `listDurableObjectIds`. Storage is isolated per test file; `remoteBindings: false` keeps it offline. |
| Second S3 backend | MinIO in Docker | As today: [`docs/install/backups-minio-r2.md`](https://github.com/Ephemeral-AI-Lab/layerfs/blob/main/docs/install/backups-minio-r2.md). |

**What each design path is tested with, locally:**

| Path | How |
| --- | --- |
| Publish, head check-and-swap, `moved` | Two daemons against one `wrangler dev` DO |
| Lost reply, settle, closed attempt token | `evictDurableObject(stub, { webSockets: "close" })` during a publish, or a proxy that drops the reply |
| WebSocket reconnect and change-log gap pull | `evictDurableObject` with sockets `close`; then `hibernate` to check push after hibernation |
| GC mark steps on alarms | `runDurableObjectAlarm` |
| Latency | toxiproxy or `tc netem` between the daemon and `localhost:8787`, or a delay in the Worker: 10–150 ms for the DO, about 70 ms for R2. One sample per case. |

**Check before relying on it** (the docs read do not say):
- whether the local S3 endpoint honours `Range` on `GetObject` (the local public endpoint does);
- whether it honours conditional PUT;
- `transactionSync` under `wrangler dev` (expected, since it is the same `workerd`, but not shown in the testing pages).

**Sandbox machines and `localhost`.** The local R2 endpoints refuse a request whose `Host` or `Origin` is not `localhost`, `127.0.0.1` or `[::1]` (403). The docs state this for the public endpoint and CORS; the S3 endpoint is unverified. A daemon in a `docker` or `lima` machine reaches the host under another name, such as `host.docker.internal`, and may be refused. Either test the daemon on `native`, or forward a port inside the machine so it still calls its own `localhost:8787`, or use Docker host networking on Linux. Unverified.

**Only real Cloudflare can check:**
- latency and p99 from each machine kind;
- DO restarts on deploy, and real eviction;
- alarm recovery;
- R2 under 64–256 parallel GETs, and its request-rate limits.

A small validation account fits Workers Free: 100k DO requests and 100k rows written a day, 5 GB in all, 1 GB per DO. A quarry-sized run writes about 1.8M rows in 13 hours, so it needs Workers Paid ($5/month). R2's free tier is 10 GB, 1M Class A and 10M Class B a month. A validation account should cost $0–5/month.

## Phases

1. **Local development.** `wrangler dev` with the DO and the opt-in local R2 S3 endpoint, DO tests with `@cloudflare/vitest-plugin`, latency injection (10–150 ms DO, ~70 ms R2), and the checks listed under [Local development and testing](#local-development-and-testing). No LayerFS change.
2. **Owner decisions** above.
3. **DO and Worker.** Schema from the SQLite text; publish in one `transactionSync`; change log; leases; generation.
4. **Backend.** `PackPersistence` and `HistoryCatalog` mapping; replica and applier; PUT-as-sealed and the final publish; settle by attempt token.
5. **Caches.** Hot pool, chunk pool, fetch queue, read-ahead, prefetch rules.
6. **Mount and GC.** `after_seq`, mount registry and machine lease, the mark and the sweep.
7. **Support table** and `store.attach` from `native`, `docker`, `lima`, `apple_container`; `unkernel` follows #295.
8. **Benchmark** against the pass criteria with real Cloudflare latency; adopt only if they pass.

Pass criteria (from #294 and #759):
- lookup, getattr, readdir: no regression (±10 %) on a warm project.
- Small-file read p50 ≤ 7 ms, p95 ≤ 35 ms.
- Chunk read, cache hit: ≤ 2.0; miss: p50 ≤ one GET + 10 ms, p99 ≤ 500 ms, whatever the chain depth.
- Commit p50 ≤ 340 ms plus the measured DO and R2 time; p90 ≤ 5 s.
- Warm mount: no network call. Remount: R2 bytes ≤ packs added since the last mount.
- Steady-state chunk pool hit rate ≥ 95 % of chunk bytes read.
- 50 short Workspaces across 5 projects on one daemon: no Workspace's warm reads slower than alone by more than 10 %.
- Per-call cost constant in history length (#758 scaling rules).

## Risks and measurement gaps

- R2 PUT and GET latency, and DO round trips, from each machine kind outside Cloudflare.
- DO restarts on deploy and eviction (each a possible `Uncertain`), alarm recovery, WebSocket reconnects.
- R2 request rates per bucket under 64–256 parallel GETs per daemon.
- Replica bootstrap time for a Store near the 10 GB limit (an 8.7 GB snapshot).
- Applier failover between daemons; file counts of the chunk pool (~39k files per quarry-sized project) on APFS and ext4.
- The share of packs reached by more than one project in a real multi-project Store, which decides how much the shared chunk pool saves.

## Sources

- LayerFS 2.0.0 architecture: [Store](https://github.com/Ephemeral-AI-Lab/layerfs/blob/1a8d46c24d/docs/architecture/engine/store/README.md), [Physical storage](https://github.com/Ephemeral-AI-Lab/layerfs/blob/1a8d46c24d/docs/architecture/core/physical-storage/README.md), [PostgreSQL](https://github.com/Ephemeral-AI-Lab/layerfs/blob/1a8d46c24d/docs/architecture/engine/store/postgresql.md), [A Workspace session](https://github.com/Ephemeral-AI-Lab/layerfs/blob/1a8d46c24d/docs/architecture/flows/workspace.md), [A Commit](https://github.com/Ephemeral-AI-Lab/layerfs/blob/1a8d46c24d/docs/architecture/flows/commit.md), [Sandboxes](https://github.com/Ephemeral-AI-Lab/layerfs/blob/1a8d46c24d/docs/architecture/control/sandboxes/README.md), [Workspace](https://github.com/Ephemeral-AI-Lab/layerfs/blob/1a8d46c24d/docs/architecture/engine/workspace/README.md).
- quarry-v2 measurements: [layerfs#758](https://github.com/Ephemeral-AI-Lab/layerfs/issues/758), [layerfs#759](https://github.com/Ephemeral-AI-Lab/layerfs/issues/759).
- Cloudflare (read 2026-12-12): [DO pricing](https://developers.cloudflare.com/durable-objects/platform/pricing/), [DO limits](https://developers.cloudflare.com/durable-objects/platform/limits/), [R2 pricing](https://developers.cloudflare.com/r2/pricing/), [Workers pricing](https://developers.cloudflare.com/workers/platform/pricing/).
- R2 latency: third-party estimates cited in #294, not ours.
