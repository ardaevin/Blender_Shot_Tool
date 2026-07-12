"""Operators: import project CSV, rescan database, create shot, save-as, increment."""

import os

import bpy
from bpy.types import Operator

from . import naming, csvio, config, validation, store, properties


def _settings(context):
    return context.window_manager.shot_tool


def _active_project_and_row(context):
    """Return (project, row, error) for the current dropdown selection.

    Requires the selected shot to be READY (folder present on disk).
    """
    s = _settings(context)
    p = store.project_by_stem(s.project)
    if p is None:
        return None, None, "No project selected"
    row = store.row_by_name(s.shot)
    if row is None:
        return None, None, "No shot selected"
    if s.shot_status != "READY":
        return None, None, "Shot is not READY (%s)" % (s.shot_status or "?")
    return p, row, None


def _prepare_target_dirs(scene_root, shotname):
    """Gatekeeper + dir creation. Return (version, error).

    Verifies the shot folder already exists, refuses to write outside it, then
    creates Scene/Renders. Version is the next free version on disk.
    """
    shot_folder = naming.shot_folder(scene_root, shotname)
    if not os.path.isdir(shot_folder):
        return None, "Shot folder missing (tool will not create it): %s" % shot_folder
    scene_dir = naming.scene_dir(scene_root, shotname)
    if not naming.is_within(scene_dir, shot_folder):
        return None, "Refusing: target is outside the shot folder"
    version = naming.next_free_version(scene_dir, shotname)
    try:
        os.makedirs(naming.renders_dir(scene_root, shotname), exist_ok=True)
    except OSError as e:
        return None, "Could not create Scene folder: %s" % e
    return version, None


class SHOTTOOL_OT_rescan_db(Operator):
    bl_idname = "shottool.rescan_db"
    bl_label = "Rescan Database"
    bl_description = "Re-read the database folder and reload the active project"

    def execute(self, context):
        s = _settings(context)
        db = properties.get_db_folder()
        if not db:
            self.report({"ERROR"}, "Set the database folder first")
            return {"CANCELLED"}
        store.scan_projects(db)
        properties.on_project_changed(s, context)
        self.report({"INFO"}, "%d project(s) in database" % len(store.projects))
        return {"FINISHED"}


