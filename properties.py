"""PropertyGroup + dynamic enums for the Shot Tool.

The database folder path persists in Blender's own user config
(``<config>/shot_tool/settings.json``) so it survives sessions without the
tool writing anything into a project tree. Everything else is transient
WindowManager state rebuilt from the database folder.
"""

import os
import json

import bpy
from bpy.props import StringProperty, EnumProperty, IntProperty

from . import store, naming

_PLACEHOLDER = [("NONE", "–", "")]

_db_cache = {"loaded": False, "value": ""}


def _settings_path():
    cfg = bpy.utils.user_resource("CONFIG", path="shot_tool", create=True)
    return os.path.join(cfg, "settings.json")


def get_db_folder():
    if not _db_cache["loaded"]:
        try:
            with open(_settings_path(), "r", encoding="utf-8") as f:
                _db_cache["value"] = json.load(f).get("db_folder", "")
        except (OSError, ValueError):
            pass
        _db_cache["loaded"] = True
    return _db_cache["value"]


def _get_db(self):
    return get_db_folder()


def _set_db(self, value):
    _db_cache["value"] = value
    _db_cache["loaded"] = True
    try:
        with open(_settings_path(), "w", encoding="utf-8") as f:
            json.dump({"db_folder": value}, f, indent=2)
    except OSError:
        pass
    store.scan_projects(value)


def _ensure_scanned():
    if not store.scanned:
        store.scan_projects(get_db_folder())


# ---------------------------------------------------------------- enum items

def _project_items(self, context):
    _ensure_scanned()
    store.proj_items = [
        (p["stem"],
         "%s (%s)" % (p["project_name"], p["code"]) if p["code"]
         else p["project_name"],
         p["root_path"])
        for p in store.projects
    ] or _PLACEHOLDER
    return store.proj_items


def _level2_items(self, context):
    p = store.project_by_stem(self.project)
    commercial = bool(p) and p.get("type") == "COMMERCIAL"
    films = p.get("films", {}) if p else {}
    items = []
    for g1 in store.level2_ids():
        if commercial:
            label = films.get(g1, "%s (unmapped)" % g1)
        else:
            label = "EP%s" % g1
        items.append((g1, label, ""))
    store.lvl2_items = items or _PLACEHOLDER
    return store.lvl2_items


def _scene_items(self, context):
    store.scn_items = [(c, "SCN%s" % c, "")
                       for c in store.scene_ids(self.episode)] or _PLACEHOLDER
    return store.scn_items


def _shot_items(self, context):
    store.shot_items = [(n, n, "")
                        for n in store.shot_ids(self.episode, self.scene)] \
        or _PLACEHOLDER
    return store.shot_items


# ------------------------------------------------------- cascading updates
# Each level resets the one below to its first entry. When the value happens
# to be unchanged Blender does not fire the update, so cascade explicitly.

def on_project_changed(self, context):
    p = store.project_by_stem(self.project)
    if p is None:
        if store.projects:
            self.project = store.projects[0]["stem"]  # re-fires this update
            return
        store.clear_rows()
        _cascade_level2(self, context)
        return
    self.root_path = p["root_path"]
    store.load_rows(p)
    _cascade_level2(self, context)


def _cascade_level2(self, context):
    ids = store.level2_ids()
    val = ids[0] if ids else "NONE"
    if self.episode != val:
        self.episode = val
    else:
        on_level2_changed(self, context)


def on_level2_changed(self, context):
    scns = store.scene_ids(self.episode)
    val = scns[0] if scns else "NONE"
    if self.scene != val:
        self.scene = val
    else:
        on_scene_changed(self, context)


def on_scene_changed(self, context):
    shots = store.shot_ids(self.episode, self.scene)
    val = shots[0] if shots else "NONE"
    if self.shot != val:
        self.shot = val
    else:
        on_shot_changed(self, context)


def on_shot_changed(self, context):
    row = store.row_by_name(self.shot)
    p = store.project_by_stem(self.project)
    if row is None or p is None:
        self.shot_status = ""
        self.shot_note = ""
        self.shot_version = 0
        return
    version = 0
    scene_root = naming.scene_root_for(p, row["g1"], row["g2"])
    if scene_root is None:
        self.shot_status = "UNMAPPED_FILM"
    elif os.path.isdir(naming.shot_folder(scene_root, row["name"])):
        self.shot_status = "READY"
        version = naming.find_max_version(
            naming.scene_dir(scene_root, row["name"]), row["name"])
    else:
        self.shot_status = "MISSING_FOLDER"
    self.shot_note = row["note"]
    self.shot_version = version


class ShotToolSettings(bpy.types.PropertyGroup):
    db_folder: StringProperty(
        name="Database Folder",
        description="Central folder holding the per-project master files",
        subtype="DIR_PATH", get=_get_db, set=_set_db,
    )

    # Register / Import form
    csv_source: StringProperty(
        name="Shot List CSV",
        description="Project CSV to import (details block + shot table); "
                    "a copy is archived in the database",
        subtype="FILE_PATH",
    )
    root_path: StringProperty(
        name="Project Root",
        description="e.g. T:\\PROJECTS\\PROJECT_A",
        subtype="DIR_PATH",
    )

    # Cascading browser (episode doubles as the film number for commercials)
    project: EnumProperty(name="Project", items=_project_items,
                          update=on_project_changed)
    episode: EnumProperty(name="Episode", items=_level2_items,
                          update=on_level2_changed)
    scene: EnumProperty(name="Scene", items=_scene_items,
                        update=on_scene_changed)
    shot: EnumProperty(name="Shot", items=_shot_items,
                       update=on_shot_changed)

    shot_status: StringProperty()
    shot_note: StringProperty()
    shot_version: IntProperty(default=0)   # latest version on disk, 0 = none
