"""Genera la voz clonada de un short con Chatterbox Multilingual (CPU).

Uso:  voz/.venv/bin/python voz/generar_voz.py short6 [--solo 0,2] [--seed 7]

Lee   voz/guiones/<short>.json  y  voz/ref.wav (referencia de voz, mono 24 kHz).
Crea  public/voz/<short>.wav            (voz completa, con pausas entre segmentos)
      src/shorts/<short>.timings.json   (tiempos por segmento y subtítulo; lo lee Remotion)
Los segmentos sueltos se guardan en voz/tomas/<short>/ para poder repetir solo alguno (--solo).
"""
import argparse, json, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEAD_IN, GAP, TAIL = 0.30, 0.35, 0.90  # segundos

ap = argparse.ArgumentParser()
ap.add_argument("short")
ap.add_argument("--solo", default="", help="índices de segmentos a regenerar, p. ej. 0,2")
ap.add_argument("--seed", type=int, default=7)
ap.add_argument("--exaggeration", type=float, default=0.6)
ap.add_argument("--cfg", type=float, default=0.4)
ap.add_argument("--montar", action="store_true", help="no genera: solo vuelve a montar wav + timings")
a = ap.parse_args()

# Si falta memoria, que el sistema mate este proceso y no el navegador/editor.
try:
    open("/proc/self/oom_score_adj", "w").write("1000")
except OSError:
    pass

import numpy as np
import soundfile as sf

guion = json.loads((ROOT / "voz/guiones" / f"{a.short}.json").read_text())
segs = guion["segments"]
TAIL = guion.get("tail", TAIL)  # silencio final propio del guion (p. ej. para llegar a 30 s)
tomas = ROOT / "voz/tomas" / a.short
tomas.mkdir(parents=True, exist_ok=True)
solo = {int(i) for i in a.solo.split(",") if i != ""}
SR = 24000


def recortar(wav, sr, umbral_db=-42.0, margen=0.06):
    """Quita el silencio inicial/final."""
    win = int(sr * 0.02)
    n = len(wav) // win
    rms = np.sqrt((wav[: n * win].reshape(n, win) ** 2).mean(axis=1) + 1e-12)
    act = np.where(20 * np.log10(rms) > umbral_db)[0]
    if len(act) == 0:
        return wav
    i0 = max(0, act[0] * win - int(margen * sr))
    i1 = min(len(wav), (act[-1] + 1) * win + int(margen * sr))
    return wav[i0:i1]


pendientes = [i for i in range(len(segs)) if not a.montar and (i in solo or (not solo and not (tomas / f"{i}.wav").exists()))]
if pendientes:
    import torch
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS

    torch.set_num_threads(os.cpu_count() or 4)
    model = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
    SR = model.sr
    model.prepare_conditionals(str(ROOT / "voz/ref.wav"), exaggeration=a.exaggeration)
    for i in pendientes:
        texto = " ".join(c["tts"] for c in segs[i]["chunks"])
        torch.manual_seed(a.seed + i)
        wav = model.generate(texto, language_id="es", exaggeration=a.exaggeration, cfg_weight=a.cfg)
        wav = recortar(wav.squeeze(0).numpy(), SR)
        sf.write(tomas / f"{i}.wav", wav, SR)
        print(f"[{i}] {len(wav) / SR:5.2f}s  {texto}", flush=True)

# Montaje: voz completa + tiempos
partes, timings, t = [np.zeros(int(LEAD_IN * SR), dtype=np.float32)], [], LEAD_IN
for i, seg in enumerate(segs):
    wav, sr = sf.read(tomas / f"{i}.wav", dtype="float32")
    SR = sr
    dur = len(wav) / sr
    pesos = [len(c["tts"]) + 6 for c in seg["chunks"]]  # +6 ≈ pausa de puntuación
    caps, ct = [], t
    for c, p in zip(seg["chunks"], pesos):
        d = dur * p / sum(pesos)
        caps.append({"from": round(ct, 2), "to": round(ct + d, 2), "text": c["caption"]})
        ct += d
    timings.append({"scene": seg["scene"], "from": round(t, 2), "to": round(t + dur, 2), "captions": caps})
    partes += [wav, np.zeros(int((GAP if i < len(segs) - 1 else TAIL) * sr), dtype=np.float32)]
    t += dur + GAP
voz = np.concatenate(partes)
voz *= 0.89 / max(1e-6, float(np.abs(voz).max()))
out = ROOT / "public/voz" / f"{a.short}.wav"
out.parent.mkdir(parents=True, exist_ok=True)
sf.write(out, voz, SR)
total = round(len(voz) / SR, 2)
(ROOT / "src/shorts" / f"{a.short}.timings.json").write_text(
    json.dumps({"total": total, "segments": timings}, ensure_ascii=False, indent=2) + "\n"
)
print(f"OK {out.relative_to(ROOT)}  {total}s", file=sys.stderr)
