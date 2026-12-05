"""Arabic text pipeline, voice engine and ARABIC_VOICE_QA gate (unit + integration + regression)."""
import json
import subprocess

import pytest

from engines.voice import arabic_text as at


def ipa(text):
    return " ".join(subprocess.run(["espeak-ng", "-q", "--ipa", "-v", "ar", text], capture_output=True, text=True).stdout.split())


# --- regressions for the diagnosed eSpeak faults -------------------------------------------
def test_shadda_moved_before_vowel_keeps_the_vowel():
    t = at.prepare("مَرَّةً أُخْرَى", "espeak")["tts_text"]
    assert "َّ" in t and "marrat" in ipa(t).replace("ˈ", "").replace("ˌ", "")


def test_ta_marbuta_at_pause_is_ah_not_t():
    for w, want in (("ثَلَاثَةٌ.", "θalaːθah"), ("خَمْسَةٌ!", "χamsah"), ("أَرْبَعَةٌ.", "ʔarbaʕah")):
        got = ipa(at.prepare(w, "espeak")["tts_text"]).replace("ˈ", "").replace("ˌ", "")
        assert got == want, (w, got)


def test_pausal_only_on_last_word_of_phrase():
    t = at.pausal("الْحَدِيقَةُ جَمِيلَةٌ.")
    assert t.startswith("الْحَدِيقَةُ ") and t.endswith("جَمِيلَهْ.")


def test_clean_nfc_removes_invisible_keeps_diacritics():
    raw = "مَر‏حَبًاـ"
    out = at.clean(raw)
    assert "‏" not in out and "ـ" not in out and "َ" in out


@pytest.mark.parametrize("n,g,want", [(3, "m", "ثَلاثَة"), (3, "f", "ثَلاث"), (5, "f", "خَمْس"), (10, "m", "عَشَرَة"),
                                      (11, "m", "أَحَدَ عَشَرَ"), (21, "m", "واحِد وَعِشْرون")])
def test_number_words_gender_agreement(n, g, want):
    assert at.number_words(n, g) == want


def test_digits_become_words_and_large_numbers_need_a_human():
    assert "ثَلاث" in at.spell_numbers("لَدَيْنا ٣ تُفّاحاتٍ", "f")
    with pytest.raises(ValueError):
        at.number_words(150)


def test_lexicon_names_and_display_text_untouched():
    p = at.prepare("أَحْسَنْتَ يا زيزو", "silma")
    assert "زِيزُو" in p["tts_text"] and p["display_text"] == "أَحْسَنْتَ يا زيزو"


def test_coverage_flags_unvocalised_words():
    assert at.coverage("الكرة جميلة")["bare"] == ["الكرة", "جميلة"]
    assert at.coverage("الْكُرَةُ جَمِيلَةٌ")["bare"] == []


def test_neural_engine_gets_pausal_stop():
    # SILMA read the final kasra of "اثْنَانِ." aloud (ASR: "اثناني"); with the pausal sukun it read "اثنان"
    assert at.prepare("اثْنَانِ.", "silma")["tts_text"] == "اثْنَانْ."
    assert at.prepare("وَأَنَا أَضَعُ الْأَخِيرَ!", "silma")["tts_text"].endswith("الْأَخِيرْ!")
    # one-word lines: light pausal (SILMA garbled a lone "ثَلَاثَهْ." but read "ثَلَاثَةٌ." correctly)
    assert at.prepare("ثَلَاثَةٌ.", "silma")["tts_text"] == "ثَلَاثَةٌ."
    # final -an stays written for SILMA (pausal -ā was heard as -a: "قليلة"); eSpeak still gets the pausal -aa,
    # also when NFC puts the tanwin before the shadda (جِدًّا)
    assert at.prepare("الْوَرْشَةُ مُظْلِمَةٌ قَلِيلًا.", "silma")["tts_text"].endswith("قَلِيلًا.")
    t = at.prepare("الْحَدِيقَةُ جَمِيلَةٌ جِدًّا.", "espeak")["tts_text"]
    assert "ً" not in t.split()[-1] and t.endswith("ا.")
    # and shadda before its vowel ("تُفَّاحَةً" was heard "تفقاحة" in NFC order)
    assert "َّ" in at.prepare("كَمْ تُفَّاحَةً عَدَدْنَا؟", "silma")["tts_text"]


def test_short_lines_slower_on_neural_engine():
    from engines.voice.engine import _speed, config
    cfg = config()
    assert _speed("خَمْسَهْ!", "silma", cfg) == 0.8
    assert _speed("كَمْ تُفَّاحَةً عَدَدْنَا؟", "silma", cfg) == 1.0
    assert _speed("خَمْسَهْ!", "espeak", cfg) == 1.0


