# Shot Tool — Blender 5.1 extension

Creates and versions per-shot `.blend` files across multiple projects (TV
shows *and* commercials), driven by a central project database, with strict
write boundaries so it can run safely on a production server.

## Panels (3D Viewport sidebar ▸ N ▸ "Shot Tool")

**Project Database** — set the database folder once (persists across
sessions), import project CSVs, see the active project's details.

**Shot Browser** — four cascading dropdowns, one-click switching:
`Project → Episode/Film → Scene → Shot`. Changing any level instantly
repopulates the ones below. Below the dropdowns, an info box shows the
selected shot's **Duration / Lens / Version** (version = latest `.blend` on
disk, `000` if the shot hasn't been created; refreshed on selection and after
every save). Then the three shot actions — **Create Shot**, **Save As Selected
Shot**, **Open Shot** — all enabled only for `READY` shots.

**Versioning** — the current open `.blend`, the selected shot's frame
range/lens, and **Save Incremental**.

## How to fill out the project CSV

A project CSV has two parts, in this order:

1. a **details block** — one setting per line, written as `KEY,VALUE`
2. the **shot table** — a header row `SHOT NAME,DURATION,LENS`, then one row
   per shot

Author it in Excel / Google Sheets and *Save As → CSV*. Column order in the
shot table doesn't matter (columns are matched by their header names), and both
comma- and semicolon-separated files are accepted.

### Details block — keys

| Key | Required | Meaning / value |
|---|---|---|
| `PROJECT NAME` | yes for a new project | Name shown in the Project dropdown; also the database filename. Use the exact project name. |
| `TYPE` | yes for a new project | `SHOW` for a TV series (uses `Episodes`) or `COMMERCIAL` for a commercial (uses `Films`). |
| `CODE` | recommended | The shot prefix, e.g. `PRA`. Rows whose shot name uses a *different* code are ignored with a warning. If omitted, it's taken from the first shot. |
| `FPS` | recommended | Whole number, e.g. `25`. Applied to every shot on Create. |
| `RESOLUTION` | recommended | `WIDTHxHEIGHT`, e.g. `1920x1080`. |
| `FILM` | commercials only | `FILM,<number>,<foldername>` — maps a shot's film number to its folder. One line per film, e.g. `FILM,001,TVC`. |

Lines may be in any order; unknown keys are ignored.

### Shot table — columns

| Column | Required | Meaning |
|---|---|---|
| `SHOT NAME` | yes | Full shot name, format `CODE_###_###_####` (see below). |
| `DURATION` | no | Length in **frames** (shots start at frame 1001). Empty/invalid → **100**. |
| `LENS` | no | Camera focal length in **mm**. Empty/invalid → **50**. |

### The shot-name format: `CODE_###_###_####`

Four parts joined by underscores:

| Part | Digits | Show | Commercial |
|---|---|---|---|
| `CODE` | — | project code (`PRA`) | project code (`PRB`) |
| 1st `###` | 3 | episode number | film number (mapped by a `FILM` line) |
| 2nd `###` | 3 | scene number | scene number |
| `####` | 4 | shot number | shot number |

- `PRA_101_002_0270` → `…\Episodes\EP101\SCN002\Shots\PRA_101_002_0270\`
- `PRB_001_001_0010` with `FILM,001,TVC` → `…\Films\TVC\SCN001\Shots\PRB_001_001_0010\`

A name that doesn't match the pattern is skipped with a warning. On a
commercial, a film number with no matching `FILM` line shows as **Unmapped
Film** until you add that mapping in a later import.

### Full examples

TV show:
```csv
PROJECT NAME,PROJECT_A
TYPE,SHOW
CODE,PRA
FPS,25
RESOLUTION,1920x1080

SHOT NAME,DURATION,LENS
PRA_101_002_0010,53,32
PRA_101_002_0020,67,75
PRA_101_003_0110,40,35
```

Commercial:
```csv
PROJECT NAME,PROJECT_B
TYPE,COMMERCIAL
CODE,PRB
FPS,25
RESOLUTION,1920x1080
FILM,001,TVC
FILM,002,WEB_15s

SHOT NAME,DURATION,LENS
PRB_001_001_0010,44,35
PRB_002_001_0030,30,50
```

### Formatting notes

- The CSV must always contain a shot table (at least the header + one shot).
- A CSV with **no details block** (just the shot table) updates whichever
  project is currently selected in the browser — handy for quick additions.
- UTF-8 with or without a byte-order mark is fine.
- A decimal comma in `LENS` (e.g. `32,5`) is accepted.
- Blank lines are ignored.

## Importing & appending

`Register / Import CSV` handles both cases:
- **New project** (unseen `PROJECT NAME`): registered from the CSV
  (`TYPE` required); the *Project Root* field must point at the project root
  (e.g. `T:\PROJECTS\PROJECT_A`).
- **Existing project**: merge — new shots/episodes/scenes/films are appended
  and appear in the dropdowns immediately. **Duplicate shot names are skipped
  with a warning** (existing data always wins). Detail fields update only if
  present in the new CSV. Merging never deletes shots.

Every imported CSV is archived in `<db>\_csv_archive\`.

## Path building

| TYPE | Shot path |
|---|---|
| SHOW | `<root>\Episodes\EP<g1>\SCN<g2>\Shots\<shot>` |
| COMMERCIAL | `<root>\Films\<FILM[g1]>\SCN<g2>\Shots\<shot>` |

`g1`/`g2` = first/second digit groups of the shot name
(`CODE_###_###_####`). A commercial shot whose `g1` has no `FILM` mapping is
blocked (`Unmapped Film`) until a later CSV adds it.

## Where the tool is allowed to write (and nowhere else)

1. The **database folder** (project JSONs + CSV archive).
2. `...\Shots\<shot>\Scene\` (+ `Renders\`) — **only if the shot folder
   already exists**. It never creates the project hierarchy (another app
   does); if the shot folder is missing the shot is blocked.

`.blend` files are **never overwritten**: every save picks the next free
version on disk and additionally refuses if the target exists.

## Shot actions

- **Create Shot** (with confirmation) — saves `<shot>_001.blend` into `Scene\`, sets fps +
  resolution (100%), frame range `1001 → 1001+duration−1`, creates a camera
  named after the shot (lens from the sheet) as the active camera, and sets
  the render output to multilayer EXR:
  `Scene\Renders\<shot>_001_` → `<shot>_001_1001.exr`.
- **Save As Selected Shot** (with confirmation) — re-saves the current scene
  as another shot: new name/location/output + that shot's duration; **keeps
  the lens and the rest of your setup** (for shots sharing a setup).
- **Open Shot** — opens the selected shot's **latest** version and restores
  the browser selection afterwards. Errors if the shot has no versions yet.
- **Save Incremental** — bumps *only* the blend version and the render-output
  version token; every manual scene edit is preserved.

Workflow rule of thumb: **Create** = start a shot fresh from the current
scene · **Open Shot + Save Incremental** = continue existing work ·
**Save As Selected** = clone the current setup to another shot. Versions
always continue from the highest on disk.

## Install

Blender 5.1+ → Edit ▸ Preferences ▸ Get Extensions ▸ ⌄ ▸ **Install from
Disk…** ▸ `blender_shot_tool.zip`.
