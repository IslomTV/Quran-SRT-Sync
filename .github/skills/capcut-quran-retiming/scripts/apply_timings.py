import argparse
import copy
import json
import os
import re
import shutil
import time
import uuid
from difflib import SequenceMatcher

WORK = os.environ.get("QRT_WORK_DIR", r"C:\Users\Family\AppData\Local\Temp\opencode")
ROOT = os.environ.get(
    "QRT_PROJECTS_DIR",
    r"C:\Users\Family\AppData\Local\CapCut\User Data\Projects\com.lveditor.draft",
)
TIMINGS = os.environ.get("QRT_TIMINGS_DIR", r"C:\QuroniKarim\AbdulBaset_AbdulSamad\timings")
BACKUPS = os.environ.get(
    "QRT_BACKUPS_DIR", r"C:\QuroniKarim\AbdulBaset_AbdulSamad\capcut_backups"
)
FPS = 30.0

AR_DIAC = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u08D3-\u08FF]")
NON_AR = re.compile(r"[^\u0600-\u06FF]+")
AYAH_MARK = re.compile(r"﴿\s*([0-9٠-٩]+)\s*﴾")
BASMALA = "بِسْمِ ٱللَّهِ ٱلرَّحْمَٰنِ ٱلرَّحِيمِ"
ISTIADHA = "أَعُوذُ بِاللَّهِ مِنَ الشَّيْطَانِ الرَّجِيمِ"


def norm(s: str) -> str:
    s = AYAH_MARK.sub(" ", s)
    s = AR_DIAC.sub("", s)
    s = s.replace("\u0640", "")
    s = re.sub(r"[إأآٱ]", "ا", s)
    s = s.replace("ى", "ي").replace("ئ", "ي").replace("ؤ", "و")
    s = s.replace("ة", "ه")
    s = NON_AR.sub("", s)
    return s