def _asr_eval():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("asr_eval", Path(__file__).parents[1] / "scripts" / "asr_eval.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_asr_digits_map_to_reference_number_words():
    ae = _asr_eval()
    ref = ae.norm("واحد، اثنان، ثلاثة... أضاء المصباح!")
    assert ae.spell_digits(ae.norm("1-2-3 أضاء المصباح"), ref) == ref
    assert ae.spell_digits("5 تفاحات", ae.norm("خمس تفاحات")) == "خمس تفاحات"  # gender form taken from the reference
    assert ae.spell_digits("7", ae.norm("ثلاثة")) == "سبعه"  # a wrong number stays wrong
    ref2 = ae.norm("اثْنَانِ وَاثْنَانِ يُسَاوِيَانِ أَرْبَعَةً.")
    assert ae.spell_digits(ae.norm("2 و2 يساويان أربعة"), ref2) == ref2  # conjunction attached to a digit
    assert ae.spell_digits("two", "one two three") == "two" and ae.spell_digits("2", "one two three") == "two"


def test_asr_critical_taa_marbuta_in_connected_speech_only():
    ae = _asr_eval()
    assert ae.heard("سلحفاة", ae.norm("هذه سلحفات صغيرة"))
    assert not ae.heard("مكعبا", ae.norm("أنا أضع مكعبة"))  # pausal ā heard as -a is not accepted


def test_plain_variant_strips_diacritics():
    assert at.prepare("وَاحِدٌ", "silma:plain")["tts_text"] == "واحد"


# --- fixture ---------------------------------------------------------------------------------
def test_benchmark_fixture_is_complete():
    from pathlib import Path
    rows = [json.loads(x) for x in (Path(__file__).parent / "fixtures/ar_voice_benchmark.jsonl").read_text(encoding="utf-8").splitlines()]
    assert 40 <= len(rows) <= 60 and len({r["id"] for r in rows}) == len(rows)
    cats = {r["cat"] for r in rows}
    assert {"homograph", "number", "ta_marbuta", "question", "sun_moon", "hamza", "dialogue"} <= cats
    assert all(at.coverage(r["text"])["bare"] == [] for r in rows), "every reference sentence is fully vocalised"


def test_scripts_have_vocalised_readings():
    from engines.common import DATA
    for p in sorted((DATA / "scripts").glob("gk-*.json")):
        s = json.loads(p.read_text(encoding="utf-8"))
        if s.get("language", "ar") != "ar":
            continue
        for sc in s["scenes"]:
            for ln in [x for x in sc["lines"] if x.get("say")]:
                assert ln.get("tts") and at.coverage(ln["tts"])["bare"] == [], (p.name, ln["say"])


# --- engine + gate ---------------------------------------------------------------------------
def test_engine_falls_back_when_models_missing(monkeypatch, tmp_path):
    from engines.voice import engine
    monkeypatch.delenv("GK_VOICE", raising=False)
    monkeypatch.setenv("GK_TTS_MODELS", str(tmp_path / "none"))
    assert engine.choose_engine() == "espeak"


def test_cache_regenerates_only_changed_lines(tmp_path):
    from engines.voice.engine import speak
    lines = [{"who": "nuri", "say": "وَاحِدٌ."}, {"who": "zizo", "say": "اثْنَانِ."}]
    first = speak(lines, tmp_path, engine="espeak")
    assert not any(r["cache"] for r in first)
    lines[1]["say"] = "ثَلَاثَةٌ."
    second = speak(lines, tmp_path, engine="espeak")
    assert [r["cache"] for r in second] == [True, False]


def test_gate_fails_without_asr_evidence_and_for_unapproved_engine(monkeypatch, tmp_path):
    from engines.voice import qa
    from engines.voice.engine import speak
    monkeypatch.setattr(qa, "models_dir", lambda: tmp_path / "no-models")
    recs = speak([{"who": "nuri", "say": "وَاحِدٌ."}], tmp_path, engine="espeak")
    v = qa.check(recs, tmp_path)
    assert v["verdict"] == "FAIL"
    assert any("no ASR evidence" in f for f in v["findings"]) and any("not approved" in f for f in v["findings"])
    assert v["human_listening"]["status"] == "pending"


def test_human_line_acceptance_is_bound_to_the_audio(monkeypatch, tmp_path):
    """ASR flags line 2; a human accepts it; the gate passes; re-synthesised audio voids the acceptance."""
    import types

    from engines.voice import qa
    py = tmp_path / "m" / "venv" / "bin" / "python"
    py.parent.mkdir(parents=True)
    py.write_text("")
    monkeypatch.setattr(qa, "models_dir", lambda: tmp_path / "m")
    monkeypatch.setattr(qa, "config", lambda: {"engines": {"silma": {"approved_for_publishing": True}},
                                               "qa": {"max_line_wer": 0.25, "max_corpus_wer": 0.05, "critical_words_must_match": True}})

    def fake_asr(cmd, **kw):
        rows = [{"id": "l01", "ref": "واحد", "hyp": "واحد", "wer": 0.0, "cer": 0.0, "critical_missing": []},
                {"id": "l02", "ref": "اثنان", "hyp": "إذنان", "wer": 1.0, "cer": 0.4, "critical_missing": ["اثنان"]}]
        Path(cmd[-1]).write_text(json.dumps({"summary": {"corpus_wer": 0.5}, "rows": rows}))
        return types.SimpleNamespace(returncode=0)
    from pathlib import Path
    monkeypatch.setattr(qa.subprocess, "run", fake_asr)
    recs = []
    for i, t in enumerate(("وَاحِدٌ.", "اثْنَانْ.")):
        w = tmp_path / f"{i}.wav"
        w.write_bytes(f"audio{i}".encode())
        recs.append({"engine": "silma", "display_text": t, "tts_text": t, "wav": str(w), "coverage": {"bare": []}, "critical": []})
    (tmp_path / "voice_lines.json").write_text(json.dumps(recs, ensure_ascii=False))
    assert qa.check(recs, tmp_path)["verdict"] == "FAIL"
    with pytest.raises(PermissionError):
        qa.accept_line(tmp_path, 2, "claude")
    qa.accept_line(tmp_path, 2, "Ghazi", "heard it, correct")
    v = qa.check(recs, tmp_path)
    assert v["verdict"] == "PASS" and v["lines"][1]["accepted_by_human"] == "Ghazi"
    Path(recs[1]["wav"]).write_bytes(b"new take")
    assert qa.check(recs, tmp_path)["verdict"] == "FAIL"


def test_critical_words_include_numbers_and_names():
    from engines.voice.qa import critical_words
    got = critical_words({"display_text": "خَمْسُ تُفّاحات! أَحْسَنْتَ يا زيزو.", "critical": []})
    assert "خمس" in got and "زيزو" in got


def test_listening_review_must_be_human(tmp_path):
    from engines.voice.qa import record_listening
    with pytest.raises(PermissionError):
        record_listening(tmp_path, "claude-agent", "pass")
    assert record_listening(tmp_path, "Ghazi", "pass")["status"] == "pass"


def test_upload_blocked_until_voice_passes(tmp_state):
    from engines.common import db
    from engines.publishing.approvals import record_decision
    from engines.publishing.youtube import upload_video
    vid = "gk-001-count-apples"
    d = tmp_state / "outputs" / vid
    d.mkdir(parents=True)
    for g in ("qc", "safety", "manifest", "duplicates"):
        (d / f"{g}.json").write_text("{}")
    (d / "voice_qa.json").write_text('{"verdict": "PASS"}')
    (d / "v.mp4").write_bytes(b"x")
    with db() as con:
        con.execute("INSERT INTO videos (id, title_ar, status, path, video_hash, created_at) VALUES (?,?,?,?,?,0)",
                    (vid, "t", "awaiting_approval", str(d / "v.mp4"), "h"))
    record_decision(vid, "approve_private", "Ghazi")
    with pytest.raises(PermissionError, match="voice"):
        upload_video(vid, dry_run=True)  # listening review still pending


def test_voice_fix_updates_lexicon_and_lists_affected_lines(tmp_state, monkeypatch, tmp_path):
    from engines.voice import arabic_text, fix
    lex = tmp_path / "lex.json"
    lex.write_text(json.dumps({"version": "1.0.0", "entries": []}))
    monkeypatch.setattr(fix, "LEXICON", lex)
    monkeypatch.setattr(arabic_text, "LEXICON", lex)
    r = fix.fix_word("gk-002-planets", "المشتري", "الْمُشْتَرِي", "Ghazi")
    assert r["lexicon_version"] == "1.0.1" and len(r["affected_lines"]) == 3
    with pytest.raises(PermissionError):
        fix.fix_word("gk-002-planets", "عطارد", "عُطارِد", "auto-bot")
    arabic_text.lexicon.cache_clear()


def test_native_rate_character_voice_no_pitch_shift(monkeypatch, tmp_path):
    """Phase III: characters differ by the model's own speaking rate; the take is never pitch-shifted afterwards."""
    from engines.voice import engine as eng
    cfg = eng.config()
    cfg["character_voice"] = "native_rate"
    monkeypatch.setattr(eng, "config", lambda: cfg)
    calls = []

    def fake_run(cmd, **k):
        calls.append(" ".join(map(str, cmd)))
        if str(cmd[-1]).endswith("jobs.json"):
            for j in json.loads(open(cmd[-1], encoding="utf-8").read())["jobs"]:
                open(j["out"], "wb").write(b"RIFF")
            return type("R", (), {"returncode": 0, "stderr": ""})()
        open(cmd[-1], "wb").write(b"RIFF")

    def no_shift(*a):
        raise AssertionError("pitch shift used")
    monkeypatch.setattr(eng.subprocess, "run", fake_run)
    monkeypatch.setattr(eng, "_shift", no_shift)
    out = eng.speak([{"who": "zizo", "say": "اثنان.", "tts": "اثْنَانِ."},
                     {"who": "tota", "say": "ذهب الثعلب إلى الظل.", "tts": "ذَهَبَ الثَّعْلَبُ إِلَى الظِّلِّ."}], tmp_path, engine="silma")
    assert out[0]["speed"] == round(0.8 * cfg["characters"]["zizo"]["tempo"], 3)
    assert out[1]["speed"] == cfg["characters"]["tota"]["tempo"]
    assert not any("rubberband" in c for c in calls)
