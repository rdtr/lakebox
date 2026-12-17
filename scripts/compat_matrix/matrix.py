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

"""Build the compatibility matrix and compare it with the previous one.

The output depends only on the data read, never on the time of the run, so
an unchanged world gives a byte-identical file and no commit.
"""

import datetime

from manifest import find_dependency
from semver_req import Version, supported_majors

SCHEMA_VERSION = 1
MAJORS_WINDOW = 10
# Dependencies of DataFusion itself shown in the matrix: they move with each
# DataFusion major, and every integration must agree on them too.
CORE_DEPENDENCIES = ("arrow", "object_store", "parquet", "sqlparser")

STATUS_RANK = {"unsupported": 0, "preview": 1, "released": 2}


def _is_normal(dep):
    return dep.get("kind") in (None, "normal")


def _dep_crate(dep):
    return dep.get("package") or dep["name"]


def _stable(entries):
    """Index entries that are neither yanked nor prereleases, as (Version, entry)."""
    out = []
    for e in entries:
        if e.get("yanked"):
            continue
        v = Version(e["vers"])
        if not v.is_prerelease:
            out.append((v, e))
    out.sort(key=lambda p: p[0])
    return out


def _days(a, b):
    return (datetime.date.fromisoformat(b) - datetime.date.fromisoformat(a)).days


def build_datafusion(sources):
    entries = sources.index_entries("datafusion")
    dates = sources.publish_dates("datafusion")
    stable = _stable(entries)
    if not stable:
        raise ValueError("datafusion has no stable release")
    released = [v for v, _ in stable]
    latest, latest_entry = stable[-1]

    deps = {}
    for d in latest_entry.get("deps", []):
        name = _dep_crate(d)
        if _is_normal(d) and name in CORE_DEPENDENCIES and name not in deps:
            deps[name] = d["req"]

    majors = {}
    lowest = latest.major - MAJORS_WINDOW + 1
    for v in released:
        if v.major < lowest:
            continue
        m = majors.setdefault(v.major, {"first": v.text, "latest": v.text})
        m["latest"] = v.text
    for info in majors.values():
        info["first_published"] = dates.get(info["first"])

    info = {
        "latest": latest.text,
        "latest_published": dates.get(latest.text),
        "target_major": latest.major,
        "dependencies": deps,
        "majors": {str(k): majors[k] for k in sorted(majors)},
    }
    return info, released


def _datafusion_dep(entry):
    """The requirement on DataFusion of one crate version: (req, via) or None.

    A direct dependency on `datafusion` wins. Crates that depend only on
    DataFusion's sub-crates (datafusion-common, datafusion-catalog, ...)
    are read through the first of those by name; all of them are released
    together with the same version.
    """
    normal = [d for d in entry.get("deps", []) if _is_normal(d)]
    for d in normal:
        if _dep_crate(d) == "datafusion":
            return d["req"], "datafusion"
    subs = sorted(
        (_dep_crate(d), d["req"]) for d in normal
        if _dep_crate(d).startswith("datafusion-")
    )
    if subs:
        return subs[0][1], subs[0][0]
    return None


def _releases(entries, dates, df_released):
    out = []
    for v, e in _stable(entries):
        dep = _datafusion_dep(e)
        if dep is None:
            continue
        req, via = dep
        out.append({
            "version": v,
            "published": dates.get(v.text),
            "req": req,
            "via": via,
            "majors": supported_majors(req, df_released),
        })
    return out


def _upstream(cfg, sources, df_released, previous, refresh_pins):
    up = cfg.get("upstream")
    if not up:
        return None
    repo, branch = up["repo"], up.get("branch", "main")
    manifests = up.get("manifests", ["Cargo.toml"])
    head, head_date = sources.branch_head(repo, branch)

    def declared_at(ref):
        for path in manifests:
            dep = find_dependency(sources.file_at(repo, path, ref), "datafusion")
            if dep and dep["source"] != "workspace":
                dep["manifest"] = path
                return dep
        return None

    dep = declared_at(head)
    commit, commit_date = head, head_date
    # Keep the pinned commit while the declaration on the branch is the
    # same, so the matrix does not change with every upstream commit.
    prev = previous or {}
    same_place = prev.get("repo") == repo and prev.get("branch") == branch
    if (same_place and not refresh_pins and prev.get("commit")
            and prev.get("datafusion") == _dep_record(dep)):
        commit, commit_date = prev["commit"], prev["commit_date"]

    out = {
        "repo": repo,
        "branch": branch,
        "commit": commit,
        "commit_date": commit_date,
        "datafusion": _dep_record(dep),
        "datafusion_majors": [],
    }
    if dep and dep["source"] == "registry":
        out["datafusion_majors"] = supported_majors(dep["req"], df_released)
    return out


