"""Add a gap-aware display lead-in to Quran timing JSON and SRT files.

The recitation timing is preserved in `speech_start` / `speech_end`.
`start` becomes the display start (possibly earlier), and each unit ends where
the next display unit begins.  That keeps the timeline gapless without
overlapping subtitles.

Rule (per ayah-to-ayah gap):
    gap < 2s        -> 0s lead
    2s <= gap <= 5s -> 1s lead
    gap > 5s        -> 2s lead
    always keep at least 1s of the previous unit after its last word.

Usage:
    python add_lead_in.py 1 3 100
    python add_lead_in.py --all
"""
import argparse
import json
import os

FPS = 30.0
DEFAULT_INPUT = os.environ.get(
    "QRT_TIMINGS_DIR", r"C:\QuroniKarim\AbdulBaset_AbdulSamad\timings"
)
DEFAULT_OUTPUT = os.environ.get(
    "QRT_TIMINGS_LEAD_DIR", r"C:\QuroniKarim\AbdulBaset_AbdulSamad\timings_lead"
)


def snap_frame(t):
    return int(round(float(t) * FPS))


def frame_seconds(frames):
    return round(frames / FPS, 6)


def srt_time(t):
    total_ms = int(round(float(t) * 1000))
    h, rem = divmod(total_ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(payload, path):
    lines = []
    for i, u in enumerate(payload["units"], 1):
        lines.append(str(i))
        lines.append(f"{srt_time(u['start'])} --> {srt_time(u['end'])}")
        lines.append(u.get("text_arabic", ""))
        lines.append("")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines).rstrip() + "\n")


def add_lead(payload):
    units = payload.get("units") or []
    counts = {0: 0, 1: 0, 2: 0}
    if not units:
        return counts
    units[0]["lead_in"] = 0.0

    for i in range(1, len(units)):
        prev = units[i - 1]
        cur = units[i]
        prev_end_f = snap_frame(prev.get("speech_end", prev["end"]))
        start_f = snap_frame(cur.get("speech_start", cur["start"]))
        gap_f = start_f - prev_end_f

        if gap_f < 2 * FPS:
            lead_f = 0
        elif gap_f <= 5 * FPS:
            lead_f = int(round(FPS))
        else:
            lead_f = int(round(2 * FPS))

        # Keep at least one second of the previous unit after its last word.
        lead_f = min(lead_f, gap_f - int(round(FPS)))
        if lead_f < 0:
            lead_f = 0

        new_start_f = start_f - lead_f
        # Never start before the previous unit's display start.
        prev_start_f = snap_frame(prev["start"])
        if new_start_f <= prev_start_f:
            new_start_f = prev_start_f + 1

        cur["start"] = frame_seconds(new_start_f)
        cur["lead_in"] = frame_seconds(lead_f)
        prev["end"] = cur["start"]
        prev["duration"] = round(prev["end"] - prev["start"], 6)
        cur["duration"] = round(cur["end"] - cur["start"], 6)
        counts[round(cur["lead_in"])] = counts.get(round(cur["lead_in"]), 0) + 1

    payload["timing_mode"] = (
        "Gapless display boundaries; each unit ends where the next begins. "
        "start is display start; speech_start is recitation start."
    )
    payload["lead_in_mode"] = (
        "gap-aware: <2s=0, 2-5s=1s, >5s=2s; at least 1s of the previous "
        "unit remains after its last word"
    )
    return counts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("surahs", nargs="*", type=int)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--input", default=DEFAULT_INPUT)
    ap.add_argument("--output", default=DEFAULT_OUTPUT)
    args = ap.parse_args()

    if not args.all and not args.surahs:
        raise SystemExit("usage: add_lead_in.py <surah> [...] | --all")

    os.makedirs(args.output, exist_ok=True)
    if args.all:
        surahs = sorted(
            int(f[:3]) for f in os.listdir(args.input)
            if f.endswith(".json") and f[:3].isdigit()
        )
    else:
        surahs = args.surahs

    for s in surahs:
        src = os.path.join(args.input, f"{s:03}.json")
        if not os.path.exists(src):
            print(f"{s:03}: missing {src}")
            continue
        payload = json.load(open(src, encoding="utf-8"))
        counts = add_lead(payload)
        jp = os.path.join(args.output, f"{s:03}.json")
        sp = os.path.join(args.output, f"{s:03}.srt")
        with open(jp, "w", encoding="utf-8", newline="\n") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
            f.write("\n")
        write_srt(payload, sp)
        print(f"{s:03}: {len(payload['units'])} units, leads {{0s:{counts.get(0, 0)}, "
              f"1s:{counts.get(1, 0)}, 2s:{counts.get(2, 0)}}} -> {jp}")

    print(f"output: {args.output}")


if __name__ == "__main__":
    main()
