# Copyright 2026 The lakebox Authors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""End-to-end tests: fake crates.io and GitHub, real files in a temp dir."""

import json
import tempfile
import unittest
from pathlib import Path

from cli import github_outputs, run
from sources import CRATES_INDEX, FetchError, Sources, _index_path
from tests.fakes import FakeTransport, FakeWorld, cargo_toml

CONFIG = {"integrations": [
    {"key": "delta", "name": "Delta Lake", "crate": "deltalake-core", "in_build": True,
     "upstream": {"repo": "delta-io/delta-rs", "branch": "main"}},
    {"key": "iceberg", "name": "Apache Iceberg", "crate": "iceberg-datafusion",
     "in_build": True, "upstream": {"repo": "apache/datafusion-iceberg"}},
    {"key": "ducklake", "name": "DuckLake", "crate": "datafusion-ducklake", "in_build": True,
     "upstream": {"repo": "datafusion-contrib/datafusion-ducklake"}},
    {"key": "paimon", "name": "Apache Paimon", "crate": "paimon-datafusion",
     "in_build": False, "upstream": {"repo": "apache/paimon-rust"}},
]}


def base_world():
    w = FakeWorld()
    for vers, date in (("53.0.0", "2026-03-23"), ("54.0.0", "2026-06-08"),
                       ("55.0.0", "2026-08-18"), ("55.2.0", "2026-10-01")):
        w.publish("datafusion", vers, date, {"arrow": "^59.0"})
    w.publish("datafusion", "56.0.0", "2026-11-24",
              {"arrow": "^60.1.0", "object_store": "^0.14.2", "serde": "1"})
    w.publish("datafusion", "57.0.0-rc1", "2026-12-10", {"arrow": "^61"})

    w.publish("deltalake-core", "0.32.1", "2026-04-28", {"datafusion": "^53"})
    w.publish("deltalake-core", "1.0.0", "2026-09-21", {"datafusion": "^55"})
    w.publish("deltalake-core", "1.1.0", "2026-11-27", {"datafusion": "^55"})
    w.commit("delta-io/delta-rs", "main", "d1" * 20, "2026-12-10", {
        "Cargo.toml": cargo_toml("56.0")})

    # An open range: the release supports two majors.
    w.publish("iceberg-datafusion", "0.11.0", "2026-11-03", {"datafusion": ">=54, <56"})
    w.commit("apache/datafusion-iceberg", "main", "i1" * 20, "2026-12-15", {
        "Cargo.toml": cargo_toml("56.0.0")})

    w.publish("datafusion-ducklake", "0.7.0", "2026-08-01", {},
              dev_deps={"datafusion": "^54"})
    w.publish("datafusion-ducklake", "0.8.0", "2026-09-16", {"datafusion": "^55"})
    w.publish("datafusion-ducklake", "0.10.0", "2026-12-03",
              {"datafusion": ("^56", "datafusion")})
    w.commit("datafusion-contrib/datafusion-ducklake", "main", "k1" * 20, "2026-12-16", {
        "Cargo.toml": '[package]\nname = "datafusion-ducklake"\n\n'
                      '[dependencies]\ndatafusion = { version = "56" }\n'})

    # Depends only on a DataFusion sub-crate.
    w.publish("paimon-datafusion", "0.5.0", "2026-11-13", {"datafusion-common": "^55.2.0"})
    w.commit("apache/paimon-rust", "main", "p1" * 20, "2026-12-16", {
        "Cargo.toml": cargo_toml("55.2.0")})
    return w


class MatrixTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.json = self.dir / "docs" / "compat-matrix.json"
        self.md = self.dir / "docs" / "compat-matrix.md"
        self.world = base_world()

    def tearDown(self):
        self.tmp.cleanup()

    def run_once(self, world=None, **kw):
        sources = Sources(FakeTransport(world or self.world))
        return run(CONFIG, sources, self.json, self.md, log=lambda *_: None, **kw)

    def types(self, events):
        return [(e["type"], e["dispatch"]) for e in events]

    def test_bootstrap(self):
        changed, events, m = self.run_once()
        self.assertTrue(changed)
        self.assertEqual(self.types(events), [("bootstrap", False)])
        self.assertEqual(m["datafusion"]["latest"], "56.0.0")  # rc ignored
        self.assertEqual(m["datafusion"]["target_major"], 56)
        self.assertEqual(m["datafusion"]["dependencies"],
                         {"arrow": "^60.1.0", "object_store": "^0.14.2"})
        self.assertEqual(m["summary"]["in_build"],
                         {"delta": "preview", "iceberg": "preview", "ducklake": "released"})
        self.assertEqual(m["summary"]["newest_common_major_released"], 55)
        self.assertEqual(m["summary"]["newest_common_major_with_preview"], 56)
        on_disk = json.loads(self.json.read_text())
        self.assertEqual(on_disk, m)
        md = self.md.read_text()
        self.assertTrue(md.startswith("<!--\nCopyright 2026 The lakebox Authors"))
        self.assertIn("<!-- Generated", md)

    def test_target_states(self):
        _, _, m = self.run_once()
        i = m["integrations"]
        self.assertEqual(i["ducklake"]["target"],
                         {"status": "released", "source": "crates.io", "version": "0.10.0"})
        self.assertEqual(i["delta"]["target"], {
            "status": "preview", "source": "git",
            "repository": "https://github.com/delta-io/delta-rs", "rev": "d1" * 20})
        self.assertEqual(i["paimon"]["target"]["status"], "unsupported")
        self.assertIn("latest release 0.5.0 is on DataFusion 55",
                      i["paimon"]["target"]["reason"])
        self.assertEqual(i["paimon"]["latest_release"]["datafusion_via"],
                         "datafusion-common")

    def test_lag_skipped_and_before_first_release(self):
        _, _, m = self.run_once()
        delta = m["integrations"]["delta"]["majors"]
        self.assertEqual(delta["53"]["lag_days"], 36)
        self.assertEqual(delta["54"], {"status": "skipped"})
        self.assertEqual(delta["55"]["first"], "1.0.0")
        self.assertEqual(delta["55"]["latest"], "1.1.0")
        self.assertEqual(delta["55"]["lag_days"], 34)
        self.assertEqual(delta["56"], {"status": "none"})
        duck = m["integrations"]["ducklake"]["majors"]
        # 0.7.0 has datafusion only as a dev-dependency: not counted.
        self.assertEqual(duck["54"], {"status": "before-first-release"})
        self.assertEqual(duck["56"]["lag_days"], 9)
        ice = m["integrations"]["iceberg"]["majors"]
        self.assertEqual(ice["54"]["lag_days"], 148)
        self.assertEqual(ice["55"]["lag_days"], 77)

    def test_unchanged_run_writes_nothing(self):
        self.run_once()
        before = (self.json.read_bytes(), self.md.read_bytes())
        mtime = self.json.stat().st_mtime_ns
        changed, events, _ = self.run_once()
        self.assertFalse(changed)
        self.assertEqual(events, [])
        self.assertEqual((self.json.read_bytes(), self.md.read_bytes()), before)
        self.assertEqual(self.json.stat().st_mtime_ns, mtime)

    def test_edited_markdown_is_regenerated(self):
        self.run_once()
        self.md.write_text("hand edit\n")
        changed, events, _ = self.run_once()
        self.assertTrue(changed)
        self.assertEqual(events, [])
        self.assertIn("<!-- Generated", self.md.read_text())

    def test_upstream_commit_alone_keeps_the_pin(self):
        self.run_once()
        self.world.commit("delta-io/delta-rs", "main", "d2" * 20, "2026-12-17",
                          {"Cargo.toml": cargo_toml("56.0")})
        changed, events, m = self.run_once()
        self.assertFalse(changed)
        self.assertEqual(m["integrations"]["delta"]["target"]["rev"], "d1" * 20)

    def test_refresh_pins(self):
        self.run_once()
        self.world.commit("delta-io/delta-rs", "main", "d2" * 20, "2026-12-17",
                          {"Cargo.toml": cargo_toml("56.0")})
        changed, events, m = self.run_once(refresh_pins=True)
        self.assertTrue(changed)
        self.assertEqual(m["integrations"]["delta"]["target"]["rev"], "d2" * 20)
        self.assertEqual(self.types(events), [("integration-update", False)])

    def test_upstream_requirement_change_moves_the_pin(self):
        self.run_once()
        self.world.commit("delta-io/delta-rs", "main", "d3" * 20, "2026-12-18",
                          {"Cargo.toml": cargo_toml("56.1")})
        self.world.publish("datafusion", "56.1.0", "2026-12-18", {"arrow": "^60.1.0"})
        changed, events, m = self.run_once()
        self.assertEqual(m["integrations"]["delta"]["target"]["rev"], "d3" * 20)
        self.assertIn(("datafusion-minor", True), self.types(events))

    def test_datafusion_patch_does_not_dispatch(self):
        self.run_once()
        self.world.publish("datafusion", "56.0.1", "2026-12-01", {"arrow": "^60.1.0"})
        changed, events, m = self.run_once()
        self.assertTrue(changed)
        self.assertEqual(self.types(events), [("datafusion-patch", False)])
        out = github_outputs(changed, events, m)
        self.assertEqual(out["dispatch"], "false")
        self.assertEqual(out["target_version"], "56.0.1")

    def test_datafusion_minor_dispatches(self):
        self.run_once()
        self.world.publish("datafusion", "56.1.0", "2026-12-18", {"arrow": "^60.1.0"})
        changed, events, m = self.run_once()
        self.assertEqual(self.types(events), [("datafusion-minor", True)])
        out = github_outputs(changed, events, m)
        self.assertEqual((out["dispatch"], out["target_version"]), ("true", "56.1.0"))
        self.assertEqual(out["reason"], "DataFusion 56.0.0 -> 56.1.0")

    def test_datafusion_major_dispatches_and_resets_targets(self):
        self.run_once()
        self.world.publish("datafusion", "57.0.0", "2027-02-01", {"arrow": "^61"})
        changed, events, m = self.run_once()
        self.assertEqual(self.types(events), [("datafusion-major", True)])
        self.assertEqual(m["datafusion"]["target_major"], 57)
        self.assertEqual(m["summary"]["in_build"],
                         {"delta": "unsupported", "iceberg": "unsupported",
                          "ducklake": "unsupported"})
        self.assertEqual(m["summary"]["newest_common_major_with_preview"], 56)
        self.assertIn("57", m["datafusion"]["majors"])

    def test_in_build_catchup_dispatches(self):
        self.run_once()
        self.world.publish("iceberg-datafusion", "0.12.0", "2026-12-20",
                           {"datafusion": "^56.0.0"})
        changed, events, m = self.run_once()
        self.assertEqual(self.types(events), [("integration-catchup", True)])
        self.assertIn("iceberg (in build): preview -> released 0.12.0",
                      events[0]["message"])
        self.assertEqual(m["summary"]["newest_common_major_released"], 55)
        out = github_outputs(changed, events, m)
        self.assertEqual(out["target_version"], "56.0.0")

    def test_tracked_only_catchup_does_not_dispatch(self):
        self.run_once()
        self.world.commit("apache/paimon-rust", "main", "p2" * 20, "2026-12-20",
                          {"Cargo.toml": cargo_toml("56.0.0")})
        changed, events, _ = self.run_once()
        self.assertTrue(changed)
        self.assertEqual(self.types(events), [("integration-catchup", False)])

    def test_new_release_on_same_major_is_recorded_without_dispatch(self):
        self.run_once()
        self.world.publish("datafusion-ducklake", "0.10.1", "2026-12-20",
                           {"datafusion": "^56"})
        changed, events, _ = self.run_once()
        self.assertEqual(self.types(events), [("integration-update", False)])

    def test_yanked_release_is_a_regression_without_dispatch(self):
        self.run_once()
        self.world.yank("datafusion-ducklake", "0.10.0")
        changed, events, m = self.run_once()
        self.assertEqual(m["integrations"]["ducklake"]["target"]["status"], "preview")
        self.assertEqual(self.types(events), [("integration-regression", False)])

    def test_upstream_on_unreleased_datafusion(self):
        self.world.commit("apache/paimon-rust", "main", "p3" * 20, "2026-12-20",
                          {"Cargo.toml": cargo_toml("57.0.0")})
        _, _, m = self.run_once()
        p = m["integrations"]["paimon"]
        self.assertEqual(p["upstream"]["datafusion_majors"], [])
        self.assertIn("(not released yet)", p["target"]["reason"])

    def test_upstream_with_git_datafusion_is_not_a_preview(self):
        self.world.commit("delta-io/delta-rs", "main", "d4" * 20, "2026-12-20",
                          {"Cargo.toml": cargo_toml(git="https://github.com/apache/datafusion")})
        _, _, m = self.run_once()
        self.assertEqual(m["integrations"]["delta"]["target"]["status"], "unsupported")
        self.assertIn("takes datafusion from git", m["integrations"]["delta"]["target"]["reason"])

    def test_fetch_error_writes_nothing(self):
        self.run_once()
        before = self.json.read_bytes()
        self.world.publish("datafusion", "56.1.0", "2026-12-18", {"arrow": "^60.1.0"})
        self.world.fail.add(f"{CRATES_INDEX}/{_index_path('paimon-datafusion')}")
        with self.assertRaises(FetchError):
            self.run_once()
        self.assertEqual(self.json.read_bytes(), before)

    def test_dry_run_writes_nothing(self):
        changed, _, _ = self.run_once(dry_run=True)
        self.assertTrue(changed)
        self.assertFalse(self.json.exists())

    def test_versions_api_is_paginated(self):
        transport = FakeTransport(self.world)
        dates = Sources(transport).publish_dates("datafusion")
        self.assertEqual(len(dates), 6)
        self.assertGreater(sum("versions" in u for u in transport.calls), 1)

    def test_outputs_are_single_lines(self):
        _, events, m = self.run_once()
        events = [{"type": "x", "dispatch": True, "message": "a\nb"}]
        out = github_outputs(True, events, m)
        self.assertEqual(out["reason"], "a b")
        for v in out.values():
            self.assertNotIn("\n", v)


if __name__ == "__main__":
    unittest.main()
