"""Turn raw CSV rows into resolved shot rows.

Rows that are malformed or carry a different project code are dropped (counted
so the UI can report them). Duration/lens never block — empty or invalid cells
fall back to defaults, with a per-row note.
"""

from . import naming


def _resolve_int(raw, default, label):
    """Return (value, note_or_None, is_warn)."""
    s = (raw or "").strip().replace(",", ".")
    if s == "":
        return default, "%s empty → %d" % (label, default), False
    try:
        v = int(float(s))
        if v <= 0:
            raise ValueError
        return v, None, False
    except ValueError:
        return default, '%s "%s" invalid → %d' % (label, s, default), True


def _resolve_float(raw, default, label):
    s = (raw or "").strip().replace(",", ".")
    if s == "":
        return default, "%s empty → %gmm" % (label, default), False
    try:
        v = float(s)
        if v <= 0:
            raise ValueError
        return v, None, False
    except ValueError:
        return default, '%s "%s" invalid → %gmm' % (label, s, default), True


def resolve_rows(raw_rows, project_code):
    """Return (resolved, malformed_count, foreign_code_count).

    Each resolved row: {code, episode, scene, shot, name, duration, lens,
    note, warn}.
    """
    resolved = []
    malformed = 0
    foreign = 0
    code = (project_code or "").strip().upper()
    for row in raw_rows:
        parsed = naming.parse_shotname(row["shot_name"])
        if parsed is None:
            malformed += 1
            continue
        if code and parsed["code"].upper() != code:
            foreign += 1
            continue
        duration, dn, dw = _resolve_int(row["duration_raw"],
                                        naming.DEFAULT_DURATION, "duration")
        lens, ln, lw = _resolve_float(row["lens_raw"],
                                      naming.DEFAULT_LENS, "lens")
        r = dict(parsed)
        r["duration"] = duration
        r["lens"] = lens
        r["note"] = "   ·   ".join(n for n in (dn, ln) if n)
        r["warn"] = dw or lw
        resolved.append(r)
    return resolved, malformed, foreign
