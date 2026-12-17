# Lessons from the 114-project run

Case study: retiming all 114 Quran projects in CapCut to the AbdulBaset
AbdulSamad recitation, 2026-12-08. This file records what actually happened,
what broke, and the rules that came out of it.

## Result

- **114/114** projects retimed and applied.
- **21 cues added**, **308 removed** in the final logs, plus 12 stale cues
  removed during the surah 101 repair.
- **114 backups** created; **114/114** four-copy timelines byte-identical.
- **114/114** `capcut diagnose`: `ok: true`, `diverged: false`.
- **114/114** `capcut lint`: 0 errors (hundreds of expected long-cue warnings).
- Post-apply validator: 0 issues on 113 projects. Project 2 had external edits
  at the time; the 002 exclusion was rescinded on 2026-12-10.
- Text/style preservation: 0 problems; 21 cues in project 2 were reflowed
  externally (line breaks only).
- Timing files: 114 JSON + SRT; 19 files had one or two single missing word
  indices; 0 critical alignment failures.

## New default order: swap the audio first

The **Audio + Background** updater in `C:\GitHub\quran-srt-sync`
(`core\capcut_audio.py`, UI buttons "Preview Audio + Background" / "Apply Audio
Updates") was added on 2026-12-08. It matches numbered projects to numbered
MP3s, probes the new duration with `ffprobe`, re-links the audio, and resizes
the final `background.png` clip to the new audio end. On 2026-12-09 this became
**Phase 0** of this skill.

Rules that came out of it:

1. When the user gives a **new audio directory + CapCut project directory**,
   replace the audio and match the background **first**. Only then inventory,
   align, and retime.
2. The MP3 that plays in CapCut must be the MP3 that QuranReciteToText reads.
   Never align the old audio and apply those timings to a swapped project.
3. Background matching means the last contiguous `background.png` segment ends
   exactly at `audio_start + new_audio_duration`. Its `source_timerange` and
   `target_timerange` durations change together.
4. Phase 0 may change audio/background/duration fields, but must not change
   subtitle text, line splits, styles, or subtitle timing. The engine checks a
   subtitle fingerprint before writing; the wrapper verifies after.
5. The MP3 stays external. Never copy it into the CapCut project folder.
6. The quran-srt-sync web **Apply** writes without backups. Use the skill's
   `replace_audio.py` wrapper, which backs up every selected project first.
7. The engine updates `draft_content.json` files but not their `template-2.tmp`
   mirrors. The wrapper refreshes every mirror from the updated root, then
   verifies all four copies are byte-identical. Without that step the mirror
   gate fails even though the audio swap succeeded.
8. Include all 114 projects by default. The earlier 002 exclusion was rescinded
   on 2026-12-10; do not add a standing `--exclude` for it. Preserve text and
   styles, but retiming replaces timing.
9. A `preview` can show 113/114 when CapCut holds one project's lock; with
   CapCut closed, the same preview matched 114/114 on 2026-12-10. Locked is a
   state, not a permanent exclusion.
10. If the new audio is **shorter**, the draft `duration` may stay at the old
    longer value until the retiming apply recomputes it from the longest
    remaining segment. Do not hand-edit the duration in Phase 0.
11. If the final background clip starts **after** the new audio end, stop and
    consolidate/shorten the background in CapCut first. The engine refuses to
    guess.
12. The retiming phase must include 002 too; the earlier exclusion was
    rescinded. Its previous external timing edits will be replaced by the new
    timing, per the user's instruction.

Preview smoke test on 2026-12-10 (read-only, no files written): with CapCut
open, 113 of 114 projects matched and 007 was reported as locked; with CapCut
closed, the same preview matched 114/114 with 0 issues. This confirms the
wrapper's matching, duration probing, and blocker reporting.

## What was added

| Surah | Added |
|---|---|
| 1 | istiʿādha |
| 2 | ayahs 47, 134 |
| 26 | ayahs 174–189 (16 cues) |
| 58 | istiʿādha |
| 85 | istiʿādha |

Total 21 cues. The surah 2 and 26 additions were ayahs present in the canonical
SRT but absent from the project. The istiʿādha additions were intros present in
the audio but absent from the project.

## Istiʿādha policy

The old projects were inconsistent: some had an istiʿādha cue regardless of the
audio. The aligner's intro words are the only reliable evidence.

- **Added/restored:** 1, 58, 85.
- **Already present and kept:** 35.
- **Removed because the audio lacks it:** 3, 4, 5, 6, 7, 8, 9, 10, 12, 15, 18,
  21, 24, 27, 30, 39, 43, 50, 59, 74 (20 cues).

Never "fix" a missing istiʿādha by copying one from another project. If the
audio does not contain it, the correct cue count is zero.

## Incidents and fixes

### 1. Surah 30 audio contains surah 31

`030.mp3` is 61:02 long. The aligner found two blocks:

- surah 30 (Ar-Rum): first ayah at 11.745 s, last end at 2257.100 s;
- surah 31 (Luqman): 2269.865 s → 3655.265 s (37:50–60:55).

Project 30 has only Ar-Rum's 60 ayahs, so the last ~23 minutes of the timeline
had no subtitle. This is a source-media problem, not a timing bug.

**Decision (2026-12-10): trim the audio to the end of Ar-Rum.** Keep the
original `audio\030.mp3` untouched; do not add Luqman to project 30 and do not
leave the ~23-minute gap.

Future procedure:

1. Create a separate trimmed file `audio_arum\030.mp3` at **2258.0 s
   (37:38.0)**. The last Ar-Rum unit ends at 2257.100 s; Luqman starts at
   2269.865 s. The 2258.0 s cut keeps a 0.9 s tail and stays 11.865 s clear of
   Luqman. Use `ffmpeg -t 2258.0 -c copy`; confirm with `ffprobe`.
2. Close CapCut. Preview and apply Phase 0 for surah 30 only:
   `replace_audio.py --audio-dir ...\audio_arum --projects-dir <drafts> --surahs 30 --apply`.
   The project folder is `30. Rum - الروم`; its current duration is
   3661.746256 s. The wrapper backs it up and shrinks the final
   `background.png` clip to 2258 s. Do not pass `--exclude 30`.
3. Copy `capcut_030_apply_log.json` aside first; `write_final_report.py` reads
   these logs and the reapply overwrites it. Then reapply the lead-in timing to
   recompute duration. Set `QRT_TIMINGS_DIR` to `...\timings_lead` and run
   `apply_timings.py 30`. Use `timings_lead\030.json` (61 units, last end
   2257.100 s), not the exact `timings\030.json`; project 30 already uses the
   lead-in variant.
4. Validate: audio and background end at 2258 s, subtitles unchanged, four
   mirrors byte-identical, `capcut diagnose` ok/not diverged, `capcut lint`
   0 errors. After the reapply the duration should be about 2258 s.

Do not let the converter take `surahs[0]` blindly. `apply_batch.py` filters the
target block and fails if it is absent.

### 2. Surah 101 had the correct track hidden

The visible text track was a stale surah-100 track. The correct surah-101 track
was hidden. The first apply pass removed 12 stale cues and unhid 101. The
project duration was corrected from 134.77 s to 121.87 s. This is why track
selection must inspect every text track and prefer content over visibility, but
still unhide the chosen primary.

### 3. Surah 2 had hidden duplicate tracks

Two hidden text tracks duplicated existing cues (288 cues total). They were
removed after verifying the text matched kept cues. The visible primary track
was kept. Lesson: duplicate tracks are common; count cues per project before
and after, and expect the removed count to be large.

### 4. Project 2 was saved in CapCut during the batch

At 19:59, while the batch was running, project 2 was opened and saved in
CapCut. Effects:

- 21 cues had line breaks reflowed (Arabic text unchanged);
- basmala moved from 0.4–6.5 s to 0–6.5 s;
- last ayah extended from 15847.067 s to 15849.233 s;
- two added cues showed a text/whitespace difference.

These were treated as user edits and left in place. The validator was relaxed
to:

- compare whitespace-squeezed text for preservation;
- report line-break-only differences separately;
- allow 2 µs timerange rounding.

Do not restore a backup over a project the user has saved. First determine
whether the changes are theirs.

### 5. CapCut re-serializes microseconds

After an external save, many timeranges differed by exactly 1 µs (for example
`2331600000` vs `2331600000`, duration `111866667` vs `111866666`). This is
normal float/JSON re-serialization. Validators must tolerate ~2 µs; otherwise a
clean project reports dozens of false mismatches.

### 6. Line-break reflow is not a text change

CapCut re-wraps Arabic text when a project is opened. The string changes, but
the visible content does not. Compare `"".join(text.split())` before reporting
a content change. In this run, 21 cues were reflowed and 0 texts changed.

### 7. `capcut lint` exits 1 on warnings

The CLI returns exit code 1 when warnings exist, even with 0 errors. The JSON
on stdout is valid. Parse `summary.errors`; do not treat exit code 1 as failure.

### 8. Removing a stale track shortens the project

Surah 101's duration was defined by the stale track. After removal, the draft
duration and `tm_duration` had to be recomputed from the longest remaining
segment. Always update:

- `draft["duration"]`;
- `draft_meta_info.json` `tm_duration`;
- `draft_settings` `draft_last_edit_time`;
- `draft_meta_info.json` `tm_draft_modified`.

### 9. Alignment gaps are usually acceptable

19 timing files had one or two single missing word indices:

- 2: ayah 243 [28]
- 4: ayah 47 [24]
- 5: ayah 61 [16]
- 6: ayah 85 [7], 137 [20]
- 7: ayah 165 [10], 188 [21]
- 8: ayah 42 [1]
- 11: ayah 24 [11]
- 12: ayah 77 [13]
- 18: ayah 53 [10]
- 27: ayah 73 [10]
- 32: ayah 9 [14]
- 34: ayah 12 [27]
- 37: ayah 98 [5]
- 38: ayah 38 [4]
- 42: ayah 7 [22]
- 47: ayah 20 [6]
- 57: ayah 19 [7]
- 67: ayah 10 [11], 23 [12]
- 105: ayah 5 [3]

All boundaries stayed gapless and the affected cue timing was within a word of
the recitation. Do not fail the whole surah for this; only "no usable words" or
"out of order" are fatal.

### 10. CPU saturation

Three aligner workers with 4 threads each saturated the CPU. More workers did
not finish faster; they only increased contention. Use the longest possible
shell timeout and let the batch run. Alignment outputs are skipped when already
present, so an interrupted batch resumes safely.

### 11. `--skip-applied` hardcodes surah 1

`apply_batch.py` treats surah 1 as always applied when `--skip-applied` is set.
Use `--force` when re-applying 001, or you will silently skip it.

### 12. Surah 1 needed a second pass

The first pass left surah 1 without an istiʿādha cue; the intro-addition path
was added after that pass. Re-applying surah 1 restored the cue at 0.5–9.0 s,
with the basmala at 9.0–19.933 s.

Lesson: treat istiʿādha as a first-class unit, not as a special case in the
removal path.

### 13. Surah 26 was missing 16 ayahs

The project jumped from ayah 173 to the end. The canonical SRT had 174–189. All
16 cues were cloned from the nearest kept cue's style and inserted with their
aligned timings. Check ayah coverage per project before applying; a missing tail
is easy to miss.

### 14. Existing split cues are the layout

Some projects split one ayah across two cues for line length. Merging them would
satisfy lint but destroy the user's layout. The word-span planner keeps both
cues and moves the boundary to the first word of the second line. Validate that
spans are contiguous and that the first starts at word 0 and the last ends at
the last word.

### 15. Original SRT must stay untouched

All new output goes to `timings\`. The `srt\arabic\` files are the canonical
text and were never modified. This makes it possible to rebuild after an
alignment or apply bug without losing the source.

## Display lead-in (default)

The gap-aware display lead-in is the default; exact sync is the opt-out. It
works like this:

- gap < 2 s: 0 s
- gap 2–5 s: 1 s
- gap > 5 s: 2 s
- always keep at least 1 s of the previous unit after its last word

The 114 timing files contain 6,117 ayah-to-ayah gaps: 96.3% are at least 1 s,
89.1% at least 2 s, median 4.0 s, 26.9% at least 5 s. The lead therefore applies
to most ayahs; it is a viewing-style change, not a timing correction.

Pilot on 001/003/100:

| Surah | 1 s leads | 2 s leads | Result |
|---|---:|---:|---|
| 1 | 5 | 1 | all gates pass |
| 3 | 149 | 38 | all gates pass |
| 100 | 7 | 3 | all gates pass |

Rolled out to 113 projects on 2026-12-08 (002 was excluded at the time): 6,065
units, 3,702 × 1 s, 1,587 × 2 s, 776 exact. All 113 passed `diagnose`, `lint`
(0 errors), and the post-apply validator; text preservation had 0 problems; all
mirrors equal.

The 002 exclusion was rescinded on 2026-12-10. A full 114-project run must
include 002 and generate/apply `timings_lead/002.json` too. Its previous
external timing edits will be replaced by the new timing; preserve text and
styles. The rollout kept `speech_start` unchanged and moved only `start`/`end`
display boundaries, so sync validation still checks the recitation. Project 2's
file mtime stayed at 19:59 during the original rollout because it was excluded
then.

Treat this as the default for every future retime; the user should not have to
mention it. Switch to exact timing only on an explicit request.

## What I would do again

1. Close CapCut. Check again before every batch.
2. If the audio changed, run Phase 0 first and verify the background endpoint.
3. Inventory and hash all four timeline copies before touching anything.
4. Pilot on 001 and 100; inspect them in CapCut, not just JSON.
5. Align everything first; convert and validate in batches.
6. Apply with `--dry-run` for a new batch, inspect track selection, then apply.
7. Run all five gates per project immediately after apply.
8. Keep the apply logs; they are required for validation and reporting.
9. Re-run the whole-set validators at the end, after any external saves.
10. Report anomalies explicitly: multi-surah audio, hidden tracks, added
    ayahs, removed istiʿādha cues, external edits, alignment gaps.
11. Leave the user's later edits alone.

## Final checklist

- [ ] New audio + project directories were found; Phase 0 preview reviewed.
- [ ] Backups exist for every Phase 0 project.
- [ ] Audio material/clip matches the new MP3 duration.
- [ ] Last background end equals the new audio end.
- [ ] Phase 0 left subtitle text and timing unchanged.
- [ ] Alignment was regenerated from the **new** audio, not the old one.
- [ ] CapCut closed before apply.
- [ ] 114/114 backups exist.
- [ ] 114/114 four timeline copies byte-identical.
- [ ] `diagnose` ok and not diverged.
- [ ] `lint` 0 errors.
- [ ] `validate_applied` 0 issues.
- [ ] `verify_text_preserved` 0 problems.
- [ ] `audit_applied` 0 problems.
- [ ] Added/removed counts reconcile with the logs.
- [ ] Istiʿādha matches the audio, surah by surah.
- [ ] Multi-surah audio documented.
- [ ] Lead-in, if requested, piloted first, then rolled out only after all gates pass.
- [ ] Report written to `retiming_report.md/.csv`.
- [ ] Project 30: audio trimmed to Ar-Rum at 2258 s, background rematched,
      `timings_lead/030.json` reapplied.
