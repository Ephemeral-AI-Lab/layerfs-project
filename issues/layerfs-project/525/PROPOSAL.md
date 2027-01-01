# Unify storage backends behind one catalog and immutable pack contract

> **Status:** Proposal; not a released contract. Copied from the body of
> [layerfs-project#525](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/525) as it read on 2027-01-01. The issue
> is the current version, and its checklist is ticked there.

In the text, `#294`, `#500` and `#509` are issues of layerfs-project:
[#294](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/294), [#500](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/500), [#509](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/509). The comments that compare
the interfaces are in [REVIEW.md](REVIEW.md).

## Goal

Use one **Catalog Engine** contract for mutable state and one **Immutable Pack Store** contract for sealed bytes. Only a catalog transaction can publish a Branch head. **All S3 and R2 access goes through OpenDAL**, including R2 paired with Cloudflare Durable Objects (DO). SQLite stays local and inline only.

[Architecture spec](#storage-contract) · [Team spec and implementation plan (Feishu)](https://lcn6nyp2mlxi.feishu.cn/wiki/XWapwE6yqiAZytkCsCGccnEWnoh#doxcnCn6S6mpehMzhMdAgnOgAlc) · [63 diagrams and 4 file trees (Feishu)](https://lcn6nyp2mlxi.feishu.cn/wiki/XWapwE6yqiAZytkCsCGccnEWnoh#doxcnoC6APdD65h6wehTAXDsQxf) · [Original proposal](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/525#issuecomment-8216029245)

This task starts at [`PackPersistence`](https://github.com/Ephemeral-AI-Lab/layerfs/blob/855d032e32687af34024c8d107091c30fe8bffc2/core/crates/layerfs-storage/src/port/persistence.rs#L397-L435). The caller-side Save refactor belongs to #509 and #500. The two changes can land independently.

## Storage contract

The two inline configurations exist today. The three external configurations are proposals for new Stores. Each Store has one catalog authority and at most one external destination.

| Configuration | Catalog and Branch heads | Immutable metadata packs | File payload packs |
| --- | --- | --- | --- |
| SQLite local | SQLite | Inline | Inline |
| PostgreSQL inline | PostgreSQL | Inline | Inline |
| PostgreSQL + AWS S3 | PostgreSQL | Inline | OpenDAL → AWS S3 |
| PostgreSQL + R2 | PostgreSQL | Inline | OpenDAL → R2 |
| Cloudflare-native | Durable Object | OpenDAL → R2 | OpenDAL → R2 |

The catalog owns history, locators, dependency edges, generations and commit outcomes. An immutable metadata pack holds encoded objects such as directory trees. In the Cloudflare trial, one DO per Store holds the catalog and the Worker uses OpenDAL for all pack I/O. Verify the Worker build, capacity and contention before rollout. If OpenDAL cannot meet the contract on Workers, keep DO + R2 disabled. No direct R2 fallback.

```text
                     Save / Commit / Merge
                              |
                 Prepare -> Publish -> Settle
                              |
              +---------------+---------------+
              |               |               |
         Local SQLite     PostgreSQL      Durable Object
         BEGIN IMMEDIATE  COPY / pipeline Worker RPC
              |               |           local transaction
              |          +----+----+          |
           Inline     Inline    OpenDAL    OpenDAL
                                  |           |
                             AWS S3 or R2     R2
```

Share validation, dependency rules, read budgets and outcomes. Keep native transactions, scheduling and fast paths. Reuse existing interfaces before adding a new trait.

1. **Prepare** — deduplicate, encode, seal and validate the batch. Bind external keys to the Store, generation, destination and exact immutable bytes.
2. **Publish** — confirm external bodies outside the catalog transaction and publication lock. Use conditional creation and bounded byte comparison on an existing key. Recheck authority, epoch, generation and head. Register locations and dependencies atomically. Preserve the option to combine the final batch, history and conditional head update in one transaction.
3. **Settle** — compare actual duplicate winners and preserve unresolved reservations. A predecessor can commit before its duplicate check finishes. A late mismatch must block head publication even if later batches have registered. A losing writer may leave unreachable bytes, never a dangling reference.

Readers resolve locations through the catalog, verify the requested extent and reconstruct delta bases. A bucket listing never establishes reachability. Persist the complete checked record index with the first registration so later batches can reference the same pack without another upload. Mark follows the winning graph, including base-only dependencies, with zero external reads.

A lost PUT reply cannot authorize registration or create a pending head intent. A lost catalog commit reply stays unknown until the original attempt is resolved and late delivery is fenced. Never replay an ambiguous write or delete packs on the failure path. Keep external deletion, sweeping and repacking disabled until a separate retirement protocol protects live roots, readers, pending publications, backups and key reuse.

## Done when

- [ ] Both inline providers pass the same contract tests for atomic registration, duplicate IDs, missing dependencies, stale heads and interrupted publication. Reopen and verify the winning tree, lineage and referenced bytes.
- [ ] Reject SQLite with any external endpoint before credential lookup, network access or mutation. Preserve SQLite format 5, PostgreSQL schema 8, tree IDs and two-way reader compatibility.
- [ ] Exercise same-key races, mismatched bytes, a split pack, delayed duplicate failure, lost acknowledgements, interruption between upload and registration, and a second head move during merge. Prove no external I/O under publication locks or during mark.
- [ ] Verify the OpenDAL boundary for conditional creates, bounded reads, exact ranges, cancellation and recovery. Report PG + AWS S3, PG + R2 and DO + R2 separately. Identify untested targets explicitly.
- [ ] Compare database trips, CPU, peak RSS and latency on matched workloads. Preserve fused Commit support and inline transaction counts. No new inline connections, locks or background threads.
- [ ] Document the read path, failure handling and backend boundaries without introducing provider-specific logic into Save.

## Related work

Coordinate with Ephemeral-AI-Lab/layerfs#1671 (storage direction), Ephemeral-AI-Lab/layerfs#1847 (pack contract), Ephemeral-AI-Lab/layerfs#1620 (OpenDAL), Ephemeral-AI-Lab/layerfs#1693 (PG Hybrid) and #294 (Cloudflare). This issue defines and tests the shared contract. Production rollout, online GC, deployment-wide connection budgets and failover remain separate work.
