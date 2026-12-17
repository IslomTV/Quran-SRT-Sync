# Detailed runbook — CapCut Quran retiming

This is the long-form version of `SKILL.md`. It records the exact sequence used
for the 114-project AbdulBaset run, including the data shapes and recovery
procedures. All scripts live in the skill's `scripts\` directory and were copied
from the validated working set.

## Phase 0 — Replace audio and match the background

**Default job order:** when the user gives a new audio directory and a CapCut
project directory, do this phase first, then inventory, alignment, and subtitle
retiming. The aligner must read the same MP3 that CapCut plays.

### Inputs and matching

- `AUDIO_DIR`: one numbered MP3 per surah, `001.mp3` … `114.mp3` (zero padding
  optional).
- `PROJECTS_DIR`: numbered CapCut folders such as `1. Fotiha - الفاتحة`.
- Matching is by the leading number only. `1.mp3` and `001.mp3` both match
  project 1.
- A missing number, duplicate number, or non-contiguous background blocks are
  errors. Never guess and never use another surah's audio.

### Commands

```powershell
$env:PYTHONIOENCODING="utf-8"
$AUDIO = "D:\Quran\NewReciter\audio"
$PROJECTS = "C:\Users\Family\AppData\Local\CapCut\User Data\Projects\com.lveditor.draft"
$WORK = "C:\Users\Family\AppData\Local\Temp\opencode"
$env:QRT_BACKUPS_DIR = "D:\Quran\NewReciter\capcut_backups"

Copy-Item "$env:USERPROFILE\.config\opencode\skills\capcut-quran-retiming\scripts\*.py" `
  $WORK -Force

# Read-only preview
python "$WORK\replace_audio.py" --audio-dir $AUDIO --projects-dir $PROJECTS

# Apply after reviewing; all matched projects are in scope
python "$WORK\replace_audio.py" --audio-dir $AUDIO --projects-dir $PROJECTS --apply
```

By default every matched project is included. Use `--exclude` only when the
user explicitly asks to skip a specific project; do not add a standing
exclusion for 002 or any other project.

The wrapper calls the tested Audio + Background engine in
`C:\GitHub\quran-srt-sync`, creates a timestamped backup of every selected
project, then applies. The engine's own web Apply does not make backups, so do
not use it directly for a skill job.

Options:

```powershell
# A subset
python "$WORK\replace_audio.py" --audio-dir $AUDIO --projects-dir $PROJECTS `
  --surahs 1 100 --apply

# Optional cleanup of unreferenced project-local MP3s
python "$WORK\replace_audio.py" --audio-dir $AUDIO --projects-dir $PROJECTS `
  --apply --remove-old-local-audio

# Override the engine checkout or backup root
python "$WORK\replace_audio.py" ... --engine "D:\Tools\quran-srt-sync" `
  --backup-dir "D:\Quran\NewReciter\capcut_backups"
```

### What the engine writes

For each selected project:

1. Replaces the MP3 material in `materials.audios[]`:
   `name`, `path`, `duration`, `local_material_id`.
2. Keeps exactly one MP3 timeline clip on the audio track. The clip starts at
   the background start and its source and target durations both equal the new
   MP3 duration.
3. Resizes the **last contiguous** `background.png` segment so its target end
   equals `audio_start + new_audio_duration`. The source duration is changed by
   the same amount. Earlier background segments are untouched.
4. Updates the root `draft_content.json`, every
   `Timelines\*\draft_content.json`, and `draft_meta_info.json`. The engine
   leaves `template-2.tmp` stale; the wrapper refreshes every mirror from the
   updated root draft before verification.
5. Grows `draft["duration"]` / `tm_duration` to the audio end when needed. It
   never shrinks the project just because the new MP3 is shorter; the later
   subtitle apply recomputes duration from the longest remaining segment.
6. Leaves subtitle text, subtitle timing, styles, and unrelated tracks
   untouched. Subtitle fingerprints are checked before and after.

The MP3 stays in `AUDIO_DIR`. It is never copied into the CapCut project.

### Safety gates

