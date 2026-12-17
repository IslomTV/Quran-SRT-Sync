import json
import os
import sys
import time
import traceback

sys.path.insert(0, r"C:\Users\Family\AppData\Local\Temp\opencode\QuranReciteToText")

THREADS = int(os.environ.get("QRT_THREADS", "4"))
os.environ.setdefault("OMP_NUM_THREADS", str(THREADS))
os.environ.setdefault("ONNX_NUM_THREADS", str(THREADS))

import config
from src import AudioPipeline
from src.audio import AudioDecoder

AUDIO = os.environ.get(
    "QRT_AUDIO_DIR", r"C:\QuroniKarim\AbdulBaset_AbdulSamad\audio"
)
OUT = os.environ.get(
    "QRT_OUT",
    os.path.join(
        os.environ.get("QRT_WORK_DIR", r"C:\Users\Family\AppData\Local\Temp\opencode"),
        "qrt_pilot",
    ),
)
os.makedirs(OUT, exist_ok=True)

surahs = [int(x) for x in sys.argv[1:]]
if not surahs:
    raise SystemExit("usage: qrt_batch.py <surah> [surah ...]")

t0 = time.time()
pipeline = AudioPipeline()
pipeline.initialize(num_threads=THREADS)
print(f"initialized in {time.time()-t0:.1f}s threads={THREADS} out={OUT}", flush=True)

for s in surahs:
    out_path = os.path.join(OUT, f"{s:03}_output.json")
    if os.path.exists(out_path) and os.path.getsize(out_path) > 1000:
        print(json.dumps({"surah": s, "skipped": True}), flush=True)
        continue
    path = os.path.join(AUDIO, f"{s:03}.mp3")
    st = time.time()
    try:
        pcm = AudioDecoder.load_audio_file(path)
        result = pipeline.process_pcm(
            audio_pcm=pcm,
            output_dir=OUT,
            export_json_files=False,
            live_profile=False,
            json_progress=False,
            qiraat="hafs",
            enable_letter_timing=False,
        )
        doc = result.to_output_dict()
        tmp = out_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=2)
        os.replace(tmp, out_path)
        block = doc["surahs"][0] if doc["surahs"] else {}
        ayahs = block.get("ayahs", [])
        print(json.dumps({
            "surah": s,
            "duration": round(len(pcm) / config.SAMPLE_RATE, 3),
            "surahs_detected": [b["surah"] for b in doc["surahs"]],
            "ayahs": len(ayahs),
            "first_ayah": ayahs[0]["ayah"] if ayahs else None,
            "last_ayah": ayahs[-1]["ayah"] if ayahs else None,
            "start": ayahs[0]["start"] if ayahs else None,
            "end": ayahs[-1]["end"] if ayahs else None,
            "elapsed": round(time.time() - st, 1),
        }, ensure_ascii=False), flush=True)
    except Exception as e:
        print(json.dumps({"surah": s, "error": repr(e)}, ensure_ascii=False), flush=True)
        traceback.print_exc()
print("done", flush=True)
