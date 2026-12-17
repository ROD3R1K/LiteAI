#!/usr/bin/env python3
"""Biblioteca de estilos y LoRAs de Studio.

Cada LoRA vive en ~/Studio/loras/<id>/ con su archivo y un lora.json:
  nombre, modelo ("imagen" | "video"), tipo, peso, activador, prompt, descripcion, archivo, licencia, repo
Tipos para imagen: estilo · personaje · concepto · luz · detalle
Tipos para video:  efecto · movimiento · color
Con "siempre": true se aplica en todas las imágenes o videos (útil para 'detalle').

Uso:  studio-loras                     lista lo instalado
      studio-loras pack                baja el paquete inicial (Apache-2.0)
      studio-loras agregar REPO [ARCH] agrega una LoRA de Hugging Face (o una URL / archivo local)
      studio-loras quitar ID
"""
import json, os, random, re, shutil, sys, urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.expanduser("~/Studio")
CARPETA = os.path.join(RAIZ, "loras")
TIPOS_IMAGEN = ["estilo", "personaje", "concepto", "luz", "detalle"]
TIPOS_VIDEO = ["efecto", "movimiento", "color"]


def _leer(ruta, defecto=None):
    try:
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return defecto


def estilos_base():
    return {k: v for k, v in _leer(os.path.join(AQUI, "estilos.json"), {}).items() if not k.startswith("_")}


def biblioteca():
    """{id: info} de las LoRAs instaladas (solo las que tienen su archivo)."""
    salida = {}
    if not os.path.isdir(CARPETA):
        return salida
    for lid in sorted(os.listdir(CARPETA)):
        info = _leer(os.path.join(CARPETA, lid, "lora.json"))
        if info and os.path.exists(os.path.join(CARPETA, lid, info.get("archivo", ""))):
            info["id"] = lid
            salida[lid] = info
    return salida


def enlazar(comfy_dir):
    """Pone cada LoRA a la vista de ComfyUI (models/loras/studio/) con un enlace, sin copiarla."""
    destino = os.path.join(comfy_dir, "models", "loras", "studio")
    os.makedirs(destino, exist_ok=True)
    for f in os.listdir(destino):
        if os.path.islink(os.path.join(destino, f)):
            os.remove(os.path.join(destino, f))
    for lid, info in biblioteca().items():
        nombre = f"{lid}.safetensors"
        os.symlink(os.path.join(CARPETA, lid, info["archivo"]), os.path.join(destino, nombre))
        info["comfy"] = f"studio/{nombre}"


def nombre_comfy(lid):
    return f"studio/{lid}.safetensors"


# ---------- elección para cada serie ----------
def opciones_estilo():
    """Estilos posibles: los de solo texto y las LoRAs de tipo estilo."""
    ops = {f"base:{k}": {"nombre": v["nombre"], "peso": v.get("peso", 1)} for k, v in estilos_base().items()}
    for lid, info in biblioteca().items():
        if info.get("modelo") == "imagen" and info.get("tipo") == "estilo":
            ops[f"lora:{lid}"] = {"nombre": info["nombre"], "peso": 1}
    return ops


def elegir_estilo(valoraciones, fijo=None):
    ops = opciones_estilo()
    if fijo and fijo in ops:
        return fijo
    pesos = {}
    for v in valoraciones:
        e = v.get("ingredientes", {}).get("estilo_id")
        if e and (v["valor"] > 0 or not v.get("motivos") or "estilo" in v["motivos"]):
            pesos[e] = pesos.get(e, 1.0) * (1.8 if v["valor"] > 0 else 0.5)
    ids = list(ops)
    return random.choices(ids, weights=[ops[i]["peso"] * pesos.get(i, 1.0) for i in ids])[0]


def conceptos_disponibles():
    """LoRAs de concepto o personaje que el director puede sumar si encajan con la historia."""
    return {lid: info["descripcion"] for lid, info in biblioteca().items()
            if info.get("modelo") == "imagen" and info.get("tipo") in ("concepto", "personaje")}


def nombre_estilo(eid):
    if eid.startswith("lora:"):
        return biblioteca().get(eid[5:], {}).get("nombre", eid)
    return estilos_base().get(eid[5:], {}).get("nombre", eid)


def preparar_serie(serie, cfg, eid):
    """Arma serie['visual']: prompt de estilo y LoRAs de imagen y video para toda la serie."""
    lib = biblioteca()
    if eid not in opciones_estilo():
        eid = "base:pixar"
    visual = {"estilo_id": eid, "imagen": [], "video": [], "prompt": "", "prompt_video": ""}
    if eid.startswith("lora:"):
        info = lib[eid[5:]]
        visual["nombre"] = info["nombre"]
        visual["imagen"].append([nombre_comfy(info["id"]), info.get("peso", 1.0)])
        visual["prompt"] = f"{info.get('activador', '')} {info.get('prompt', '')}".strip()
    else:
        base = estilos_base()[eid[5:]]
        visual["nombre"], visual["prompt"] = base["nombre"], base["prompt"]
    visual["prompt_video"] = visual["prompt"] if not eid.startswith("lora:") else lib[eid[5:]].get("prompt", "")
    for lid, info in lib.items():
        tipo, mod = info.get("tipo"), info.get("modelo")
        aplicar = info.get("siempre") or (tipo == "luz" and random.random() < 0.4) or \
            (tipo == "color" and random.random() < cfg.get("probabilidad_color_video", 0.15))
        if aplicar:
            visual[mod].append([nombre_comfy(lid), info.get("peso", 1.0)])
            clave = "prompt" if mod == "imagen" else "prompt_video"
            visual[clave] = f"{info.get('activador', '')} {visual[clave]}".strip()
            visual.setdefault("extras", []).append(info["nombre"])
    for lid in serie.get("loras_concepto", []) or []:
        info = lib.get(lid)
        if info and [nombre_comfy(lid), info.get("peso", 1.0)] not in visual["imagen"]:
            visual["imagen"].append([nombre_comfy(lid), info.get("peso", 1.0)])
            visual["prompt"] = f"{info.get('activador', '')} {visual['prompt']}".strip()
            visual.setdefault("extras", []).append(info["nombre"])
    serie["visual"] = visual
    serie.setdefault("ingredientes", {})["estilo_id"] = eid
    serie["ingredientes"]["estilo"] = visual["nombre"]
    return visual