def _dep_record(dep):
    if dep is None:
        return None
    return {k: dep[k] for k in sorted(dep)}


def build_integration(cfg, sources, df_info, df_released, previous,
                      refresh_pins):
    entries = sources.index_entries(cfg["crate"])
    dates = sources.publish_dates(cfg["crate"])
    releases = _releases(entries, dates, df_released)
    target = df_info["target_major"]

    out = {
        "name": cfg["name"],
        "crate": cfg["crate"],
        "in_build": bool(cfg.get("in_build")),
        "latest_release": None,
        "majors": {},
    }
    if releases:
        last = releases[-1]
        out["latest_release"] = {
            "version": last["version"].text,
            "published": last["published"],
            "datafusion_req": last["req"],
            "datafusion_via": last["via"],
            "datafusion_majors": last["majors"],
        }

    highest_supported = max((m for r in releases for m in r["majors"]),
                            default=None)
    first_release = min((r["published"] for r in releases if r["published"]),
                        default=None)
    major_list = list(df_info["majors"])
    for idx, (major_text, df_major) in enumerate(df_info["majors"].items()):
        major = int(major_text)
        on = [r for r in releases if major in r["majors"]]
        if not on:
            next_first = (df_info["majors"][major_list[idx + 1]]["first_published"]
                          if idx + 1 < len(major_list) else None)
            if first_release and next_first and first_release >= next_first:
                # The crate's first release came after this major was
                # superseded: it did not exist yet, it did not skip it.
                status = "before-first-release"
            elif highest_supported is not None and highest_supported > major:
                status = "skipped"
            else:
                status = "none"
            out["majors"][major_text] = {"status": status}
            continue
        df_first = df_major["first_published"]
        # A release older than the DataFusion major can match an open
        # requirement such as ">=54"; it is not counted as following it.
        after = [r for r in on if r["published"] and df_first
                 and r["published"] >= df_first]
        first = min(after or on, key=lambda r: (r["published"] or "", r["version"]))
        lag = None
        if first["published"] and df_first:
            lag = max(0, _days(df_first, first["published"]))
        out["majors"][major_text] = {
            "status": "released",
            "first": first["version"].text,
            "first_published": first["published"],
            "latest": max(r["version"] for r in on).text,
            "lag_days": lag,
        }

    prev_up = (previous or {}).get("upstream")
    out["upstream"] = _upstream(cfg, sources, df_released, prev_up, refresh_pins)
    out["target"] = _target_status(out, target)
    return out


def _target_status(entry, target):
    on_target = entry["majors"].get(str(target), {})
    if on_target.get("status") == "released":
        return {"status": "released", "source": "crates.io",
                "version": on_target["latest"]}
    up = entry.get("upstream")
    if up and target in up["datafusion_majors"]:
        return {"status": "preview", "source": "git",
                "repository": f"https://github.com/{up['repo']}",
                "rev": up["commit"]}
    return {"status": "unsupported", "reason": _unsupported_reason(entry, up)}


def _unsupported_reason(entry, up):
    parts = []
    rel = entry.get("latest_release")
    if rel:
        majors = ", ".join(str(m) for m in rel["datafusion_majors"]) or "none released"
        parts.append(f"latest release {rel['version']} is on DataFusion {majors}")
    else:
        parts.append("no release depends on DataFusion")
    if up:
        dep = up["datafusion"]
        if dep is None:
            parts.append(f"{up['branch']} does not declare datafusion")
        elif dep["source"] == "registry":
            majors = ", ".join(str(m) for m in up["datafusion_majors"])
            parts.append(f"{up['branch']} requires {dep['req']}"
                         + (f" (DataFusion {majors})" if majors
                            else " (not released yet)"))
        else:
            parts.append(f"{up['branch']} takes datafusion from {dep['source']}")
    return "; ".join(parts)