class SHOTTOOL_OT_import_csv(Operator):
    bl_idname = "shottool.import_csv"
    bl_label = "Register / Import CSV"
    bl_description = ("Import the CSV into the project database: new projects "
                      "are registered, existing ones get new shots appended. "
                      "A copy of the CSV is archived in the database")

    def execute(self, context):
        s = _settings(context)
        db = properties.get_db_folder()
        if not db or not os.path.isdir(db):
            self.report({"ERROR"}, "Database folder is not set or does not exist")
            return {"CANCELLED"}

        csv_src = bpy.path.abspath(s.csv_source) if s.csv_source else ""
        if not csv_src or not os.path.isfile(csv_src):
            self.report({"ERROR"}, "Pick a project CSV file first")
            return {"CANCELLED"}

        details, films, raw_rows, err = csvio.read_project_csv(csv_src)
        if err:
            self.report({"ERROR"}, err)
            return {"CANCELLED"}

        # ---- resolve the target project
        if details.get("project_name"):
            stem = config.stem_from_name(details["project_name"])
        elif s.project and store.project_by_stem(s.project):
            stem = s.project        # detail-less CSV updates the active project
        else:
            self.report({"ERROR"},
                        "CSV has no PROJECT NAME line and no project is selected")
            return {"CANCELLED"}
        if not stem:
            self.report({"ERROR"}, "Invalid PROJECT NAME in CSV")
            return {"CANCELLED"}

        existing = store.project_by_stem(stem)

        # ---- resolve the shot code (CSV > existing > derived from rows)
        code = details.get("code") or (existing or {}).get("code") or ""
        if not code:
            for r in raw_rows:
                parsed = naming.parse_shotname(r["shot_name"])
                if parsed:
                    code = parsed["code"]
                    break
        details["code"] = code

        resolved, malformed, foreign = validation.resolve_rows(raw_rows, code)

        data, report = config.merge_import(existing, details, films, resolved)

        # ---- project root: form value applies to new projects, or when the
        # target IS the active project (never to a third project by accident)
        form_root = bpy.path.abspath(s.root_path).rstrip("\\/") if s.root_path else ""
        if form_root and (existing is None or stem == s.project):
            data["root_path"] = form_root
        if not data.get("root_path") or not os.path.isdir(data["root_path"]):
            self.report({"ERROR"}, "Project root does not exist: %s"
                        % (data.get("root_path") or "<empty>"))
            return {"CANCELLED"}
        if existing is None and data.get("type") not in ("SHOW", "COMMERCIAL"):
            self.report({"ERROR"},
                        "New project needs a TYPE line (SHOW or COMMERCIAL) in the CSV")
            return {"CANCELLED"}

        try:
            config.save_project(db, stem, data)
        except OSError as e:
            self.report({"ERROR"}, "Could not write project entry: %s" % e)
            return {"CANCELLED"}
        config.archive_csv(db, stem, csv_src)

        store.scan_projects(db)
        if s.project != stem:
            s.project = stem            # fires the cascade
        else:
            properties.on_project_changed(s, context)

        # ---- report
        parts = ["%s: %d new shot(s)" % (stem, report["new"])]
        if report["dups"]:
            shown = ", ".join(report["dups"][:5])
            more = "" if len(report["dups"]) <= 5 else " +%d more" % (len(report["dups"]) - 5)
            parts.append("%d duplicate(s) skipped (%s%s)" % (len(report["dups"]), shown, more))
        if malformed:
            parts.append("%d malformed ignored" % malformed)
        if foreign:
            parts.append("%d foreign-code ignored" % foreign)
        if report["film_conflicts"]:
            parts.append("film remap skipped: " + "; ".join(report["film_conflicts"]))
        level = {"WARNING"} if (report["dups"] or malformed or foreign
                                or report["film_conflicts"]) else {"INFO"}
        self.report(level, " — ".join(parts))
        return {"FINISHED"}


def _setup_scene(context, proj, row, scene_root, shotname, version):
    scene = context.scene
    r = scene.render
    r.fps = int(proj["fps"])
    r.fps_base = 1.0
    r.resolution_x = int(proj["res_x"])
    r.resolution_y = int(proj["res_y"])
    r.resolution_percentage = 100

    scene.frame_start = naming.START_FRAME
    scene.frame_end = naming.START_FRAME + int(row["duration"]) - 1
    scene.frame_current = naming.START_FRAME

    # Camera named after the shot; reuse if it already exists.
    obj = bpy.data.objects.get(shotname)
    if obj is None or obj.type != "CAMERA":
        cam_data = bpy.data.cameras.new(shotname)
        obj = bpy.data.objects.new(shotname, cam_data)
        scene.collection.objects.link(obj)
    obj.data.lens = float(row["lens"])
    scene.camera = obj

    # Render output: multilayer EXR, 100%, frame token appended by Blender.
    ims = r.image_settings
    ims.media_type = "MULTI_LAYER_IMAGE"
    ims.file_format = "OPEN_EXR_MULTILAYER"
    r.use_file_extension = True
    r.filepath = naming.render_output_base(scene_root, shotname, version)


