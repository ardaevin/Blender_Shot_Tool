"""Shot Tool — create and version shot .blend files across multiple projects.

Projects are registered in a central database folder (one CSV + JSON per
project). A cascading Project → Episode → Scene → Shot browser switches
context with one click. The tool only ever writes into the database folder
and into an existing ``<root>/Episodes/EP###/SCN###/Shots/<shot>/Scene``
folder. It never creates the Episodes / EP### / SCN### / Shots / <shot>
hierarchy — that is made by another application.
"""

import bpy
from bpy.app.handlers import persistent

from . import properties, operators, ui, store

_classes = (
    properties.ShotToolSettings,
    operators.SHOTTOOL_OT_rescan_db,
    operators.SHOTTOOL_OT_import_csv,
    operators.SHOTTOOL_OT_create_shot,
    operators.SHOTTOOL_OT_save_as_shot,
    operators.SHOTTOOL_OT_open_shot,
    operators.SHOTTOOL_OT_save_incremental,
    ui.SHOTTOOL_PT_database,
    ui.SHOTTOOL_PT_browser,
    ui.SHOTTOOL_PT_version,
)


def _init_ui_state():
    """Scan the database and load the active project (deferred: timers may
    write properties, register()/draw() may not)."""
    try:
        wm = bpy.context.window_manager
        if wm is None or not hasattr(wm, "shot_tool"):
            return None
        s = wm.shot_tool
        if not store.scanned:
            store.scan_projects(properties.get_db_folder())
        if store.projects:
            properties.on_project_changed(s, bpy.context)
        # Restore the browser selection after Open Shot re-loaded the file.
        sel = store.pending_selection
        if sel:
            store.pending_selection = None
            if store.project_by_stem(sel["project"]):
                if s.project != sel["project"]:
                    s.project = sel["project"]
                if sel["episode"] in store.level2_ids():
                    s.episode = sel["episode"]
                if sel["scene"] in store.scene_ids(s.episode):
                    s.scene = sel["scene"]
                if sel["shot"] in store.shot_ids(s.episode, s.scene):
                    s.shot = sel["shot"]
    except Exception:
        pass
    return None


@persistent
def _on_load_post(_dummy):
    # WindowManager properties reset on file load; rebuild the browser state.
    bpy.app.timers.register(_init_ui_state, first_interval=0.2)


def register():
    for cls in _classes:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.shot_tool = bpy.props.PointerProperty(
        type=properties.ShotToolSettings
    )
    bpy.app.handlers.load_post.append(_on_load_post)
    bpy.app.timers.register(_init_ui_state, first_interval=0.2)


def unregister():
    if _on_load_post in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load_post)
    if hasattr(bpy.types.WindowManager, "shot_tool"):
        del bpy.types.WindowManager.shot_tool
    for cls in reversed(_classes):
        bpy.utils.unregister_class(cls)
