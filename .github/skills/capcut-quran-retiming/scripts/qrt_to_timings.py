import json
import os
import re
import sys

WORK = os.environ.get("QRT_WORK_DIR", r"C:\Users\Family\AppData\Local\Temp\opencode")
SRT_DIR = os.environ.get(
    "QRT_SRT_DIR", r"C:\QuroniKarim\AbdulBaset_AbdulSamad\srt\arabic"
)
OUT_DIR = os.environ.get("QRT_TIMINGS_DIR", r"C:\QuroniKarim\AbdulBaset_AbdulSamad\timings")
INFO = os.environ.get(
    "QRT_SURAH_INFO", os.path.join(WORK, "QuranReciteToText", "data", "surah_info.json")
)
PILOT = os.environ.get("QRT_OUT", os.path.join(WORK, "qrt_pilot"))

FPS = 30.0
BASMALA = "بِسْمِ ٱللَّهِ ٱلرَّحْمَٰنِ ٱلرَّحِيمِ"
ISTIADHA = "أَعُوذُ بِاللَّهِ مِنَ الشَّيْطَانِ الرَّجِيمِ"


def parse_srt(surah):
    p = os.path.join(SRT_DIR, f"{surah}_arabic.srt")
    t = open(p, encoding="utf-8-sig").read().replace("\r\n", "\n")
    blocks = [b for b in re.split(r"\n\s*\n", t.strip()) if b.strip()]
    cues = []
    for b in blocks:
        lines = b.split("\n")
        if len(lines) >= 3 and "-->" in lines[1]:
            cues.append(" ".join(x.strip() for x in lines[2:]).replace("\ufeff", "").strip())
    return cues


def strip_basmala(cue):
    # Basmala is four whitespace-separated words. Only strip when present.
    words = cue.split()
    if len(words) >= 4:
        prefix = " ".join(words[:4])
        # Compare a diacritic-insensitive form.
        def bare(s):
            s = re.sub(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u08D3-\u08FF]", "", s)
            s = s.replace("\u0640", "")
            s = re.sub(r"[إأآٱ]", "ا", s)
            s = s.replace("ى", "ي").replace("ئ", "ي").replace("ؤ", "و")
            s = re.sub(r"[^\u0600-\u06FF]", "", s)
            return s
        if "بسماللهالرحمنالرحيم" in bare(prefix):
            return " ".join(words[4:]).strip()
    return cue


def parse_loc(loc):
    try:
        parts = [int(x) for x in str(loc).split(":")]
        return parts
    except (TypeError, ValueError):
        return None


def collect_intro_words(intro, kind):
    out = []
    if not intro:
        return out
    for w in intro.get("words", []):
        loc = parse_loc(w.get("location"))
        if not loc:
            continue
        if kind == "istiadha" and loc[0] == 0:
            out.append(w)
        elif kind == "basmala" and loc[:2] == [1, 1]:
            out.append(w)
    return out


def collect_ayah_words(ayah, expected):
    """Keep one copy of each expected word, in word order."""
    by_idx = {}
    for seg in ayah.get("segments", []):
        for w in seg.get("words", []):
            loc = parse_loc(w.get("location"))
            if not loc or len(loc) < 3:
                continue
            if loc[1] != ayah["ayah"]:
                continue
            idx = loc[2]
            if idx < 1 or idx > expected:
                continue
            # Prefer the first occurrence; later repeats are recitation repeats.
            if idx not in by_idx:
                by_idx[idx] = w
    words = [by_idx[i] for i in range(1, expected + 1) if i in by_idx]
    missing = [i for i in range(1, expected + 1) if i not in by_idx]
    return words, missing


def collect_segments(ayah, expected):
    """Aligner chunks for an ayah, filtered to valid word locations.

    A chunk that adds no new word index (a trailing repeat) is dropped, so a
    spurious end-of-file chunk cannot stretch the ayah.
    """
    out = []
    covered = set()
    for seg in ayah.get("segments", []):
        ws = []
        idxs = []
        for w in seg.get("words", []):
            loc = parse_loc(w.get("location"))
            if not loc or len(loc) < 3 or loc[1] != ayah["ayah"]:
                continue
            idx = loc[2]
            if idx < 1 or idx > expected:
                continue
            ws.append(w)
            idxs.append(idx)
        if not ws:
            continue
        new = [i for i in idxs if i not in covered]
        if not new and covered:
            continue
        covered.update(idxs)
        ws.sort(key=lambda w: w["start"])
        out.append({
            "start": round(ws[0]["start"], 6),
            "end": round(ws[-1]["end"], 6),
            "text": " ".join(w.get("word", "") for w in ws),
            "word_indices": idxs,
            "words": [{"word": w.get("word", ""), "start": round(w["start"], 6),
                       "end": round(w["end"], 6), "location": w.get("location"),
                       "score": w.get("score")} for w in ws],
        })
    out.sort(key=lambda x: x["start"])
    return out


def snap(t):
    return round(t * FPS) / FPS


