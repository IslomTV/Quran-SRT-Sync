import csv
import hashlib
import json
import os
import sys

WORK = os.environ.get("QRT_WORK_DIR", r"C:\Users\Family\AppData\Local\Temp\opencode")
ROOT = os.environ.get(
    "QRT_PROJECTS_DIR",
    r"C:\Users\Family\AppData\Local\CapCut\User Data\Projects\com.lveditor.draft",
)
OUT = os.environ.get("QRT_INVENTORY_OUT", os.path.join(WORK, "project_inventory.json"))

rows = []
for name in sorted(os.listdir(ROOT), key=lambda s: (int(s.split(".")[0]) if s.split(".")[0].isdigit() else 999, s)):
    if not name.split(".")[0].isdigit():
        continue
    surah = int(name.split(".")[0])
    p = os.path.join(ROOT, name)
    dc = os.path.join(p, "draft_content.json")
    if not os.path.exists(dc):
        rows.append({"surah": surah, "folder": name, "error": "no draft_content.json"})
        continue
    try:
        with open(dc, encoding="utf-8") as draft_file:
            d = json.load(draft_file)
    except (OSError, UnicodeError, json.JSONDecodeError) as e:
        rows.append({"surah": surah, "folder": name, "error": f"json: {e}"})
        continue

    tracks = d.get("tracks", [])
    text_tracks = [t for t in tracks if t.get("type") == "text"]
    text_segs = sum(len(t.get("segments", [])) for t in text_tracks)
    audio_mats = d.get("materials", {}).get("audios", [])
    video_mats = d.get("materials", {}).get("videos", [])
    text_mats = d.get("materials", {}).get("texts", [])

    # audio segment range
    audio_segs = []
    for t in tracks:
        if t.get("type") == "audio":
            for s in t.get("segments", []):
                audio_segs.append({
                    "start": s.get("target_timerange", {}).get("start"),
                    "duration": s.get("target_timerange", {}).get("duration"),
                    "material_id": s.get("material_id"),
                })

    row = {
        "surah": surah,
        "folder": name,
        "duration": d.get("duration"),
        "fps": d.get("fps"),
        "width": d.get("canvas_config", {}).get("width"),
        "height": d.get("canvas_config", {}).get("height"),
        "tracks": len(tracks),
        "text_tracks": len(text_tracks),
        "text_segments": text_segs,
        "text_materials": len(text_mats),
        "audio_segments": len(audio_segs),
        "audio_start": audio_segs[0]["start"] if audio_segs else None,
        "audio_duration": audio_segs[0]["duration"] if audio_segs else None,
        "audio_materials": [
            {
                "id": m.get("id"),
                "path": m.get("path"),
                "duration": m.get("duration"),
                "local_material_id": m.get("local_material_id"),
                "type": m.get("type"),
            }
            for m in audio_mats
        ],
        "video_materials": [
            {"id": m.get("id"), "path": m.get("path"), "duration": m.get("duration")}
            for m in video_mats
        ],
    }

    # text track details: first/last segment times and first text
    if text_tracks:
        segs = []
        texts = {m.get("id"): m for m in text_mats}
        for t in text_tracks:
            for s in t.get("segments", []):
                tr = s.get("target_timerange", {})
                mid = s.get("material_id")
                txt = ""
                if mid in texts:
                    try:
                        content = json.loads(texts[mid].get("content", "{}"))
                        if not isinstance(content, dict):
                            raise ValueError("content must decode to an object")
                        txt = content.get("text", "")
                        if not isinstance(txt, str):
                            raise ValueError("text must be a string")
                    except (TypeError, ValueError) as e:
                        print(
                            f"warning: invalid text material {mid} in {dc}: {e}",
                            file=sys.stderr,
                        )
                        txt = ""
                segs.append({
                    "start": tr.get("start"),
                    "duration": tr.get("duration"),
                    "text": txt.strip()[:60],
                })
        segs.sort(key=lambda x: x["start"] or 0)
        row["first_text_start"] = segs[0]["start"] if segs else None
        row["last_text_end"] = (segs[-1]["start"] + segs[-1]["duration"]) if segs else None
        row["first_text"] = segs[0]["text"] if segs else None
        row["last_text"] = segs[-1]["text"] if segs else None

    # hashes of timeline copies
    files = [
        "draft_content.json",
        "template-2.tmp",
        os.path.join("Timelines", "4E96246F-6E19-4a5c-BDE0-B25479BBD47C", "draft_content.json"),
        os.path.join("Timelines", "4E96246F-6E19-4a5c-BDE0-B25479BBD47C", "template-2.tmp"),
    ]
    hashes = {}
    for f in files:
        fp = os.path.join(p, f)
        if os.path.exists(fp):
            hashes[f] = hashlib.sha256(open(fp, "rb").read()).hexdigest()[:16]
        else:
            hashes[f] = None
    row["hashes"] = hashes
    row["diverged"] = len(set(v for v in hashes.values() if v)) > 1
    rows.append(row)

json.dump(rows, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

print(f"wrote {OUT} ({len(rows)} projects)")
print(f"{'s':>3} {'text':>4} {'dur_s':>8} {'audio_s':>8} {'div':>3}  folder")
for r in rows:
    if r.get("error"):
        print(f"{r['surah']:>3} ERROR {r['error']}")
        continue
    print(f"{r['surah']:>3} {r['text_segments']:>4} {(r['duration'] or 0)/1e6:>8.2f} {(r['audio_duration'] or 0)/1e6:>8.2f} {str(r['diverged']):>3}  {r['folder']}")