| Situation | Result |
|---|---|
| CapCut running | The wrapper stops before writing |
| `.locked` / lock file | Preview reports the project as an issue; close CapCut and rerun |
| Missing/duplicate numbered MP3 | Project is skipped; fix the folder first |
| No `background.png` clip | Blocked; this pipeline does not invent one |
| Background gap/overlap | Blocked; consolidate the background first |
| Final background starts after new audio end | Blocked; shorten/consolidate first |
| Root and timeline background timing differ | Blocked; repair mirrors first |
| External user timing edits | Keep the project in scope; Phase 0 leaves subtitles alone, retiming replaces timing. Preserve text/styles. |

### Post-apply checks

```powershell
python "$WORK\inventory_projects.py"
```

Check for every project:

- `audio_duration` equals the new MP3 duration;
- `audio_start` equals the background start (normally 0);
- `diverged` is false and all timeline hashes match (the wrapper refreshes
  `template-2.tmp` before checking);
- the last background end equals the audio end in `draft_content.json`;
- subtitles are unchanged from the backup.

Run the CapCut CLI on the pilots (or all projects):

```powershell
$cli = "C:\Users\Family\AppData\Roaming\npm\node_modules\capcut-cli\dist\index.js"
node $cli diagnose "<project folder>"
node $cli lint "<project folder>"
```

Require `ok: true`, `diverged: false`, and `lint` 0 errors.

`replace_audio.py` writes `audio_swap_summary.json` in `QRT_WORK_DIR` with the
preview issues, selected projects, backup paths, updated rows, errors, and a
per-project `verified` result. Treat any `errors` or `verified: false` as a
stop.

### Shorter vs longer audio

- **Longer new audio:** the last background clip extends to the new end; the
  project duration grows. The old subtitles still end early until retiming.
- **Shorter new audio:** the last background clip shortens to the new end. The
  draft `duration` may remain at the old longer value until the retiming apply
  recomputes it; do not "fix" it by hand in Phase 0.
- **New audio ends before the final background clip starts:** stop and
  consolidate/shorten the background in CapCut, then rerun.

### Environment for the timing phase

After Phase 0, use the same new audio and project paths:

```powershell
$env:QRT_AUDIO_DIR = $AUDIO
$env:QRT_PROJECTS_DIR = $PROJECTS
$env:QRT_BACKUPS_DIR = "D:\Quran\NewReciter\capcut_backups"
$env:QRT_TIMINGS_DIR = "D:\Quran\NewReciter\timings"
$env:QRT_TIMINGS_LEAD_DIR = "D:\Quran\NewReciter\timings_lead"
$env:QRT_SRT_DIR = "C:\QuroniKarim\AbdulBaset_AbdulSamad\srt\arabic"
```

`QRT_SRT_DIR` stays the canonical Arabic text source; only the audio changes.
All bundled scripts honor these variables. If a variable is unset, the script
falls back to the validated AbdulBaset paths.

## 0. Preconditions

- **Phase 0 is complete:** the project plays the new audio and the background
  ends with it. If not, run Phase 0 first.
- CapCut is **closed** (check `Get-Process CapCut,Jianying`).
- The audio set exists as `<sss>.mp3`, one file per surah.
- `QRT_AUDIO_DIR`, `QRT_PROJECTS_DIR`, `QRT_BACKUPS_DIR`, `QRT_TIMINGS_DIR`,
  and `QRT_TIMINGS_LEAD_DIR` point at the new job. `QRT_SRT_DIR` points at the
  canonical Arabic SRT text (it may stay on the AbdulBaset folder).
- Canonical Arabic SRT exists as `<sss>_arabic.srt`; do not modify it.
- QuranReciteToText is installed at
  `C:\Users\Family\AppData\Local\Temp\opencode\QuranReciteToText` and has its
  model/data files available.
- The CapCut CLI is installed:
  `C:\Users\Family\AppData\Roaming\npm\node_modules\capcut-cli\dist\index.js`.
- Work directory exists:
  `C:\Users\Family\AppData\Local\Temp\opencode`.
