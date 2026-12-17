# New-reciter job prompt template

Copy this into the chat and replace every `<...>` placeholder. Keep the safety
lines and the "all 114" instruction unless you intentionally want a subset.

```text
Use the capcut-quran-retiming skill for a new-reciter job.

New reciter: <RECITER_NAME>
New audio directory: <AUDIO_DIR>
CapCut projects directory: <PROJECTS_DIR>
Backup directory: <BACKUPS_DIR>
Work / log directory: <WORK_DIR>
Aligner output directory: <ALIGNER_OUT_DIR>
Exact timings directory: <TIMINGS_DIR>
Lead-in timings directory: <TIMINGS_LEAD_DIR>
Report directory: <REPORT_DIR>
Canonical Arabic SRT directory: <SRT_DIR>

The audio directory must contain one numbered MP3 per surah: 001.mp3 … 114.mp3
(1.mp3 … 114.mp3 also works). Use all 114 projects. Do not exclude project 002
or any other project unless I explicitly name an exclusion in this prompt.

The canonical Arabic SRT files are the text source and do not change with the
reciter. Project 002 is included; its previous external timing edits will be
replaced by the new timing, while its text, line splits, and styles are
preserved.

Required order:
1. Phase 0 first: replace each project's audio with the numbered MP3s and match
   the final background.png clip to the new audio. Preview first and show me the
   matching, durations, background endpoints, and blockers. Apply only after the
   preview is clean. Back up every project before writing, close CapCut first,
   refresh and verify all four timeline mirrors, and confirm subtitles are
   unchanged.
2. Inventory the projects and confirm each audio duration and background end.
3. Pilot on surahs 001 and 100. Do not batch until both pass every gate.
4. Run forced alignment on the new audio for all 114 surahs.
5. Convert to gapless 30 fps timings and SRT.
6. Add the default gap-aware 1–2 s lead-in to every project, including 002.
7. Apply timings to all 114 projects, matching existing cues word-by-word.
8. Validate every project with capcut diagnose, capcut lint, validate_applied,
   verify_text_preserved, and audit_applied. All four mirrors must be identical.
9. Write the report to <REPORT_DIR>.

Preserve:
- all existing Arabic text, line splits, and styling;
- project 30 as Ar-Rum only; if 030.mp3 contains Luqman after Ar-Rum, trim it
  after Ar-Rum and rematch the background before timing;
- the canonical SRT directory (read-only).

Do not:
- exclude 002 or any project by number;
- use the quran-srt-sync web Apply button (it has no backups);
- copy the MP3s into the project folders;
- edit subtitles while CapCut is running.

Set the QRT_* environment variables from the paths above before running the
scripts. If any project is locked, missing an MP3, has no background.png, or has
a background gap, stop and tell me before applying Phase 0. Report per-surah
counts, added/removed cues, anomalies, backup paths, and validation results.
```

## One-shot variant

If you do not want to approve the preview manually, add this sentence to step 1:

```text
If the preview shows no blockers, proceed with the apply without waiting for
another confirmation.
```

## Subset variant

If you only want some surahs, add their numbers explicitly and keep the rest of
the template unchanged:

```text
Only run surahs <LIST>. Leave every other project untouched.
```
