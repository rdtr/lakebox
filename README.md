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

# lakebox

A batteries-included distribution of [Apache DataFusion](https://datafusion.apache.org/) with
table formats (Delta Lake, Apache Iceberg, DuckLake and others) built in, kept current with
each DataFusion release. It also serves as a testbed for upstream DataFusion work.

**lakebox is an unofficial project. It is not part of, endorsed by, or affiliated with the
Apache Software Foundation or the Apache DataFusion project.** Apache, Apache DataFusion and
DataFusion are trademarks of the Apache Software Foundation.

## Status

Phase 1: the [compatibility matrix](docs/compat-matrix.md) shows which DataFusion major each
integration supports, regenerated daily by `.github/workflows/detect.yml`
(see [scripts/compat_matrix](scripts/compat_matrix/README.md)). There is no binary yet.
[docs/00-research.md](docs/00-research.md) is the research and decision memo.

## License

Apache License 2.0. See [LICENSE](LICENSE).
