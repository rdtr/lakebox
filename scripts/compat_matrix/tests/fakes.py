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

"""A fake crates.io and GitHub, answering the same URLs as the real ones.

The responses have the shape of the real ones (sparse index lines, the
paginated versions API, the commits and contents APIs), trimmed to the
fields the script reads.
"""

import copy
import json
import urllib.parse

from sources import CRATES_API, CRATES_INDEX, GITHUB_API, FetchError, _index_path

PAGE_SIZE = 3  # small, so the tests go through pagination


class FakeWorld:
    def __init__(self):
        self.crates = {}  # name -> list of version dicts
        self.repos = {}   # repo -> {"branches": {b: sha}, "commits": {sha: (date, files)}}
        self.fail = set()  # URLs that answer with an error

    def publish(self, crate, vers, date, deps=None, yanked=False, dev_deps=None):
        """deps: {name: req} or {name: (req, package)} for a renamed one."""
        deps_out = []
        for name, req in (deps or {}).items():
            d = {"name": name, "req": req, "kind": "normal", "optional": False}
            if isinstance(req, tuple):
                d["req"], d["package"] = req
            deps_out.append(d)
        for name, req in (dev_deps or {}).items():
            deps_out.append({"name": name, "req": req, "kind": "dev",
                             "optional": False})
        self.crates.setdefault(crate, []).append(
            {"vers": vers, "date": date, "deps": deps_out, "yanked": yanked})

    def yank(self, crate, vers):
        for v in self.crates[crate]:
            if v["vers"] == vers:
                v["yanked"] = True

    def commit(self, repo, branch, sha, date, files):
        r = self.repos.setdefault(repo, {"branches": {}, "commits": {}})
        r["commits"][sha] = (date, dict(files))
        r["branches"][branch] = sha

    def copy(self):
        return copy.deepcopy(self)


class FakeTransport:
    def __init__(self, world):
        self.world = world
        self.calls = []

    def get(self, url, accept=None):
        self.calls.append(url)
        if url in self.world.fail:
            raise FetchError(f"GET {url} failed: simulated")
        if url.startswith(CRATES_INDEX + "/"):
            return self._index(url)
        if url.startswith(CRATES_API + "/crates/"):
            return self._versions(url)
        if url.startswith(GITHUB_API + "/repos/"):
            return self._github(url, accept)
        raise FetchError(f"GET {url} failed: unknown URL in fake")

    def _crate_by_index_path(self, path):
        for name in self.world.crates:
            if _index_path(name) == path:
                return name
        return None

    def _index(self, url):
        name = self._crate_by_index_path(url[len(CRATES_INDEX) + 1:])
        if name is None:
            raise FetchError(f"GET {url} failed: HTTP Error 404")
        lines = []
        for v in self.world.crates[name]:
            lines.append(json.dumps({"name": name, "vers": v["vers"],
                                     "deps": v["deps"], "yanked": v["yanked"]}))
        return "\n".join(lines) + "\n"

    def _versions(self, url):
        parsed = urllib.parse.urlparse(url)
        name = parsed.path.split("/")[4]
        query = urllib.parse.parse_qs(parsed.query)
        if name not in self.world.crates:
            raise FetchError(f"GET {url} failed: HTTP Error 404")
        # The real API returns newest first and pages with an opaque cursor.
        versions = list(reversed(self.world.crates[name]))
        start = int(query.get("seek", ["0"])[0])
        page = versions[start:start + PAGE_SIZE]
        more = start + PAGE_SIZE < len(versions)
        return json.dumps({
            "versions": [{"num": v["vers"], "created_at": v["date"] + "T12:00:00.000Z",
                          "yanked": v["yanked"]} for v in page],
            "meta": {"total": len(versions),
                     "next_page": f"?per_page=100&seek={start + PAGE_SIZE}"
                     if more else None},
        })

    def _github(self, url, accept):
        parsed = urllib.parse.urlparse(url)
        parts = parsed.path.split("/")  # '', repos, owner, name, kind, rest...
        repo = f"{parts[2]}/{parts[3]}"
        r = self.world.repos.get(repo)
        if r is None:
            raise FetchError(f"GET {url} failed: HTTP Error 404")
        if parts[4] == "commits":
            sha = r["branches"][parts[5]]
            date = r["commits"][sha][0]
            return json.dumps({"sha": sha,
                               "commit": {"committer": {"date": date + "T00:00:00Z"}}})
        if parts[4] == "contents":
            assert accept == "application/vnd.github.raw"
            path = "/".join(parts[5:])
            ref = urllib.parse.parse_qs(parsed.query)["ref"][0]
            files = r["commits"][ref][1]
            if path not in files:
                raise FetchError(f"GET {url} failed: HTTP Error 404")
            return files[path]
        raise FetchError(f"GET {url} failed: unknown GitHub URL in fake")


def cargo_toml(req=None, git=None):
    """A workspace manifest that declares datafusion one way or another."""
    if git:
        dep = f'datafusion = {{ git = "{git}", rev = "abc" }}'
    else:
        dep = f'datafusion = {{ version = "{req}", default-features = false }}'
    return ("[workspace]\nmembers = [\"crates/a\"]\n\n"
            "[workspace.dependencies]\n"
            f"{dep}\n"
            'arrow = "60"\n')
