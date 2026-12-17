"""Voces en español con Kokoro (corre en la CPU: no le quita memoria a la placa de video)."""
import os, random, warnings
warnings.filterwarnings("ignore")

_pipe = None
BASE = {"masculina": ["em_alex", "em_santa"], "femenina": ["ef_dora"]}
MEZCLA = {"masculina": ["am_onyx", "am_adam", "am_michael", "bm_george", "bm_lewis", "am_eric"],
          "femenina": ["af_bella", "af_nicole", "af_sarah", "af_sky", "bf_emma", "af_heart"]}
# voz_estilo del director -> (tono, velocidad) extra, para que cada personaje suene distinto
ESTILO = {"normal": (1.0, 1.0), "grave": (0.86, 0.97), "ronca": (0.9, 0.95), "aguda": (1.12, 1.04),
          "chillona": (1.2, 1.08), "suave": (1.0, 0.95), "rapida": (1.0, 1.1), "lenta": (0.96, 0.9)}
VENV_VOZ = os.path.expanduser("~/Studio/.venv-voz/bin/python")
FRASE_REF = ("Hola. Esta es mi voz, y la vas a escuchar durante toda la historia. "
             "A veces hablo tranquilo, y a veces no tanto. ¿Me escuchas bien?")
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
        et, ev = ESTILO.get(p.get("voz_estilo", "normal"), (1.0, 1.0))
        v["velocidad"], v["tono"] = round(vel * ev, 3), round(tono * et, 3)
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


def actor_disponible(cfg):
    return cfg.get("motor_voz", "chatterbox") == "chatterbox" and os.path.exists(VENV_VOZ)


def referencia(p, carpeta_serie, ajustar):
    """Muestra de voz del personaje (Kokoro + tono propio): el actor la imita en cada frase, con emoción."""
    ruta = os.path.join(carpeta_serie, "personajes", f"{p['id']}_voz.wav")
    if not os.path.exists(ruta):
        crudo = ruta + ".crudo.wav"
        hablar(FRASE_REF, p["voz"], crudo)
        ajustar(crudo, ruta, p["voz"]["tono"])
        os.remove(crudo)
    return ruta


def actuar(lineas, carpeta_tmp, log, progreso=None):
    """Graba todas las líneas del capítulo con el actor (un solo proceso: el modelo se carga una vez).
    Devuelve cuántas quedaron grabadas; las que falten se graban con Kokoro."""
    import json, subprocess
    os.makedirs(carpeta_tmp, exist_ok=True)
    ruta = os.path.join(carpeta_tmp, "actor.json")
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump({"lineas": lineas}, f, ensure_ascii=False)
    hechas = 0
    try:
        proc = subprocess.Popen([VENV_VOZ, os.path.join(os.path.dirname(os.path.abspath(__file__)), "voz_chatterbox.py"),
                                 ruta], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True)
        cola = []
        for linea in proc.stdout:
            if linea.startswith("OK "):
                hechas += 1
                if progreso:
                    progreso(hechas, len(lineas))
            else:
                cola = (cola + [linea.rstrip()])[-15:]
        proc.wait(timeout=60)
        if proc.returncode:
            log("El actor de voz falló; las frases que falten van con la voz básica. " + " | ".join(cola[-4:]))
    except Exception as e:
        log(f"El actor de voz no arrancó ({e}); se usa la voz básica")
    return sum(os.path.exists(l["salida"]) for l in lineas)


def liberar():
    """Saca Kokoro de la RAM antes de pasar a la generación de imágenes."""
    global _pipe
    _pipe = None
    import gc
    gc.collect()
