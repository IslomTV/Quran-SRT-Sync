---
name: CapCut Quran Retiming
description: Replace numbered CapCut Quran project audio with a new MP3 set, match the background image to the new audio length, then retime existing Arabic subtitles without changing text or styling. Use when the user gives a new audio directory plus CapCut projects directory, asks to swap or replace recitation audio, resync or retime Quran subtitles, apply QuranReciteToText forced-alignment timings, fix ayah timing, add missing ayahs, or validate CapCut timelines and mirrors.
---

# CapCut Quran Retiming

Reusable pipeline for retiming existing CapCut Quran subtitle projects against
a new recitation. It was validated end-to-end on **114/114** projects for the
AbdulBaset AbdulSamad audio on 2026-12-08.

The default job now starts one step earlier. When the user gives a **new audio
directory** and a **CapCut project directory**, do **Phase 0 — audio
replacement and background matching** first, then extract ayah timings from
that same new audio and retime the subtitles. Never align the old audio and
apply those timings to a project that now plays a different MP3. For a new
reciter, start from `references/new-reciter-prompt.md`.

The rule that matters: **edit timing only**. The Arabic text, line splits, and
styling already in each CapCut project are the user's work. Never re-import
subtitle text or let a tool regenerate it. Phase 0 is the one exception to
"timing only": it changes the audio reference and the background clip length,
but it must leave every subtitle cue untouched.

**Default display style:** apply the gap-aware 1–2 s lead-in. The exact
recitation timing remains in `timings/` for auditing; the cue starts shown in
CapCut come from `timings_lead/`. Skip the lead-in only when the user explicitly
asks for exact recitation sync.

## Non-negotiables

0. **Swap the audio before timing.** Phase 0 replaces the MP3 and makes the
   background end with the new audio. Inventory, alignment, and apply happen
   only after Phase 0 passes. The audio that plays in CapCut must be the audio
   given to QuranReciteToText.
1. **Back up the whole project folder before writing.** Use a timestamped copy
   under `capcut_backups\`. Never edit without a backup.
2. **Close CapCut first.** If CapCut is running it can overwrite the draft from
   memory, or save an older copy after the apply.
3. **Root `draft_content.json` is canonical**, but CapCut also reads
   `template-2.tmp` and the nested copy under `Timelines\<id>\`. All four files
   must be byte-identical after every write.
4. **Preserve existing cues and line splits.** Retime a split cue to its first
   matched word instead of merging it into one long cue.
5. **Gapless boundaries at 30 fps.** Each ayah ends where the next begins; never
   leave a frame gap between consecutive units.
6. **Istiʿādha only when the audio has it.** The aligner's intro words decide;
   an old cue is not evidence.
7. **Basmala stays a separate cue.** In surah 1 the basmala is ayah 1; surah 9
   has no basmala.
8. **A hidden track may be the correct one.** Inspect every text track before
   choosing. Never assume the first or visible track is right.
9. **Never take `surahs[0]` blindly.** One audio file can contain two surahs.
10. **After writing, validate all four timeline copies and reopen in CapCut.**

## Validated paths

| What | Path |
|---|---|
| CapCut drafts | `C:\Users\Family\AppData\Local\CapCut\User Data\Projects\com.lveditor.draft` |
| Audio | `C:\QuroniKarim\AbdulBaset_AbdulSamad\audio\<sss>.mp3` |
| Canonical Arabic SRT (read-only source of text) | `C:\QuroniKarim\AbdulBaset_AbdulSamad\srt\arabic\<sss>_arabic.srt` |
| New timings (JSON + SRT) | `C:\QuroniKarim\AbdulBaset_AbdulSamad\timings\` |
| Pre-edit backups | `C:\QuroniKarim\AbdulBaset_AbdulSamad\capcut_backups\` |
| Work directory / scripts | `C:\Users\Family\AppData\Local\Temp\opencode` |
| Audio + Background engine | `C:\GitHub\quran-srt-sync` (Audio + Background updater) |
| QuranReciteToText | `C:\Users\Family\AppData\Local\Temp\opencode\QuranReciteToText` |
| CapCut CLI | `C:\Users\Family\AppData\Roaming\npm\node_modules\capcut-cli\dist\index.js` |

Run Python with UTF-8 output:

```powershell
$env:PYTHONIOENCODING="utf-8"
```

Copy the bundled scripts into the work directory once:

```powershell
Copy-Item "$env:USERPROFILE\.config\opencode\skills\capcut-quran-retiming\scripts\*.py" `
  "C:\Users\Family\AppData\Local\Temp\opencode\" -Force
```

