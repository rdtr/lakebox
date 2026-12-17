<!--
Copyright 2026 The lakebox Authors

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.
-->

# Phase 0: research and decision memo

Date: 2026-12-07. Latest DataFusion on crates.io: 56.0.0 (published 2026-11-24).

Each claim is marked **[V]** (verified today, with the source) or **[A]** (assumed, not checked).
Version data comes from the crates.io API (`/api/v1/crates/<name>/<version>/dependencies`),
repository state from GitHub at the commits named, DataFusion internals from `apache/datafusion`
at tag `56.0.0` and `main` at `a92665526`.

## 1. Summary

**Purpose.** The repository's first job is to produce upstream work, as the brief says: "this
repo should feed it, not replace it". The distribution is the testbed where gaps in
datafusion-ffi, statistics, join ordering and spilling show up with a reproducer and numbers,
and those become DataFusion PRs (section 10). End-user demand for the binary is secondary and
was not measured. Each phase below is judged by the upstream work it yields (section 14).

1. **Recommendation: a new repository, not a contribution to dft.** dft is alive but is moving
   away from bundling table formats. It is not "clearly better", so I did not stop here. A
   testbed also needs room for experimental builds against upstream branches and for
   benchmarks, which a shared end-user tool would not take.
2. **The brief's thesis needs one correction.** The lag is not mainly in the distribution's own
   code. It is in the integration crates. Thirteen days after DataFusion 56, one table format of
   six has a 56 release. With "no fork, no `[patch]`", an agent that bumps this repo quickly
   still waits for the slowest crate. Section 4 has the numbers and section 8 a way around it.
3. **Iceberg and Delta have not shared a DataFusion major on crates.io since 53.** A strict
   "crates.io releases only" rule gives a binary with both formats that is three majors old.
4. **datafusion-ffi does not work across majors, and upstream says so in writing since
   2026-12-03.** A provider built against N cannot be loaded into a host built against N+k.
   DML over FFI exists only from 56 (delete, update, truncate; not merge).
5. **Several facts in the brief are out of date.** They are listed in section 2.

## 2. Corrections to the brief

