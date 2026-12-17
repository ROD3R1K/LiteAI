"""Actor de voz: Chatterbox Multilingual (MIT) con emoción. Corre en ~/Studio/.venv-voz, en la CPU (no usa la placa).
Uso: python voz_chatterbox.py trabajo.json   (lista de líneas: texto, ref, emocion, salida)
Imprime "OK n" por cada línea terminada; si una salida ya existe, la saltea (se puede retomar)."""
import json, os, sys

import numpy as np
import soundfile as sf
import torch

torch.set_num_threads(max(1, os.cpu_count() or 1))
import librosa  # noqa: E402
from chatterbox.mtl_tts import ChatterboxMultilingualTTS  # noqa: E402

# emoción -> (exageración, cfg, volumen). Más exageración = más actuado; cfg bajo = más libre y dramático.
EMO = {
    "neutral": (0.45, 0.5, 1.0), "alegre": (0.65, 0.45, 1.0), "enojado": (0.85, 0.3, 1.0),
    "gritando": (1.0, 0.25, 1.0), "triste": (0.45, 0.55, 0.85), "miedo": (0.75, 0.35, 0.9),
    "susurro": (0.35, 0.5, 0.45), "burlon": (0.7, 0.35, 1.0), "sorprendido": (0.8, 0.35, 1.0),
    "orgulloso": (0.65, 0.4, 1.0), "nervioso": (0.75, 0.35, 0.95),
}

trabajo = json.load(open(sys.argv[1], encoding="utf-8"))
modelo = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
print("LISTO_MODELO", flush=True)
for i, l in enumerate(trabajo["lineas"]):
    if os.path.exists(l["salida"]):
        print("OK", i, flush=True)
        continue
    ex, cfg, vol = EMO.get(l.get("emocion"), EMO["neutral"])
    palabras = max(1, len(l["texto"].split()))
    mejor = None
    for intento in range(2):   # si "alucina" (habla de más), se reintenta una vez y se queda con la más corta
        w = modelo.generate(l["texto"], language_id="es", audio_prompt_path=l["ref"],
                            exaggeration=ex, cfg_weight=cfg).squeeze(0).cpu().numpy()
        w, _ = librosa.effects.trim(w, top_db=35)
        if mejor is None or len(w) < len(mejor):
            mejor = w
        if len(w) / modelo.sr <= 1.5 + palabras * 0.55:
            break
    w = mejor * vol
    pico = float(np.abs(w).max() or 1.0)
    if pico > 0.97:
        w = w * (0.97 / pico)
    sf.write(l["salida"] + ".tmp.wav", w.astype("float32"), modelo.sr)
    os.replace(l["salida"] + ".tmp.wav", l["salida"])
    print("OK", i, flush=True)