## Pipeline at a glance

1. **Phase 0 — Swap audio and match background.** Link the new numbered MP3s,
   resize the last `background.png` clip to the new audio end, and verify the
   subtitles did not change.
2. **Step 0 — Inventory** every project, new audio duration, text tracks, and
   timeline hash.
3. **Pilot** on surahs 1 and 100; do not batch until both pass every gate.
4. **Align** each new audio with QuranReciteToText.
5. **Convert** alignment to gapless 30 fps unit timings and SRT.
6. **Add** the gap-aware 1–2 s display lead-in with `add_lead_in.py` (default;
   skip only for an explicit exact-sync request).
7. **Apply** timings to CapCut drafts by matching existing cues word-by-word.
8. **Validate** with `capcut diagnose`, `capcut lint`, and the three custom
   validators.
9. **Report** per-surah counts, additions, removals, and anomalies.

---

## Phase 0 — Replace audio and match the background (default first step)

Trigger: the user supplies a new numbered MP3 directory and a CapCut projects
directory, or asks to "replace the audio", "use this new recitation", or "match
the background to the new audio". Do this before inventory, alignment, or any
subtitle edit.

The tested engine is the **Audio + Background** updater in
`C:\GitHub\quran-srt-sync` (`core\capcut_audio.py`). It already:

- matches numbered projects (`1. Fotiha…`) to numbered MP3s (`1.mp3` or
  `001.mp3`);
- reads the new MP3 duration with `ffprobe`;
- replaces the audio material and timeline clip, consolidating duplicate MP3
  clips/materials;
- resizes the last contiguous `background.png` clip so it ends exactly with the
  new audio;
- updates the root draft, every timeline draft, and `draft_meta_info.json`.

The web app's apply writes **without backups**. Do not use its Apply button for
a skill job. Use the bundled wrapper, which backs up first:

```powershell
$env:PYTHONIOENCODING="utf-8"
$AUDIO = "D:\Quran\NewReciter\audio"
$PROJECTS = "C:\Users\Family\AppData\Local\CapCut\User Data\Projects\com.lveditor.draft"
$WORK = "C:\Users\Family\AppData\Local\Temp\opencode"
$env:QRT_BACKUPS_DIR = "D:\Quran\NewReciter\capcut_backups"

Copy-Item "$env:USERPROFILE\.config\opencode\skills\capcut-quran-retiming\scripts\*.py" `
  $WORK -Force

# 1. Read-only preview: matching, durations, background endpoints, blockers.
python "$WORK\replace_audio.py" --audio-dir $AUDIO --projects-dir $PROJECTS

# 2. Apply only after the preview is clean. All 114 matched projects are in
#    scope; do not exclude a project by number unless the user explicitly asks.
python "$WORK\replace_audio.py" --audio-dir $AUDIO --projects-dir $PROJECTS --apply
```

By default every matched project is included. The `--exclude` flag exists only
for an explicit user request to skip a specific project; do not add a standing
exclusion for 002 or any other project.

Useful options:

```powershell
# Only some surahs
python "$WORK\replace_audio.py" --audio-dir $AUDIO --projects-dir $PROJECTS `
  --surahs 1 100 --apply

# Also remove unreferenced project-local MP3s (default: keep them)
python "$WORK\replace_audio.py" --audio-dir $AUDIO --projects-dir $PROJECTS `
  --apply --remove-old-local-audio
