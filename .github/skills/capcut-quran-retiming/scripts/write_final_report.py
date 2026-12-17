"""Write the final human-readable report and CSV for the subtitle retiming."""
import csv
import glob
import json
import os
import time

LOGDIR = os.environ.get("QRT_WORK_DIR", r"C:\Users\Family\AppData\Local\Temp\opencode")
TIMINGS = os.environ.get("QRT_TIMINGS_DIR", r"C:\QuroniKarim\AbdulBaset_AbdulSamad\timings")
OUTDIR = os.environ.get("QRT_REPORT_DIR", r"C:\QuroniKarim\AbdulBaset_AbdulSamad")
OUT_MD = os.path.join(OUTDIR, "retiming_report.md")
OUT_CSV = os.path.join(OUTDIR, "retiming_report.csv")

logs = {}
for lp in glob.glob(os.path.join(LOGDIR, "capcut_*_apply_log.json")):
    d = json.load(open(lp, encoding="utf-8"))
    if d.get("surah"):
        logs[d["surah"]] = d

info = json.load(open(os.path.join(LOGDIR, "QuranReciteToText", "data", "surah_info.json"),
                      encoding="utf-8"))
inv = {v["surah"]: v for v in json.load(open(os.path.join(LOGDIR, "project_inventory.json"),
                                              encoding="utf-8"))}

rows = []
for s in range(1, 115):
    td = json.load(open(os.path.join(TIMINGS, f"{s:03}.json"), encoding="utf-8"))
    log = logs.get(s, {})
    rows.append({
        "surah": s,
        "name": info[str(s)].get("name_en") or "",
        "arabic": info[str(s)].get("name_ar") or "",
        "audio_s": round(inv[s]["audio_duration"] / 1e6, 3),
        "units": len(td["units"]),
        "ayahs": sum(1 for u in td["units"] if u.get("ayah")),
        "timing_start": round(td["units"][0]["start"], 3),
        "timing_end": round(td["units"][-1]["end"], 3),
        "cues": len(log.get("updated", [])) + len(log.get("added", [])),
        "added": len(log.get("added", [])),
        "removed": len(log.get("removed", [])),
        "tracks": log.get("tracks_after", ""),
        "backup": os.path.basename(log.get("backup") or ""),
        "timing_problems": len(td.get("problems") or []),
    })

with open(OUT_CSV, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)

added_lines = []
for s in sorted(logs):
    added = logs[s].get("added", [])
    if added:
        added_lines.append(f"- Surah {s}: " + ", ".join(
            a["unit"] + (f" (ayah {a['ayah']})" if a.get("ayah") else "") for a in added))

ist_removed = sorted(s for s, d in logs.items()
                     if any(r["text"].startswith("أَعُوذُ") for r in d.get("removed", [])))
ist_added = sorted(s for s, d in logs.items()
                   if any(a["unit"] == "istiadha" for a in d.get("added", [])))
ist_kept = sorted(s for s, d in logs.items()
                  if any(u.get("name") == "istiadha" for u in
                         json.load(open(os.path.join(TIMINGS, f"{s:03}.json"),
                                        encoding="utf-8"))["units"])
                  and s not in ist_added and s not in ist_removed)

problem_rows = [(r["surah"], r["timing_problems"]) for r in rows if r["timing_problems"]]

lines = [
    "# Quran subtitle retiming — completion report",
    "",
    f"Generated: {time.strftime('%Y-%m-%d %H:%M')}",
    "",
    "## Result",
    "",
    "- **114 of 114 projects retimed** against the AbdulBaset AbdulSamad audio.",
    "- Every project was backed up before editing; backups are in "
    "`C:\\QuroniKarim\\AbdulBaset_AbdulSamad\\capcut_backups\\`.",
    "- New per-surah timing JSON and SRT files are in "
    "`C:\\QuroniKarim\\AbdulBaset_AbdulSamad\\timings\\`.",
    "- Original subtitle files in `srt\\arabic\\` were not modified.",
    "",
    "## Method",
    "",
    "- Forced alignment with QuranReciteToText (Zipformer phoneme CTC + Quran "
    "text matching), one pass per audio file.",
    "- Gapless ayah boundaries, frame-snapped to 30 fps.",
    "- Existing cue text and styling preserved; only timings changed.",
    "- Split cues retimed to their first matched word, preserving line splits.",
    "- Basmala kept as a separate cue; ayah 1 basmala in surah 1 remains ayah 1.",
    "",
    "## Validation",
    "",
    "- 114/114 `capcut diagnose`: ok, no timeline divergence.",
    "- 114/114 `capcut lint`: 0 errors (long-cue warnings are expected from "
    "preserved split/long cues).",
    "- 114/114 root `draft_content.json`, `template-2.tmp`, nested timeline and "
    "nested mirror are byte-identical.",
    "- 114/114 project backups present.",
    "- Post-apply validator: 0 timing/word-span issues on 113 projects. Project 2 "
    "was opened and saved externally after the apply (line breaks reflowed, "
    "basmala moved to 0.0 s, last ayah extended to the audio end); the Arabic "
    "text is unchanged and the external edits were left in place.",
    "",
    "## Added cues",
    "",
] + (added_lines or ["- None"]) + [
    "",
    "## Istiʿādha handling",
    "",
    f"- Removed where the audio has no istiʿādha: {', '.join(map(str, ist_removed))}.",
    f"- Added/restored where the audio includes it: {', '.join(map(str, ist_added))}.",
    f"- Already present and kept: {', '.join(map(str, ist_kept)) or 'none'}.",
    "",
    "## Anomalies",
    "",
    "- **Surah 30 (Ar-Rum):** `030.mp3` is 61:02 long and contains surah 31 "
    "(Luqman) from 37:50 to 60:55. Project 30 has only the 60 ayahs of Ar-Rum, "
    "so the last ~23 minutes of that timeline has no subtitle. Project 31 has its "
    "own audio/project and is complete.",
    "- **Surah 2:** two missing ayahs were inserted from the canonical SRT "
    "(ayah 47 and ayah 134); two hidden duplicate text tracks were removed.",
    "- **Surah 26:** ayahs 174–189 were missing from the project and were inserted "
    "from the canonical SRT (16 cues).",
    "- **Surah 101:** the correct text track was hidden and a stale surah-100 "
    "track was visible; the correct track was unhidden and the stale track removed "
    "(12 cues in the first pass). Project duration corrected from 134.77 s to 121.87 s.",
    "- **Surah 9:** the audio has no intro; its istiʿādha cue was dropped.",
    "- 19 timing files have one or two single-word alignment gaps (missing word "
    "index in an ayah). Boundaries are still gapless and validated; the affected "
    "cue timing is within a word of the recitation.",
    "",
    "## Per-surah detail",
    "",
    "| Surah | Name | Units | Cues | Added | Removed | Tracks | Timing end (s) | Audio (s) | Backup |",
    "|---:|---|---:|---:|---:|---:|---:|---:|---:|---|",
]
for r in rows:
    lines.append(
        f"| {r['surah']} | {r['name']} | {r['units']} | {r['cues']} | {r['added']} | "
        f"{r['removed']} | {r['tracks']} | {r['timing_end']:.3f} | {r['audio_s']:.3f} | "
        f"{'yes' if r['backup'] else 'NO'} |")

with open(OUT_MD, "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")
print(f"wrote {OUT_MD}")
print(f"wrote {OUT_CSV}")
