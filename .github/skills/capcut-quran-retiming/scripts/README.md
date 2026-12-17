# Scripts

These are the scripts used for the validated 114-project run plus the Phase 0
audio-swap wrapper. The timing pipeline imports its modules from the work
directory, so the simplest way to reuse them is:

```powershell
Copy-Item "C:\Users\Family\.config\opencode\skills\capcut-quran-retiming\scripts\*.py" `
          "C:\Users\Family\AppData\Local\Temp\opencode\" -Force
```

Then run them from the work directory as documented in `../references/workflow.md`.

| Script | Purpose |
|---|---|
| `replace_audio.py` | **Phase 0:** preview/apply a new numbered MP3 set, back up projects, resize the last `background.png` clip to the new audio end, refresh mirrors |
| `inventory_projects.py` | Build `project_inventory.json`: durations, tracks, timeline hashes |
| `qrt_batch.py` | Run QuranReciteToText forced alignment for one or more surahs |
| `qrt_validate.py` | Validate one raw aligner output against surah metadata |
| `qrt_to_timings.py` | Convert alignment to gapless 30 fps timing JSON + SRT |
| `add_lead_in.py` | Create the default gap-aware 1–2 s display lead-in variant |
| `apply_timings.py` | Core apply: track selection, word matching, insertion, mirrors |
| `apply_batch.py` | Batch convert/apply/validate driver, calls CapCut CLI |
| `validate_applied.py` | Per-project timing and word-span validator |
| `verify_text_preserved.py` | Compare against backups; detect text/style changes |
| `audit_applied.py` | Hash mirrors, backups, overlaps, durations |
| `write_final_report.py` | Generate `retiming_report.md` and `.csv` |

## Phase 0 audio swap

```powershell
$env:QRT_BACKUPS_DIR="D:\Quran\NewReciter\capcut_backups"

# Preview only
python replace_audio.py --audio-dir "D:\Quran\NewReciter\audio" `
  --projects-dir "C:\Users\Family\AppData\Local\CapCut\User Data\Projects\com.lveditor.draft"

# Apply (all matched projects are in scope)
python replace_audio.py --audio-dir "D:\Quran\NewReciter\audio" `
  --projects-dir "C:\Users\Family\AppData\Local\CapCut\User Data\Projects\com.lveditor.draft" `
  --apply
```

All matched projects are in scope by default. Use `--exclude` only when the user
explicitly asks to skip a specific project.

`replace_audio.py` loads the tested Audio + Background engine from
`C:\GitHub\quran-srt-sync` (override with `QRT_AUDIO_ENGINE`). It backs up every
selected project before writing, refreshes the `template-2.tmp` mirrors that the
engine leaves stale, and verifies audio duration, background end, and timeline
mirrors afterward. The engine's web Apply does not create backups.

## Environment

All scripts honor these variables; unset values fall back to the validated
AbdulBaset paths.

| Variable | Used by | Meaning |
|---|---|---|
| `QRT_PROJECTS_DIR` | inventory, apply, audit | CapCut projects root |
| `QRT_AUDIO_DIR` | `qrt_batch.py` | New numbered MP3 directory |
| `QRT_SRT_DIR` | `qrt_to_timings.py` | Canonical Arabic SRT directory |
| `QRT_TIMINGS_DIR` | convert, apply, report | Output timing JSON/SRT directory |
| `QRT_TIMINGS_LEAD_DIR` | `add_lead_in.py` | Output lead-in variant directory |
| `QRT_BACKUPS_DIR` | apply, `replace_audio.py` | Project backup root |
| `QRT_OUT` | aligner/convert | Raw aligner output directory |
| `QRT_WORK_DIR` | all | Work/log directory |
| `QRT_SURAH_INFO` | convert/validate | `surah_info.json` path |
| `QRT_CAPCUT_CLI` | `apply_batch.py` | CapCut CLI entry point |
| `QRT_REPORT_DIR` | `write_final_report.py` | Report output directory |
| `QRT_AUDIO_ENGINE` | `replace_audio.py` | quran-srt-sync checkout |

Set the paths for a new reciter before running anything:

```powershell
$env:QRT_AUDIO_DIR="D:\Quran\NewReciter\audio"
$env:QRT_PROJECTS_DIR="C:\Users\Family\AppData\Local\CapCut\User Data\Projects\com.lveditor.draft"
$env:QRT_SRT_DIR="C:\QuroniKarim\AbdulBaset_AbdulSamad\srt\arabic"
$env:QRT_TIMINGS_DIR="D:\Quran\NewReciter\timings"
$env:QRT_TIMINGS_LEAD_DIR="D:\Quran\NewReciter\timings_lead"
$env:QRT_BACKUPS_DIR="D:\Quran\NewReciter\capcut_backups"
```

Do not run `apply_batch.py` against a different project set until a two-surah
pilot passes every gate.
