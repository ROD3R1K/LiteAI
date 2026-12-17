"""Voces en español con Kokoro (corre en la CPU: no le quita memoria a la placa de video)."""
import os, random, warnings
warnings.filterwarnings("ignore")

_pipe = None
BASE = {"masculina": ["em_alex", "em_santa"], "femenina": ["ef_dora"]}
MEZCLA = {"masculina": ["am_onyx", "am_adam", "am_michael", "bm_george", "bm_lewis", "am_eric"],
          "femenina": ["af_bella", "af_nicole", "af_sarah", "af_sky", "bf_emma", "af_heart"]}
EDAD = {"nino": (1.18, 1.25), "joven": (1.12, 1.06), "adulto": (1.08, 1.0), "mayor": (1.0, 0.9)}


def _pipeline():
    global _pipe
    if _pipe is None:
        import espeakng_loader
        from phonemizer.backend.espeak.wrapper import EspeakWrapper
        EspeakWrapper.set_library(espeakng_loader.get_library_path())
        os.environ["ESPEAK_DATA_PATH"] = espeakng_loader.get_data_path()
        from kokoro import KPipeline
        _pipe = KPipeline(lang_code="e")
    return _pipe


def evitar(valoraciones):
    """Voces de mezcla de series que no gustaron por las voces: se usan menos."""
    malas = {}
    for v in valoraciones:
        if v["valor"] < 0 and "voces" in v.get("motivos", []):
            for voz in v.get("voces", []):
                malas[voz.get("mezcla")] = malas.get(voz.get("mezcla"), 1.0) * 0.3
    return malas


def asignar(personajes, malas=None):
    """Da a cada personaje una voz única: mezcla de una voz española con otra, más velocidad y tono."""
    malas = malas or {}
    usadas = set()
    for p in personajes:
        g = p.get("voz_genero", "masculina")
        for _ in range(20):
            v = {"base": random.choice(BASE[g]),
                 "mezcla": random.choices(MEZCLA[g], weights=[malas.get(m, 1.0) for m in MEZCLA[g]])[0],
                 "peso": round(random.uniform(0.55, 0.75), 2)}
            if (v["base"], v["mezcla"]) not in usadas:
                break
        usadas.add((v["base"], v["mezcla"]))
        vel, tono = EDAD.get(p.get("voz_edad", "adulto"), (1.0, 1.0))
        v["velocidad"], v["tono"] = vel, tono
        p["voz"] = v


def hablar(texto, voz, salida):
    import numpy as np, soundfile as sf
    p = _pipeline()
    clave = f"{voz['base']}+{voz['mezcla']}@{voz['peso']}"
    if clave not in p.voices:
        p.voices[clave] = p.load_voice(voz["base"]) * voz["peso"] + p.load_voice(voz["mezcla"]) * (1 - voz["peso"])
    partes = [a.numpy() for _, _, a in p(texto, voice=clave, speed=voz["velocidad"])]
    audio = np.concatenate(partes) if partes else np.zeros(2400, dtype="float32")
    sf.write(salida, audio, 24000)
    return len(audio) / 24000


def liberar():
    """Saca Kokoro de la RAM antes de pasar a la generación de imágenes."""
    global _pipe
    _pipe = None
    import gc
    gc.collect()
