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

"""Semantic versions and Cargo version requirements.

Only what the matrix needs: parse released versions, and decide whether a
released (non-prerelease) version satisfies a Cargo requirement such as
"^55.2", "56.0.0", ">=54, <56" or "56.*".
"""

import re

_VERSION_RE = re.compile(
    r"^(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$"
)
_COMPARATOR_RE = re.compile(
    r"^(\^|~|=|>=|<=|>|<)?\s*(\*|\d+)(?:\.(\*|\d+))?(?:\.(\*|\d+))?"
    r"(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$"
)


class Version:
    """A released semantic version. Ordering ignores build metadata."""

    __slots__ = ("major", "minor", "patch", "pre", "text")

    def __init__(self, text):
        m = _VERSION_RE.match(text.strip())
        if not m:
            raise ValueError(f"not a semantic version: {text!r}")
        self.major, self.minor, self.patch = (int(m.group(i)) for i in (1, 2, 3))
        self.pre = m.group(4)
        self.text = text.strip()

    @property
    def is_prerelease(self):
        return self.pre is not None

    def key(self):
        # A prerelease sorts before its release. Prerelease identifiers are
        # compared as plain strings, which is enough for sorting the lists
        # the matrix handles (prereleases are excluded from every decision).
        return (self.major, self.minor, self.patch, self.pre is None, self.pre or "")

    def __lt__(self, other):
        return self.key() < other.key()

    def __eq__(self, other):
        return isinstance(other, Version) and self.key() == other.key()

    def __hash__(self):
        return hash(self.key())

    def __repr__(self):
        return f"Version({self.text!r})"


def _bounds(op, major, minor, patch):
    """Return (low, high) for one comparator: low inclusive, high exclusive.

    Versions are tuples (major, minor, patch). None means unbounded.
    `minor` and `patch` are None when the comparator leaves them out or
    uses a wildcard.
    """
    inf = None
    if major is None:  # "*"
        return (0, 0, 0), inf
    if op in ("", "^"):
        if minor is None:
            return (major, 0, 0), (major + 1, 0, 0)
        p = patch or 0
        if major > 0:
            return (major, minor, p), (major + 1, 0, 0)
        if minor > 0:
            return (0, minor, p), (0, minor + 1, 0)
        if patch is None:
            return (0, 0, 0), (0, 1, 0)
        return (0, 0, p), (0, 0, p + 1)
    if op == "~":
        if minor is None:
            return (major, 0, 0), (major + 1, 0, 0)
        return (major, minor, patch or 0), (major, minor + 1, 0)
    if op == "=":
        if minor is None:
            return (major, 0, 0), (major + 1, 0, 0)
        if patch is None:
            return (major, minor, 0), (major, minor + 1, 0)
        return (major, minor, patch), (major, minor, patch + 1)
    if op == ">=":
        return (major, minor or 0, patch or 0), inf
    if op == ">":
        if minor is None:
            return (major + 1, 0, 0), inf
        if patch is None:
            return (major, minor + 1, 0), inf
        return (major, minor, patch + 1), inf
    if op == "<":
        return (0, 0, 0), (major, minor or 0, patch or 0)
    if op == "<=":
        if minor is None:
            return (0, 0, 0), (major + 1, 0, 0)
        if patch is None:
            return (0, 0, 0), (major, minor + 1, 0)
        return (0, 0, 0), (major, minor, patch + 1)
    raise ValueError(f"unknown operator {op!r}")


class Requirement:
    """A Cargo version requirement: comparators joined by commas (AND)."""

    def __init__(self, text):
        self.text = text.strip()
        if not self.text:
            raise ValueError("empty version requirement")
        self._ranges = []
        for part in self.text.split(","):
            part = part.strip()
            m = _COMPARATOR_RE.match(part)
            if not m:
                raise ValueError(f"cannot parse version requirement {text!r}")
            op = m.group(1) or ""
            nums = []
            for g in m.group(2, 3, 4):
                nums.append(None if g in (None, "*") else int(g))
            major, minor, patch = nums
            # A wildcard ends the comparator: "56.*.3" is not valid Cargo.
            if "*" in m.group(2, 3, 4):
                if op not in ("", "="):
                    raise ValueError(f"wildcard with operator in {text!r}")
                op = "="
                if m.group(2) == "*":
                    major = None
                if m.group(3) == "*":
                    minor = patch = None
            self._ranges.append(_bounds(op, major, minor, patch))

    def matches(self, version):
        """True if a released version satisfies every comparator.

        Prerelease versions never match: the matrix only reasons about
        releases.
        """
        if version.is_prerelease:
            return False
        v = (version.major, version.minor, version.patch)
        for low, high in self._ranges:
            if v < low:
                return False
            if high is not None and v >= high:
                return False
        return True

    def __repr__(self):
        return f"Requirement({self.text!r})"


def supported_majors(req_text, released_versions):
    """Majors of `released_versions` that satisfy the requirement, sorted.

    A requirement that matches no released version returns an empty list,
    for example an upstream branch that already depends on a DataFusion
    version that is not released yet.
    """
    req = Requirement(req_text)
    return sorted({v.major for v in released_versions if req.matches(v)})
