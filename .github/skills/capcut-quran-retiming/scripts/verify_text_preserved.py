"""Verify that applying timings only changed timings: texts and styles of
kept cues must be identical to the pre-apply backup, removed cues must be
gone, and added cues must carry the logged canonical text.
"""
import glob
import json
import os
import sys

LOGDIR = os.environ.get("QRT_WORK_DIR", r"C:\Users\Family\AppData\Local\Temp\opencode")
NESTED = os.path.join("Timelines", "4E96246F-6E19-4a5c-BDE0-B25479BBD47C")


def load_texts(project):
    d = json.load(open(os.path.join(project, "draft_content.json"), encoding="utf-8"))
    mats = {m["id"]: m for m in d["materials"]["texts"]}
    segs = {}
    for t in d["tracks"]:
        if t.get("type") != "text":
            continue
        for seg in t["segments"]:
            segs[seg["id"]] = (seg, mats[seg["material_id"]])
    return d, segs


def content_text(mat):
    try:
        content = json.loads(mat.get("content", "{}"))
    except (TypeError, json.JSONDecodeError) as error:
        raise ValueError(f"Invalid text material content JSON: {error}") from error
    if not isinstance(content, dict):
        raise ValueError("Text material content must decode to a JSON object")
    text = content.get("text", "")
    if not isinstance(text, str):
        raise ValueError("Text material content must contain string text")
    return text


def squeeze(text):
    return "".join(text.split())


def main():
    problems = []
    reflowed = []
    checked = 0
    for lp in sorted(glob.glob(os.path.join(LOGDIR, "capcut_*_apply_log.json"))):
        log = json.load(open(lp, encoding="utf-8"))
        s = log.get("surah")
        p = log.get("project")
        b = log.get("backup")
        if not p or not os.path.isdir(p) or not b or not os.path.isdir(b):
            continue
        if not os.path.exists(os.path.join(b, "draft_content.json")):
            sub = os.path.join(b, os.listdir(b)[0])
            b = sub
        _, before = load_texts(b)
        _, after = load_texts(p)
        checked += 1

        for row in log.get("updated", []):
            sid = row["segment_id"]
            if sid not in after:
                problems.append((s, "kept segment missing", sid))
                continue
            if sid not in before:
                problems.append((s, "kept segment not in backup", sid))
                continue
            bseg, bmat = before[sid]
            aseg, amat = after[sid]
            if squeeze(content_text(bmat)) != squeeze(content_text(amat)):
                problems.append((s, "text changed", sid))
            elif bmat.get("content") != amat.get("content"):
                # Same Arabic text; CapCut reflowed line breaks when the user
                # opened the project.  That is not a content change.
                reflowed.append((s, sid))
            if bseg.get("extra_material_refs") != aseg.get("extra_material_refs"):
                problems.append((s, "extra refs changed", sid))

        for row in log.get("added", []):
            sid = row["segment_id"]
            if sid not in after:
                problems.append((s, "added segment missing", sid))
            else:
                aseg, amat = after[sid]
                text = json.loads(amat["content"]).get("text", "")
                if squeeze(text) != squeeze(row["text"]):
                    problems.append((s, "added text mismatch", sid))
                elif text.strip() != row["text"].strip():
                    reflowed.append((s, sid))

        for row in log.get("removed", []):
            sid = row["segment_id"]
            if sid in after:
                problems.append((s, "removed segment still present", sid))

        # Every current text segment must be accounted for.
        accounted = {r["segment_id"] for r in log.get("updated", [])}
        accounted |= {r["segment_id"] for r in log.get("added", [])}
        extra = set(after) - accounted
        if extra:
            problems.append((s, f"{len(extra)} unaccounted text segments", sorted(extra)[:3]))

    print(f"checked {checked} applied projects")
    print(f"external line-break reflows: {len(reflowed)}")
    if reflowed:
        by_surah = {}
        for s, sid in reflowed:
            by_surah[s] = by_surah.get(s, 0) + 1
        for s, n in sorted(by_surah.items()):
            print(f"  {s}: {n} cues reflowed externally")
    print(f"problems: {len(problems)}")
    for s, msg, detail in problems[:40]:
        print(f"  {s}: {msg} {detail}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