- `PYTHONIOENCODING=utf-8` is set for every Python command.

Create a fresh work directory only if you intend to rebuild artifacts. The
validated run kept all scripts, logs, and aligner outputs there.

## 1. Inventory

```powershell
cd C:\Users\Family\AppData\Local\Temp\opencode
python inventory_projects.py
```

Writes `project_inventory.json` (one object per numbered project folder).

Important fields:

| Field | Meaning |
|---|---|
| `surah` | Number parsed from the folder prefix |
| `folder` | Full project folder name, including Arabic title |
| `duration`, `fps` | Draft timeline duration and frame rate |
| `text_tracks`, `text_segments` | Number of text tracks and cues |
| `audio_duration` | Length of the first audio segment |
| `first_text_start`, `last_text_end` | Text coverage |
| `hashes` | SHA-256 prefixes of the four timeline copies |
| `diverged` | True when the four copies differ |

Preflight checks:

1. `audio_duration` equals the **new** MP3 duration (from Phase 0).
2. `audio_duration` ≤ `duration`; the project may still have a longer stale
   duration after a shorter swap. The retiming apply recomputes it.
3. `last_text_end` ≤ `audio_duration` after retiming; before retiming, old
   subtitles may end early.
4. `diverged` is false.
5. Every project folder has `draft_content.json`.
6. The last background end equals `audio_duration`.

If a project is divergent, decide which copy is newest and sync it before
retiming. Do not apply timings on top of a divergent draft.

### Pilot

Pick one short surah (001) and one long surah (100). Run steps 2–6 for both.
Open both in CapCut and check:

- istiʿādha/basmala appear at the right time;
- the first ayah starts when the reciter starts;
- a split ayah changes line at the right word;
- the last ayah disappears at the audio end;
- no duplicate or stale text is visible.

Only continue to the full batch after both pilots pass all automated gates.

## 2. Forced alignment

```powershell
$env:PYTHONIOENCODING="utf-8"
$env:QRT_THREADS="4"
python qrt_batch.py 1 2 3
```

`qrt_batch.py`:

- prepends the QuranReciteToText checkout to `sys.path`;
- sets `OMP_NUM_THREADS` and `ONNX_NUM_THREADS` from `QRT_THREADS`;
- loads `config`, `AudioPipeline`, and `AudioDecoder`;
- decodes `<audio>\<sss>.mp3`;
- calls `pipeline.process_pcm(..., qiraat="hafs", export_json_files=False,
  live_profile=False, json_progress=False, enable_letter_timing=False)`;
- writes `qrt_pilot\<sss>_output.json` atomically;
- skips an existing output larger than 1 KB.

Output log line example:

```json
{"surah": 30, "duration": 3661.746, "surahs_detected": [30, 31], "ayahs": 60,
 "first_ayah": 1, "last_ayah": 60, "start": 11.745, "end": 2257.1, "elapsed": 123.4}
```

`ayahs` here is the count in the first detected block only; check
`surahs_detected` and the second block explicitly for multi-surah files.

### Batch strategy

- Three workers, 4 threads each, was the practical maximum on this machine.
- Run overnight with a very long timeout (`86400000` ms in the shell tool).
- Each worker writes one file; rerunning only processes missing/failed files.
- Keep the aligner output. It is needed to rebuild timings without re-aligning.

## 3. Alignment → timings

```powershell
python qrt_to_timings.py 1 2 3
```

For each surah:

1. Read `surah_info.json`:
   - `num_verses` — expected ayah count;
   - `verses[n-1].num_words` — expected word count per ayah.
2. Read `srt\arabic\<sss>_arabic.srt`; require cue count == `num_verses`.
3. Build intro units:
   - istiʿādha if `intro.words` has location `0:*`;
   - basmala if location starts `1:1`;
   - skip basmala for surahs 1 and 9.
4. Build ayah units 1..N:
   - one word per expected index, first occurrence only;
   - record missing indices as problems but keep the words that exist;
   - start = first word start; end = last word end;
   - segments = aligner chunks filtered to valid word locations, dropping
     chunks that add no new word index (trailing repeats).
