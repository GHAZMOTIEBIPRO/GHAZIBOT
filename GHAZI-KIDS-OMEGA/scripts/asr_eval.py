"""Independent ASR check of synthesized Arabic speech (faster-whisper, runs in the TTS venv).

<venv>/bin/python scripts/asr_eval.py manifest.json out.json [--model large-v3-turbo]
manifest.json: [{"id":..., "wav":..., "ref":...}, ...]
WER/CER are reported raw (diacritics/punctuation kept) and normalised (no diacritics, unified alef/ya/ta marbuta).
ASR ignores many pronunciation errors (vowels, emphatics): a low WER is never a PASS on its own.
"""
from __future__ import annotations

import json
import re
import sys
import time

HARAKAT = re.compile("[ً-ْٰـ]")


def norm(s: str) -> str:
    s = HARAKAT.sub("", s)
    s = re.sub("[إأآٱ]", "ا", s).replace("ى", "ي").replace("ة", "ه")
    s = re.sub(r"[^ء-ي0-9a-z\s]", " ", s.lower())
    return re.sub(r"\s+", " ", s).strip()


DIGIT_WORDS = {"0": ["صفر"], "1": ["واحد", "واحده"], "2": ["اثنان", "اثنين", "اثنتان", "اثنتين"],
               "3": ["ثلاثه", "ثلاث"], "4": ["اربعه", "اربع"], "5": ["خمسه", "خمس"], "6": ["سته", "ست"],
               "7": ["سبعه", "سبع"], "8": ["ثمانيه", "ثماني", "ثمان"], "9": ["تسعه", "تسع"], "10": ["عشره", "عشر"]}
for _d, _w in zip(map(str, range(11)), "zero one two three four five six seven eight nine ten".split()):
    DIGIT_WORDS[_d].append(_w)  # English takes: used only when the reference contains the word


def spell_digits(n_hyp: str, n_ref: str) -> str:
    """Whisper often writes spoken numbers as digits ("1-2-3"). Map each digit token back to a number word,
    choosing the gender form the reference uses, so a correctly spoken number is not counted as an error.
    A digit with no number word in the reference becomes the masculine form (and still counts as an error)."""
    ref_words = set(n_ref.split())

    def word(d):
        if d.startswith("و") and d[1:].isdigit():  # "و2" = the conjunction attached to a digit ("واثنان")
            w = word(d[1:])
            return "و" + w if "و" + w in ref_words or w not in ref_words else w
        opts = DIGIT_WORDS.get(d)
        if not opts:
            return d
        return next((o for o in opts if o in ref_words or "و" + o in ref_words), opts[0])
    return " ".join(word(t) for t in n_hyp.split())


def heard(word: str, n_hyp: str) -> bool:
    """Critical word present in the normalised transcript. A final taa marbuta is pronounced -t when the word
    is not at a pause (سُلَحْفَاةٌ صَغِيرَةٌ = sulaḥfātun), and ASR then writes ت; that is correct speech."""
    w = norm(word)
    return w in n_hyp or (w.endswith("ه") and w[:-1] + "ت" in n_hyp)


NORMALISATION = ("diacritics removed; alef forms -> ا; ى -> ي; final ة -> ه; punctuation removed; digits mapped back to the "
                 "reference number word; a final ة heard as ت accepted for critical words only")


def counts(jiwer, ref, hyp) -> dict:
    """Reference word count and the alignment: substitutions, deletions, insertions (WER = (S+D+I)/N)."""
    o = jiwer.process_words(ref, hyp or "-")
    return {"ref_words": o.hits + o.substitutions + o.deletions, "S": o.substitutions, "D": o.deletions, "I": o.insertions}


def main(manifest, out, model_name="large-v3-turbo"):
    import jiwer  # heavy deps live in the TTS/ASR venv; the text helpers above stay importable without them
    import librosa
    import soundfile as sf
    from faster_whisper import WhisperModel
    rows = json.load(open(manifest, encoding="utf-8"))
    t = time.time()
    asr = WhisperModel(model_name, device="cpu", compute_type="int8", cpu_threads=4)
    res = []
    for r in rows:
        if r["wav"].endswith(".mp4"):  # the final published track (voice + music), decoded as the viewer hears it
            audio = librosa.load(r["wav"], sr=16000, mono=True)[0]
        else:
            audio, sr = sf.read(r["wav"], dtype="float32", always_2d=True)
            audio = librosa.resample(audio.mean(axis=1), orig_sr=sr, target_sr=16000) if sr != 16000 else audio.mean(axis=1)
        segs, _ = asr.transcribe(audio, language=r.get("lang", "ar"), beam_size=5, vad_filter=False, condition_on_previous_text=False)
        hyp = " ".join(s.text.strip() for s in segs)
        n_ref = norm(r["ref"])
        n_hyp = spell_digits(norm(hyp), n_ref)
        res.append({**r, "hyp": hyp, "wer_raw": round(jiwer.wer(r["ref"], hyp or "-"), 3),
                    "wer": round(jiwer.wer(n_ref, n_hyp or "-"), 3), "cer": round(jiwer.cer(n_ref, n_hyp or "-"), 3),
                    "critical_missing": [w for w in r.get("critical", []) if not heard(w, n_hyp)], **counts(jiwer, n_ref, n_hyp)})
    refs = [norm(r["ref"]) for r in res]
    hyps = [spell_digits(norm(r["hyp"]), ref) or "-" for r, ref in zip(res, refs)]  # same normalisation as the per-line WER
    summary = {"asr": f"faster-whisper {model_name} int8 beam5", "normalisation": NORMALISATION, "n": len(res),
               **counts(jiwer, refs, hyps), "corpus_wer": round(jiwer.wer(refs, hyps), 4),
               "corpus_cer": round(jiwer.cer(refs, hyps), 4), "critical_missing": sum(len(r["critical_missing"]) for r in res),
               "seconds": round(time.time() - t, 1)}
    json.dump({"summary": summary, "rows": res}, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    a = sys.argv[1:]
    main(a[0], a[1], *(a[3:4] if "--model" in a else []))
