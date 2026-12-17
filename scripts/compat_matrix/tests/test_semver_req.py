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

from semver_req import Requirement, Version, supported_majors


def ok(req, version):
    return Requirement(req).matches(Version(version))


class RequirementTest(unittest.TestCase):
    def test_caret_and_bare_are_the_same(self):
        for req in ("^55.2", "55.2", "55.2.0", "^55.2.0"):
            self.assertTrue(ok(req, "55.2.0"), req)
            self.assertTrue(ok(req, "55.9.1"), req)
            self.assertFalse(ok(req, "55.1.9"), req)
            self.assertFalse(ok(req, "56.0.0"), req)

    def test_caret_major_only(self):
        self.assertTrue(ok("^56", "56.3.0"))
        self.assertTrue(ok("56", "56.0.0"))
        self.assertFalse(ok("56", "57.0.0"))

    def test_caret_below_one(self):
        self.assertTrue(ok("^0.14.2", "0.14.9"))
        self.assertFalse(ok("^0.14.2", "0.15.0"))
        self.assertTrue(ok("^0.0.3", "0.0.3"))
        self.assertFalse(ok("^0.0.3", "0.0.4"))
        self.assertTrue(ok("^0", "0.9.0"))
        self.assertFalse(ok("^0.0", "0.1.0"))

    def test_tilde(self):
        self.assertTrue(ok("~55.1", "55.1.7"))
        self.assertFalse(ok("~55.1", "55.2.0"))
        self.assertTrue(ok("~55", "55.9.0"))

    def test_exact_and_partial_exact(self):
        self.assertTrue(ok("=55.2.0", "55.2.0"))
        self.assertFalse(ok("=55.2.0", "55.2.1"))
        self.assertTrue(ok("=55", "55.9.9"))
        self.assertTrue(ok("=55.2", "55.2.4"))
        self.assertFalse(ok("=55.2", "55.3.0"))

    def test_ranges(self):
        self.assertTrue(ok(">=54, <56", "55.0.0"))
        self.assertFalse(ok(">=54, <56", "56.0.0"))
        self.assertTrue(ok(">54", "55.0.0"))
        self.assertFalse(ok(">54", "54.9.0"))
        self.assertTrue(ok(">54.1", "54.2.0"))
        self.assertFalse(ok(">54.1", "54.1.5"))
        self.assertTrue(ok("<=55", "55.4.0"))
        self.assertFalse(ok("<=55.2", "55.3.0"))
        self.assertTrue(ok("<=55.2.1", "55.2.1"))

    def test_wildcards(self):
        self.assertTrue(ok("*", "1.0.0"))
        self.assertTrue(ok("56.*", "56.4.0"))
        self.assertFalse(ok("56.*", "57.0.0"))
        self.assertTrue(ok("56.1.*", "56.1.3"))
        self.assertFalse(ok("56.1.*", "56.2.0"))

    def test_prerelease_never_matches(self):
        self.assertFalse(ok("^56", "56.0.0-rc1"))
        self.assertFalse(ok("*", "57.0.0-rc.1"))

    def test_invalid(self):
        for bad in ("", "abc", ">=*", "56.x.1"):
            with self.assertRaises(ValueError, msg=bad):
                Requirement(bad)

    def test_version_ordering(self):
        vs = sorted(Version(t) for t in ("56.0.0", "56.0.0-rc1", "55.10.0", "55.9.0"))
        self.assertEqual([v.text for v in vs],
                         ["55.9.0", "55.10.0", "56.0.0-rc1", "56.0.0"])

    def test_supported_majors(self):
        released = [Version(t) for t in ("54.0.0", "55.0.0", "55.2.0", "56.0.0")]
        self.assertEqual(supported_majors("^55.2", released), [55])
        self.assertEqual(supported_majors(">=54", released), [54, 55, 56])
        self.assertEqual(supported_majors("57.0.0", released), [])


if __name__ == "__main__":
    unittest.main()
