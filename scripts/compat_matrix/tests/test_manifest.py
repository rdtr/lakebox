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

import unittest

from manifest import ManifestError, find_dependency


def dep(text):
    return find_dependency(text, "datafusion")


class FindDependencyTest(unittest.TestCase):
    def test_string(self):
        d = dep('[workspace.dependencies]\ndatafusion = "56.0.0"\n')
        self.assertEqual(d, {"source": "registry", "req": "56.0.0",
                             "table": "workspace.dependencies"})

    def test_inline_table_with_features(self):
        d = dep('[dependencies]\ndatafusion = { version = "56", default-features = false, '
                'features = ["parquet", "sql"] }  # comment\n')
        self.assertEqual(d["req"], "56")
        self.assertEqual(d["table"], "dependencies")

    def test_multi_line_inline_table(self):
        # lance-format/lance declares it this way.
        text = ('[workspace.dependencies]\n'
                'datafusion = { version = "55.0.0", default-features = false, features = [\n'
                '    "crypto_expressions",\n'
                '    "datetime_expressions", # trailing comment\n'
                '] }\n'
                'arrow = "59"\n')
        self.assertEqual(dep(text)["req"], "55.0.0")

    def test_renamed_package(self):
        d = dep('[dependencies]\ndf = { package = "datafusion", version = "55.2" }\n')
        self.assertEqual(d["req"], "55.2")

    def test_git(self):
        d = dep('[workspace.dependencies]\n'
                'datafusion = { git = "https://github.com/apache/datafusion", rev = "abc" }\n')
        self.assertEqual(d["source"], "git")
        self.assertEqual(d["rev"], "abc")

    def test_workspace_reference(self):
        d = dep('[dependencies]\ndatafusion = { workspace = true }\n')
        self.assertEqual(d["source"], "workspace")

    def test_dotted_table(self):
        d = dep('[workspace.dependencies.datafusion]\nversion = "56"\n'
                'default-features = false\n\n[workspace.dependencies]\narrow = "60"\n')
        self.assertEqual(d["req"], "56")

    def test_dev_and_target_dependencies_are_ignored(self):
        text = ('[package]\nname = "x"\n\n'
                '[dev-dependencies]\ndatafusion = "57"\n\n'
                "[target.'cfg(unix)'.dependencies]\ndatafusion = \"58\"\n")
        self.assertIsNone(dep(text))

    def test_workspace_dependencies_win(self):
        text = ('[dependencies]\ndatafusion = "55"\n\n'
                '[workspace.dependencies]\ndatafusion = "56"\n')
        self.assertEqual(dep(text)["req"], "56")

    def test_hash_inside_string_is_not_a_comment(self):
        d = dep('[dependencies]\ndatafusion = { git = "https://x/y#z", branch = "main" }\n')
        self.assertEqual(d["git"], "https://x/y#z")

    def test_other_names_do_not_match(self):
        self.assertIsNone(dep('[dependencies]\ndatafusion-ffi = "56"\n'))

    def test_unterminated(self):
        with self.assertRaises(ManifestError):
            dep('[dependencies]\ndatafusion = { version = "56", features = [\n')


if __name__ == "__main__":
    unittest.main()