5. Sort units chronologically (istiʿādha, basmala, then ayahs), snap boundaries
   to 30 fps, and make them gapless.
6. Write `timings\<sss>.json` and `timings\<sss>.srt`.

Timing JSON shape:

```json
{
  "surah": 1,
  "name_arabic": "الفاتحة",
  "name_english": "Al-Fatihah",
  "audio": "001.mp3",
  "audio_duration": 95.1,
  "fps": 30.0,
  "method": "QuranReciteToText forced alignment ...",
  "timing_mode": "Gapless: each unit ends where the next begins; last unit ends at its last word.",
  "units": [
    {
      "name": "istiadha",
      "start": 0.5, "end": 9.0, "duration": 8.5,
      "speech_start": 0.5, "speech_end": 8.9,
      "text_arabic": "أَعُوذُ بِاللَّهِ ...",
      "words": [{"word": "...", "start": 0.5, "end": 1.1,
                 "location": "0:1:1", "score": 0.9}]
    }
  ],
  "problems": ["ayah 243 missing word indices [28]"]
}
```

`start`/`end` are the authoritative gapless values; `speech_start`/
`speech_end` are the raw word extents retained for auditing. In the default
lead-in mode, `start` is the display start and `speech_start` stays the
recitation start.

### Conversion gates

Reject a surah if:

- detected surah block ≠ target surah;
- ayah unit count ≠ `num_verses`;
- any `no usable words` or `words out of order` problem;
- unit boundaries are not monotonic;
- last unit end > audio duration.

Accept and record single missing word indices. In the 114-project run, 19 files
had one or two such gaps and all remained gapless.

### Multi-surah input

`qrt_to_timings.build()` intentionally refuses an alignment with more than one
surah block. `apply_batch.convert_if_ready()` handles this by selecting the
block whose `surah` matches the project, writing a temporary
`qrt_pilot\<sss>_target.json`, then calling `build()` on that.

If the target block is absent, fail with a critical error. Do not fall back to
`surahs[0]`.

### Display lead-in (default)

`add_lead_in.py` reads `timings\<sss>.json` and writes the display variant to
`timings_lead\<sss>.json` and `.srt`. This is the default display mode; skip it
only for an explicit exact-sync request.

```powershell
python add_lead_in.py 1 3 100
$env:QRT_TIMINGS_DIR="C:\QuroniKarim\AbdulBaset_AbdulSamad\timings_lead"
python apply_batch.py 1 3 100 --keep-going
```

The rule is based on the gap between the previous unit's last word and the
next unit's first word:

| Gap | Lead |
|---|---:|
| < 2 s | 0 s |
| 2–5 s | 1 s |
| > 5 s | 2 s |

The lead is capped at `gap − 1 s`, so at least one second of the previous unit
remains visible after its last word. The first unit never gets a lead.

Frame-based implementation:

1. `gap_f = snap_frame(speech_start) - snap_frame(prev.speech_end)`.
2. `lead_f = 0` if `gap_f < 60`; `30` if `60 <= gap_f <= 150`; `60` otherwise.
3. `lead_f = min(lead_f, gap_f - 30)`; clamp at 0.
4. `new_start_f = snap_frame(speech_start) - lead_f`.
5. Set `current.start = new_start_f / 30`, `previous.end = current.start`,
   update both `duration` values, and record `lead_in`.
6. Write the SRT from display `start`/`end`; `speech_start`/`speech_end` stay
   unchanged for sync validation.

Piloted on 001/003/100, then made the default and rolled out on 2026-12-08:

- 001: 5 × 1 s leads, 1 × 2 s lead.
- 003: 149 × 1 s, 38 × 2 s.
- 100: 7 × 1 s, 3 × 2 s.
- 113 projects total on 2026-12-08 (002 was excluded at the time): 3,702 units
  with a 1 s lead, 1,587 with a 2 s lead, 776 exact.
- `diagnose` ok, `lint` 0 errors, `validate_applied` 0 issues, text preservation
  0 problems, all four mirrors equal.

