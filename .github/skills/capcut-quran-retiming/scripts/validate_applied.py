import json
import os
import sys

WORK = os.environ.get("QRT_WORK_DIR", r"C:\Users\Family\AppData\Local\Temp\opencode")
sys.path.insert(0, WORK)
import apply_timings as A

FPS = A.FPS


def frame(t_us):
    return round(t_us / 1_000_000 * FPS)


def check(surah, project, log_path):
    timing_doc, units, by_ayah, by_name = A.load_timings(surah)
    unit_by_name = {u["name"]: u for u in units}
    log = json.load(open(log_path, encoding="utf-8"))
    draft = json.load(open(os.path.join(project, "draft_content.json"), encoding="utf-8"))
    texts = {m["id"]: m for m in draft["materials"]["texts"]}
    seg_by_id = {}
    for t in draft["tracks"]:
        if t.get("type") != "text":
            continue
        for seg in t["segments"]:
            seg_by_id[seg["id"]] = (t, seg)

    issues = []
    groups = {}
    for row in log["updated"]:
        groups.setdefault(row["unit"], []).append(row)
    for row in log.get("added", []):
        groups.setdefault(row["unit"], []).append(row)

    for name in sorted(unit_by_name, key=lambda n: unit_by_name[n]["start"]):
        u = unit_by_name[name]
        rows = sorted(groups.get(name, []), key=lambda r: r["new_start"])
        if not rows:
            issues.append(f"{name}: no cues")
            continue
        if len(rows) == 1:
            r = rows[0]
            if frame(r["new_start"]) != frame(u["start"] * 1_000_000):
                issues.append(f"{name}: single cue start {r['new_start']/1e6:.3f} != unit start {u['start']:.3f}")
            if frame(r["new_end"]) != frame(u["end"] * 1_000_000):
                issues.append(f"{name}: single cue end {r['new_end']/1e6:.3f} != unit end {u['end']:.3f}")
            continue

        spans = []
        for r in rows:
            if r.get("text"):
                txt = r["text"]
            else:
                txt = json.loads(texts[seg_by_id[r["segment_id"]][1]["material_id"]]["content"])["text"]
            span = A.word_span_for_row(txt, u)
            if not span:
                issues.append(f"{name}: no word span for {txt[:40]!r}")
                spans.append(None)
            else:
                spans.append(span)

        if all(spans):
            if spans[0][0] != 0:
                issues.append(f"{name}: first cue span starts at word {spans[0][0]}, not 0")
            if spans[-1][1] != len(u["words"]) - 1:
                issues.append(f"{name}: last cue span ends at word {spans[-1][1]}, not {len(u['words'])-1}")
            for k in range(len(spans) - 1):
                if spans[k][1] + 1 != spans[k + 1][0]:
                    issues.append(f"{name}: cue {k+1} span {spans[k][0]}-{spans[k][1]} then {spans[k+1][0]}-{spans[k+1][1]} (not contiguous)")
            # Starts: first at unit start, later at first word of the span.
            if frame(rows[0]["new_start"]) != frame(u["start"] * 1_000_000):
                issues.append(f"{name}: cue 0 start {rows[0]['new_start']/1e6:.3f} != unit start {u['start']:.3f}")
            for k in range(1, len(rows)):
                w = u["words"][spans[k][0]]
                if frame(rows[k]["new_start"]) != frame(w["start"] * 1_000_000):
                    issues.append(f"{name}: cue {k} start {rows[k]['new_start']/1e6:.3f} != word {w['start']:.3f}")
            # Ends chain to the next cue, last at unit end.
            for k in range(len(rows) - 1):
                if rows[k]["new_end"] != rows[k + 1]["new_start"]:
                    issues.append(f"{name}: cue {k} end {rows[k]['new_end']/1e6:.3f} != cue {k+1} start {rows[k+1]['new_start']/1e6:.3f}")
            if frame(rows[-1]["new_end"]) != frame(u["end"] * 1_000_000):
                issues.append(f"{name}: last cue end {rows[-1]['new_end']/1e6:.3f} != unit end {u['end']:.3f}")

        for r in rows:
            seg = seg_by_id[r["segment_id"]][1]
            tr = seg["target_timerange"]
            # CapCut re-serializes microseconds with +/-1 us rounding when a
            # project is opened and saved; do not treat that as a change.
            if (abs(tr["start"] - r["new_start"]) > 2
                    or abs(tr["duration"] - (r["new_end"] - r["new_start"])) > 2):
                issues.append(f"{name}: segment {r['segment_id']} timerange mismatch "
                              f"(current {tr['start']},{tr['duration']} vs logged "
                              f"{r['new_start']},{r['new_end'] - r['new_start']})")

    # Every text cue in the project must be in the log.
    logged = {r["segment_id"] for r in log["updated"]}
    logged |= {r["segment_id"] for r in log.get("added", [])}
    for sid in seg_by_id:
        if sid not in logged:
            issues.append(f"project has unlogged text segment {sid}")
    # Gapless unit chain.
    for a, b in zip(units, units[1:]):
        if frame(a["end"] * 1_000_000) != frame(b["start"] * 1_000_000):
            issues.append(f"unit gap: {a['name']} end {a['end']:.3f} != {b['name']} start {b['start']:.3f}")

    print(f"=== {surah}: {len(units)} units, {len(log['updated'])} cues, "
          f"{len(log.get('added', []))} added, {len(issues)} issues")
    for i in issues[:30]:
        print("  !", i)
    return issues


if __name__ == "__main__":
    surah = int(sys.argv[1])
    project = sys.argv[2]
    log_path = sys.argv[3] if len(sys.argv) > 3 else os.path.join(
        WORK, f"capcut_{surah:03}_apply_log.json")
    issues = check(surah, project, log_path)
    raise SystemExit(1 if issues else 0)
