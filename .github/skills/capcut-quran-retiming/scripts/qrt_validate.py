import json
import os
import sys

WORK = os.environ.get("QRT_WORK_DIR", r"C:\Users\Family\AppData\Local\Temp\opencode")
INFO = os.environ.get(
    "QRT_SURAH_INFO", os.path.join(WORK, "QuranReciteToText", "data", "surah_info.json")
)
PILOT = os.environ.get("QRT_OUT", os.path.join(WORK, "qrt_pilot"))


def validate(path, surah):
    d = json.load(open(path, encoding="utf-8"))
    info = json.load(open(INFO, encoding="utf-8"))[str(surah)]
    issues = []
    if len(d.get("surahs", [])) != 1:
        issues.append(f"detected {len(d.get('surahs', []))} surah blocks")
    if not d.get("surahs"):
        return issues, None
    block = d["surahs"][0]
    if block.get("surah") != surah:
        issues.append(f"detected surah {block.get('surah')} instead of {surah}")
    ayahs = block.get("ayahs", [])
    nums = [a["ayah"] for a in ayahs]
    if nums != list(range(1, info["num_verses"] + 1)):
        issues.append(f"ayah sequence mismatch: {len(nums)} ayahs, first {nums[:5]}, last {nums[-5:]}")
    prev_end = -1.0
    for a in ayahs:
        n = a["ayah"]
        if n < 1 or n > info["num_verses"]:
            continue
        expected = info["verses"][n - 1]["num_words"]
        words = [w for seg in a["segments"] for w in seg["words"]]
        if len(words) != expected:
            issues.append(f"ayah {n}: {len(words)} words, expected {expected}")
        ref = a.get("matched_ref", "")
        if not ref.startswith(f"{surah}:{n}:"):
            issues.append(f"ayah {n}: matched_ref {ref!r}")
        if a["start"] > a["end"] + 1e-6:
            issues.append(f"ayah {n}: start > end")
        if a["start"] < prev_end - 0.5:
            issues.append(f"ayah {n}: starts {a['start']-prev_end:.2f}s before previous end")
        prev_end = a["end"]
        low = [w for w in words if w.get("score", 1.0) < 0.5]
        if low:
            issues.append(f"ayah {n}: {len(low)} low-score words")
    intro = block.get("intro")
    intro_desc = None
    if intro:
        locs = [w.get("location", "") for w in intro.get("words", [])]
        has_isti = any(l.startswith("0:") for l in locs)
        has_basm = any(l.startswith("1:1:") for l in locs)
        intro_desc = {"start": intro.get("start"), "end": intro.get("end"),
                      "istiadha": has_isti, "basmala": has_basm,
                      "words": len(locs)}
        if not has_isti and not has_basm:
            issues.append(f"intro with unknown locations {locs[:3]}")
    return issues, {"ayahs": len(ayahs), "intro": intro_desc,
                    "start": ayahs[0]["start"] if ayahs else None,
                    "end": ayahs[-1]["end"] if ayahs else None}


if __name__ == "__main__":
    for s in [int(x) for x in sys.argv[1:]]:
        path = os.path.join(PILOT, f"{s:03}_output.json")
        issues, summary = validate(path, s)
        print(f"\n=== {s} === {summary}")
        for i in issues[:20]:
            print("  !", i)
        print(f"  issues: {len(issues)}")
