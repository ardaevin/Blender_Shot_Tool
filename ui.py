"""N-panel UI for the Shot Tool (3D Viewport sidebar, tab 'Shot Tool')."""

import bpy
from bpy.types import Panel

from . import store, naming

_STATUS_LABEL = {
    "MISSING_FOLDER": "Missing Folder",
    "UNMAPPED_FILM": "Unmapped Film",
}


class _ShotToolPanel:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Shot Tool"


class SHOTTOOL_PT_database(_ShotToolPanel, Panel):
    bl_idname = "SHOTTOOL_PT_database"
    bl_label = "Project Database"

    def draw(self, context):
        s = context.window_manager.shot_tool
        layout = self.layout

        layout.prop(s, "db_folder")
        layout.operator("shottool.rescan_db", icon="FILE_REFRESH")

        box = layout.box()
        box.label(text="Register / Import Project CSV", icon="COLLECTION_NEW")
        col = box.column(align=True)
        col.prop(s, "csv_source")
        col.prop(s, "root_path")
        box.operator("shottool.import_csv", icon="IMPORT")

        p = store.project_by_stem(s.project)
        if p:
            box = layout.box()
            box.label(text="Active: %s" % p["project_name"], icon="FILE_TICK")
            col = box.column(align=True)
            col.label(text="Type: %s   Code: %s"
                      % (p.get("type", "?"), p.get("code", "?")))
            col.label(text="%s fps   %s×%s   %d shot(s)"
                      % (p.get("fps"), p.get("res_x"), p.get("res_y"),
                         len(p.get("shots", []))))
            if p.get("type") == "COMMERCIAL" and p.get("films"):
                films = ", ".join("%s=%s" % (k, v)
                                  for k, v in sorted(p["films"].items()))
                col.label(text="Films: %s" % films)


class SHOTTOOL_PT_browser(_ShotToolPanel, Panel):
    bl_idname = "SHOTTOOL_PT_browser"
    bl_label = "Shot Browser"

    def draw(self, context):
        s = context.window_manager.shot_tool
        layout = self.layout

        if not store.projects:
            layout.label(text="No projects in the database yet", icon="INFO")
            return

        p = store.project_by_stem(s.project)
        lvl2_label = "Film" if p and p.get("type") == "COMMERCIAL" else "Episode"

        col = layout.column(align=True)
        col.prop(s, "project")
        col.prop(s, "episode", text=lvl2_label)
        col.prop(s, "scene")
        col.prop(s, "shot")

        row = store.row_by_name(s.shot)
        if row is None:
            layout.label(text="No shots for this selection", icon="ERROR")
            return

        if s.shot_note:
            layout.label(text=s.shot_note,
                         icon="ERROR" if row["warn"] else "INFO")

        # Selected-shot info: duration / lens / latest version on disk
        box = layout.box()
        col = box.column(align=True)
        col.label(text="Duration: %d frames" % row["duration"], icon="TIME")
        col.label(text="Lens: %g mm" % row["lens"], icon="CAMERA_DATA")
        col.label(text="Version: %s" % naming.format_version(s.shot_version),
                  icon="FILE_BLEND")

        ready = s.shot_status == "READY"
        col = layout.column(align=True)
        col.enabled = ready
        col.operator("shottool.create_shot", icon="ADD")
        col.operator("shottool.save_as_shot", icon="COPYDOWN")
        col.operator("shottool.open_shot", icon="FILEBROWSER")
        if not ready and s.shot_status:
            layout.label(text="Blocked: %s"
                         % _STATUS_LABEL.get(s.shot_status, s.shot_status),
                         icon="CANCEL")


class SHOTTOOL_PT_version(_ShotToolPanel, Panel):
    bl_idname = "SHOTTOOL_PT_version"
    bl_label = "Versioning"

    def draw(self, context):
        s = context.window_manager.shot_tool
        layout = self.layout

        # Current open blend file on top
        blendpath = bpy.data.filepath
        if blendpath:
            layout.label(text=bpy.path.basename(blendpath), icon="FILE_BLEND")
        else:
            layout.label(text="Unsaved file", icon="ERROR")

        # Selected-shot frame range / lens below it
        row = store.row_by_name(s.shot)
        if row is not None:
            end = 1001 + row["duration"] - 1
            layout.label(text="%d frames (1001–%d) · %g mm"
                         % (row["duration"], end, row["lens"]), icon="TIME")

        layout.operator("shottool.save_incremental", icon="DUPLICATE")
