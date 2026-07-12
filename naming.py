"""Pure path / naming logic for the Shot Tool.

No ``bpy`` imports here on purpose, so this module is unit-testable with a
plain Python interpreter and holds the single source of truth for every path
the tool ever touches.
"""

import os
import re

SHOTNAME_RE = re.compile(r'^([A-Za-z0-9]+)_(\d{3})_(\d{3})_(\d{4})$')
BLEND_RE = re.compile(r'^(.+)_(\d{3})\.blend$', re.IGNORECASE)

VERSION_PAD = 3
START_FRAME = 1001
DEFAULT_DURATION = 100
DEFAULT_LENS = 50.0
PIPELINE_DIRNAME = "_BlenderPipeline"


def parse_shotname(name):
    """Return dict(code, episode, scene, shot, name) or None if malformed."""
    name = (name or "").strip()
    m = SHOTNAME_RE.match(name)
    if not m:
        return None
    return {
        "code": m.group(1),
        "episode": m.group(2),
        "scene": m.group(3),
        "shot": m.group(4),
        "name": name,
    }


def parse_blend_filename(filename):
    """Return dict(shotname, version:int) for ``<shot>_<NNN>.blend`` or None."""
    m = BLEND_RE.match(filename or "")
    if not m:
        return None
    return {"shotname": m.group(1), "version": int(m.group(2))}


def format_version(v):
    return str(int(v)).zfill(VERSION_PAD)


def scene_root_from_anchor(anchor_path):
    """Resolve the scene root from whatever the user pointed at.

    Accepts the ``_BlenderPipeline`` folder, a file inside it, or the scene
    folder itself.
    """
    p = os.path.normpath(anchor_path)
    if os.path.isfile(p):
        p = os.path.dirname(p)
    if os.path.basename(p).lower() == PIPELINE_DIRNAME.lower():
        return os.path.dirname(p)
    return p


def pipeline_dir(scene_root):
    return os.path.join(scene_root, PIPELINE_DIRNAME)


def expected_ep_scn_digits(scene_root):
    """Digits expected from the folder the CSV lives in, e.g. ('101', '002')."""
    scn_folder = os.path.basename(scene_root)                    # SCN002
    ep_folder = os.path.basename(os.path.dirname(scene_root))    # EP101
    ep = re.sub(r'\D', '', ep_folder)
    scn = re.sub(r'\D', '', scn_folder)
    return ep, scn


def scene_root_for(project, g1, g2):
    """Scene root for a shot, by project type. Returns None if unresolvable.

    SHOW:       <root>/Episodes/EP<g1>/SCN<g2>
    COMMERCIAL: <root>/Films/<films[g1]>/SCN<g2>
    (g1/g2 = first/second digit groups of the shot name.)
    """
    root = project.get("root_path", "")
    if not root:
        return None
    if project.get("type") == "COMMERCIAL":
        film = project.get("films", {}).get(g1)
        if not film:
            return None
        return os.path.join(root, "Films", film, "SCN%s" % g2)
    return os.path.join(root, "Episodes", "EP%s" % g1, "SCN%s" % g2)


def shot_folder(scene_root, shotname):
    return os.path.join(scene_root, "Shots", shotname)


def scene_dir(scene_root, shotname):
    return os.path.join(shot_folder(scene_root, shotname), "Scene")


def renders_dir(scene_root, shotname):
    return os.path.join(scene_dir(scene_root, shotname), "Renders")


def blend_filename(shotname, version):
    return "%s_%s.blend" % (shotname, format_version(version))


def blend_path(scene_root, shotname, version):
    return os.path.join(scene_dir(scene_root, shotname),
                        blend_filename(shotname, version))


def render_output_base(scene_root, shotname, version):
    """Render filepath base; Blender appends ``<frame>.exr`` automatically."""
    return os.path.join(renders_dir(scene_root, shotname),
                        "%s_%s_" % (shotname, format_version(version)))


def find_max_version(scene_dir_path, shotname):
    """Highest existing ``<shotname>_NNN.blend`` version on disk, or 0."""
    if not os.path.isdir(scene_dir_path):
        return 0
    pat = re.compile(r'^' + re.escape(shotname) + r'_(\d{3})\.blend$',
                     re.IGNORECASE)
    mx = 0
    for f in os.listdir(scene_dir_path):
        m = pat.match(f)
        if m:
            mx = max(mx, int(m.group(1)))
    return mx


def next_free_version(scene_dir_path, shotname, min_version=1):
    """Lowest version above every existing one AND with no .blend on disk.

    Guarantees the returned version's file does not exist, so callers can never
    overwrite. ``min_version`` forces the result to be at least that value
    (incremental save uses it to stay above the current version).
    """
    v = max(find_max_version(scene_dir_path, shotname) + 1, int(min_version))
    while os.path.exists(os.path.join(scene_dir_path, blend_filename(shotname, v))):
        v += 1
    return v


def bump_output_version_token(current_output, shotname, new_version):
    """Replace only the version token in ``<shotname>_NNN_`` within a path.

    Returns the new path, or None if the token could not be located (so the
    caller can leave a hand-edited output path untouched).
    """
    pat = re.compile(r'(' + re.escape(shotname) + r'_)(\d{3})(_)')
    repl = r'\g<1>' + format_version(new_version) + r'\g<3>'
    new, n = pat.subn(repl, current_output or "")
    return new if n else None


def is_within(path, root):
    """True if ``path`` is ``root`` or sits inside it (case-insensitive)."""
    path = os.path.normcase(os.path.abspath(path))
    root = os.path.normcase(os.path.abspath(root))
    return path == root or path.startswith(root + os.sep)
