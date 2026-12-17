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

# compat_matrix

Generates `docs/compat-matrix.json` and `docs/compat-matrix.md`: which DataFusion major each
integration crate supports, and what the build should use on the newest major.

```sh
python3 scripts/compat_matrix                  # regenerate, write if changed
python3 scripts/compat_matrix --dry-run        # show events, write nothing
python3 scripts/compat_matrix --refresh-pins   # move preview pins to the branch head
python3 -m unittest discover -s scripts/compat_matrix/tests -t scripts/compat_matrix
```

`GITHUB_TOKEN` (optional locally) raises the GitHub API rate limit.
`COMPAT_MATRIX_USER_AGENT` sets the User-Agent; crates.io asks crawlers to identify
themselves, and the workflow sets it to the repository URL.

## Why Python with the standard library only

The job needs HTTP, JSON and a little version arithmetic. In Python that runs in under a
minute on a runner without a Rust toolchain or a build, and it has no dependencies that would
themselves need bumping. A Rust tool would need a compile step in a job that otherwise takes
seconds. The code runs on Python 3.10 (no `tomllib`), so `manifest.py` reads the few Cargo.toml
forms it needs line by line.

## What it reads

- The crates.io sparse index (`index.crates.io`): every version of a crate, with its
  dependencies and its yanked flag. One request per crate.
- The crates.io versions API: the publish date of each version.
- The GitHub API: the head commit of each integration's upstream branch and the `Cargo.toml`
  at that commit.

Yanked versions and prereleases are ignored everywhere. A crate's DataFusion requirement comes
from its normal (not dev or build) dependency on `datafusion`, or, if it has none, on the first
`datafusion-*` crate by name. A requirement "supports" a DataFusion major if a released
DataFusion version of that major satisfies it.

Any failed request stops the run with exit code 2 and writes nothing. A partial answer would
look like a change and could start a bump.

## Status on the target major

The target major is the newest released DataFusion major (the `edge` line).

- `released`: a crates.io release depends on it. The build uses the newest such release.
- `preview`: no release, but the upstream branch's `Cargo.toml` requires it from crates.io.
  The build may pin that exact commit (`source: git`, `rev`); never a fork, never
  `[patch]`. An upstream branch that takes DataFusion itself from git is not a preview.
- `unsupported`: neither; `reason` says why. The build leaves the feature out.

A preview pin stays on the same commit until the branch changes how it declares `datafusion`,
or until `--refresh-pins`. Without this the matrix, and the repository, would change with every
upstream commit. Whether the pinned commit builds is not checked here; Phase 2's build is the
check.

The summary also gives the newest major on which every in-build integration has a release,
and the same counting previews. They are for information: the release line is `edge` only.

## Output stability

The output depends only on the data, not on the time of the run: no timestamps, sorted keys,
and a fixed window of the last ten DataFusion majors. An unchanged world gives byte-identical
files, so the workflow commits only real changes.

## Events

Each run compares the new matrix with the committed one.

| Event | Bump dispatched |
|---|---|
| `datafusion-major`, `datafusion-minor`: a newer DataFusion major or minor | yes |
| `integration-catchup` for an in-build integration: `unsupported` → `preview` → `released` on the target major | yes |
| `integration-catchup` for a tracked-only integration | no |
| `datafusion-patch`, `integration-update` (new release or pin on the same status), `integration-regression` (for example a yanked release), `integration-added`, `integration-removed` | no |
| `bootstrap` (no previous matrix), `schema-change` | no |

With `--github-output`, the script writes `changed`, `dispatch`, `target_version`, `reason`
and `summary` for the workflow.

## Adding an integration

Add an entry to `integrations.json`: `key`, `name`, `crate`, `in_build`, and `upstream` with
`repo`, `branch` and the `manifests` to search for the `datafusion` declaration (first match
wins; `workspace = true` sends the search to the next file). JSON files carry no license
header, since JSON has no comments.