def _common_major(integrations, df_info, with_preview):
    in_build = [i for i in integrations.values() if i["in_build"]]
    if not in_build:
        return None
    for major_text in sorted(df_info["majors"], key=int, reverse=True):
        major = int(major_text)

        def ok(i):
            if i["majors"].get(major_text, {}).get("status") == "released":
                return True
            up = i.get("upstream")
            return with_preview and up is not None and major in up["datafusion_majors"]

        if all(ok(i) for i in in_build):
            return major
    return None


def build_matrix(config, sources, previous=None, refresh_pins=False):
    df_info, df_released = build_datafusion(sources)
    prev_integrations = (previous or {}).get("integrations", {})
    integrations = {}
    for cfg in sorted(config["integrations"], key=lambda c: c["key"]):
        integrations[cfg["key"]] = build_integration(
            cfg, sources, df_info, df_released,
            prev_integrations.get(cfg["key"]), refresh_pins)
    return {
        "schema_version": SCHEMA_VERSION,
        "release_line": "edge",
        "datafusion": df_info,
        "integrations": integrations,
        "summary": {
            "target_major": df_info["target_major"],
            "in_build": {k: i["target"]["status"]
                         for k, i in integrations.items() if i["in_build"]},
            "newest_common_major_released": _common_major(
                integrations, df_info, with_preview=False),
            "newest_common_major_with_preview": _common_major(
                integrations, df_info, with_preview=True),
        },
    }


def _version_tuple(text):
    v = Version(text)
    return (v.major, v.minor, v.patch)


def compare(previous, current):
    """Events between two matrices.

    Returns a list of dicts with "type", "message" and "dispatch". Only a
    new DataFusion major or minor, and an in-build integration that becomes
    available on the target major, ask for a bump.
    """
    if not previous:
        return [{"type": "bootstrap", "dispatch": False,
                 "message": "no previous matrix; nothing to compare"}]
    if previous.get("schema_version") != current["schema_version"]:
        return [{"type": "schema-change", "dispatch": False,
                 "message": "schema version changed; not comparing"}]

    events = []
    old = previous["datafusion"]["latest"]
    new = current["datafusion"]["latest"]
    o, n = _version_tuple(old), _version_tuple(new)
    if n > o:
        if n[0] != o[0]:
            kind, dispatch = "datafusion-major", True
        elif n[1] != o[1]:
            kind, dispatch = "datafusion-minor", True
        else:
            kind, dispatch = "datafusion-patch", False
        events.append({"type": kind, "dispatch": dispatch,
                       "message": f"DataFusion {old} -> {new}"})
    elif n < o:
        events.append({"type": "datafusion-regression", "dispatch": False,
                       "message": f"latest DataFusion went back from {old} to {new} "
                                  "(yanked?)"})

    same_target = (previous["datafusion"]["target_major"]
                   == current["datafusion"]["target_major"])
    prev_int = previous.get("integrations", {})
    for key, cur in current["integrations"].items():
        before = prev_int.get(key)
        if before is None:
            events.append({"type": "integration-added", "dispatch": False,
                           "message": f"{key}: now tracked"})
            continue
        if not same_target:
            continue  # the DataFusion event covers it
        b, a = before["target"], cur["target"]
        rb, ra = STATUS_RANK[b["status"]], STATUS_RANK[a["status"]]
        label = f"{key} ({'in build' if cur['in_build'] else 'tracked only'})"
        if ra > rb:
            events.append({
                "type": "integration-catchup", "dispatch": cur["in_build"],
                "message": f"{label}: {b['status']} -> {a['status']}"
                           f"{_detail(a)} on DataFusion "
                           f"{current['datafusion']['target_major']}"})
        elif ra < rb:
            events.append({"type": "integration-regression", "dispatch": False,
                           "message": f"{label}: {b['status']} -> {a['status']}"})
        elif a.get("version") != b.get("version") or a.get("rev") != b.get("rev"):
            events.append({"type": "integration-update", "dispatch": False,
                           "message": f"{label}: {b['status']}{_detail(b)} -> "
                                      f"{a['status']}{_detail(a)}"})
    for key in prev_int:
        if key not in current["integrations"]:
            events.append({"type": "integration-removed", "dispatch": False,
                           "message": f"{key}: no longer tracked"})
    return events


def _detail(target):
    if target.get("version"):
        return f" {target['version']}"
    if target.get("rev"):
        return f" @{target['rev'][:12]}"
    return ""
