"""Module-level runtime cache for the Shot Tool.

Holds the scanned project list (full JSON data) and the active project's
parsed shot rows. Survives .blend file loads (module state). No ``bpy`` here.
"""

from . import config, naming

scanned = False
db_folder = ""
projects = []      # full project dicts from config.scan_projects (incl. stem)
rows = []          # active project's shots: {name, g1, g2, duration, lens, note, warn}
pending_selection = None   # browser selection to restore after a file open

# Enum item tuples must stay referenced at module level (Blender does not keep
# strings returned from items callbacks alive).
proj_items = []
lvl2_items = []
scn_items = []
shot_items = []


def scan_projects(folder):
    global scanned, db_folder, projects
    db_folder = folder or ""
    projects = config.scan_projects(db_folder)
    scanned = True


def project_by_stem(stem):
    for p in projects:
        if p["stem"] == stem:
            return p
    return None


def load_rows(project):
    """Parse the project's stored shots into browser rows."""
    global rows
    rows = []
    for s in project.get("shots", []):
        parsed = naming.parse_shotname(s["name"])
        if parsed is None:
            continue
        rows.append({
            "name": s["name"],
            "g1": parsed["episode"],   # episode digits / film number
            "g2": parsed["scene"],
            "duration": int(s.get("duration", naming.DEFAULT_DURATION)),
            "lens": float(s.get("lens", naming.DEFAULT_LENS)),
            "note": s.get("note", ""),
            "warn": bool(s.get("warn", False)),
        })


def clear_rows():
    global rows
    rows = []


def level2_ids():
    return sorted({r["g1"] for r in rows})


def scene_ids(g1):
    return sorted({r["g2"] for r in rows if r["g1"] == g1})


def shot_ids(g1, g2):
    return sorted(r["name"] for r in rows
                  if r["g1"] == g1 and r["g2"] == g2)


def row_by_name(name):
    for r in rows:
        if r["name"] == name:
            return r
    return None
