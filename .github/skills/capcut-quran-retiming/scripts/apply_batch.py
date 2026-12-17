import argparse
import glob
import json
import os
import subprocess
import sys

WORK = os.environ.get("QRT_WORK_DIR", r"C:\Users\Family\AppData\Local\Temp\opencode")
sys.path.insert(0, WORK)
import apply_timings as A
import validate_applied as V
import qrt_to_timings as Q
import qrt_validate as QV

SUMMARY = os.environ.get("QRT_BATCH_SUMMARY", os.path.join(WORK, "apply_batch_summary.json"))
CAPCUT_CLI = os.environ.get(
    "QRT_CAPCUT_CLI", r"C:\Users\Family\AppData\Roaming\npm\node_modules\capcut-cli\dist\index.js"
)


def capcut_json(args):
    p = subprocess.run(["node", CAPCUT_CLI] + args, capture_output=True, text=True, encoding="utf-8")
    # `capcut lint` exits 1 when it reports warnings; the JSON is still valid.
    try:
        return json.loads(p.stdout), None
    except json.JSONDecodeError as e:
        return None, f"bad JSON from capcut (exit {p.returncode}): {e}; " \
                     f"{(p.stderr or p.stdout or '').strip()[:300]}"


INFO_DATA = json.load(open(Q.INFO, encoding="utf-8"))


