"""The project database: one master JSON per project in the database folder.

CSVs are *imports* merged into the JSON; a copy of every imported CSV is
archived under ``_csv_archive``. The database folder is the ONLY place
(besides existing shot Scene folders) the tool writes to.
"""

import os
import json
import re
import shutil
import time

ARCHIVE_DIRNAME = "_csv_archive"


def stem_from_name(name):
    """Filesystem-safe stem from a project name."""
    return re.sub(r'[^A-Za-z0-9_\-]+', '_', (name or "").strip()).strip('_')


def _read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def scan_projects(db_folder):
    """Return the projects found in the database folder (full data)."""
    out = []
    if not db_folder or not os.path.isdir(db_folder):
        return out
    for f in sorted(os.listdir(db_folder)):
        if not f.lower().endswith(".json"):
            continue
        data = _read_json(os.path.join(db_folder, f))
        if not isinstance(data, dict) or "root_path" not in data:
            continue
        data["stem"] = f[:-5]
        data.setdefault("project_name", data["stem"])
        data.setdefault("type", "SHOW")
        data.setdefault("code", "")
        data.setdefault("fps", 25)
        data.setdefault("res_x", 1920)
        data.setdefault("res_y", 1080)
        data.setdefault("films", {})
        data.setdefault("shots", [])
        out.append(data)
    return out


def save_project(db_folder, stem, data):
    """Write ``<stem>.json``. Raises OSError."""
    data = {k: v for k, v in data.items() if k != "stem"}
    p = os.path.join(db_folder, stem + ".json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    return p


def archive_csv(db_folder, stem, csv_src):
    """Copy the imported CSV into <db>/_csv_archive/. Returns path or None."""
    try:
        adir = os.path.join(db_folder, ARCHIVE_DIRNAME)
        os.makedirs(adir, exist_ok=True)
        base = os.path.basename(csv_src)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        dst = os.path.join(adir, "%s_%s_%s" % (stem, stamp, base))
        shutil.copyfile(csv_src, dst)
        return dst
    except OSError:
        return None


def merge_import(existing, details, films, resolved_rows):
    """Merge one CSV import into a project. Returns (data, report).

    - New shots are appended; duplicate names are skipped (listed in report).
    - New FILM mappings are added; re-mapping an existing number is skipped
      with a warning (existing kept).
    - Detail fields update only when present in the CSV.
    """
    data = dict(existing) if existing else {
        "project_name": "", "type": "", "code": "",
        "root_path": "", "fps": 25, "res_x": 1920, "res_y": 1080,
        "films": {}, "shots": [],
    }
    report = {"new": 0, "dups": [], "film_conflicts": []}

    for key in ("project_name", "type", "code", "fps", "res_x", "res_y"):
        if key in details and details[key] != "":
            data[key] = details[key]

    fmap = dict(data.get("films", {}))
    for num, name in films.items():
        if num in fmap and fmap[num] != name:
            report["film_conflicts"].append(
                "%s stays %s (CSV wanted %s)" % (num, fmap[num], name))
        else:
            fmap[num] = name
    data["films"] = fmap

    have = {s["name"] for s in data.get("shots", [])}
    shots = list(data.get("shots", []))
    for r in resolved_rows:
        if r["name"] in have:
            report["dups"].append(r["name"])
            continue
        have.add(r["name"])
        shots.append({
            "name": r["name"],
            "duration": r["duration"],
            "lens": r["lens"],
            "note": r["note"],
            "warn": r["warn"],
        })
        report["new"] += 1
    data["shots"] = shots
    return data, report
