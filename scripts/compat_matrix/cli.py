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

"""Command line: regenerate the matrix, report what changed."""

import argparse
import json
import os
import sys
from pathlib import Path

from manifest import ManifestError
from matrix import build_matrix, compare
from render import render
from sources import DEFAULT_USER_AGENT, FetchError, HttpTransport, Sources

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent


def dump_json(data):
    return json.dumps(data, indent=2, sort_keys=True) + "\n"


def _read(path):
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None


def _one_line(text):
    return " ".join(text.split())


def run(config, sources, json_path, md_path, refresh_pins=False, dry_run=False,
        log=print):
    """Regenerate both files. Returns (changed, events, matrix)."""
    old_json = _read(json_path)
    previous = json.loads(old_json) if old_json else None
    matrix = build_matrix(config, sources, previous, refresh_pins)
    new_json, new_md = dump_json(matrix), render(matrix)
    changed = new_json != old_json or new_md != _read(md_path)
    events = compare(previous, matrix)
    if changed and not dry_run:
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(new_json, encoding="utf-8")
        md_path.write_text(new_md, encoding="utf-8")
    for e in events:
        flag = " [dispatch]" if e["dispatch"] else ""
        log(f"event {e['type']}{flag}: {e['message']}")
    log(f"matrix {'changed' if changed else 'unchanged'}"
        f"{' (dry run, nothing written)' if dry_run and changed else ''}")
    return changed, events, matrix


def github_outputs(changed, events, matrix):
    dispatch = [e for e in events if e["dispatch"]]
    return {
        "changed": "true" if changed else "false",
        "dispatch": "true" if dispatch else "false",
        "target_version": matrix["datafusion"]["latest"],
        "reason": _one_line("; ".join(e["message"] for e in dispatch)),
        "summary": _one_line("; ".join(e["message"] for e in events
                                       if e["type"] != "bootstrap")),
    }


def main(argv=None):
    p = argparse.ArgumentParser(prog="compat_matrix", description=__doc__)
    p.add_argument("--config", type=Path, default=HERE / "integrations.json")
    p.add_argument("--json", type=Path, default=REPO / "docs" / "compat-matrix.json")
    p.add_argument("--markdown", type=Path, default=REPO / "docs" / "compat-matrix.md")
    p.add_argument("--refresh-pins", action="store_true",
                   help="move preview pins to the head of the upstream branch")
    p.add_argument("--dry-run", action="store_true", help="write nothing")
    p.add_argument("--github-output", type=Path,
                   help="append step outputs here (GitHub Actions $GITHUB_OUTPUT)")
    args = p.parse_args(argv)

    config = json.loads(args.config.read_text(encoding="utf-8"))
    transport = HttpTransport(
        user_agent=os.environ.get("COMPAT_MATRIX_USER_AGENT") or DEFAULT_USER_AGENT,
        github_token=os.environ.get("GITHUB_TOKEN") or None,
    )
    try:
        changed, events, matrix = run(
            config, Sources(transport), args.json, args.markdown,
            refresh_pins=args.refresh_pins, dry_run=args.dry_run)
    except (FetchError, ManifestError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if args.github_output:
        with args.github_output.open("a", encoding="utf-8") as f:
            for k, v in github_outputs(changed, events, matrix).items():
                f.write(f"{k}={v}\n")
    return 0
