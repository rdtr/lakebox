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

"""Find how a Cargo.toml declares one dependency.

The script must run on Python 3.10, which has no `tomllib`, so this is a
small line-based reader. It understands the forms that workspace manifests
use for a dependency:

    datafusion = "56.0"
    datafusion = { version = "56.0", default-features = false }
    df = { package = "datafusion", version = "56" }
    datafusion = { git = "https://...", rev = "abc" }
    datafusion = { workspace = true }

    [workspace.dependencies.datafusion]
    version = "56"

Only `[workspace.dependencies]` and `[dependencies]` are read, in that
order. Dev, build and target-specific dependencies are ignored. An inline
table may span several lines when the line breaks are inside an array,
as TOML allows.
"""

import re

_HEADER_RE = re.compile(r"^\[\s*([^\[\]]+?)\s*\]$")
_KEY_RE = re.compile(r'^("?)([A-Za-z0-9_.-]+)\1\s*=\s*(.*)$')
_STRING_RE = re.compile(r'^"((?:[^"\\]|\\.)*)"$')
_INLINE_FIELD_RE = re.compile(
    r'([A-Za-z0-9_-]+)\s*=\s*("(?:[^"\\]|\\.)*"|true|false|\[[^\]]*\])'
)

_TABLES = ("workspace.dependencies", "dependencies")


class ManifestError(ValueError):
    pass


def _strip_comment(line):
    out = []
    in_str = False
    prev = ""
    for ch in line:
        if ch == '"' and prev != "\\":
            in_str = not in_str
        if ch == "#" and not in_str:
            break
        out.append(ch)
        prev = ch
    return "".join(out).strip()


def _brace_depth(text):
    depth, in_str, prev = 0, False, ""
    for ch in text:
        if ch == '"' and prev != "\\":
            in_str = not in_str
        elif not in_str:
            if ch in "{[":
                depth += 1
            elif ch in "}]":
                depth -= 1
        prev = ch
    return depth


def _unquote(value):
    m = _STRING_RE.match(value)
    return m.group(1) if m else None


def _parse_inline(value):
    if not (value.startswith("{") and value.endswith("}")):
        raise ManifestError(f"unsupported dependency value: {value}")
    fields = {}
    for key, raw in _INLINE_FIELD_RE.findall(value[1:-1]):
        if raw in ("true", "false"):
            fields[key] = raw == "true"
        elif raw.startswith("["):
            fields[key] = raw
        else:
            fields[key] = raw[1:-1]
    return fields


def _describe(fields):
    """Turn the fields of a dependency into the matrix's description."""
    if fields.get("workspace") is True:
        return {"source": "workspace"}
    if "git" in fields:
        out = {"source": "git", "git": fields["git"]}
        for ref in ("rev", "tag", "branch"):
            if ref in fields:
                out[ref] = fields[ref]
        return out
    if "path" in fields and "version" not in fields:
        return {"source": "path", "path": fields["path"]}
    if "version" in fields:
        return {"source": "registry", "req": fields["version"]}
    raise ManifestError(f"dependency without version, git or path: {fields}")


def find_dependency(text, name):
    """Return how `name` is declared, or None if it is not declared.

    The result is a dict with "source" set to "registry" (with "req"),
    "git" (with "git" and "rev", "tag" or "branch"), "path" or
    "workspace", plus "table", the table it was found in.
    """
    found = {}
    table = None
    dotted = None  # fields of a [<table>.<dep>] section being read
    dotted_table = None

    def finish_dotted():
        if dotted is not None and dotted_table not in found:
            found[dotted_table] = dotted

    pending = None  # an inline table still open at the end of a line
    for raw in text.splitlines():
        line = _strip_comment(raw)
        if pending is not None:
            pending += " " + line
            if _brace_depth(pending) > 0:
                continue
            line, pending = pending, None
        elif not line:
            continue
        key = _KEY_RE.match(line)
        if key and key.group(3).strip().startswith("{") and _brace_depth(line) > 0:
            pending = line
            continue
        if line.startswith("[["):
            finish_dotted()
            dotted = None
            table = None
            continue
        header = _HEADER_RE.match(line)
        if header:
            finish_dotted()
            dotted = None
            table = header.group(1).replace(" ", "")
            for t in _TABLES:
                if table == f"{t}.{name}":
                    dotted, dotted_table = {"package": name}, t
            continue
        key = _KEY_RE.match(line)
        if not key:
            continue
        k, value = key.group(2), key.group(3).strip()
        if dotted is not None:
            if value in ("true", "false"):
                dotted[k] = value == "true"
            else:
                s = _unquote(value)
                if s is not None:
                    dotted[k] = s
            continue
        if table not in _TABLES or table in found:
            continue
        if value.startswith("{"):
            fields = _parse_inline(value)
            dep = fields.get("package", k)
            if dep == name:
                found[table] = fields
        elif k == name:
            s = _unquote(value)
            if s is None:
                raise ManifestError(f"unsupported value for {name}: {value}")
            found[table] = {"version": s}
    if pending is not None:
        raise ManifestError("unterminated inline table")
    finish_dotted()

    for t in _TABLES:
        if t in found:
            out = _describe(found[t])
            out["table"] = t
            return out
    return None