```

Then point the timing pipeline at the same audio and projects:

```powershell
$env:QRT_AUDIO_DIR = $AUDIO
$env:QRT_PROJECTS_DIR = $PROJECTS
$env:QRT_BACKUPS_DIR = "D:\Quran\NewReciter\capcut_backups"
$env:QRT_TIMINGS_DIR = "D:\Quran\NewReciter\timings"
$env:QRT_TIMINGS_LEAD_DIR = "D:\Quran\NewReciter\timings_lead"
$env:QRT_SRT_DIR = "C:\QuroniKarim\AbdulBaset_AbdulSamad\srt\arabic"
```

`QRT_SRT_DIR` is the canonical Arabic text source; it does not change when the
reciter changes. All timing scripts honor these variables, so do not edit their
constants for a new reciter.

### What Phase 0 changes

- `materials.audios[]`: the MP3 material's `name`, `path`, `duration`, and
  `local_material_id`.
- The audio track: one full-length clip at the background start, with
  `source_timerange.duration` and `target_timerange.duration` equal to the new
  MP3 duration.
- The **last** contiguous `background.png` video segment: `source_timerange`
  and `target_timerange` durations change so the background ends at
  `audio_start + new_audio_duration`.
- `draft["duration"]` and `draft_meta_info.json` `tm_duration` grow to the new
  audio end when needed.
- `template-2.tmp` mirrors are refreshed from the updated root draft by the
  wrapper; the engine itself updates only `draft_content.json`.
- Project/edit timestamps.

### What Phase 0 must not change

- Subtitle text, line splits, styles, and subtitle timings.
- Earlier background segments; only the final contiguous segment is resized.
- The MP3 file itself; it stays external and is never copied into the project.
- Unrelated audio/video/text tracks and materials.

### Phase 0 safety gates

| Check | Action |
|---|---|
| CapCut running | Stop; ask the user to close it completely |
| `.locked` / lock file in a project | Skip that project; close CapCut and preview again |
| Missing or duplicate numbered MP3 | Report it; never borrow another surah's file |
| No `background.png` clip | Block that project; do not invent a background |
| Background clips have a gap/overlap | Block; fix/consolidate the background first |
| Final background starts after the new audio ends | Block; shorten/consolidate background clips first |
| Different root/timeline background timing | Block; repair the mirrors first |
| Project has external user timing edits | Keep it in scope; Phase 0 leaves subtitles alone, and retiming replaces timing. Preserve text/styles; do not exclude 002. |

After apply:

1. Confirm `audio_swap_summary.json` has no `errors` and every selected project
   says `verified`.
2. Run `python inventory_projects.py`. Each `audio_duration` must equal the new
   MP3 and `diverged` must be false.
3. Run the CapCut CLI on the pilots (or all projects):
   ```powershell
   $cli = "C:\Users\Family\AppData\Roaming\npm\node_modules\capcut-cli\dist\index.js"
   node $cli diagnose "<project folder>"
   node $cli lint "<project folder>"
   ```
   Require `ok: true`, `diverged: false`, and `lint` 0 errors.
4. Confirm the background end equals the audio end. If the project duration is
   still the old longer value, that is expected after a **shorter** swap; the
   retiming apply recomputes it from the longest remaining segment.
5. Only then continue with Step 0/inventory, pilot, alignment, and retiming.

If the new audio is shorter and the last background clip would start after the
new audio end, the engine refuses to guess. Consolidate or shorten the
background clips in CapCut first, then rerun Phase 0.

---

## Step 0 — Inventory and pilot

```powershell
cd C:\Users\Family\AppData\Local\Temp\opencode
python inventory_projects.py
```

`project_inventory.json` records for each surah: folder, `duration`, `fps`,
text tracks/segments, audio material path and duration, first/last text, and
hashes of the four timeline copies. Check:

- `audio_duration` equals the **new** MP3 duration;
- `audio_duration` ≤ `duration`; a shorter swap may leave an old longer
  duration until the retiming apply recomputes it;
- `last_text_end` is not beyond the audio end after retiming;
- `diverged` is false and all four hashes match.

Fix divergent projects before retiming, not after.

Pilot on **001 and 100** (one short, one long). Run the full pipeline, open both
in CapCut, scrub the intro, a split ayah, and the last ayah. Only then batch.

---

## Step 1 — Forced alignment

```powershell
$env:QRT_THREADS="4"
python qrt_batch.py 1 2 3
```

The runner loads `QuranReciteToText`, uses `AudioDecoder.load_audio_file()`,
then `AudioPipeline.process_pcm(..., qiraat="hafs", export_json_files=False)`.
It writes `qrt_pilot\<sss>_output.json` and **skips any output larger than
1 KB**, so reruns are safe. It prints one JSON line per surah with duration,
detected surah blocks, ayah count, first/last ayah, and elapsed time.

Operational notes:

- Each worker uses 4 threads. Three concurrent workers saturated this CPU;
  more will not help. Alignment is the long pole — run batches overnight with
  a very large shell timeout (for example `86400000` ms).
- A file can contain more than one surah. `030.mp3` also contains surah 31 from
  **37:50 to 60:55**. Filter to the target block before conversion; never take
  block 0 by default.
- If the project covers only the first surah, tell the user that the tail of the
  audio has no subtitles. Do not silently trim their audio.

---

## Step 2 — Alignment to timings

```powershell
python qrt_to_timings.py 1 2 3
```

Outputs `timings\<sss>.json` and `timings\<sss>.srt`. The canonical
`srt\arabic\` files are **read-only** and must stay untouched.

What the converter does:

- Reads canonical cue text from `<sss>_arabic.srt`; requires cue count to equal
  `num_verses` from `QuranReciteToText\data\surah_info.json`.
- Adds intro units only when the aligner returns words for them:
  istiʿādha at location `0:*`, basmala at `1:1`. Surah 1 numbers the basmala as
  ayah 1; surah 9 has no basmala (and this audio has no istiʿādha for it).
- Strips the basmala from the first canonical cue for surahs other than 1 and 9,
  because it is a separate unit in the audio.
- Keeps one word per expected word index (first occurrence only), drops trailing
  repeat chunks, and orders words chronologically.
- Sets each unit `start` to its first word, `end` to its last word, then makes
  boundaries gapless: `start_i = round(speech_start_i * 30) / 30`, and
  `end_i = start_{i+1}`; the last `end` is the last word end. All values are
  therefore exact 30 fps frame times.

Quality gates before applying:

- every surah has the expected number of ayah units;
- no `no usable words` or `words out of order` problems;
- missing word indices are allowed (1–2 single words occurred in 19 files), but
  boundaries must remain ordered and gapless;
- last unit end is within the audio duration.

Do not regenerate SRT timings from the old SRT; the alignment JSON is the
source of truth.

### Display lead-in (default)

Generate a lead-in variant where the next ayah appears during a long pause,
before its first word. Exact timing stays in `timings/`; the applied display
timings come from `timings_lead/`.

```powershell
# generate for the projects being retimed (or use --all)
python add_lead_in.py 1 3 100
$env:QRT_TIMINGS_DIR="C:\QuroniKarim\AbdulBaset_AbdulSamad\timings_lead"
python apply_batch.py 1 3 100 --keep-going
```

All 114 projects are in scope. The earlier 002 exclusion was rescinded by the
user on 2026-12-10; include 002 like every other project. Preserve its text and
styles, but the lead-in/retiming replaces its timing.

To opt out and use strict recitation sync, skip `add_lead_in.py` and leave
`QRT_TIMINGS_DIR` unset.

`add_lead_in.py` moves each cue's `start` earlier and shortens the previous
cue's `end` to the same value, so cues stay gapless and never overlap.
`speech_start` remains the true recitation start; only display timing changes.

Rule:

| Gap after previous unit's last word | Lead |
|---|---:|
| < 2 s | 0 s |
| 2–5 s | 1 s |
| > 5 s | 2 s |

The lead is capped at `gap − 1 s`, so at least one second of the previous unit
remains visible after its last word. The first unit never gets a lead.

Piloted on 001/003/100, then made the default and rolled out to 113 projects on
2026-12-08; project 002 was excluded at the time. Across those 113 projects,
6,065 units, 3,702 got a 1 s lead, 1,587 got a 2 s lead, and 776 kept the exact
start. Every rolled-out project passed `diagnose`, `lint` (0 errors), and the
post-apply validators; text preservation had 0 problems and all timeline
mirrors stayed byte-identical.

On 2026-12-10 the user rescinded the 002 exclusion: a full 114-project run must
include 002. Generate and apply `timings_lead/002.json` too; do not add a
standing exclusion. Its previous external timing edits will be replaced by the
new timing, which the user explicitly approved. Preserve text and styles.

---

## Step 3 — Apply to the CapCut draft

```powershell
cd C:\Users\Family\AppData\Local\Temp\opencode
python apply_batch.py 1 100 --dry-run
python apply_batch.py 1 100
python apply_batch.py (1..114) --keep-going
```

`apply_batch.py` converts missing timing files if the aligner output is ready,
applies each surah, and runs `diagnose`, `lint`, and `validate_applied`
immediately. A single surah can be applied with:

```powershell
python apply_timings.py 1
```

### 3a. Choose the right text track

Score every `type == "text"` track by how many cue texts contain an ayah marker
`﴿n﴾` matching the timing units. Normalize Arabic before comparing:

- strip Quranic diacritics/marks, tatweel, and ayah markers;
- unify `إ أ آ ٱ` → `ا`, `ى ئ` → `ي`, `ؤ` → `و`, `ة` → `ه`;
- remove everything outside the Arabic block.

Selection rules:

- candidates are tracks within **2 good ayahs** of the best score;
- prefer a **visible** track; a hidden track is used only if nothing visible
  matches;
- primary = candidate with the most rows (later index on a tie);
- add lower-index visible patch tracks only for ayahs/basmala/istiʿādha not
  already covered;
- hidden tracks never contribute visible text; their unique ayahs are filled
  from the canonical SRT;
- if no track matches, stop without writing.

Real cases from the run:

- **Surah 101:** the correct 101 track was hidden; a stale surah-100 track was
  visible. The 101 track was unhidden, the stale cues removed, and duration
  corrected from 134.77 s to 121.87 s.
- **Surah 2:** two hidden duplicate text tracks (288 cues) were removed after
  their content was verified as duplicates.
- **Surah 30:** only Ar-Rum text exists although the audio also has Luqman.

### 3b. Preserve split cues with word spans

For each timing unit, collect all existing cues assigned to it:

- **one cue** → start at unit start, end at unit end;
- **multiple cues** → find the best contiguous span of unit words matching each
  cue (normalized coverage ≥ 0.75). Drop a shorter cue fully contained in a
  longer one. Order by span, force the first cue to the unit start, start each
  later cue on its first matched word, and chain each cue's end to the next
  cue's start. The last cue ends at the unit end.
- If any cue has no span, fall back to a **proportional character-length split**
  across the unit, frame-snapped, and log it.
- Deduplicate near-identical cues within one unit (similarity > 0.96), but
  never merge intentional line splits.

Only `target_timerange.start`, `target_timerange.duration`, and
`source_timerange = null` change. Cue text and styles stay byte-identical.

### 3c. Add missing ayahs and intros

For a missing ayah, clone the nearest kept cue as the style donor:

- new UUIDs for segment, text material, and every `extra_material_refs` item;
- set the canonical SRT text;
- rescale every style `range` by `new_text_length / old_text_length`;
- clear `words` and `current_words`;
- insert into the same target track and sort by start.

Do the same for a missing intro the audio actually has (for example istiʿādha
in surahs 1, 58, 85), using the earliest kept cue as donor.

### 3d. Remove what does not belong

Every segment that maps to no unit is removed and logged with its text and old
timing. This covers stale duplicate tracks, cues from another surah, and
istiʿādha cues where the audio has no istiʿādha. Empty text tracks are dropped.
In the validated run: **308 removed in final logs** (288 hidden duplicates in
surah 2 + 20 istiʿādha cues) plus 12 stale surah-100 cues during the surah 101
repair.

### 3e. Write and sync all timeline copies

`write_draft()` must:

1. compute `max_end` over **all** tracks and set `draft["duration"]`;
2. atomically write root `draft_content.json` (UTF-8, compact JSON);
3. copy the exact bytes to `template-2.tmp`,
   `Timelines\<timeline-id>\draft_content.json`, and the nested
   `template-2.tmp`;
4. set `draft_meta_info.json` `tm_draft_modified` (µs) and `tm_duration`;
5. set `draft_settings` `draft_last_edit_time` (seconds).

On these projects the nested timeline id is
`4E96246F-6E19-4a5c-BDE0-B25479BBD47C`; verify per project instead of hardcoding
blindly.

---

## Step 4 — Validation gates

Every project must pass all five (`verify_text_preserved` and `audit_applied`
scan the whole applied set):

```powershell
$cli = "C:\Users\Family\AppData\Roaming\npm\node_modules\capcut-cli\dist\index.js"
node $cli diagnose "<project folder>"
node $cli lint "<project folder>"