def efectos_video():
    return {lid: info for lid, info in biblioteca().items()
            if info.get("modelo") == "video" and info.get("tipo") in ("efecto", "movimiento")}


# ---------- instalación ----------
def _bajar(url, destino):
    tmp = destino + ".parcial"
    print(f"  bajando {os.path.basename(destino)}...")
    req = urllib.request.Request(url, headers={"User-Agent": "LiteAI-Studio"})
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length", 0))
        hecho = 0
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)
            hecho += len(b)
            if total:
                print(f"\r  {hecho * 100 // total}% de {total >> 20} MB", end="", flush=True)
    print()
    os.replace(tmp, destino)


def instalar(lid, info):
    carpeta = os.path.join(CARPETA, lid)
    os.makedirs(carpeta, exist_ok=True)
    destino = os.path.join(carpeta, os.path.basename(info["archivo"]))
    if not os.path.exists(destino):
        if info.get("local"):
            shutil.copy(info["local"], destino)
        else:
            url = info.get("url") or f"https://huggingface.co/{info['repo']}/resolve/main/{info['archivo']}"
            _bajar(url, destino)
    info = {k: v for k, v in info.items() if k not in ("local", "id", "comfy")}
    info["archivo"] = os.path.basename(info["archivo"])
    with open(os.path.join(carpeta, "lora.json"), "w", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False, indent=2)
    print(f"  ✓ {info['nombre']} ({info['modelo']}, {info['tipo']})")


def pack():
    cat = _leer(os.path.join(AQUI, "catalogo_loras.json"), {})
    for lid, info in cat.items():
        if not lid.startswith("_"):
            instalar(lid, dict(info))


def _preguntar(texto, defecto=""):
    r = input(f"{texto}{f' [{defecto}]' if defecto else ''}: ").strip()
    return r or defecto


def agregar(fuente, archivo=None):
    info = {}
    if os.path.isfile(fuente):
        info["local"], info["archivo"] = fuente, os.path.basename(fuente)
    elif fuente.startswith("http"):
        info["url"], info["archivo"] = fuente, archivo or fuente.split("?")[0].rsplit("/", 1)[-1]
    else:
        info["repo"] = fuente
        if not archivo:
            with urllib.request.urlopen(f"https://huggingface.co/api/models/{fuente}", timeout=30) as r:
                d = json.load(r)
            archivos = [s["rfilename"] for s in d.get("siblings", []) if s["rfilename"].endswith(".safetensors")]
            if not archivos:
                sys.exit("Ese repositorio no tiene archivos .safetensors")
            for i, a in enumerate(archivos):
                print(f"  {i + 1}) {a}")
            archivo = archivos[int(_preguntar("¿Cuál archivo?", "1")) - 1]
            lic = (d.get("cardData") or {}).get("license")
            print(f"  Licencia: {lic or 'no indicada'} (revísala si vas a monetizar)")
            info["licencia"] = lic or ""
        info["archivo"] = archivo
    print("La LoRA tiene que ser para FLUX.2 Klein 4B (imagen) o Wan 2.2 TI2V 5B (video).")
    info["modelo"] = "video" if _preguntar("¿Para imagen o video? (i/v)", "i").lower().startswith("v") else "imagen"
    tipos = TIPOS_IMAGEN if info["modelo"] == "imagen" else TIPOS_VIDEO
    info["tipo"] = _preguntar(f"Tipo ({' / '.join(tipos)})", tipos[0])
    if info["tipo"] not in tipos:
        sys.exit("Tipo no válido")
    info["nombre"] = _preguntar("Nombre para mostrar", os.path.splitext(info["archivo"])[0])
    info["activador"] = _preguntar("Palabra clave que la activa (si tiene)", "")
    info["peso"] = float(_preguntar("Fuerza (0.5 a 1.5)", "1.0"))
    info["descripcion"] = _preguntar("En inglés, qué hace o cuándo usarla", info["nombre"])
    if info["tipo"] == "detalle":
        info["siempre"] = True
    lid = re.sub(r"[^a-z0-9]+", "-", info["nombre"].lower()).strip("-") or "lora"
    instalar(lid, info)


def listar():
    lib = biblioteca()
    print("Estilos sin LoRA:", ", ".join(v["nombre"] for v in estilos_base().values()))
    if not lib:
        print("No hay LoRAs instaladas. Prueba:  studio-loras pack")
    for lid, info in lib.items():
        print(f"  {lid:20} {info['modelo']:7} {info['tipo']:11} {info['nombre']}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        listar()
    elif a[0] == "pack":
        pack()
    elif a[0] == "agregar" and len(a) >= 2:
        agregar(a[1], a[2] if len(a) > 2 else None)
    elif a[0] == "quitar" and len(a) == 2:
        shutil.rmtree(os.path.join(CARPETA, a[1]), ignore_errors=True)
        print("Quitada:", a[1])
    else:
        print(__doc__)