def build(surah, align_path, audio_duration=None):
    info = json.load(open(INFO, encoding="utf-8"))[str(surah)]
    n_ayahs = info["num_verses"]
    align = json.load(open(align_path, encoding="utf-8"))
    if len(align.get("surahs", [])) != 1:
        raise SystemExit(f"surah {surah}: alignment detected {len(align.get('surahs', []))} blocks")
    block = align["surahs"][0]
    if block.get("surah") != surah:
        raise SystemExit(f"surah {surah}: alignment is for surah {block.get('surah')}")

    cues = parse_srt(surah)
    if surah not in (1, 9):
        if len(cues) != n_ayahs:
            raise SystemExit(f"surah {surah}: SRT has {len(cues)} cues, expected {n_ayahs}")
        cues[0] = strip_basmala(cues[0])
    elif len(cues) != n_ayahs:
        raise SystemExit(f"surah {surah}: SRT has {len(cues)} cues, expected {n_ayahs}")

    units = []

    # Intro: isti'adha and/or basmala.
    intro = block.get("intro")
    for kind, text in (("istiadha", ISTIADHA), ("basmala", BASMALA)):
        if surah == 1 and kind == "basmala":
            continue  # basmala is ayah 1
        if surah == 9 and kind == "basmala":
            continue  # surah 9 has no basmala
        ws = collect_intro_words(intro, kind)
        if not ws:
            continue
        ws = sorted(ws, key=lambda w: w["start"])
        units.append({
            "name": kind,
            "start": round(ws[0]["start"], 6),
            "end": round(ws[-1]["end"], 6),
            "speech_start": round(ws[0]["start"], 6),
            "speech_end": round(ws[-1]["end"], 6),
            "text_arabic": text,
            "words": [{"word": w.get("word", ""), "start": round(w["start"], 6),
                       "end": round(w["end"], 6), "location": w.get("location"),
                       "score": w.get("score")} for w in ws],
        })

    ayahs = {a["ayah"]: a for a in block.get("ayahs", [])}
    problems = []
    for n in range(1, n_ayahs + 1):
        a = ayahs.get(n)
        if not a:
            problems.append(f"ayah {n} missing")
            continue
        expected = info["verses"][n - 1]["num_words"]
        ws, missing = collect_ayah_words(a, expected)
        if missing:
            problems.append(f"ayah {n} missing word indices {missing}")
        if not ws:
            problems.append(f"ayah {n} has no usable words")
            continue
        # Word starts must be monotonic; if not, sort by location and warn.
        starts = [w["start"] for w in ws]
        if starts != sorted(starts):
            problems.append(f"ayah {n} words out of order")
        units.append({
            "name": f"ayah{n}",
            "ayah": n,
            "start": round(ws[0]["start"], 6),
            "end": round(ws[-1]["end"], 6),
            "speech_start": round(ws[0]["start"], 6),
            "speech_end": round(ws[-1]["end"], 6),
            "text_arabic": cues[n - 1],
            "words": [{"word": w.get("word", ""), "start": round(w["start"], 6),
                       "end": round(w["end"], 6), "location": w.get("location"),
                       "score": w.get("score")} for w in ws],
            "segments": collect_segments(a, expected),
        })

    # Chronological order, then gapless frame-snapped boundaries.
    units.sort(key=lambda u: (u["speech_start"], 0 if u["name"] == "istiadha" else 1 if u["name"] == "basmala" else 2))
    boundaries = [snap(u["speech_start"]) for u in units]
    boundaries.append(snap(units[-1]["speech_end"]))
    for i, u in enumerate(units):
        u["start"] = round(boundaries[i], 6)
        u["end"] = round(boundaries[i + 1], 6)
        u["duration"] = round(u["end"] - u["start"], 6)

    payload = {
        "surah": surah,
        "name_arabic": info.get("name_ar"),
        "name_english": info.get("name_en"),
        "audio": f"{surah:03}.mp3",
        "audio_duration": audio_duration,
        "fps": FPS,
        "method": "QuranReciteToText forced alignment (Zipformer phoneme CTC + Quran text matching)",
        "timing_mode": "Gapless: each unit ends where the next begins; last unit ends at its last word.",
        "units": units,
        "problems": problems,
    }
    return payload


def srt_time(t):
    total_ms = int(round(t * 1000))
    h, rem = divmod(total_ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(payload, path):
    lines = []
    for i, u in enumerate(payload["units"], 1):
        lines.append(str(i))
        lines.append(f"{srt_time(u['start'])} --> {srt_time(u['end'])}")
        lines.append(u["text_arabic"])
        lines.append("")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines).rstrip() + "\n")


if __name__ == "__main__":
    os.makedirs(OUT_DIR, exist_ok=True)
    for s in [int(x) for x in sys.argv[1:]]:
        path = os.path.join(PILOT, f"{s:03}_output.json")
        payload = build(s, path)
        jp = os.path.join(OUT_DIR, f"{s:03}.json")
        sp = os.path.join(OUT_DIR, f"{s:03}.srt")
        with open(jp, "w", encoding="utf-8", newline="\n") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
            f.write("\n")
        write_srt(payload, sp)
        print(f"{s:03}: {len(payload['units'])} units, {len(payload['problems'])} problems -> {jp}")
        for p in payload["problems"][:8]:
            print("  !", p)
