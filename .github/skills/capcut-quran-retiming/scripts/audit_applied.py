import glob
import hashlib
import json
import os
import sys

ROOT = os.environ.get(
    "QRT_PROJECTS_DIR",
    r"C:\Users\Family\AppData\Local\CapCut\User Data\Projects\com.lveditor.draft",
)
LOGDIR = os.environ.get("QRT_WORK_DIR", r"C:\Users\Family\AppData\Local\Temp\opencode")
NESTED = os.path.join("Timelines", "4E96246F-6E19-4a5c-BDE0-B25479BBD47C")


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    rows = []
    problems = []
    for log_path in sorted(glob.glob(os.path.join(LOGDIR, "capcut_*_apply_log.json"))):
        log = json.load(open(log_path, encoding="utf-8"))
        s = log.get("surah")
        p = log.get("project")
        if not p or not os.path.isdir(p):
            problems.append((s, "missing project"))
            continue
        root = os.path.join(p, "draft_content.json")
        nested = os.path.join(p, NESTED, "draft_content.json")
        root_t = os.path.join(p, "template-2.tmp")
        nested_t = os.path.join(p, NESTED, "template-2.tmp")
        hashes = {}
        for label, path in (("root", root), ("nested", nested), ("root_t", root_t), ("nested_t", nested_t)):
            hashes[label] = sha(path) if os.path.exists(path) else None
        mirrors_ok = len(set(hashes.values())) == 1 and hashes["root"] is not None
        if not mirrors_ok:
            problems.append((s, f"mirrors differ {hashes}"))
        backup = log.get("backup")
        if not backup or not os.path.isdir(backup):
            problems.append((s, "missing backup"))
        d = json.load(open(root, encoding="utf-8"))
        max_end = 0
        text_cues = 0
        for t in d["tracks"]:
            if t.get("type") != "text":
                continue
            segs = sorted(t["segments"], key=lambda x: x["target_timerange"]["start"])
            text_cues += len(segs)
            prev_end = None
            for seg in segs:
                tr = seg["target_timerange"]
                st, du = tr["start"], tr["duration"]
                if du <= 0:
                    problems.append((s, f"nonpositive duration {du}"))
                if prev_end is not None and st < prev_end:
                    problems.append((s, f"overlap within track {st} < {prev_end}"))
                prev_end = st + du
                max_end = max(max_end, prev_end)
        meta = json.load(open(os.path.join(p, "draft_meta_info.json"), encoding="utf-8"))
        tm_duration = meta.get("tm_duration")
        if tm_duration is not None and max_end > tm_duration + 1:
            problems.append((s, f"text end {max_end} > tm_duration {tm_duration}"))
        rows.append({"surah": s, "cues": text_cues, "tracks": len(d["tracks"]),
                     "max_end_s": round(max_end / 1e6, 3), "tm_duration_s": round(tm_duration / 1e6, 3) if tm_duration else None,
                     "mirrors_ok": mirrors_ok, "backup": backup})
    print(f"applied logs: {len(rows)}")
    for r in rows:
        print(f"  {r['surah']:3} cues={r['cues']:3} tracks={r['tracks']} end={r['max_end_s']:9.3f} "
              f"tm={r['tm_duration_s']} mirrors={r['mirrors_ok']}")
    print(f"problems: {len(problems)}")
    for s, msg in problems:
        print(f"  {s}: {msg}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