class SHOTTOOL_OT_create_shot(Operator):
    bl_idname = "shottool.create_shot"
    bl_label = "Create Shot"
    bl_description = "Set up the current scene and save it as the shot .blend"

    def invoke(self, context, event):
        proj, row, err = _active_project_and_row(context)
        if err:
            self.report({"ERROR"}, err)
            return {"CANCELLED"}
        scene_root = naming.scene_root_for(proj, row["g1"], row["g2"])
        target = row["name"]
        if scene_root is not None:
            v = naming.next_free_version(
                naming.scene_dir(scene_root, target), target)
            target = naming.blend_filename(target, v)
        return context.window_manager.invoke_confirm(
            self, event,
            title="Create Shot",
            message=("Set up the current scene and save it as '%s'?" % target),
            confirm_text="Create",
            icon='WARNING',
        )

    def execute(self, context):
        proj, row, err = _active_project_and_row(context)
        if err:
            self.report({"ERROR"}, err)
            return {"CANCELLED"}

        shotname = row["name"]
        scene_root = naming.scene_root_for(proj, row["g1"], row["g2"])
        if scene_root is None:
            self.report({"ERROR"}, "No film mapping for shot number %s" % row["g1"])
            return {"CANCELLED"}
        version, err = _prepare_target_dirs(scene_root, shotname)
        if err:
            self.report({"ERROR"}, err)
            return {"CANCELLED"}

        _setup_scene(context, proj, row, scene_root, shotname, version)

        blend_path = naming.blend_path(scene_root, shotname, version)
        if os.path.exists(blend_path):
            self.report({"ERROR"}, "Refusing to overwrite existing file: %s" % blend_path)
            return {"CANCELLED"}
        try:
            bpy.ops.wm.save_as_mainfile(filepath=blend_path)
        except RuntimeError as e:
            self.report({"ERROR"}, "Save failed: %s" % e)
            return {"CANCELLED"}

        properties.on_shot_changed(_settings(context), context)  # refresh version display
        self.report({"INFO"}, "Created %s" % os.path.basename(blend_path))
        return {"FINISHED"}


class SHOTTOOL_OT_save_as_shot(Operator):
    bl_idname = "shottool.save_as_shot"
    bl_label = "Save As Selected Shot"
    bl_description = ("Save the current scene as the selected shot: new name, "
                      "location and render output, plus that shot's duration. "
                      "Lens and the rest of the setup are kept")

    def invoke(self, context, event):
        _, row, err = _active_project_and_row(context)
        if err:
            self.report({"ERROR"}, err)
            return {"CANCELLED"}
        return context.window_manager.invoke_confirm(
            self, event,
            title="Save As Selected Shot",
            message=("Save the current scene as '%s'? A new versioned file is "
                     "created — nothing is overwritten." % row["name"]),
            confirm_text="Save As",
            icon='WARNING',
        )

    def execute(self, context):
        proj, row, err = _active_project_and_row(context)
        if err:
            self.report({"ERROR"}, err)
            return {"CANCELLED"}

        shotname = row["name"]
        scene_root = naming.scene_root_for(proj, row["g1"], row["g2"])
        if scene_root is None:
            self.report({"ERROR"}, "No film mapping for shot number %s" % row["g1"])
            return {"CANCELLED"}
        version, err = _prepare_target_dirs(scene_root, shotname)
        if err:
            self.report({"ERROR"}, err)
            return {"CANCELLED"}

        scene = context.scene
        # Duration -> frame range. Lens is deliberately left untouched.
        scene.frame_start = naming.START_FRAME
        scene.frame_end = naming.START_FRAME + int(row["duration"]) - 1
        scene.frame_current = naming.START_FRAME

        # Keep the "camera named after the shot" convention; transform/lens kept.
        cam_note = ""
        cam = scene.camera
        if cam is not None:
            cam.name = shotname
            if cam.data is not None:
                cam.data.name = shotname
            if cam.name != shotname:
                cam_note = " (camera name clashed → %s)" % cam.name
        else:
            cam_note = " (no active camera to rename)"

        # Retarget render output path only; format/extension are preserved.
        scene.render.filepath = naming.render_output_base(scene_root, shotname, version)

        blend_path = naming.blend_path(scene_root, shotname, version)
        if os.path.exists(blend_path):
            self.report({"ERROR"}, "Refusing to overwrite existing file: %s" % blend_path)
            return {"CANCELLED"}
        try:
            bpy.ops.wm.save_as_mainfile(filepath=blend_path)
        except RuntimeError as e:
            self.report({"ERROR"}, "Save failed: %s" % e)
            return {"CANCELLED"}

        properties.on_shot_changed(_settings(context), context)  # refresh version display
        self.report({"INFO"}, "Saved as %s%s" % (os.path.basename(blend_path), cam_note))
        return {"FINISHED"}


