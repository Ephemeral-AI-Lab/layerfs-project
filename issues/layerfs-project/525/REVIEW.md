# Review of the storage backend interfaces

> **Status:** Review comments; open questions, not decisions. Copied from three
> comments by [Mola-maker](https://github.com/Mola-maker) on
> [layerfs-project#525](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/525), posted 2026-12-30. Answers belong on
> the issue.

The text is unchanged, in its original Chinese. Only the code fence around the
diagram was added. The issue body links the first comment as its "Original
proposal"; the current spec is in [PROPOSAL.md](PROPOSAL.md).

In the text, `#294`, `#509` and `#525` are issues of layerfs-project:
[#294](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/294), [#509](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/509), [#525](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/525). The others are in layerfs:
[#1620](https://github.com/Ephemeral-AI-Lab/layerfs/pull/1620), [#1671](https://github.com/Ephemeral-AI-Lab/layerfs/issues/1671), [#1693](https://github.com/Ephemeral-AI-Lab/layerfs/pull/1693),
[#1846](https://github.com/Ephemeral-AI-Lab/layerfs/pull/1846), [#1847](https://github.com/Ephemeral-AI-Lab/layerfs/pull/1847).

## Interface comparison

[Comment](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/525#issuecomment-8216029245)

@Xuanwo @yifanxuaaa 结合最近我们在 #525 (PR #1847)、#509 (PR #1846) 以及你们在 #1620、#1693、#294、#1671 上的推进，我把当前存储后端和对象存储层的接口逐行对了一遍。

整体大方向高度一致：**“强事务目录（SQLite / PG / DO）+ 统一 OpenDAL 不可变字节层”** 是正确的长期分工（不把 SQLite/PG 强行塞进 OpenDAL，同时用 OpenDAL 一次性终结 S3/R2/GCS/Azblob 的协议重复维护）。

但在具体接口上，现在 `#525`、`#1620`、`#1693` 三边已经出现了几处轻微错位；趁三份 PR 还没合入，建议对齐下面 5 点，避免合入后再返工：

### 1. 统一 `ExternalPackStore` 契约，避免 `core/` 和 `engine/` 出现两套同名 trait
- 目前 `PR #1847 (#525)` 在 `core/crates/layerfs-storage/src/port/backend/external.rs` 定义了公开的 `ExternalPackStore`；
- 同时 `PR #1693` 在 `engine/crates/layerfs-persistence/src/backend/postgresql/blobs.rs` 里也定义了一个 `pub(crate) trait ExternalPackStore`。
- **建议合并为一套 `core` 契约**，并且取两边各自的长处：
  1. **采纳 `#1620/#1693` 的优势**：
     - 给 `read_range` 加上 `expected_total_len: usize`（对应 `ImmutableStore::range(..., info.length)`），保留 `#1620` 里 `valid_range` 对 HTTP `206` + `Content-Range` 总长的传输层强校验；
     - 在写入接口或调用上下文上考虑透传 `deadline: Instant`，统一单次尝试的绝对超时控制；
     - 在确定性内容寻址场景下（如 `#1620/#294` 的 `packs/<sha256>` 或 `#1693` 的 `store_instance_id` 派生规则），支持省掉 `CatalogBackend` 每次读都额外发一次 `locate_packs` 的往返。
  2. **采纳 `#525` 的安全/边界约束（建议补进 `#1620/#1693`）**：
     - **有界整包读（防止恶意/损坏对象 OOM）**：`#1620` 的 `ImmutableStore::get` 以及 `ConditionNotMatch`（HTTP 412）回读比对目前直接 `self.op.read(key).await?.to_vec()`，`#1693` 的 `blobs/opendal.rs` 里 `get(key, None, length)` 也忽略了 `length`。建议在 `ImmutableStore::get` 强制传入 `expected_len` 并在缓冲超长时立即拒绝 `Integrity`/`Malformed`；
     - **保留 `Uncertain` 错误分类**：`#1693` 的 `blobs/opendal.rs` 目前把 `Missing / Invalid / Integrity` 之外的所有 `ObjectStoreError`（包括超时、5xx、连接中断）统一映射成了 `PersistenceError::BackendUnavailable`。写入丢失回执时应保留 `PersistenceError::Uncertain`，符合 LayerFS 一贯的 one-attempt 不确定性语义；
     - **读写与删除分权**：`#1693` 的 `ExternalPackStore` 把 `delete` 挂在了读写同一个 trait 上；建议像 `#525` 那样将写入/读取路径与 GC 删除路径拆成两个 trait（读写端口不暴露 `delete/list`，仅由 `gc_blob_retirement_*` 持有删除能力）；
     - **跨 Store 绑定**：`#1693` 的 `store_policy` 已有 `blob_namespace + store_instance_id + clone_guard`，正好直接映射到 `#525` 的 `ExternalStoreId`，建议两端直接复用这一层绑定，杜绝跨桶证明误注册。

### 2. 防止后端矩阵和双 SQL 维护成本继续膨胀
现在 `layerfs-persistence` 并行维护 SQLite（32 表）+ Inline PG（30 表），再叠加 Hybrid PG（`hybrid.sql` 新增 3 张表）和未来 Cloudflare DO，每次改 schema 或加优化都要多处打补丁（比如 `#509` 刚给 SQLite/PG 补完 compaction 全表守卫，而且 `#1693` 的 `hybrid.sql` 新表合入后也需要纳入同一套守卫规则）。
- **建议明确收敛路线**：
  - 本地单机：保持 **SQLite Inline** 直连（零 OpenDAL/Tokio 依赖，保留 guest worker 轻量化）；
  - 云端后端：聚焦 **Hybrid PG（PG 目录 + OpenDAL Payload）** 与 **Cloudflare（DO 目录 + OpenDAL/R2）**，原则上不再给 Inline PG 的大 BLOB 路径叠加新特性。

### 3. 下一阶段值得排期的两项架构瘦身（不阻塞当前 PR）
1. **收束过胖的 `PackPersistence` / `PackCatalog` 端口**：当前端口已有 25+ 个方法（大量为 SQLite/PG 往返特化的 `locate_chains_with_*` / `read_groups*` 变体），新后端实现成本高，后续建议收拢为少量带 `FetchPlan / Options` 的原语。
2. **解耦全局单写者锁（云端多项目并发）**：当前所有项目共用 Store 级 `store_lane` 串行写，后续云端多租户/多项目场景需要考虑下沉到 Project/Branch 粒度（以及外部 pack 并发批量上传/读取）。

---

### 需要和两位拍板的 4 个具体问题
1. **合入顺序**：是先合 `#1620`（共享 OpenDAL 层 + Backup）和 `#525`（Core 后端契约），再让 `#1693`（Hybrid PG）直接实现 Core 的 `ExternalPackStore`；还是 `#1693` 先按现状合入，后续再统一？
2. **`read_range` 签名**：是否在 `PR #1847 (#525)` 里现在就把 `read_range` 补上 `expected_total_len: usize`（以及是否加 `deadline`），一步对齐 `#1620/#1693`？
3. **`ImmutableStore` 的两个边界**：`#1620` 是否同意给 `get` / 412 回读加上 `expected_len` 内存上限，以及在 `#1693` 区分 `Uncertain` vs `BackendUnavailable`？
4. **Schema 守卫联动**：`PR #1846 (#509)` 改成了扫描 `sql/postgresql/schema/*.sql` 全目录，合入 `#1693` 时 `hybrid.sql` 新增的 3 张表会自动受该守卫约束——需确认 `hybrid.sql` 的表在 PG compaction 里的处理策略直接登记进守卫表。

## Picture

[Comment](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/525#issuecomment-8216036741)

<img width="931" height="475" alt="image" src="https://github.com/user-attachments/assets/7bed0edc-5f95-4b03-be5e-e118fd72eb2d" />

## Architecture: today and next

[Comment](https://github.com/Ephemeral-AI-Lab/layerfs-project/issues/525#issuecomment-8216048760)

```text
================================================================================
                        LayerFS 统一存储后端架构（现状 + 演进）
================================================================================

  [上层业务]  Save / Reader / Store-Service (Commit · Merge · Init) / Daemon
                  |                       |                       |
                  v                       v                       v
  [Core 端口] PackPersistence       HistoryCatalog         MergeScratch / Spill
             (不可变 pack 读写)     (Head/Branch/Lineage   (本地临时盘私有 SQLite)
                  |                  + 期望 Head/Epoch/
                  |                    Generation Fence)
        +---------+---------------------------+
        |                                     |
        | (A) 本地直连内联路径                  | (B) 目录 + 外部不可变对象路径 (#525)
        |     (零外部依赖 / 零孤儿字节)          |     CatalogBackend<C, E>
        v                                     |     - 先全量校验 + 预派生全部 Key
  StorageProvider / PostgresStorage           |     - 条件写 + 有界回读确认 (ExternalStoreId)
  (当前 main 生产直连，不经对象存储)             |     - 原子注册目录 / 读前容量预检
        |                                     +-------------------+-------------------+
        |                                     |                   |                   |
        v                                     v                   v                   v
  +------------------+              +------------------+  +------------------+  +--------------------+
  | SQLite 单文件     |              | PostgreSQL 目录   |  | Cloudflare DO    |  | ExternalPackStore  |
  | (32 表, WAL)     |              | (PG Schema 30+表)|  | (SQLite-backed   |  | (不可变字节读写契约) |
  | - 历史 + 目录     |              | - 历史 + 目录     |  |  单写者目录/头/   |  | - create_if_absent |
  | - 全部 Pack BLOB |              | - Metadata Pack  |  |  租约/GC状态)     |  | - 有界 read_pack   |
  | - flock 单写者    |              | - store_lane 锁  |  |                  |  | - 校验 read_range  |
  +------------------+              +------------------+  +------------------+  +--------------------+
                                                                                          |
                                                                                          v
                                                                                +--------------------+
                                                                                | OpenDAL 0.60.0 层  |
                                                                                | (#1620 / #1693)    |
                                                                                | ImmutableStore     |
                                                                                | - 无重试/无重定向   |
                                                                                | - Content-Range强校 |
                                                                                +---------+----------+
                                                                                          |
                                                                          +---------------+---------------+
                                                                          v               v               v
                                                                     AWS S3 / MinIO  Cloudflare R2   GCS / Azblob
                                                                     (Hybrid Payload) (All Packs)    (Backup/Store)
```