The 002 exclusion was rescinded on 2026-12-10. A full 114-project rollout must
include 002 and generate/apply `timings_lead/002.json`; its previous external
timing edits will be replaced. Preserve text and styles.

For strict recitation sync, skip this step and leave `QRT_TIMINGS_DIR` unset;
`timings\` remains the exact-timing source.

## 4. Apply

```powershell
python apply_batch.py 1 100 --dry-run
python apply_batch.py 1 100
python apply_batch.py (1..114) --keep-going
```

Per-surah internals (`apply_timings.apply`):

1. Locate the project folder by numeric prefix.
2. Load `draft_content.json`, its `materials.texts`, and all text tracks.
3. Load the timing JSON.
4. Score and select tracks (see below).
5. Assign every cue to a unit:
   - marker `﴿n﴾` → `ayahN` when the normalized text matches ≥ 0.55;
   - basmala cue → `basmala`, or `ayah1` in surah 1;
   - istiʿādha cue → `istiadha`, or `drop` if the audio has no intro;
   - no marker → best text match to an ayah, otherwise unassigned.
6. For each unit, plan cue timings (word spans or proportional fallback).
7. Mark all mapped segments kept; remove every other text segment with a log.
8. Apply `start`/`duration`; set `source_timerange = null`.
9. Insert missing ayahs/intros from canonical SRT, cloning style.
10. Drop empty text tracks.
11. Back up the project folder.
12. Write root, mirrors, metadata, and settings.

### Track selection in detail

`track_analysis` returns:

- `good`: ayah number → best text score;
- `has_basmala`, `has_istiadha`;
- `n_good`, `n_rows`, `hidden` (`attribute != 0`).

`choose_tracks`:

```text
max_good = max(n_good)
candidates = tracks with n_good >= max_good - 2
if any candidate is visible: keep only visible candidates
primary = candidate with most rows, later index on tie
selected = [primary]
for each other visible track in ascending index:
    add it only if it has an ayah/basmala/istiʿādha not already covered