python validate_applied.py 1 "<project folder>" `
  "$WORK\capcut_001_apply_log.json"
python verify_text_preserved.py
python audit_applied.py
```

| Gate | Pass condition |
|---|---|
| `diagnose` | `ok: true`, `diverged: false`, `write_guard: "ok"` |
| `lint` | `summary.errors == 0` (warnings are expected for preserved long cues) |
| `validate_applied` | 0 issues |
| `verify_text_preserved` | 0 problems; external line-break reflows reported separately |
| `audit_applied` | 0 problems; all four timeline copies byte-identical |

`validate_applied` checks:

- every unit has at least one cue;
- one cue spans the whole unit; several cues have contiguous word spans;
- first span starts at word 0 and last span ends at the last word;
- cue 0 starts at the unit start, each later cue starts at its matched word;
- each cue ends exactly where the next begins; last cue ends at the unit end;
- every text segment in the project is logged (updated or added);
- unit boundaries are gapless;
- current timeranges match the apply log within **2 µs**.

`verify_text_preserved` compares against the backup: kept text (ignoring
whitespace) and `extra_material_refs` unchanged, added text matches the log,
removed cues gone, no unaccounted segments. Whitespace-only differences are
CapCut line-break reflow after the user opens the project — report them, do not
treat them as text changes.