| Brief | Found | |
|---|---|---|
| dft has feature flags for Delta/Iceberg/Hudi | Iceberg and Hudi were removed in April 2025 (dft #313, #314, #316). Today: Delta and Vortex only. ClickHouse and MongoDB were removed on 2026-12-06 (#423), the TUI the same day (#421). | [V] `git log` of datafusion-dft at `8e95a51` |
| dft 0.2.x early 2025, 0.3.0 Feb 2026 | Correct. 0.3.0 (2026-02-16) depends on DataFusion ^51. `main` is on 55 as version 0.4.0, not published. | [V] crates.io, `Cargo.toml` |
| `iceberg-datafusion` lives in iceberg-rust | Moved to `apache/datafusion-iceberg` in September 2026 (iceberg-rust #3029, #3228). The last crates.io release, 0.11.0, is still from iceberg-rust and targets DataFusion ^54. The new repo's `main` is on 56 and has no release yet. | [V] https://github.com/apache/iceberg-rust/pull/3228, https://github.com/apache/datafusion-iceberg |
| "a DuckLake Rust implementation if one exists" | It exists: `datafusion-ducklake` (datafusion-contrib, maintained by Hotdata), with INSERT, DELETE, UPDATE and MERGE. | [V] https://github.com/datafusion-contrib/datafusion-ducklake `COMPATIBILITY.md` |
| DELETE/UPDATE hooks since DataFusion 52 | Correct: `TableProvider::delete_from` and `update` first appear at tag 52.0.0. `truncate` follows in 53, `merge_into` in 55 (#22988). | [V] `datafusion/catalog/src/table.rs` at each tag |
| "update_from hooks" | No method of that name exists in `TableProvider` at 56.0.0. | [V] `git grep update_from 56.0.0` returns nothing |
| #17718, #18249, #24768 | All three exist and are open: join order API discussion (alamb), join order enumeration epic (NGA-TRAN), spilling hash join epic (jayzhan211, 42 comments). | [V] GitHub API |
| claude-code-action has a `--max-turns` cap | Yes, but only through `claude_args`. The `max_turns` input is deprecated. | [V] `action.yml`, `docs/usage.md` |

## 3. datafusion-dft

Source: https://github.com/datafusion-contrib/datafusion-dft at `8e95a51` (2026-12-06). All [V].

- **What it is now:** CLI, inline REPL, FlightSQL server and HTTP server on one execution
  engine. 206 stars, Apache-2.0.
- **Integrations:** Delta Lake (`deltalake` 1.1), Vortex, S3, HuggingFace (via OpenDAL), WASM
  UDFs, JSON functions, and its own inspection functions for Parquet, Arrow IPC, RocksDB and
  pcap. No Iceberg, Hudi, DuckLake, Paimon or Lance.
- **DataFusion version:** 55 on `main` (56 is 13 days old). On crates.io: 51.
- **How it followed DataFusion:** in bursts. It sat on 46 from June to November 2025 while
  47 to 50 came out, went to 50 in November 2025, then 51 to 52 to 54 to 55 between July and
  September 2026.
- **Maintainer:** one person. matthewmturner has 395 commits; the next contributor has 18.
  Activity is steady (8 commits so far in December). PRs are merged with no description.
- **Releases:** two git tags (v0.1.0, v0.2.0), no GitHub releases, no prebuilt binaries.
  Installation is `cargo install`.
- **Open issues about upgrades:** none. Upgrades are done by the maintainer without an issue.
  When a dependency lags, the feature is removed (ClickHouse and MongoDB were "temporarily
  disabled" in #403 in September because `datafusion-table-providers` had no DataFusion 55
  release, then deleted in #423).
- **Direction:** #420 ("More extensible app") adds a library API: `DftRunner` and an `Extension`
  trait, so that others build their own `dft` binary with their own catalogs and formats.
  The project is turning into a shell that others extend, and away from bundling.

### Recommendation: new repository

- dft has spent 20 months removing the integrations this project wants to add. Putting six
  table formats back is against its direction, and each one makes the sole maintainer's
  upgrades harder. That is the reason they were removed.
- This project's core is the automation: a compatibility matrix, an agent with write access,
  auto-merge, immutable fixtures. That is a governance decision for a repository. It cannot be
  added to someone else's single-maintainer project by pull request.
- Using dft as a library (`DftRunner` plus extensions) is possible, but it adds one more crate
  that must follow DataFusion, and its published version is five majors behind. `datafusion-cli`
  is a better base: it is published with every DataFusion release (56.0.0 on 2026-11-24), and
  `apache/datafusion-iceberg` already uses it as a library for its playground binary. [V]
- What is worth offering to dft: the compatibility matrix (Phase 1), which answers the question
  its maintainer answers by hand before each upgrade.

## 4. Integration crates

Lag is the number of days from DataFusion N on crates.io to the first release of the crate that
depends on N. All [V] from crates.io, releases since March 2025. "skip" means no release ever
targeted that major.

DataFusion releases: 47 2025-04-20, 48 06-11, 49 07-27, 50 09-16, 51 11-19, 52 2026-01-12,
53 03-23, 54 06-08, 55 08-18, 56 11-24. About one major every two months.

| Crate | Latest | Depends on | 47 | 48 | 49 | 50 | 51 | 52 | 53 | 54 | 55 | 56 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `deltalake-core` | 1.1.5 (11-27) | ^55 | 11 | 31 | 31 | 24 | 42 | 37 | 36 | skip | 34 | not yet (`main` is on 56) |
| `iceberg-datafusion` | 0.11.0 (11-03) | ^54 | 46 | 121 | skip | skip | 61 | 66 | 120 | 148 | skip | not yet (new repo `main` is on 56) |
| `datafusion-ducklake` | 0.10.0 (12-03) | ^56 | | | | first | 86 | 58 | 30 | 30 | 29 | **9** |
| `paimon-datafusion` | 0.5.0 (11-13) | ^55.2 | | | | | | | 37 | 49 | 87 | not yet |
| `lance-datafusion` | 15.0.0 (11-30) | ^55 | 45 | 22 | 47 | 20 | 78 | 60 | 49 | 46 | 104 | not yet |
| `hudi-datafusion` | 0.6.0 (11-03) | ^55.2 | skip | skip | skip | skip | skip | skip | skip | 94 | 77 | not yet |
| `datafusion-table-providers` | 0.15.1 (10-29) | ^55.2 | 46 | 12 | 8 | 3 | 15 | 45 | 27 | 27 | 57 | not yet |
| `datafusion-flight-sql-server` | 0.4.20 (11-24) | ^56 | 5 | 19 | 3 | 41 | 30 | 2 | 2 | 51 | 25 | **0** |
| `datafusion-cli` | 56.0.0 | 56 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

What this shows:

- **Typical lag is one to three months**, as long as or longer than the gap between DataFusion
  majors. Most crates reach N shortly before or after N+1 ships.
- **All formats except Iceberg lined up on 55 on 2026-11-30**, 104 days after 55 and six days
  after 56. Lance was the last.
- **Iceberg and Delta on crates.io share only 47, 48, 51, 52 and 53.** Delta skipped 54;
  Iceberg skipped 55. The newest common major is 53 (March 2026).
- The move of `iceberg-datafusion` to `apache/datafusion-iceberg` should improve this: its
  `main` reached 56 within nine days. But it depends on `iceberg` by git revision, so it
  cannot be published until iceberg-rust makes a release. [V] its `Cargo.toml`

Arrow and object_store move with DataFusion: 54 uses arrow 58.3 and object_store 0.13, 55 uses
arrow 59.2 and object_store 0.13, 56 uses arrow 60.1 and object_store 0.14. [V] crates.io

### Read, write and DML

Checked by which `TableProvider` methods each crate implements at its current `main`. [V] by
`grep` unless marked.

| Integration | Read | INSERT | DELETE / UPDATE | MERGE | Notes |
|---|---|---|---|---|---|
| Delta (`deltalake-core`) | yes | `insert_into` | not through `TableProvider`; own API in `operations/delete.rs`, `update`, `merge` | own API | The distro would need glue to map SQL DML to `DeltaOps`. |
| Iceberg (`iceberg-datafusion`) | yes | `insert_into` | no | no | README says "querying ... and inserting rows". Catalogs: REST and others from iceberg-rust. |
| DuckLake (`datafusion-ducklake`) | yes | `insert_into` | `delete_from`, `update` | yes | Catalog backends: SQLite (default), DuckDB, PostgreSQL, MySQL. Data inlining supported. |
| Paimon (`paimon-datafusion`) | yes | `insert_into` | own modules `delete.rs`, `update.rs` [A: not checked how they are wired] | `merge_into` hook | Also brings its own SQL extensions and functions. |
| Lance (`lance`, `lancedb`) | yes | [A] not confirmed | [A] not confirmed | `merge_insert` own API | Lance releases a major about every two weeks (9.0 in July, 15.0 in November). |
| Hudi (`hudi-datafusion`) | yes | no | no | no | Read only. |
| `object_store` | S3, GCS, Azure, HTTP, local | | | | Part of DataFusion's own dependency set; no alignment problem as long as every crate uses the version DataFusion uses. `datafusion-cli` already wires S3, GCS and HTTP. |
| `datafusion-table-providers` | Postgres, MySQL, SQLite, DuckDB, ClickHouse, MSSQL, Oracle, ODBC, ADBC, FlightSQL, MongoDB, Cassandra | Postgres, DuckDB, MSSQL, ADBC | Postgres, DuckDB, MSSQL | no | Depends on `datafusion-federation`. |

A second DuckLake crate exists, `ducklake` (borchero/ducklake-sdk, 0.0.22). It has no
DataFusion dependency and is not a candidate. [V] crates.io

## 5. datafusion-ffi

Source: `datafusion/ffi` at tag 56.0.0 and at `main`. All [V] unless marked.

**Can a `TableProvider` built against DataFusion N be loaded with `dlopen` into a host built
against N+k? No.** It works only when both sides use the same major.

- The crate's README says so since #27929 (merged 2026-12-03): the interfaces "are not stable
  across major versions", "nothing checks the layout at runtime", and a mismatch "is undefined
  behavior". Before that PR the README claimed the opposite.
- The `FFI_*` structs are `#[repr(C)]` structs of function pointers. Their layout changed in
  52 (session argument, codec), 54 (statistics) and 56 (DML callbacks), and
  `FFI_ExecutionPlan`, `FFI_PhysicalExpr` and the UDF structs changed in between.
- What does hold: stability across Rust compiler versions within one major. Loading with
  `libloading` works and has an example (`datafusion-examples/examples/ffi/ffi_module_loader`).
- `datafusion_ffi::version()` returns the major. The README tells loaders to compare it. The
  example loader does not.

**DML over FFI:**

| `TableProvider` method | In the trait since | In `FFI_TableProvider` since |
|---|---|---|
| `scan`, `insert_into`, `supports_filters_pushdown` | before 50 | before 50 |
| `statistics` | before 50 | 54 |
| `delete_from`, `update` | 52 | 56 (#23906) |
| `truncate` | 53 | 56 (#23906) |
| `merge_into` | 55 | missing; PR #23867 open since 2026-07-24 |
| `scan_with_args` (statistics requests, skip) | 51 | missing |
| `constraints`, `get_column_default`, `get_table_definition`, `get_logical_plan` | before 50 | missing (tracked in #22328) |

**What is missing for N to N+k:**

- A design. Issue #17374 ("Stabilize FFI Boundary", timsaucer, September 2025) asks for it and
  has no comments and no owner. It names one idea, adding new callbacks only at the end of a
  struct, and says it is not known whether that is enough.
- A negotiation step: struct size or a per-struct version, so a newer host can tell which
  callbacks an older provider has.
- Stable encodings. Filters, statistics and plans cross the boundary as `datafusion-proto`
  bytes. Protobuf tolerates added fields, but the project does not promise that an N message
  decodes in N+k.
- A check in CI that a layout change is intended.
- Smaller problems at the boundary today: provider methods do not run inside the provider's
  tokio runtime (#26262, PR #26263 open); planner properties are lost on foreign plans
  (umbrella #25152).

**What this means for INSTALL / LOAD.** Cross-major loading is not needed to ship the feature.
DuckDB extensions are also built per DuckDB version and platform [A: from memory, not checked
today]. The workable design today is an extension index keyed by DataFusion major and target
triple, with a version check before any struct is touched, and CI that rebuilds every extension
for each major. That is the same build loop this project automates. It does not remove the
alignment problem: an extension for major N can be built only when its upstream crate supports
N. Each extension also carries its own copy of DataFusion (tens of megabytes [A]).

## 6. How DataFusion publishes upgrade information

All [V] from `apache/datafusion`.

- **Upgrade guide.** Up to 56, one file per version:
  `docs/source/library-user-guide/upgrading/<version>.md` at the release tag. On 2026-12-01
  (#27769) `main` changed to a single `upgrading/index.md` that holds only the unreleased
  version (57 now) plus links to the versioned docs site
  (`https://datafusion.apache.org/versions/56.0.0/library-user-guide/upgrading/56.0.0.html`).
  The layout for 57 at its tag is therefore not known yet [A]. The agent should read the guide
  from the git tag and search both paths.
- From 57 on, the guide's code examples run as doctests (#27916), and there is a written rule
  for how to write guide entries (#27967). The guide is becoming more reliable as agent input.
- **Changelog.** `dev/changelog/<version>.md`, generated by `dev/release/generate-changelog.py`.
  It has a `**Breaking changes:**` section that lists PRs by title. For 56.0.0: 1209 commits,
  about 120 breaking entries. Titles only; the agent has to open the PR for detail.
- **Deprecation policy.** `docs/source/contributor-guide/api-health.md`: deprecated APIs stay
  for six majors or six months, whichever is longer. Compiling with deprecation warnings as
  errors on N therefore shows most of the work for later majors in advance.
- **Release branches.** `branch-53` to `branch-56`. Patch releases are backported: 54.2.0 and
  55.3.0 both came out on 2026-11-17. A distribution that stays on N-1 still gets fixes.
- **Release candidates.** Tags `56.0.0-rc1` and `-rc2` exist in git. They
  are not published to crates.io [A]. A bump against the RC tag by git dependency could start
  about a week before the release.

## 7. Other projects in the same space

- **datafusion-cli** (apache/datafusion). The official CLI, released with every DataFusion
  version. Parquet, CSV, JSON, Avro, Arrow; S3, GCS, HTTP. No table formats, no catalog
  persistence, no extension loading, and by design no dependency on crates outside the project.
  It is usable as a library and is the natural base for this distribution. [V]
- **datafusion-table-providers** (datafusion-contrib). A library of providers for databases
  (section 4). It overlaps as a dependency, not as a product. It already exports FFI providers
  for Python. Its lag has grown from days to two months during 2026. [V]
- **Spice** (spiceai/spiceai, 3.2k stars, v2.4.3). A full product: federation, acceleration,
  search, LLM inference. `main` is on DataFusion 55.3. It solves alignment the opposite way: 102 git
  dependencies in its root `Cargo.toml`, with its own forks of DataFusion, Ballista,
  datafusion-federation, datafusion-table-providers, Vortex and arrow-adbc on `spiceai-55`
  branches. This is what staying current with many integrations costs when done by hand. [V]
- **Sail** (lakehq/sail, 3.5k stars, v0.7.3). A Spark Connect server on DataFusion; `main` is
  already on 56. It avoids the alignment problem by owning its integrations: `sail-delta-lake`,
  `sail-iceberg` and catalog crates for Glue, HMS, Unity and Iceberg REST live in its
  workspace. Different interface (Spark, not a SQL CLI), same lesson. [V]
- **GlareDB** (1.0k stars). Last release v25.6.3 in June 2025, last push November 2025. It
  left DataFusion for its own engine [A: its workspace has no DataFusion dependency in the
  lines I read; not checked further]. Not a base and not active competition.
- **ROAPI** (3.4k stars). Serves static datasets over REST, GraphQL and FlightSQL. On
  DataFusion 52 with `deltalake` 0.31; last release March 2026. It shows the same lag for a
  small project with one table format. [V]

None of these is a current, prebuilt, SQL-first binary with several table formats. The gap the
brief describes is real.

## 8. Risks and things in the brief I would change

1. **Strict "disable the feature until upstream releases" gives a poor newest build.** Today a
   56 build would have DuckLake and nothing else. Proposal: two release lines from one
   repository, both driven by the matrix.
   - `full`: the newest DataFusion major for which every enabled integration has a release.
     Today 55 without Iceberg, or 53 with it.
   - `edge`: the newest DataFusion major, with whatever is ready.
2. **Allow a pinned git revision of the upstream repository** (never a fork, never `[patch]`)
   as a third state between "released" and "disabled". `delta-rs` and `apache/datafusion-iceberg`
   were both on 56 on `main` within two weeks. The cost: a build with git dependencies cannot
   be published to crates.io. Binaries from cargo-dist are not affected. Mark such features as
   "preview" in the matrix.
3. **The agent's highest-value work is upstream, and it cannot do it alone.** The lag is in
   delta-rs, paimon-rust, hudi-rs, lance and datafusion-table-providers. A bump PR to those
   projects shortens the lag for everyone, but DataFusion's AI policy (and those of the other
   projects) rules out unreviewed agent PRs. The agent can prepare the branch; a person has to
   own and submit it. The matrix tells which project to help first.
4. **Six table formats in one `--all-features` build is heavy.** Lance, delta-rs and the DuckDB
   backend of DuckLake are each large. A cold build on a hosted runner may take most of an
   hour and may hit the disk limit [A: to be measured in Phase 2]. The loop "build until
   green" multiplies that. Start with Delta, Iceberg and DuckLake; add Paimon and Lance once
   the loop is measured. Leave Hudi out: read only, and it skipped seven majors.
5. **Delta's DML is not behind `TableProvider`.** "DML delegation through hooks" works today
   for DuckLake and partly Paimon only. For Delta the distro needs its own glue, which is code
   the agent must migrate on every bump.
6. **Runtime extensions are not "the main differentiator from dft" yet.** FFI gives no relief
   from version alignment (section 5). Treat INSTALL / LOAD as a packaging feature for the
   later phase and as a source of upstream work, not as the answer to the maintenance problem.
7. **Add a comparison benchmark against DuckDB to Phase 2.** The brief asks where the distro
   can serve as a testbed for #17718, #18249 and #24768 but plans no measurement. Run TPC-H,
   TPC-DS and ClickBench queries over the same data as Iceberg, Delta and DuckLake tables, in
   this binary and in DuckDB, on a fixed machine, and publish the results with the matrix.
   - Queries where DataFusion loses on multi-join plans are cases for join ordering (#17718,
     #18249) and for statistics from table formats (section 10, item 8).
   - Queries that fail or slow down under a memory limit are cases for the spilling hash join
     (#24768).
   - Queries where it wins are material for the README and for upstream discussions.
   The point is not a ranking: each lost query is a reproducer to attach to an upstream issue
   or PR. Where DataFusion stands against DuckDB today is not measured here [A].

## 9. Phase 3 questions from df-hub

Source: `anthropics/claude-code-action` `action.yml` and `docs/` at `v1` (v1.0.296). [V] unless
marked.

**Inputs that matter here**

- `prompt`: when set, the action runs in automation mode with no `@claude` trigger.
  `workflow_dispatch`, `schedule` and `repository_dispatch` are handled
  (`src/github/context.ts`), although `docs/custom-automations.md` still says "coming soon"
  for `workflow_dispatch`.
- `claude_args`: all CLI flags go here: `--max-turns`, `--model`, `--allowedTools`,
  `--disallowedTools`, `--permission-mode`. The old inputs `max_turns`, `allowed_tools`,
  `model` are deprecated.
- Authentication to Claude, one of: `anthropic_api_key`; `claude_code_oauth_token`; or workload
  identity federation (`anthropic_federation_rule_id` with `anthropic_organization_id`), which
  exchanges the workflow's OIDC token and needs **no stored secret**; or Bedrock, Vertex,
  Foundry.
- Authentication to GitHub: by default the Claude GitHub App (needs `id-token: write`). With
  `github_token` the action uses that token instead.
- Default permission mode is "auto": edits in the workspace run, and a safety review decides
  other tool calls. For a strict allow-list set `--permission-mode acceptEdits` or `default`
  and list the Bash commands (`cargo`, `git`).

**What the action will not do**

- It does not open pull requests by default. It pushes a branch and returns a link. The bump
  workflow should open the PR in its own step after the action.
- It pushes only to its own branch, never force-pushes, never rebases.
- The Claude GitHub App has no `workflows` permission, so the agent cannot change
  `.github/workflows`. This is the wanted behavior and comes for free.

**What an automation-authored PR can and cannot touch**

- With the default `GITHUB_TOKEN`: a push or a PR created by it does not start `pull_request`
  or `push` workflows. The exceptions are `workflow_dispatch` and `repository_dispatch`. So
  `detect.yml` can start `bump.yml` (with `actions: write`), but a PR opened with
  `GITHUB_TOKEN` gets no `test.yml` run. [A: from GitHub's documentation as I remember it; the
  action's FAQ confirms the first half]
- `GITHUB_TOKEN` can never push changes under `.github/workflows`; that needs a PAT or an App
  with the `workflows` permission. [A]
- Ways to get tests on the bump PR: (a) let the Claude App token push the branch and open the
  PR, since App tokens do start workflows [A]; (b) have `bump.yml` start `test.yml` on the
  branch by `workflow_dispatch`; (c) a small GitHub App of your own with `contents` and
  `pull-requests` write only. I suggest (b) first because it needs no extra credential, then
  (c).
- Protecting `tests/fixtures/` and `tests/expected/`: CODEOWNERS only asks for a review; it
  does not fail a check. The guard has to be a job that compares the PR's changed paths with
  the PR author, and it must run from the base branch's workflow definition so that the PR
  cannot change the guard. Because the agent cannot edit workflows, a normal `pull_request` job
  is enough for agent PRs.
- Auto-merge with "no features disabled": the bump job writes a machine-readable result file,
  and a later step enables auto-merge only when it says so. A required code-owner review on
  `.github/` and the test directories does not block PRs that leave those paths alone.

**Risk that remains.** The agent job runs `cargo build`, which runs the build scripts of
several hundred third-party crates in a job that holds a token with `contents: write`. The
action's secret scrubbing for subprocesses is best-effort and tied to specific inputs
(`docs/security.md`); do not rely on it. Keep the
agent job's permissions to `contents: write` and `pull-requests: write`, protect `main` with a
required check, and prefer workload identity federation over a long-lived API key.

## 10. Upstream candidates for df-hub

Existing issues and PRs were searched in apache/datafusion today. [V] for the numbers; the
"nothing found" entries are [A] because GitHub search with several words returned empty
results more than once.

| # | Candidate | Existing work | Size | Suggestion |
|---|---|---|---|---|
| 1 | `FFI_TableProvider`: forward `constraints`, `get_column_default`, `get_table_definition`, `get_logical_plan` | Issue #22328, assigned to Amogh-2404 since June. Their #23906 did the DML part and merged in August. Nothing since. | small | Ask on the issue whether the rest is free, then take it. |
| 2 | `FFI_TableProvider::scan_with_args`, carrying statistics requests and skip | Listed in #22328. No PR found. | medium | After 1. Needs an FFI form of `StatisticsRequest`. This is the piece that connects FFI to the statistics work. |
| 3 | MERGE over FFI | PR #23867 (wirybeaver) open since July | | Do not duplicate. A review of it is useful. |
| 4 | Provider methods outside the tokio runtime | Issue #26262, PR #26263 open | | Leave. |
| 5 | Version check in the FFI loader example, and a helper that refuses a mismatched library | None found. #13827 (closed) added `version()` only. | small | Good first PR; the README already recommends it. |
| 6 | CI check that fails when an `FFI_*` struct layout changes without a marker | None found | small to medium | Propose on #17374 first. It makes breaks visible, which is the precondition for any stability promise. |
| 7 | Cross-major stability design (#17374) | Open, no comments, no owner | large | A written proposal on the issue, from experience with the distro's extension loader. Not a first PR. |
| 8 | Statistics from table formats (Iceberg Puffin NDV into `distinct_count`) | Hooks exist since 55 (#22300, adriangb; larger design in #21996). NDV epic #20766. `StatisticsRegistry` is the default path since 56 (#23651). No issue about sketches found. | medium | The consumer belongs in `apache/datafusion-iceberg`, not in datafusion. The distro can be the testbed: TPC-H on Iceberg with and without NDV, feeding #17718 and #18249. |

Item 1 and item 5 are the two that could start now.

## 11. Repository name

**Decided 2026-12-16: `lakebox`, at `github.com/rdtr/lakebox` (public).** The project may
later be proposed to datafusion-contrib or to Apache DataFusion, so it is set up for that from
the start:

- License Apache-2.0 (`LICENSE`). Every file carries the Apache-2.0 header, in the plain
  form ("Copyright 2026 The lakebox Authors"), not the ASF form ("Licensed to the Apache
  Software Foundation"), which is only for code the ASF holds. The header changes on a
  donation.
- Only Apache-compatible dependencies (ASF Category A, such as Apache-2.0, MIT, BSD; no
  Category X, such as GPL, LGPL, SSPL). The direct candidates were checked today:
  `deltalake`, `iceberg-datafusion`, `datafusion-ducklake`, `paimon-datafusion`,
  `lance-datafusion`, `datafusion-cli` and `datafusion-ffi` are Apache-2.0; `duckdb` (used by
  DuckLake's DuckDB backend) is MIT [V: crates.io API]. Transitive dependencies and the C++
  code bundled by `duckdb` are not checked [A]; Phase 2 adds a `cargo deny` license check
  to CI.
- The README says that lakebox is unofficial and not an Apache project, and that
  "DataFusion" is a trademark of the ASF.

The proposals were (crates.io name free as of 2026-12-07 for each [V]):

- `datafusion-distro`: says what it is; matches the `datafusion-*` naming of the ecosystem.
  "DataFusion" is an ASF mark, so the README must state that this is not an Apache project.
- `lakebox`: short binary name, no trademark question, says "lake formats in a box".
- `dfpack`: short, neutral; less descriptive.

`fusebox` is taken on crates.io.

## 12. Verified and assumed, in short

Verified: every version and date in sections 3 and 4, the FFI struct history, the trait method
history, the three issue numbers, the action's inputs, the state of dft.

Assumed, to check when they start to matter: GitHub token rules in section 9; build time and
disk use of the full feature set; how Paimon and Lance wire DELETE and UPDATE; that DuckDB
extensions are per version; that release candidates are not on crates.io; GlareDB's engine.

## 13. Open questions

All seven were decided by the user. Phase 1 was approved on 2026-12-17.

1. ~~Is a pinned upstream git revision acceptable as a "preview" state (section 8, item 2)?~~
   **Decided 2026-12-17: yes.** A preview integration is pinned to an exact upstream commit.
   The matrix records the revision and keeps preview apart from published releases. No forks,
   no Cargo `[patch]`.
2. ~~Two release lines (`full` and `edge`), or one?~~ **Decided 2026-12-17: the `edge` line
   only for now**, tracking the latest DataFusion release. The newest common supported major
   in the matrix is for information only.
3. ~~First set of integrations?~~ **Decided 2026-12-17: Delta Lake, Iceberg and DuckLake.**
   Other crates may be tracked in the matrix without being added to the build.
4. ~~Base on `datafusion-cli` as a library?~~ **Decided 2026-12-17: yes**, for the Phase 2
   CLI.
5. ~~Repository name.~~ **Decided 2026-12-16: `lakebox`** (section 11).
6. ~~For Phase 3: API key, OAuth token or workload identity federation?~~ **Decided
   2026-12-17: postponed to Phase 3.** No credentials are provisioned before then.
7. ~~Move a prototype of the FFI extension loader forward to right after Phase 2?~~
   **Decided 2026-12-16: yes.** The prototype comes right after Phase 2 (section 14). It was
   listed under "Later" in the brief, but it is the shortest path to FFI PRs (section 10,
   items 2, 6 and 7).

## 14. Proposed next step

Phase 1 as written in the brief, with two additions that come out of this research:

- The matrix records three states per crate and major: released, on upstream `main` (with the
  revision), not yet. It also records the newest major on which all tracked crates meet.
- The script is the one used for section 4, cleaned up. Python with the standard library only:
  it needs HTTP and JSON, runs in seconds on a runner without a Rust build, and has no
  dependencies to bump.

What each phase should yield upstream ("section 10" items are DataFusion PR candidates; bump
PRs to integration crates are submitted by a person, see section 8, item 3):

| Phase | Upstream work it yields |
|---|---|
| 1. Compatibility matrix | Which integration crate to send a DataFusion bump PR to first, and when. |
| 2. Workspace, tests, DuckDB benchmark | Reproducers for join ordering (#17718, #18249), statistics from table formats (section 10, item 8) and hash join spilling (#24768). |
| 2b. FFI extension loader prototype (moved up, decided 2026-12-16) | Section 10, items 2, 6 and 7, with the loader as the test case. |
| 3. AI bump loop | Bump branches for integration crates; gaps in the upgrade guide found while migrating, as documentation PRs to DataFusion. |
| 4. Release | Little directly. |

Items 1 and 5 of section 10 do not depend on any phase and can start now as separate tasks.
