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

"""Read crates.io and GitHub.

Every network call goes through a `Transport`, so the tests replace it with
recorded responses. Any failure raises `FetchError`: the matrix is never
written from partial data, since a missing answer would look like a change.
"""

import json
import time
import urllib.error
import urllib.parse
import urllib.request

CRATES_API = "https://crates.io/api/v1"
CRATES_INDEX = "https://index.crates.io"
GITHUB_API = "https://api.github.com"

DEFAULT_USER_AGENT = "compat-matrix-script/1"


class FetchError(RuntimeError):
    pass


class HttpTransport:
    """urllib with a User-Agent, retries, and a pause between crates.io calls.

    crates.io asks crawlers for at most one request per second and for a
    User-Agent that identifies them. The workflow sets one that names the
    repository; the default is generic.
    """

    def __init__(self, user_agent=DEFAULT_USER_AGENT, github_token=None,
                 retries=3, crates_interval=1.0, timeout=30):
        self.user_agent = user_agent
        self.github_token = github_token
        self.retries = retries
        self.crates_interval = crates_interval
        self.timeout = timeout
        self._last_crates_call = 0.0

    def get(self, url, accept=None):
        headers = {"User-Agent": self.user_agent}
        if accept:
            headers["Accept"] = accept
        host = urllib.parse.urlparse(url).hostname or ""
        if host == "api.github.com" and self.github_token:
            headers["Authorization"] = f"Bearer {self.github_token}"
        crates = host.endswith("crates.io")
        last_error = None
        for attempt in range(self.retries):
            if crates:
                wait = self._last_crates_call + self.crates_interval - time.monotonic()
                if wait > 0:
                    time.sleep(wait)
            try:
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    return resp.read().decode("utf-8")
            except urllib.error.HTTPError as e:
                last_error = e
                if e.code not in (429, 500, 502, 503, 504):
                    break
            except (urllib.error.URLError, TimeoutError) as e:
                last_error = e
            finally:
                if crates:
                    self._last_crates_call = time.monotonic()
            time.sleep(2 ** attempt)
        raise FetchError(f"GET {url} failed: {last_error}")


def _index_path(name):
    name = name.lower()
    if len(name) <= 2:
        return f"{len(name)}/{name}"
    if len(name) == 3:
        return f"3/{name[0]}/{name}"
    return f"{name[0:2]}/{name[2:4]}/{name}"


class Sources:
    def __init__(self, transport):
        self.t = transport

    def index_entries(self, crate):
        """All versions of a crate from the sparse index, one dict each."""
        body = self.t.get(f"{CRATES_INDEX}/{_index_path(crate)}")
        entries = []
        for line in body.splitlines():
            line = line.strip()
            if line:
                entries.append(json.loads(line))
        if not entries:
            raise FetchError(f"no index entries for {crate}")
        return entries

    def publish_dates(self, crate):
        """Map version -> publish date (YYYY-MM-DD, UTC) from the API."""
        dates = {}
        url = f"{CRATES_API}/crates/{crate}/versions?per_page=100"
        while url:
            data = json.loads(self.t.get(url))
            for v in data.get("versions", []):
                dates[v["num"]] = v["created_at"][:10]
            next_page = (data.get("meta") or {}).get("next_page")
            url = (f"{CRATES_API}/crates/{crate}/versions{next_page}"
                   if next_page else None)
        return dates

    def branch_head(self, repo, branch):
        """(commit sha, commit date) of a branch's head."""
        data = json.loads(self.t.get(f"{GITHUB_API}/repos/{repo}/commits/{branch}"))
        return data["sha"], data["commit"]["committer"]["date"][:10]

    def file_at(self, repo, path, ref):
        """Raw content of a file at a commit."""
        return self.t.get(
            f"{GITHUB_API}/repos/{repo}/contents/{path}?ref={ref}",
            accept="application/vnd.github.raw",
        )