`audit_applied` checks: four timeline hashes equal, backup exists, no overlap
within a track, no non-positive durations, and text end ≤ `tm_duration`.

`capcut lint` exits **1** when it has warnings. Parse its JSON from stdout; do
not use the exit code as the pass/fail signal.

Finally, open a sample of projects in CapCut and scrub the intro, a split ayah,
and the last ayah.

---

## Step 5 — Report

```powershell
python write_final_report.py
```

Writes `retiming_report.md` and `retiming_report.csv` to `QRT_REPORT_DIR`
(default `C:\QuroniKarim\AbdulBaset_AbdulSamad\`). Include per-surah units,
cues, added, removed, tracks, backup, timing problems; list added cues, the
istiʿādha policy, and every anomaly.

---

## Decision rules

| Situation | Action |
|---|---|
| New audio directory + projects directory given | Run Phase 0 first, then retime from that same audio |
| New MP3 is longer | Last background extends; project duration grows |
| New MP3 is shorter | Last background shortens; old longer `duration` may remain until the retiming apply recomputes it |
| Final background starts after the new audio end | Stop; consolidate/shorten the background first |
| Missing or duplicate numbered MP3 | Skip that project; ask the user; never borrow another surah's audio |
| Project has external user timing edits | Keep it in scope; preserve text/styles, but retiming replaces timing. Do not exclude 002. |
| CapCut is open | Stop; ask the user to close it before applying |
| Project saved externally during the run | Do not overwrite; verify text, note timing nudges, re-run validators |
| Long pause before the next ayah | Apply the default `timings_lead`: 1 s lead for 2–5 s gaps, 2 s for >5 s |
| Exact recitation sync is required | Skip lead-in; apply `timings/` unchanged |
| Correct track hidden | Unhide it; remove stale visible cues |
| Duplicate hidden tracks | Verify duplicates, remove their cues, drop empty tracks |
| Audio contains a second surah | Filter to the target block; warn about the unsubtitled tail |
| Project 30 audio includes Luqman after Ar-Rum | Trim to Ar-Rum at 2258 s; keep the original, rematch background, reapply `timings_lead/030.json` |
| Audio lacks istiʿādha | Remove the old cue |
| Audio has istiʿādha but project lacks it | Add it from canonical text, cloning style |
| Split cue has no word span | Proportional fallback; log it |
| 1–2 missing word indices | Accept if boundaries are ordered and gapless |
| >2 missing words or words out of order | Reject alignment; rerun that surah |
| Cue text edited externally | Preserve the user's text; only restore timing if asked |
| Timerange differs by ≤2 µs | CapCut re-serialization rounding; ignore |
| Only line breaks differ | External reflow; ignore, but report |
| Removing a stale track shortens the project | Recompute `duration`, `tm_duration`, `draft_last_edit_time` |

**Project 30 is a pending one-off.** Keep `audio\030.mp3` untouched; create
`audio_arum\030.mp3` cut at 2258.0 s (37:38), run Phase 0 for surah 30, then
reapply `timings_lead\030.json` to recompute duration. Full procedure:
`references/lessons-learned.md`.

## Pitfalls learned the hard way

1. **CapCut can overwrite your work.** In this run project 2 was opened and
   saved at 19:59 while the batch was running; 21 cues were reflowed, the
   basmala moved to 0–6.5 s, and the last ayah was extended to 15849.233 s.
   Those were left as user edits. Always check process state and mtimes.
2. **Writing only the root file is not enough.** CapCut reads the nested
   timeline and `template-2.tmp` mirrors. All four must be byte-identical.
3. **`capcut lint` returning exit code 1 is normal** when there are warnings;
   the JSON on stdout is still valid.
4. **Hidden text tracks are often the correct ones**, especially after earlier
   repair attempts. A stale visible track can be from another surah entirely.
5. **`surahs[0]` is a trap.** Multi-surah files exist; filter by `surah` and
   fail loudly if the target block is absent.
6. **The canonical SRT includes the basmala in the first cue** for most surahs.
   Strip it there, not after import.
7. **An old istiʿādha cue proves nothing.** Only the aligner's intro words are
   evidence that the audio contains it.
8. **Never round to milliseconds.** Use microseconds, but compare frames at
   30 fps. CapCut re-saves with ±1 µs rounding; allow 2 µs in validators.
9. **Do not merge split cues to satisfy lint.** Long-cue warnings are expected
   when preserving the user's layout. Merging destroys their line breaks.
10. **Adding a cue is more than a new segment.** Clone `extra_material_refs`
    with fresh IDs and rescale style ranges, or animations and colors attach to
    the wrong characters.
11. **A removed stale track can shorten the project.** Recompute duration from
    the longest remaining segment and update both metadata files.
12. **Aligner gaps are usually harmless.** 19 timing files had one or two
    missing single-word indices; all boundaries stayed gapless and the run
    completed. Only structural failures are fatal.
13. **Parallelism has a ceiling.** Three aligner processes with 4 threads each
    saturated the CPU. More processes only add contention; use long timeouts.
14. **`apply_batch.py --skip-applied` hardcodes surah 1 as already applied.**
    Use `--force` when re-applying 001.
15. **Lead-in shortens the previous cue, it does not overlap.** Move the
    boundary; keep at least 1 s of the previous unit after its last word, and
    never apply a 2 s lead when the gap is 5 s or less.
16. **Keep the original SRT directory untouched.** New output belongs in
    `timings\`; the canonical files are the text source for rebuilds.
17. **The web Audio + Background Apply has no backups.** Use
    `replace_audio.py`; it backs up every selected project before calling the
    engine.
18. **Background matching is a video clip edit.** Change the last background
    segment's source and target durations together; leaving one behind causes
    a freeze or a black tail.
19. **Phase 0 is not a subtitle step.** Verify subtitle text/timing are
    unchanged. Only audio/background/duration fields may move.
20. **A shorter swap can leave the old duration.** The draft may still be
    longer than the new audio until retiming recomputes it. Do not hand-edit it
    in Phase 0.
21. **Locked projects are real.** A read-only preview on 2026-12-10 reported
    project 007 locked while CapCut had it open. Close CapCut and rerun; never
    force a locked project.

## Files

- `references/workflow.md` — detailed runbook, data shapes, and rerun steps.
- `references/lessons-learned.md` — the 114-project case study and incidents.
- `references/draft-format.md` — CapCut draft JSON fields touched by the apply.
- `references/new-reciter-prompt.md` — fill-in prompt template for a new audio set.
- `scripts/README.md` — script index and environment variables.
- `scripts/` — validated copies of the pipeline:
  `replace_audio.py`, `qrt_batch.py`, `qrt_validate.py`, `qrt_to_timings.py`,
  `add_lead_in.py`, `apply_timings.py`, `apply_batch.py`, `validate_applied.py`,
  `verify_text_preserved.py`, `audit_applied.py`, `inventory_projects.py`,
  `write_final_report.py`.

The scripts honor the `QRT_*` environment variables documented in
`scripts/README.md`; unset values fall back to the validated AbdulBaset paths.
Set the paths for the new reciter instead of editing the script constants.