def marker(s: str):
    m = AYAH_MARK.search(s)
    if not m:
        return None
    return int(m.group(1).translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")))


BASMALA_N = norm(BASMALA)
ISTIADHA_N = norm(ISTIADHA)


def score_text(seg: str, unit: str):
    ns, nu = norm(seg), norm(unit)
    if not ns or not nu:
        return 0.0, 0.0, 0.0
    sm = SequenceMatcher(None, ns, nu, autojunk=False)
    matched = sum(b.size for b in sm.get_matching_blocks())
    cov = matched / len(ns)
    ratio = sm.ratio()
    return 0.7 * cov + 0.3 * ratio, cov, ratio


def project_dir(surah):
    return next(os.path.join(ROOT, n) for n in os.listdir(ROOT)
                if n.split(".")[0].isdigit() and int(n.split(".")[0]) == surah)


def load_project(surah, path=None):
    p = path or project_dir(surah)
    draft = json.load(open(os.path.join(p, "draft_content.json"), encoding="utf-8"))
    texts = {m["id"]: m for m in draft["materials"]["texts"]}
    tracks = []
    for ti, t in enumerate(draft["tracks"]):
        if t.get("type") != "text":
            continue
        rows = []
        for si, seg in enumerate(t["segments"]):
            txt = json.loads(texts[seg["material_id"]]["content"])["text"].strip()
            rows.append({
                "track_index": ti, "track": t, "seg_index": si, "seg": seg,
                "text": txt, "marker": marker(txt),
                "start": seg["target_timerange"]["start"],
                "dur": seg["target_timerange"]["duration"],
            })
        tracks.append({"index": ti, "track": t, "rows": rows})
    return p, draft, texts, tracks


def load_timings(surah):
    d = json.load(open(os.path.join(TIMINGS, f"{surah:03}.json"), encoding="utf-8"))
    units = d["units"]
    by_ayah = {u["ayah"]: u for u in units if u.get("ayah")}
    by_name = {u["name"]: u for u in units}
    return d, units, by_ayah, by_name


def unit_text(u):
    return u.get("text_arabic") or ""


def intro_kind(text):
    """Return 'basmala'/'istiadha' when the cue is essentially that intro."""
    n = norm(text)
    if not n:
        return None
    for name, ref in (("basmala", BASMALA_N), ("istiadha", ISTIADHA_N)):
        if not ref:
            continue
        sm = SequenceMatcher(None, n, ref, autojunk=False)
        matched = sum(b.size for b in sm.get_matching_blocks())
        if matched / len(n) >= 0.85 and matched / len(ref) >= 0.85:
            return name
    return None


def classify_non_marker(text, by_name):
    """Map a non-marker cue to a unit name, or 'drop' when it does not belong."""
    kind = intro_kind(text)
    if kind == "basmala":
        if "basmala" in by_name:
            return "basmala", 1.0
        # Al-Fatiha numbers the basmala as ayah 1.
        a1 = by_name.get("ayah1")
        if a1 is not None and intro_kind(unit_text(a1)) == "basmala":
            return "ayah1", 1.0
        return "drop", 1.0
    if kind == "istiadha":
        if "istiadha" in by_name:
            return "istiadha", 1.0
        # The audio has no isti'adha: do not invent one.
        return "drop", 1.0
    return None, 0.0


def track_analysis(track, by_ayah, by_name):
    good = {}
    has_basmala = False
    has_istiadha = False
    for r in track["rows"]:
        txt = r["text"]
        m = r["marker"]
        if m and m in by_ayah:
            sc, cov, ratio = score_text(txt, unit_text(by_ayah[m]))
            if sc >= 0.55:
                good[m] = max(good.get(m, 0.0), sc)
            continue
        name, sc = classify_non_marker(txt, by_name)
        if name == "basmala":
            has_basmala = True
        elif name == "istiadha":
            has_istiadha = True
        elif name == "ayah1" and 1 in by_ayah:
            good[1] = max(good.get(1, 0.0), 1.0)
    return {"good": good, "has_basmala": has_basmala, "has_istiadha": has_istiadha,
            "n_good": len(good), "n_rows": len(track["rows"]),
            "hidden": track["track"].get("attribute", 0) != 0}


def choose_tracks(tracks, by_ayah, by_name):
    analyses = [(t, track_analysis(t, by_ayah, by_name)) for t in tracks]
    if not analyses:
        return [], analyses
    max_good = max(a["n_good"] for _, a in analyses)
    if max_good == 0:
        return [], analyses
    # A track that is two ayahs short but keeps line splits is a better primary
    # than a clean duplicate that lacks the project's existing layout. Prefer a
    # visible track; a hidden track is used only when nothing visible matches.
    candidates = [(t, a) for t, a in analyses if a["n_good"] >= max_good - 2]
    visible = [(t, a) for t, a in candidates if not a["hidden"]]
    if visible:
        candidates = visible
    primary = max(candidates, key=lambda x: (x[1]["n_rows"], -x[0]["index"]))[0]
    pa = next(a for t, a in analyses if t is primary)
    selected = [primary]
    covered = set(pa["good"])
    have_basmala = pa["has_basmala"]
    have_istiadha = pa["has_istiadha"]
    # Add lower-index visible patch tracks first, so a complete later duplicate
    # is skipped. Hidden tracks never contribute visible text; their unique
    # ayahs are filled from the canonical SRT instead.
    for t, a in sorted(analyses, key=lambda x: x[0]["index"]):
        if t is primary or a["hidden"]:
            continue
        unique = set(a["good"]) - covered
        need_b = a["has_basmala"] and not have_basmala
        need_i = a["has_istiadha"] and not have_istiadha
        if unique or need_b or need_i:
            selected.append(t)
            covered |= set(a["good"])
            have_basmala = have_basmala or a["has_basmala"]
            have_istiadha = have_istiadha or a["has_istiadha"]
    selected.sort(key=lambda t: t["index"])
    return selected, analyses


def assign_track(track, by_ayah, by_name):
    """Assign rows of one track to units. Returns list of (row, unit_name)."""
    rows = track["rows"]
    out = []
    marker_positions = [i for i, r in enumerate(rows) if r["marker"] in by_ayah]
    for i, r in enumerate(rows):
        txt = r["text"]
        name, sc = classify_non_marker(txt, by_name)
        if name == "drop":
            out.append((r, None, sc))
            continue
        if name:
            out.append((r, name, sc))
            continue
        m = r["marker"]
        if m and m in by_ayah:
            sc, cov, ratio = score_text(txt, unit_text(by_ayah[m]))
            if sc >= 0.30:
                out.append((r, f"ayah{m}", sc))
            else:
                out.append((r, None, sc))
            continue
        # Non-marker: candidates between previous and next marker.
        prev_m = None
        next_m = None
        for j in range(i - 1, -1, -1):
            if rows[j]["marker"] in by_ayah:
                prev_m = rows[j]["marker"]
                break
        for j in range(i + 1, len(rows)):
            if rows[j]["marker"] in by_ayah:
                next_m = rows[j]["marker"]
                break
        cands = []
        if prev_m is not None and next_m is not None and next_m >= prev_m:
            cands = list(range(prev_m, next_m + 1))
        elif prev_m is not None:
            cands = list(range(prev_m, min(prev_m + 2, max(by_ayah) + 1)))
        elif next_m is not None:
            cands = list(range(max(1, next_m - 1), next_m + 1))
        else:
            cands = list(by_ayah)
        best = None
        for m2 in cands:
            if m2 not in by_ayah:
                continue
            sc, cov, ratio = score_text(txt, unit_text(by_ayah[m2]))
            if best is None or sc > best[0]:
                best = (sc, m2)
        if best and best[0] >= 0.45:
            out.append((r, f"ayah{best[1]}", best[0]))
        else:
            out.append((r, None, best[0] if best else 0.0))
    return out


def match_chunk(text, unit):
    best = (0.0, None)
    for ch in unit.get("segments", []):
        sc, cov, ratio = score_text(text, ch.get("text", ""))
        if sc > best[0]:
            best = (sc, ch)
    return best


def frame_us(frame):
    return int(round(frame * 1_000_000 / FPS))


def snap_frame(t):
    return int(round(t * FPS))


def word_span_for_row(text, unit):
    """Best contiguous word span of `unit` matching one project cue."""
    words = unit.get("words") or []
    if not words:
        return None
    wn = [norm(w.get("word", "")) for w in words]
    rn = norm(text)
    if not rn or not any(wn):
        return None
    full = "".join(wn)
    if not full:
        return None
    sm = SequenceMatcher(None, rn, full, autojunk=False)
    matched = sum(b.size for b in sm.get_matching_blocks())
    if matched / len(rn) >= 0.95 and matched / len(full) >= 0.95:
        return (0, len(words) - 1, 1.0, 1.0)
    best = None
    n = len(words)
    for i in range(n):
        acc = ""
        for j in range(i, n):
            acc += wn[j]
            if len(acc) > len(rn) * 2.5 + 30:
                break
            sm = SequenceMatcher(None, rn, acc, autojunk=False)
            matched = sum(b.size for b in sm.get_matching_blocks())
            cov_row = matched / len(rn)
            cov_win = matched / len(acc)
            score = 0.65 * cov_row + 0.25 * cov_win + 0.10 * sm.ratio()
            if best is None or score > best[0]:
                best = (score, i, j, cov_row, cov_win)
    if best and best[3] >= 0.75:
        return (best[1], best[2], best[3], best[4])
    return None


def proportional_timings(unit, kept):
    f0, f1 = snap_frame(unit["start"]), snap_frame(unit["end"])
    if f1 <= f0:
        f1 = f0 + 1
    total = sum(max(1, len(norm(r["text"]))) for r, _ in kept)
    bounds = [f0]
    acc = 0
    for i, (r, sc) in enumerate(kept):
        if i == len(kept) - 1:
            b = f1
        else:
            acc += max(1, len(norm(r["text"])))
            b = f0 + int(round((f1 - f0) * acc / total))
            if b <= bounds[-1]:
                b = bounds[-1] + 1
        bounds.append(b)
    return [(r, frame_us(bounds[i]), frame_us(bounds[i + 1]))
            for i, (r, sc) in enumerate(kept)]


def plan_unit_timings(unit, rows):
    """rows: list of (row, score). Returns list of (row, start_us, end_us).

    Existing split cues are kept. Each cue starts on its first matched word
    and the next cue starts on its own first word, so lines appear as the
    reciter reaches them.
    """
    if not rows:
        return []
    # Deduplicate identical/near-identical texts within the unit.
    kept = []
    for r, sc in sorted(rows, key=lambda x: -x[1]):
        nt = norm(r["text"])
        dup = False
        for k, _ in kept:
            nk = norm(k["text"])
            if nt == nk or SequenceMatcher(None, nt, nk, autojunk=False).ratio() > 0.96:
                dup = True
                break
        if not dup:
            kept.append((r, sc))
    # Keep the original cue order for the fallback and for stable output.
    kept.sort(key=lambda x: (x[0]["track_index"], x[0]["seg_index"]))
    if len(kept) == 1:
        r = kept[0][0]
        return [(r, frame_us(snap_frame(unit["start"])), frame_us(snap_frame(unit["end"])))]

    items = []
    for idx, (r, sc) in enumerate(kept):
        span = word_span_for_row(r["text"], unit)
        items.append({"row": r, "order": idx, "span": span})
    if not all(it["span"] for it in items):
        return proportional_timings(unit, kept)

    # A full-ayah cue contains a line cue: keep the fuller one.
    keep = []
    for it in items:
        i, j = it["span"][:2]
        contained = False
        for other in items:
            if other is it:
                continue
            oi, oj = other["span"][:2]
            if oi <= i and j <= oj and (oj - oi) > (j - i):
                if len(norm(it["row"]["text"])) < 0.9 * len(norm(other["row"]["text"])):
                    contained = True
                    break
        if not contained:
            keep.append(it)
    if len(keep) == 1:
        r = keep[0]["row"]
        return [(r, frame_us(snap_frame(unit["start"])), frame_us(snap_frame(unit["end"])))]
    if not keep:
        return proportional_timings(unit, kept)

    keep.sort(key=lambda x: (x["span"][0], x["span"][1], x["order"]))
    bounds = [snap_frame(unit["start"])]
    for it in keep[1:]:
        f = snap_frame(unit["words"][it["span"][0]]["start"])
        if f <= bounds[-1]:
            f = bounds[-1] + 1
        bounds.append(f)
    bounds.append(snap_frame(unit["end"]))
    if bounds[-1] <= bounds[-2]:
        bounds[-1] = bounds[-2] + 1
    return [(keep[i]["row"], frame_us(bounds[i]), frame_us(bounds[i + 1]))
            for i in range(len(keep))]


def new_id():
    return str(uuid.uuid4()).upper()


def clone_material_refs(draft, refs):
    """Clone referenced extra materials so new cues do not share animation ids."""
    new_refs = []
    for ref in refs or []:
        found = None
        for key, arr in draft["materials"].items():
            if not isinstance(arr, list):
                continue
            for m in arr:
                if isinstance(m, dict) and m.get("id") == ref:
                    found = (key, m)
                    break
            if found:
                break
        if not found:
            new_refs.append(ref)
            continue
        key, m = found
        nm = copy.deepcopy(m)
        nm["id"] = new_id()
        draft["materials"][key].append(nm)
        new_refs.append(nm["id"])
    return new_refs


def add_missing_units(draft, texts, target_track, missing_units, donor_row):
    """Add one cloned-style cue per missing ayah, using the canonical SRT text."""
    if donor_row is None or not target_track["segments"]:
        return []
    donor_seg = donor_row["seg"]
    donor_mat = texts[donor_seg["material_id"]]
    donor_text = json.loads(donor_mat["content"]).get("text", "")
    base_render = donor_seg.get("render_index")
    base_track_render = donor_seg.get("track_render_index")
    added = []
    for u in missing_units:
        text = unit_text(u).replace("\ufeff", "").strip()
        if not text:
            continue
        start = frame_us(snap_frame(u["start"]))
        end = frame_us(snap_frame(u["end"]))
        if end <= start:
            end = start + 1

        mat = copy.deepcopy(donor_mat)
        mat["id"] = new_id()
        content = json.loads(mat["content"])
        old_len = max(1, len(content.get("text", donor_text)))
        new_len = max(1, len(text))
        content["text"] = text
        for style in content.get("styles", []) or []:
            rng = style.get("range")
            if isinstance(rng, list) and len(rng) == 2:
                a = int(round(rng[0] * new_len / old_len))
                b = int(round(rng[1] * new_len / old_len))
                a = max(0, min(new_len, a))
                b = max(a + 1, min(new_len, b))
                style["range"] = [a, b]
        mat["content"] = json.dumps(content, ensure_ascii=False)
        mat["words"] = {"start_time": [], "end_time": [], "text": []}
        mat["current_words"] = {"start_time": [], "end_time": [], "text": []}
        draft["materials"]["texts"].append(mat)

        seg = copy.deepcopy(donor_seg)
        seg["id"] = new_id()
        seg["material_id"] = mat["id"]
        seg["target_timerange"] = {"start": start, "duration": end - start}
        seg["source_timerange"] = None
        seg["visible"] = True
        seg["group_id"] = ""
        seg["keyframe_refs"] = []
        seg["common_keyframes"] = []
        seg["extra_material_refs"] = clone_material_refs(
            draft, donor_seg.get("extra_material_refs", []))
        if base_render is not None:
            seg["render_index"] = base_render
        if base_track_render is not None:
            seg["track_render_index"] = base_track_render
        target_track["segments"].append(seg)
        added.append({
            "unit": u["name"], "ayah": u.get("ayah"), "segment_id": seg["id"],
            "material_id": mat["id"], "text": text,
            "new_start": start, "new_end": end, "new_dur": end - start,
        })
    target_track["segments"].sort(key=lambda s: s["target_timerange"]["start"])
    return added


def backup_project(p):
    os.makedirs(BACKUPS, exist_ok=True)
    name = os.path.basename(p)
    dst = os.path.join(BACKUPS, f"{name}_backup_{time.strftime('%Y%m%d_%H%M%S')}")
    if os.path.exists(dst):
        dst += "_1"
    shutil.copytree(p, dst)
    return dst


def write_draft(p, draft):
    # Removing a stale text track can shorten the project; keep the timeline
    # duration and the metadata duration in step with the longest remaining
    # segment (audio/video normally define it).
    max_end = 0
    for track in draft["tracks"]:
        for seg in track.get("segments", []):
            tr = seg.get("target_timerange")
            if tr:
                max_end = max(max_end, int(tr["start"]) + int(tr["duration"]))
    if max_end > 0:
        draft["duration"] = max_end
    root = os.path.join(p, "draft_content.json")
    root_mirror = os.path.join(p, "template-2.tmp")
    nested_dir = os.path.join(p, "Timelines", "4E96246F-6E19-4a5c-BDE0-B25479BBD47C")
    nested = os.path.join(nested_dir, "draft_content.json")
    nested_mirror = os.path.join(nested_dir, "template-2.tmp")
    tmp = root + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        json.dump(draft, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, root)
    canonical = open(root, encoding="utf-8").read()
    for target in (root_mirror, nested, nested_mirror):
        if not os.path.exists(os.path.dirname(target)):
            continue
        tmp_target = target + ".tmp"
        with open(tmp_target, "w", encoding="utf-8", newline="") as f:
            f.write(canonical)
        os.replace(tmp_target, target)
    now_us = int(time.time() * 1_000_000)
    meta_path = os.path.join(p, "draft_meta_info.json")
    if os.path.exists(meta_path):
        meta = json.load(open(meta_path, encoding="utf-8"))
        old = meta.get("tm_draft_modified")
        meta["tm_draft_modified"] = now_us
        if max_end > 0:
            meta["tm_duration"] = max_end
        tmp_meta = meta_path + ".tmp"
        with open(tmp_meta, "w", encoding="utf-8", newline="") as f:
            json.dump(meta, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp_meta, meta_path)
    else:
        old = None
    settings = os.path.join(p, "draft_settings")
    if os.path.exists(settings):
        text = open(settings, encoding="utf-8").read()
        now_s = int(time.time())
        lines = []
        for line in text.splitlines():
            if line.startswith("draft_last_edit_time="):
                lines.append(f"draft_last_edit_time={now_s}")
            else:
                lines.append(line)
        with open(settings, "w", encoding="utf-8", newline="") as f:
            f.write("\n".join(lines) + "\n")
    return {"tm_draft_modified_old": old, "tm_draft_modified_new": now_us}


def apply(surah, dry_run=False, no_backup=False, project_path=None):
    p, draft, texts, tracks = load_project(surah, project_path)
    timing_doc, units, by_ayah, by_name = load_timings(surah)
    selected, analyses = choose_tracks(tracks, by_ayah, by_name)

    print(f"\n=== Surah {surah}: {os.path.basename(p)} ===")
    for t, a in analyses:
        sel = "SELECT" if t in selected else "skip  "
        print(f"  {sel} track {t['index']}: {a['n_rows']} rows, {a['n_good']} good ayahs, "
              f"basmala={a['has_basmala']} istiadha={a['has_istiadha']} "
              f"hidden={a['hidden']}")
    if not selected:
        print("  ERROR: no text track matches this surah; nothing written")
        return {"surah": surah, "error": "no matching text track"}
    primary = selected[0]
    if primary["track"].get("attribute", 0) != 0:
        primary["track"]["attribute"] = 0
        print(f"  unhid primary track {primary['index']}")

    # Assign rows to units.
    per_unit = {u["name"]: [] for u in units}
    for t in selected:
        for r, name, sc in assign_track(t, by_ayah, by_name):
            if name and name in per_unit:
                per_unit[name].append((r, sc))

    # Build new timings and decide which segments survive.
    kept_ids = set()
    log = []
    for u in units:
        rows = per_unit.get(u["name"], [])
        if not rows:
            continue
        timed = plan_unit_timings(u, rows)
        for r, start, end in timed:
            if end <= start:
                end = start + 1
            kept_ids.add(r["seg"]["id"])
            log.append({
                "unit": u["name"], "track": r["track_index"], "segment_id": r["seg"]["id"],
                "text": r["text"], "old_start": r["start"], "old_dur": r["dur"],
                "new_start": start, "new_end": end, "new_dur": end - start,
            })

    # Report units with no text.
    missing_units = [u for u in units if not per_unit.get(u["name"])]
    missing = [u["name"] for u in missing_units]
    if missing:
        print(f"  units with no text: {missing[:20]}{' ...' if len(missing) > 20 else ''}")

    # Remove all text segments that did not map to a unit, with an audit trail.
    removed = []
    for t in tracks:
        new_segs = []
        for seg in t["track"]["segments"]:
            if seg["id"] in kept_ids:
                new_segs.append(seg)
            else:
                txt = json.loads(texts[seg["material_id"]]["content"])["text"].strip()
                tr = seg["target_timerange"]
                removed.append({
                    "track": t["index"], "segment_id": seg["id"], "text": txt,
                    "old_start": tr["start"], "old_dur": tr["duration"],
                })
        t["track"]["segments"] = new_segs

    # Apply timings to kept segments; preserve each cue's existing visibility.
    seg_by_id = {seg["id"]: seg for t in tracks for seg in t["track"]["segments"]}
    for row in log:
        seg = seg_by_id[row["segment_id"]]
        seg["target_timerange"]["start"] = row["new_start"]
        seg["target_timerange"]["duration"] = row["new_dur"]
        seg["source_timerange"] = None

    # Fill genuinely missing ayahs from the canonical SRT text, cloning the
    # nearest kept cue's style.
    missing_ayahs = [u for u in missing_units if u.get("ayah")]
    missing_intro_units = [u for u in missing_units if not u.get("ayah")]
    missing_intros = [u["name"] for u in missing_intro_units]
    added = []
    if missing_ayahs:
        donor_log = None
        if log:
            donor_log = min(
                log,
                key=lambda row: min(abs((by_name[row["unit"]].get("ayah") or 0) - (m.get("ayah") or 0))
                                    for m in missing_ayahs),
            )
        if donor_log:
            donor_track = next(t for t in tracks if t["index"] == donor_log["track"])
            donor_row = next(r for r in donor_track["rows"]
                             if r["seg"]["id"] == donor_log["segment_id"])
            target = next((t for t in selected if t["track"]["segments"]), donor_track)
            added = add_missing_units(draft, texts, target["track"], missing_ayahs, donor_row)
        else:
            print("  WARNING: no kept cue to clone for missing ayahs")

    # Intros the audio actually has (e.g. isti'adha) are added too, using the
    # earliest kept cue as the style donor.
    if missing_intro_units and log:
        donor_log = min(log, key=lambda row: row["new_start"])
        donor_track = next(t for t in tracks if t["index"] == donor_log["track"])
        donor_row = next(r for r in donor_track["rows"]
                         if r["seg"]["id"] == donor_log["segment_id"])
        target = next((t for t in selected if t["track"]["segments"]), donor_track)
        added += add_missing_units(draft, texts, target["track"],
                                   missing_intro_units, donor_row)

    # Drop empty text tracks.
    before_tracks = len(draft["tracks"])
    draft["tracks"] = [t for t in draft["tracks"]
                       if t.get("type") != "text" or t.get("segments")]
    after_tracks = len(draft["tracks"])

    print(f"  kept {len(kept_ids)} text segments, removed {len(removed)}, "
          f"added {len(added)}; tracks {before_tracks}->{after_tracks}")
    added_intros = [a["unit"] for a in added if a.get("ayah") is None]
    if added_intros:
        print(f"  added missing intro cues: {added_intros}")
    still_intros = [n for n in missing_intros if n not in {a["unit"] for a in added}]
    if still_intros:
        print(f"  WARNING: intro units not added: {still_intros}")
    still_missing = [u["name"] for u in missing_ayahs
                     if u["name"] not in {a["unit"] for a in added}]
    if still_missing:
        print(f"  WARNING: missing ayahs not filled: {still_missing}")
    for row in log[:8]:
        print(f"    {row['unit']:>10} {row['new_start']/1e6:9.3f}-{row['new_end']/1e6:9.3f} "
              f"{row['text'][:50]!r}")
    if len(log) > 8:
        print(f"    ... {len(log)-8} more")

    if dry_run:
        print("  DRY RUN: no files written")
        return {"surah": surah, "log": log, "removed": removed, "missing": missing,
                "added": added, "missing_intros": missing_intros}

    backup = None if no_backup else backup_project(p)
    meta = write_draft(p, draft)
    out = {
        "surah": surah, "project": p, "backup": backup,
        "updated": log, "removed": removed, "missing": missing,
        "added": added, "missing_intros": missing_intros,
        "tracks_before": before_tracks, "tracks_after": after_tracks,
        **meta,
    }
    log_path = os.path.join(WORK, f"capcut_{surah:03}_apply_log.json")
    with open(log_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"  wrote {log_path}")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("surahs", nargs="+", type=int)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-backup", action="store_true")
    ap.add_argument("--project", default=None, help="project folder (for testing a copy)")
    args = ap.parse_args()
    for s in args.surahs:
        apply(s, dry_run=args.dry_run, no_backup=args.no_backup, project_path=args.project)