```

Why the 2-ayah tolerance: a track that preserves the user's line splits but is
missing one or two ayahs is a better primary than a clean duplicate that has no
layout. The missing ayahs are filled from the canonical SRT.

Why "most rows": split cues produce more rows and are the layout to preserve.

Why visible preference: CapCut hides tracks the user disabled. A hidden track
can still be the correct content (surah 101), but only use it as primary when no
visible track matches. Unhide it before writing.

### Word-span planning

`word_span_for_row(text, unit)`:

- normalize both the cue text and every word;
- if the full unit text matches the cue at ≥95% both ways, span = all words;
- otherwise slide a contiguous window `[i, j]` over unit words, accumulating
  normalized word strings;
- score = `0.65 * coverage_of_row + 0.25 * coverage_of_window + 0.10 * ratio`;
- accept only if row coverage ≥ 0.75.

`plan_unit_timings`:

1. Deduplicate near-identical cues within the unit (`ratio > 0.96`).
2. Sort kept cues by original track/segment order for stable output.
3. One cue → whole unit.
4. Find a span for every cue. If any fails → proportional fallback.
5. Drop a shorter cue fully contained in a longer cue's span.
6. Sort by span start, then span end.
7. `bounds[0] = unit start`; each later cue starts at its span's first word
   (forced to at least previous frame + 1); last bound = unit end.
8. Convert frame numbers back to microseconds.

This is what makes a two-line cue change lines at the exact word instead of at
a proportional midpoint.

### Missing-unit insertion

`add_missing_units(draft, texts, target_track, missing_units, donor_row)`:

- donor = nearest kept cue for ayahs, earliest kept cue for intros;
- deep-copy donor text material;
- new material id, new segment id;
- replace content text with canonical SRT text;
- rescale each style `range` by `len(new)/len(old)`, clamped;
- set `words` and `current_words` to empty arrays;
- deep-copy `extra_material_refs`, assigning new UUIDs to each referenced
  material so animations do not collide;
- set `target_timerange`, `source_timerange = null`, `visible = true`,
  `group_id = ""`, clear keyframes;
- append to target track, then sort by start.

### Removal policy

Remove a text segment when:

- it is a stale duplicate (same/near-same text as a kept cue);
- it is a cue from another surah (for example the surah-100 track in project
  101);
- it is an istiʿādha cue but the audio has no istiʿādha;
- it has no marker and no acceptable text match.

Log every removal with track index, segment id, text, old start, old duration.
Never silently delete.

### Duration and metadata

After removing tracks/cues, recompute:

```python
max_end = max(seg.start + seg.duration for all tracks)
draft["duration"] = max_end
meta["tm_duration"] = max_end
meta["tm_draft_modified"] = now_us
draft_settings["draft_last_edit_time"] = now_s
```

Write compact UTF-8 JSON without a BOM. Use `.tmp` then `os.replace` for
atomicity. Read the root file back and copy the exact bytes to all mirrors.

## 5. Validation

### CLI

```powershell
$cli = "C:\Users\Family\AppData\Roaming\npm\node_modules\capcut-cli\dist\index.js"
node $cli diagnose "<project>"
node $cli lint "<project>"
```

`diagnose` output:

```json
{"ok": true, "diverged": false, "write_guard": "ok"}
```

`lint` output:

```json
{"summary": {"errors": 0, "warnings": 623, "info": 3, "total": 626}}
```

`lint` may exit 1 when warnings exist. Use the JSON summary, not the exit code.

### `validate_applied.py`

```powershell
python validate_applied.py 1 "<project>" "capcut_001_apply_log.json"
```

Checks per timing unit:

- cues exist;
- single cue covers `unit.start` → `unit.end`;
- multi-cue spans are contiguous, start at word 0, end at last word;
- cue 0 starts at unit start;
- later cue starts at the first word of its span;
- cue ends chain to the next cue start;
- last cue ends at unit end;
- all project text segments are in the log;
- unit chain is gapless;
- current timeranges match the log within 2 µs.

### `verify_text_preserved.py`

Compares every applied project to its backup:

- kept cue text, whitespace-squeezed, must be identical;
- `extra_material_refs` must be identical;
- added cue text must match the logged canonical text;
- removed cues must be gone;
- no unaccounted text segments.

Line-break-only differences are recorded as `external line-break reflows`. They
happen when the user opens and saves a project in CapCut; do not fail the run
for them. In this run, 21 cues in project 2 were reflowed this way.

### `audit_applied.py`

Checks every apply log:

- four timeline copies exist and have equal SHA-256;
- backup exists;
- no negative/zero durations;
- no overlap within one track;
- text end ≤ `tm_duration`.

### Manual CapCut check

Open a few projects after the batch. Check:

- no duplicate text;
- split lines appear progressively at the right words;
- the last ayah ends at the audio end;
- no leftover cue from another surah;
- duration in the project matches the audio.

## 6. Report

```powershell
python write_final_report.py
```

Reads all `capcut_*_apply_log.json`, the timing JSONs, `surah_info.json`, and
`project_inventory.json`. Writes:

- `C:\QuroniKarim\AbdulBaset_AbdulSamad\retiming_report.md`
- `C:\QuroniKarim\AbdulBaset_AbdulSamad\retiming_report.csv`

The report contains per-surah counts, total added/removed, istiʿādha policy,
and anomalies. Keep it with the timings and backups.

## 7. Rerun and recovery scenarios

### Timing is wrong for one surah

1. Fix the alignment output or timing JSON.
2. Restore the project from its backup if the current draft has user edits.
3. Re-run `python apply_batch.py <surah> --force --keep-going`.
4. Re-run all five validation gates.

### Alignment failed structurally

Delete `qrt_pilot\<sss>_output.json`, rerun `python qrt_batch.py <sss>`, then
`python qrt_to_timings.py <sss>` and apply.

### Multi-surah audio

`apply_batch.py` automatically filters to the target block. If the target block
is missing, stop and inspect the aligner output. Do not guess.

### Project 30: trim the audio to Ar-Rum

Project 30's `030.mp3` contains Luqman after Ar-Rum. The decision is to keep the
original file untouched and point project 30 at a trimmed copy:

1. Create `audio_arum\030.mp3` at 2258.0 s (37:38). The last Ar-Rum unit ends
   at 2257.100 s; Luqman starts at 2269.865 s. Use
   `ffmpeg -t 2258.0 -c copy` and confirm with `ffprobe`.
2. Close CapCut. Run Phase 0 with
   `replace_audio.py --audio-dir ...\audio_arum --projects-dir <drafts> --surahs 30 --apply`.
   Do not pass `--exclude 30`. The wrapper backs up `30. Rum - الروم` and
   shrinks the final `background.png` clip to the new end.
3. Preserve the existing `capcut_030_apply_log.json` first (the report reads
   it), then set `QRT_TIMINGS_DIR=...\timings_lead` and run
   `apply_timings.py 30` to recompute duration. Use `timings_lead\030.json`,
   not `timings\030.json`.
4. Validate audio/background end at 2258 s, subtitles unchanged, four mirrors
   identical, `diagnose` ok, `lint` 0 errors. Duration should drop from
   3661.746256 s to about 2258 s.

### New audio replaces an existing recitation

1. Run Phase 0 preview; resolve missing/ambiguous MP3s and locked projects.
2. Apply Phase 0; verify `audio_swap_summary.json` and `inventory_projects.py`.
3. Regenerate alignment outputs for the new audio. Do not reuse the old
   aligner output; its timings belong to a different recitation.
4. Rebuild `timings\`, `timings_lead\`, and the apply logs.
5. Re-run all validation gates and report the new audio filename/duration.

### Project opened in CapCut during the run

1. Stop the batch.
2. Compare the current draft's mtime and content to the apply log.
3. Preserve user text edits.
4. Re-run validators; if timings were nudged, decide with the user whether to
   re-apply.
5. Do not blindly restore the backup and destroy their edits.

### Stale/duplicate text tracks

1. Inspect every text track: `attribute`, segment count, first/last text.
2. Identify the correct surah by ayah markers, not by position.
3. Unhide the correct track.
4. Remove cues from the stale track; drop the empty track.
5. Recompute duration and metadata.

### Added cue looks wrong

Check:

- style `range` values are within the new text length;
- `extra_material_refs` are fresh IDs;
- `words`/`current_words` are empty;
- donor cue had the correct font/size/color;
- segment is in the right track and visible.

## 8. Batch order that worked

The 114 projects were applied in five batches (A–E), roughly 23 projects per
batch, with `--keep-going`. Aligner batches ran separately and overlapped in
time. All 114 timing files and SRTs were generated before the final apply pass.

Practical order:

1. Run Phase 0: replace the audio and match the background.
2. Inventory the projects and confirm the new audio/background endpoints.
3. Align all audio (or at least the next batch).
4. Convert all available outputs.
5. Validate timing JSONs.
6. Apply a batch.
7. Run per-project CLI + custom validators immediately.
8. Fix failures before starting the next batch.
9. Re-run `--validate-only` over the whole set at the end.

Full final validation:

```powershell
python apply_batch.py (1..114) --validate-only --keep-going
python verify_text_preserved.py
python audit_applied.py
```

## 9. Artifacts produced by the validated run

| Artifact | Location |
|---|---|
| 114 alignment outputs | `qrt_pilot\*_output.json` |
| Audio swap summary | `audio_swap_summary.json` in the work directory |
| 114 timing JSON + SRT | `timings\` (plus `001_full.srt`, a comparison artifact) |
| Lead-in output (default) | `timings_lead\` (113 JSON/SRT from the 2026-12-08 run; add 002 for a full 114 rollout) |
| Per-surah apply logs | `capcut_<sss>_apply_log.json` in the work dir |
| Batch summary | `apply_batch_summary.json` |
| Backups | `capcut_backups\<project>_backup_<timestamp>\` |
| Final report | `retiming_report.md` / `.csv` |
| Project inventory | `project_inventory.json` |

Do not delete the apply logs: the validators and report depend on them.