class SHOTTOOL_OT_open_shot(Operator):
    bl_idname = "shottool.open_shot"
    bl_label = "Open Shot"
    bl_description = "Open the latest version of the shot selected in the browser"

    def execute(self, context):
        s = _settings(context)
        proj, row, err = _active_project_and_row(context)
        if err:
            self.report({"ERROR"}, err)
            return {"CANCELLED"}

        shotname = row["name"]
        scene_root = naming.scene_root_for(proj, row["g1"], row["g2"])
        if scene_root is None:
            self.report({"ERROR"}, "No film mapping for shot number %s" % row["g1"])
            return {"CANCELLED"}
        scene_dir = naming.scene_dir(scene_root, shotname)
        version = naming.find_max_version(scene_dir, shotname)
        if version == 0:
            self.report({"ERROR"},
                        "No versions of %s exist yet — use Create Shot" % shotname)
            return {"CANCELLED"}

        blend_path = naming.blend_path(scene_root, shotname, version)
        # Opening resets WindowManager state; remember the selection so the
        # load_post handler can restore the browser to this shot.
        store.pending_selection = {
            "project": s.project, "episode": s.episode,
            "scene": s.scene, "shot": s.shot,
        }
        try:
            bpy.ops.wm.open_mainfile(filepath=blend_path)
        except RuntimeError as e:
            store.pending_selection = None
            self.report({"ERROR"}, "Open failed: %s" % e)
            return {"CANCELLED"}
        return {"FINISHED"}


class SHOTTOOL_OT_save_incremental(Operator):
    bl_idname = "shottool.save_incremental"
    bl_label = "Save Incremental"
    bl_description = "Save the next version of the open shot (version bump only)"

    def execute(self, context):
        blendpath = bpy.data.filepath
        if not blendpath:
            self.report({"ERROR"}, "Create or save the shot first")
            return {"CANCELLED"}

        scene_dir = os.path.dirname(blendpath)
        parsed = naming.parse_blend_filename(os.path.basename(blendpath))
        if not parsed:
            self.report({"ERROR"}, "File name is not <shot>_<version>.blend")
            return {"CANCELLED"}

        shotname = parsed["shotname"]
        cur_v = parsed["version"]
        new_v = naming.next_free_version(scene_dir, shotname, min_version=cur_v + 1)
        new_blend = os.path.join(scene_dir, naming.blend_filename(shotname, new_v))
        if os.path.exists(new_blend):
            self.report({"ERROR"}, "Refusing to overwrite existing file: %s" % new_blend)
            return {"CANCELLED"}

        # Bump ONLY the version token in the render output path; touch nothing else.
        scene = context.scene
        new_out = naming.bump_output_version_token(scene.render.filepath, shotname, new_v)
        out_msg = ""
        if new_out is not None:
            scene.render.filepath = new_out
        else:
            out_msg = " (output path left unchanged — version token not found)"

        try:
            bpy.ops.wm.save_as_mainfile(filepath=new_blend)
        except RuntimeError as e:
            self.report({"ERROR"}, "Save failed: %s" % e)
            return {"CANCELLED"}

        properties.on_shot_changed(_settings(context), context)  # refresh version display
        self.report({"INFO"}, "Saved v%s%s" % (naming.format_version(new_v), out_msg))
        return {"FINISHED"}
