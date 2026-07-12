"""Read project CSVs (import format) with stdlib only.

Layout: an optional project-details block, then the shot table:

    PROJECT NAME,PROJECT_B
    TYPE,COMMERCIAL
    CODE,PRB
    FPS,25
    RESOLUTION,1920x1080
    FILM,001,TVC

    SHOT NAME,DURATION,LENS
    PRB_001_001_0010,44,35

Every line above the ``SHOT NAME`` row is a detail line. Robust to Excel
quirks: UTF-8 BOM, comma *or* semicolon delimiters (Turkish Excel uses ``;``),
blank lines, case/spacing in keys, any column order in the shot table.
"""

import csv
import io
import re


def _detect_delimiter(line):
    counts = {d: line.count(d) for d in (",", ";", "\t", "|")}
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else ","


def _parse_resolution(value):
    m = re.match(r'^\s*(\d+)\s*[xX*]\s*(\d+)\s*$', value or "")
    if not m:
        return None
    return int(m.group(1)), int(m.group(2))


def read_project_csv(csv_path):
    """Return (details, films, rows, error).

    details: dict with any of project_name, type, code, fps, res_x, res_y.
    films:   {"001": "TVC", ...} (empty for shows / when absent).
    rows:    [{shot_name, duration_raw, lens_raw}].
    error:   human-readable message, or None on success.
    """
    try:
        with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
            content = f.read()
    except OSError as e:
        return {}, {}, [], "Could not read CSV: %s" % e

    if not content.strip():
        return {}, {}, [], "CSV is empty"

    # Detect the delimiter on the shot-table header line (most columns);
    # fall back to the first non-empty line.
    probe = next((ln for ln in content.splitlines()
                  if "SHOT NAME" in ln.upper().replace("_", " ")), None)
    if probe is None:
        probe = next((ln for ln in content.splitlines() if ln.strip()), "")
    delim = _detect_delimiter(probe)

    reader = csv.reader(io.StringIO(content), delimiter=delim)
    all_rows = [r for r in reader if any(c.strip() for c in r)]
    if not all_rows:
        return {}, {}, [], "CSV has no data rows"

    details = {}
    films = {}
    table = None       # column indexes once the SHOT NAME row is found
    rows = []

    def norm(cell):
        return cell.strip().upper()

    for r in all_rows:
        first = norm(r[0]) if r else ""
        if table is None:
            header = [norm(c).replace("_", " ") for c in r]
            if "SHOT NAME" in header or "SHOTNAME" in [h.replace(" ", "") for h in header]:
                def find_col(*names):
                    flat = [h.replace(" ", "") for h in header]
                    for n in names:
                        if n in flat:
                            return flat.index(n)
                    return -1
                table = {
                    "name": find_col("SHOTNAME"),
                    "dur": find_col("DURATION", "DUR"),
                    "lens": find_col("LENS", "FOCAL", "FOCALLENGTH"),
                }
                continue
            # ---- detail line
            key = first.replace("_", " ")
            val = r[1].strip() if len(r) > 1 else ""
            if key == "FILM":
                num = re.sub(r'\D', '', val).zfill(3)
                name = r[2].strip() if len(r) > 2 else ""
                if num and name:
                    films[num] = name
            elif key in ("PROJECT NAME", "PROJECT", "NAME"):
                details["project_name"] = val
            elif key == "TYPE":
                t = norm(val)
                if t in ("SHOW", "TV", "TVSHOW", "TV SHOW", "SERIES"):
                    details["type"] = "SHOW"
                elif t in ("COMMERCIAL", "COM", "AD", "ADVERT"):
                    details["type"] = "COMMERCIAL"
                elif t:
                    return {}, {}, [], 'TYPE must be SHOW or COMMERCIAL (got "%s")' % val
            elif key == "CODE":
                details["code"] = val
            elif key == "FPS":
                try:
                    details["fps"] = int(float(val.replace(",", ".")))
                except ValueError:
                    pass
            elif key == "RESOLUTION":
                res = _parse_resolution(val)
                if res:
                    details["res_x"], details["res_y"] = res
            # unknown keys are silently ignored
        else:
            # ---- shot table row
            def cell(i):
                return r[i].strip() if 0 <= i < len(r) else ""
            name = cell(table["name"])
            if not name:
                continue
            rows.append({
                "shot_name": name,
                "duration_raw": cell(table["dur"]),
                "lens_raw": cell(table["lens"]),
            })

    if table is None:
        return {}, {}, [], "CSV has no 'SHOT NAME' table header"
    if not rows:
        return details, films, [], "CSV has a shot table but no shot rows"
    return details, films, rows, None
