"""F5-TTS-family worker (SILMA TTS v1, Habibi-TTS MSA). Runs inside the isolated TTS venv, not the app env.

<venv>/bin/python engines/voice/f5_worker.py jobs.json
jobs.json: {"model": "silma"|"habibi_msa", "models_dir": "...", "ref_wav": "...", "ref_text": "...",
            "nfe": 32, "speed": 1.0, "seed": 7, "jobs": [{"text": "...", "out": "x.wav"}, ...]}
Loads the model once, writes 24 kHz mono WAVs, prints one JSON line per job (seconds, audio seconds, RTF).
Model weights are pinned by sha256 in configs/voice_engines.json; this script never downloads them
(the Vocos vocoder, MIT, is fetched once into the HF cache).
"""
from __future__ import annotations

import json
import resource
import sys
import time
from importlib.resources import files
from pathlib import Path

import soundfile as sf
import torch
from f5_tts.infer.utils_infer import infer_process, load_model, load_vocoder
from f5_tts.model import DiT

SILMA_ARCH = dict(dim=768, depth=18, heads=12, ff_mult=2, text_dim=512, text_mask_padding=True, conv_layers=4, pe_attn_head=None)
MODELS = {
    "silma": {"ckpt": "silma/model.pt", "vocab": "silma/vocab.txt", "arch": SILMA_ARCH, "prefix": None},
    "habibi_msa": {"ckpt": "habibi_msa/model_200000.safetensors", "vocab": "habibi_msa/vocab.txt", "arch": None, "prefix": "①"},
}


def main(job_file: str):
    cfg = json.loads(Path(job_file).read_text(encoding="utf-8"))
    torch.set_num_threads(int(cfg.get("threads", 4)))
    m = MODELS[cfg["model"]]
    arch = m["arch"]
    if arch is None:
        from omegaconf import OmegaConf
        arch = dict(OmegaConf.load(str(files("f5_tts").joinpath("configs/F5TTS_v1_Base.yaml"))).model.arch)
    md = Path(cfg["models_dir"])
    t = time.time()
    vocoder = load_vocoder("vocos", device="cpu")
    model = load_model(DiT, arch, str(md / m["ckpt"]), mel_spec_type="vocos", vocab_file=str(md / m["vocab"]), device="cpu")
    print(json.dumps({"event": "loaded", "seconds": round(time.time() - t, 1)}), flush=True)

    def fmt(s):
        return f"{m['prefix']}〈{s}〉" if m["prefix"] else s

    for job in cfg["jobs"]:
        torch.manual_seed(int(cfg.get("seed", 7)))  # same text + settings -> same take (reproducible re-renders)
        t = time.time()
        wav, sr, _ = infer_process(cfg["ref_wav"], fmt(cfg["ref_text"]), fmt(job["text"]), model, vocoder, mel_spec_type="vocos",
                                   nfe_step=int(cfg.get("nfe", 32)), speed=float(job.get("speed", cfg.get("speed", 1.0))), device="cpu",
                                   show_info=lambda *a, **k: None)
        sf.write(job["out"], wav, sr)
        dt = time.time() - t
        dur = len(wav) / sr
        print(json.dumps({"out": job["out"], "seconds": round(dt, 2), "audio_s": round(dur, 2), "rtf": round(dt / max(dur, 1e-3), 2),
                          "max_rss_mb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024}), flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