def convert_if_ready(s):
    output = os.path.join(Q.PILOT, f"{s:03}_output.json")
    if not os.path.exists(output):
        return None, "no-output"
    doc = json.load(open(output, encoding="utf-8"))
    blocks = doc.get("surahs", [])
    if len(blocks) > 1:
        # Some source files contain more than one surah (e.g. 030.mp3 also
        # contains surah 31).  Keep only the block for the project surah.
        match = [b for b in blocks if b.get("surah") == s]
        if not match:
            return None, f"critical: no block for surah {s} among {[b.get('surah') for b in blocks]}"
        doc["surahs"] = [match[0]]
        output = os.path.join(Q.PILOT, f"{s:03}_target.json")
        with open(output, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=2)
    issues, info = QV.validate(output, s)
    critical = []
    for i in issues:
        # The raw aligner can stretch an ayah end with a spurious trailing
        # repeat; build() recomputes ends from word indices and orders the
        # units, so only structural problems are fatal here.
        if (i.startswith(("detected", "ayah sequence")) or "matched_ref" in i
                or "unknown locations" in i):
            critical.append(i)
    n = INFO_DATA[str(s)]["num_verses"]
    if info is None or info.get("ayahs") != n:
        critical.append("ayah count mismatch")
    if critical:
        return None, "critical: " + "; ".join(critical[:3])
    payload = Q.build(s, output)
    ayah_units = sum(1 for u in payload["units"] if u.get("ayah"))
    if ayah_units != n:
        return None, f"critical: {ayah_units} ayah units, expected {n}"
    bad = [p for p in payload["problems"] if "no usable words" in p or "out of order" in p]
    if bad:
        return None, "critical: " + "; ".join(bad[:3])
    os.makedirs(Q.OUT_DIR, exist_ok=True)
    jp = os.path.join(Q.OUT_DIR, f"{s:03}.json")
    sp = os.path.join(Q.OUT_DIR, f"{s:03}.srt")
    with open(jp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")
    Q.write_srt(payload, sp)
    return payload, "ok"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("surahs", nargs="+", type=int)
    ap.add_argument("--no-backup", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--keep-going", action="store_true")
    ap.add_argument("--validate-only", action="store_true")
    ap.add_argument("--convert", action="store_true")
    ap.add_argument("--skip-applied", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    applied = set()
    if args.skip_applied and not args.force:
        for lp in glob.glob(os.path.join(WORK, "capcut_*_apply_log.json")):
            try:
                with open(lp, encoding="utf-8") as log_file:
                    log = json.load(log_file)
            except (OSError, json.JSONDecodeError) as error:
                raise SystemExit(f"ERROR: Cannot read apply log {lp}: {error}") from error
            if not isinstance(log, dict) or "surah" not in log:
                raise SystemExit(f"ERROR: Invalid apply log format: {lp}")
            applied.add(log["surah"])

    summary = []
    failed = False
    for s in args.surahs:
        if args.skip_applied and not args.force and (s in applied or s == 1):
            print(f"\n=== {s}: SKIP, already applied ===")
            summary.append({"surah": s, "status": "already-applied"})
            continue
        timing_path = os.path.join(A.TIMINGS, f"{s:03}.json")
        if args.convert and not args.validate_only and not os.path.exists(timing_path):
            try:
                payload, msg = convert_if_ready(s)
            except Exception as e:
                payload, msg = None, f"convert error {e!r}"
            if payload is None:
                print(f"\n=== {s}: SKIP convert, {msg} ===")
                summary.append({"surah": s, "status": "convert-skip", "reason": msg})
                if msg.startswith("critical"):
                    failed = True
                    if not args.keep_going:
                        break
                continue
            print(f"\n=== {s}: converted {len(payload['units'])} units, "
                  f"{len(payload['problems'])} problems ===")
        if not os.path.exists(timing_path):
            print(f"\n=== {s}: SKIP, no timings file ===")
            summary.append({"surah": s, "status": "no-timings"})
            continue
        if args.validate_only:
            p, *_ = A.load_project(s)
            log_path = os.path.join(WORK, f"capcut_{s:03}_apply_log.json")
            if not os.path.exists(log_path):
                print(f"\n=== {s}: SKIP, no apply log ===")
                summary.append({"surah": s, "status": "no-log"})
                continue
            log = json.load(open(log_path, encoding="utf-8"))
            out = {"project": p, "backup": log.get("backup"),
                   "updated": log.get("updated", []), "removed": log.get("removed", []),
                   "added": log.get("added", []), "missing": log.get("missing"),
                   "tracks_after": log.get("tracks_after")}
        else:
            try:
                out = A.apply(s, dry_run=args.dry_run, no_backup=args.no_backup)
            except Exception as e:
                print(f"\n=== {s}: APPLY ERROR {e!r} ===")
                summary.append({"surah": s, "status": "apply-error", "error": repr(e)})
                failed = True
                if not args.keep_going:
                    break
                continue
            if args.dry_run:
                summary.append({"surah": s, "status": "dry-run", "missing": out.get("missing"),
                                "added": len(out.get("added", []))})
                continue
            if out.get("error"):
                summary.append({"surah": s, "status": "error", "error": out["error"]})
                failed = True
                if not args.keep_going:
                    break
                continue

        p = out["project"]
        log_path = os.path.join(WORK, f"capcut_{s:03}_apply_log.json")
        issues = []
        diag, err = capcut_json(["diagnose", p])
        if err:
            issues.append(f"diagnose: {err}")
        else:
            if not diag.get("ok"):
                issues.append("diagnose not ok")
            if diag.get("diverged"):
                issues.append("diagnose diverged")
            if diag.get("write_guard") not in (None, "ok"):
                issues.append(f"write_guard {diag.get('write_guard')}")
        lint, err = capcut_json(["lint", p])
        if err:
            issues.append(f"lint: {err}")
        elif lint.get("summary", {}).get("errors", 0) != 0:
            issues.append(f"lint errors {lint['summary']['errors']}")
        try:
            issues.extend(V.check(s, p, log_path))
        except Exception as e:
            issues.append(f"validator error {e!r}")
        status = "ok" if not issues else "issues"
        print(f"  POST {s}: {status} ({len(issues)} issues)")
        for i in issues[:10]:
            print("    !", i)
        summary.append({
            "surah": s, "status": status, "issues": issues,
            "backup": out.get("backup"), "updated": len(out.get("updated", [])),
            "removed": len(out.get("removed", [])), "added": len(out.get("added", [])),
            "missing": out.get("missing"), "tracks_after": out.get("tracks_after"),
        })
        if issues:
            failed = True
            if not args.keep_going:
                break

    with open(SUMMARY, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print(f"\nsummary: {SUMMARY}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
