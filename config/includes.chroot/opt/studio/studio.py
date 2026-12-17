#!/usr/bin/env python3
"""LiteAI Studio: estudio autónomo de microseries. Uso:
    studio            genera capítulos sin parar (y abre la web en el puerto 8080)
    studio --uno      genera un solo capítulo y termina
    studio web        solo la web
"""
import glob, json, os, random, re, shutil, sys, threading, time, traceback

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import clientes, director, loras, montaje, workflows  # noqa: E402
from clientes import Cancelado  # noqa: E402

RAIZ = os.path.expanduser("~/Studio")
SERIES = os.path.join(RAIZ, "series")
ORDENES = os.path.join(RAIZ, "ordenes")
ETAPAS = {"guion": (0, 4), "voces": (4, 8), "escenas": (8, 28), "video": (28, 92), "montaje": (92, 100)}
NOMBRES_ETAPA = {"serie": "Inventando la serie", "guion": "Escribiendo el guion", "voces": "Grabando voces",
                 "escenas": "Dibujando escenas", "video": "Animando", "critica": "El crítico revisa",
                 "montaje": "Editando", "portada": "Creando la portada"}


def log(msg):
    linea = f"[{time.strftime('%d/%m %H:%M:%S')}] {msg}"
    print(linea, flush=True)
    with open(os.path.join(RAIZ, "studio.log"), "a", encoding="utf-8") as f:
        f.write(linea + "\n")


def leer(ruta, defecto=None):
    try:
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return defecto


def guardar(ruta, datos):
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)
    os.replace(tmp, ruta)


def cargar_config():
    """config.json de fábrica → lo que pongas en ~/Studio/config.json (solo las claves que quieras cambiar)."""
    for d in (SERIES, ORDENES, os.path.join(RAIZ, "musica"), os.path.join(RAIZ, "loras")):
        os.makedirs(d, exist_ok=True)
    propia = os.path.join(RAIZ, "config.json")
    if not os.path.exists(propia):
        guardar(propia, {"_ayuda": "Pon acá solo lo que quieras cambiar, por ejemplo \"capitulos_por_serie\": 8. "
                                   "Lo que no pongas sale de /opt/studio/config.json."})
    base = leer(os.path.join(AQUI, "config.json"))
    for capa in (leer(propia, {}),):
        for k, v in capa.items():
            if k == "modelos":
                base["modelos"].update(v)
            elif not k.startswith("_"):
                base[k] = v
    base["comfy_carpeta"] = os.path.expanduser(base["comfy_carpeta"])
    return base


def slug(t):
    s = re.sub(r"[^a-z0-9]+", "-", t.lower().translate(str.maketrans("áéíóúñü", "aeiounu"))).strip("-")
    return (s or "serie")[:40] + "-" + time.strftime("%m%d%H%M")


def cuadros_para(seg, fps):
    n = int(seg * fps)
    return max(33, min(121, 4 * ((n - 1 + 3) // 4) + 1))


class Progreso:
    """Escribe ~/Studio/progreso.json para que la web muestre qué está pasando."""

    def __init__(self):
        self.d = {"activo": False}
        self.ruta = os.path.join(RAIZ, "progreso.json")
        self.fase, self.fase_ini = None, 0.0

    # --- Registro de tiempos: ~/Studio/tiempos.jsonl, una línea por fase terminada y una "TOTAL" por trabajo ---
    def _anotar(self, fase, seg, fin="ok"):
        d = self.d
        r = {"t": round(time.time()), "fecha": time.strftime("%Y-%m-%d %H:%M"), "trabajo": d.get("trabajo"),
             "carpeta": d.get("carpeta"), "numero": d.get("numero"), "fase": fase, "seg": round(seg), "fin": fin}
        try:
            with open(os.path.join(RAIZ, "tiempos.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        except OSError:
            pass

    def _cerrar_fase(self, fin="ok"):
        if self.fase and self.d.get("activo"):
            self._anotar(self.fase, time.time() - self.fase_ini, fin)
        self.fase = None

    def _cerrar_trabajo(self, fin):
        if self.d.get("activo"):
            self._cerrar_fase(fin)
            self._anotar("TOTAL", time.time() - self.d.get("inicio", time.time()), fin)

    def empezar(self, trabajo, carpeta=None, numero=None):
        self._cerrar_trabajo("interrumpido")
        self.d = {"activo": True, "trabajo": trabajo, "carpeta": carpeta, "numero": numero, "etapa": "",
                  "detalle": "", "i": 0, "n": 1, "paso": [0, 0], "inicio": time.time(), "vista": None}
        self._guardar()

    def etapa(self, clave, i=0, n=1, detalle=""):
        fase = "personajes" if clave == "escenas" and detalle.startswith("Diseñando") else clave
        if fase != self.fase:
            self._cerrar_fase()
            self.fase, self.fase_ini = fase, time.time()
        self.d.update({"etapa": clave, "nombre_etapa": NOMBRES_ETAPA.get(clave, clave), "i": i, "n": max(n, 1),
                       "detalle": detalle, "paso": [0, 0]})
        self._guardar()

    def paso(self, v, m):
        self.d["paso"] = [v, m]
        self._guardar()

    def vista(self, ruta):
        if ruta and ruta.startswith(RAIZ):
            self.d["vista"] = "/media/" + os.path.relpath(ruta, RAIZ) + f"?t={int(time.time())}"
            self._guardar()

    def terminar(self, texto="Esperando"):
        fin = {"Esperando": "ok", "Cancelado": "cancelado", "Detenido": "detenido"}.get(texto, "error")
        self._cerrar_trabajo(fin)
        self.d = {"activo": False, "trabajo": texto}
        self._guardar()

    def _guardar(self):
        d = self.d
        if d.get("activo"):
            clave = d.get("etapa")
            a, b = ETAPAS.get("video" if clave == "critica" else clave, (0, 0))
            frac = (d["i"] + (d["paso"][0] / d["paso"][1] if d["paso"][1] else 0)) / d["n"]
            d["porcentaje"] = round(a + (b - a) * min(1.0, frac), 1)
            pasado = time.time() - d["inicio"]
            d["restante"] = int(pasado * (100 - d["porcentaje"]) / d["porcentaje"]) if d["porcentaje"] > 3 else None
        d["actualizado"] = time.time()
        try:
            guardar(self.ruta, d)
        except OSError:
            pass


class Studio:
    def __init__(self, cfg):
        self.cfg = cfg
        self.prog = Progreso()
        self.comfy = clientes.Comfy(cfg["comfy_url"], cfg["comfy_carpeta"], log,
                                    al_progreso=self.prog.paso, cancelar=self.hay_cancelacion)
        self.llm = clientes.Ollama(cfg["ollama_url"], cfg["modelo_director"], log)
        self.subidas = {}
        self.cancelar_pedido = None
        loras.enlazar(cfg["comfy_carpeta"])

    # ---------- órdenes desde la web ----------
    def ordenes(self):
        salida = []
        for ruta in sorted(glob.glob(os.path.join(ORDENES, "*.json"))):
            o = leer(ruta)
            if o:
                o["_ruta"] = ruta
                salida.append(o)
        return salida

    def hay_cancelacion(self):
        for o in self.ordenes():
            if o["tipo"] in ("cancelar", "descartar_serie"):
                if o["tipo"] == "descartar_serie" and o.get("carpeta") != self.prog.d.get("carpeta"):
                    continue
                self.cancelar_pedido = o
                return True
        return False

    def verificar(self):
        """Se llama entre pasos: corta el trabajo si se pidió cancelar, o espera si está en pausa."""
        if self.hay_cancelacion():
            raise Cancelado()
        avisado = False
        while os.path.exists(os.path.join(RAIZ, "pausa")):
            if not avisado:
                log("En pausa (reanudar desde la web)")
                self.prog.d["pausado"] = True
                self.prog._guardar()
                avisado = True
            time.sleep(3)
            if self.hay_cancelacion():
                raise Cancelado()
        if avisado:
            self.prog.d["pausado"] = False
            log("Reanudado")

    # ---------- memoria ----------
    def memoria(self):
        return leer(os.path.join(RAIZ, "memoria.json"), {"series": [], "valoraciones": []})

    def guardar_memoria(self, m):
        guardar(os.path.join(RAIZ, "memoria.json"), m)

    def pensar(self):
        """Antes de usar al director se cierra ComfyUI: por turnos, nunca los dos juntos en la RAM."""
        self.verificar()
        self.comfy.detener()
        self.llm.asegurar()

    def subir(self, ruta):
        clave = (ruta, os.path.getmtime(ruta))
        if clave not in self.subidas:
            self.subidas[clave] = self.comfy.subir(ruta)
        return self.subidas[clave]

    def visual(self, s):
        v = s.get("visual") or {}
        return (v.get("prompt") or self.cfg["estilo_visual"], v.get("imagen", []),
                v.get("prompt_video") or v.get("prompt") or self.cfg["estilo_visual"], v.get("video", []))

    def imagen(self, s, prompt, destino, w, h, refs=()):
        self.verificar()
        self.comfy.asegurar()
        estilo, loras_img, _, _ = self.visual(s)
        nombres = [self.subir(r) for r in refs]
        g = workflows.imagen(self.cfg["modelos"], f"{estilo}. {prompt}", random.randint(1, 2**48), w, h,
                             self.cfg["pasos_imagen"], nombres, loras=loras_img)
        tmp = destino + "_tmp"
        rutas = self.comfy.ejecutar(g, tmp)
        shutil.move(rutas[0], destino)
        shutil.rmtree(tmp, ignore_errors=True)
        self.prog.vista(destino)

    # ---------- serie ----------
    def serie_activa(self):
        for nombre in sorted(os.listdir(SERIES)):
            s = leer(os.path.join(SERIES, nombre, "serie.json"))
            if s and not s.get("terminada"):
                return os.path.join(SERIES, nombre), s
        return None, None

    def crear_serie(self):
        import voces
        self.prog.empezar("Nueva serie")
        self.prog.etapa("serie")
        self.pensar()
        mem = self.memoria()
        eid = loras.elegir_estilo(mem.get("valoraciones", []), self.cfg.get("estilo_fijo"))
        s = director.nueva_serie(self.llm, self.cfg, mem, log, loras.nombre_estilo(eid), loras.conceptos_disponibles())
        loras.preparar_serie(s, self.cfg, eid)
        voces.asignar(s["personajes"], voces.evitar(mem.get("valoraciones", [])))
        carpeta = os.path.join(SERIES, slug(s["titulo"]))
        os.makedirs(os.path.join(carpeta, "personajes"), exist_ok=True)
        s.update({"creada": time.time(), "terminada": False, "hechos": [], "resumenes": []})
        guardar(os.path.join(carpeta, "serie.json"), s)
        mem["series"].append({"titulo": s["titulo"], "carpeta": os.path.basename(carpeta),
                              "ingredientes": s["ingredientes"]})
        self.guardar_memoria(mem)
        log(f"Nueva serie: {s['titulo']} — estilo {s['visual']['nombre']}")
        return carpeta, s

    def arte_serie(self, carpeta, s, rehacer_portada=False):
        """Fichas de personajes y portada (si faltan)."""
        self.comfy.asegurar()
        for i, p in enumerate(s["personajes"]):
            ruta = os.path.join(carpeta, "personajes", p["id"] + ".png")
            if not os.path.exists(ruta):
                self.prog.etapa("escenas", 0, 1, f"Diseñando a {p['nombre']}")
                log(f"Diseñando personaje: {p['nombre']}")
                self.imagen(s, "Character reference sheet, single character, full body, front view, "
                               f"neutral pose, plain light grey background. {p['descripcion_visual']}",
                            ruta, 768, 1024)
        portada = os.path.join(carpeta, "portada.png")
        if rehacer_portada or not os.path.exists(portada):
            self.prog.etapa("portada")
            refs = [os.path.join(carpeta, "personajes", p["id"] + ".png") for p in s["personajes"][:3]]
            mapa = " ".join(f"The character in image {i + 1} is {p['nombre']}."
                            for i, p in enumerate(s["personajes"][:3]))
            log("Creando portada")
            self.imagen(s, f"Vertical movie poster, no text, no letters. {mapa} {s['prompt_portada']}",
                        portada, 768, 1152, refs)

    # ---------- capítulo ----------
    def capitulo(self, carpeta, s, num=None):
        import voces
        num = num or len(s["hechos"]) + 1
        self.prog.empezar(f"«{s['titulo']}» · capítulo {num}", os.path.basename(carpeta), num)
        self.arte_serie(carpeta, s)
        cdir = os.path.join(carpeta, f"cap{num:02d}")
        os.makedirs(cdir, exist_ok=True)
        ruta_estado = os.path.join(cdir, "capitulo.json")
        c = leer(ruta_estado)
        t0 = time.time()
        _, _, estilo_video, loras_video = self.visual(s)
        efectos = loras.efectos_video()
        if not c:
            log(f"Escribiendo capítulo {num} de «{s['titulo']}»")
            self.prog.etapa("guion")
            self.pensar()
            c = director.escribir_capitulo(self.llm, self.cfg, s, num, s["resumenes"][:num - 1],
                                           {k: v["descripcion"] for k, v in efectos.items()})
            c.update({"numero": num, "estado": "guion", "tiempos": {}})
            guardar(ruta_estado, c)
        personajes = {p["id"]: p for p in s["personajes"]}
        tomas = c["tomas"]

        # 1. Voces (CPU) -> definen cuánto dura cada toma
        if c["estado"] == "guion":
            log("Grabando voces")
            actuadas = set()
            if voces.actor_disponible(self.cfg):
                # Actor de voz con emoción: imita la muestra de cada personaje y actúa cada frase
                self.prog.etapa("voces", 0, 1, "preparando las voces de los personajes")
                self.comfy.detener()   # el actor usa ~3 GB de RAM: ComfyUI afuera mientras tanto
                refs = {pid: voces.referencia(p, carpeta, montaje.ajustar_voz) for pid, p in personajes.items()}
                voces.liberar()
                lineas = [{"texto": d["texto"], "emocion": d.get("emocion", "neutral"), "ref": refs[d["personaje"]],
                           "salida": os.path.join(cdir, f"t{i:02d}_v{j}_actor.wav"), "clave": (i, j)}
                          for i, t in enumerate(tomas) for j, d in enumerate(t["dialogo"])]
                if lineas:
                    log(f"  el actor de voz graba {len(lineas)} frases")
                    voces.actuar([{k: v for k, v in l.items() if k != "clave"} for l in lineas], os.path.join(cdir, "tmp"),
                                 log, lambda k, n: self.prog.etapa("voces", k, n, f"frase {k}/{n}"))
                    actuadas = {l["clave"] for l in lineas if os.path.exists(l["salida"])}
            for i, t in enumerate(tomas):
                self.prog.etapa("voces", i, len(tomas), f"toma {i + 1}/{len(tomas)}")
                self.verificar()
                t["audio"] = []
                for j, d in enumerate(t["dialogo"]):
                    p = personajes[d["personaje"]]
                    final = os.path.join(cdir, f"t{i:02d}_v{j}.wav")
                    if (i, j) in actuadas:
                        actor = os.path.join(cdir, f"t{i:02d}_v{j}_actor.wav")
                        montaje.ajustar_voz(actor, final, 1.0)   # el tono ya viene en la muestra
                        os.remove(actor)
                    else:
                        crudo = os.path.join(cdir, f"t{i:02d}_v{j}_crudo.wav")
                        voces.hablar(d["texto"], p["voz"], crudo)
                        montaje.ajustar_voz(crudo, final, p["voz"]["tono"])
                        os.remove(crudo)
                    t["audio"].append([final, montaje.duracion(final)])
                t["dur"] = montaje.duracion_toma(t["audio"], t.get("intensidad", 3))
            voces.liberar()
            c["estado"] = "voces"; c["tiempos"]["voces"] = round(time.time() - t0)
            guardar(ruta_estado, c)

        # 2. Imágenes iniciales con personajes consistentes
        if c["estado"] == "voces":
            log("Dibujando escenas")
            t1 = time.time()
            self.comfy.asegurar()
            W, H = self.cfg["resolucion_final"]
            for i, t in enumerate(tomas):
                destino = os.path.join(cdir, f"t{i:02d}_inicio.png")
                if os.path.exists(destino):
                    continue
                self.prog.etapa("escenas", i, len(tomas), f"escena {i + 1}/{len(tomas)}")
                refs, mapa = [], []
                for pid in t["personajes"][:2]:
                    refs.append(os.path.join(carpeta, "personajes", pid + ".png"))
                    mapa.append(f"The character in image {len(refs)} is {personajes[pid]['nombre']} "
                                f"({personajes[pid]['descripcion_visual']}).")
                previa = os.path.join(cdir, f"t{i - 1:02d}_inicio.png")
                if i and tomas[i - 1].get("lugar") == t.get("lugar") and os.path.exists(previa):
                    refs.append(previa)
                    mapa.append(f"Keep the same location and lighting as image {len(refs)}.")
                self.imagen(s, f"Vertical 9:16 frame, {t['plano']}. {' '.join(mapa)} "
                               f"Scene: {t['imagen']}. Location: {t['lugar']}.", destino, W, H, refs)
                t["inicio"] = destino
                guardar(ruta_estado, c)
            self.comfy.liberar()   # FLUX.2 fuera de la memoria antes de cargar Wan
            c["estado"] = "escenas"; c["tiempos"]["escenas"] = round(time.time() - t1)
            guardar(ruta_estado, c)

        # 3. Video + crítico, en tandas para no cambiar de modelo a cada rato
        if c["estado"] == "escenas":
            t2 = time.time()
            minima = self.cfg["nota_minima"]
            for ronda in range(self.cfg["intentos_por_toma"]):
                pendientes = [i for i, t in enumerate(tomas)
                              if (t.get("nota") is None or t["nota"] < minima)
                              and len(t.get("versiones", [])) == ronda]
                if pendientes and ronda > 0 and self.cfg.get("simplificar_al_reintentar", True):
                    # Antes de reintentar, el director reescribe más simple lo que el crítico marcó como fallido
                    self.prog.etapa("critica", 0, 1, "El director simplifica las tomas flojas")
                    self.pensar()
                    for i in pendientes:
                        t = tomas[i]
                        if t.get("simplificada_ronda") == ronda:
                            continue
                        problemas = next((v.get("problemas") for v in reversed(t.get("versiones", []))
                                          if v.get("problemas")), "no se ve lo pedido")
                        try:
                            nuevo = director.simplificar(self.llm, t, problemas)
                            t.setdefault("movimiento_original", t["movimiento"])
                            t["movimiento"], t["simplificada_ronda"] = nuevo, ronda
                            log(f"  toma {i + 1}: nuevo movimiento → {nuevo}")
                        except Exception as e:
                            log(f"  toma {i + 1}: no se pudo simplificar ({e}); se reintenta igual")
                    guardar(ruta_estado, c)
                if pendientes:
                    log(f"Animando {len(pendientes)} tomas (ronda {ronda + 1})")
                    self.comfy.asegurar()
                for k, i in enumerate(pendientes):
                    t = tomas[i]
                    self.prog.etapa("video", k, len(pendientes),
                                    f"toma {i + 1}/{len(tomas)}" + (f" · intento {ronda + 1}" if ronda else ""))
                    self.prog.vista(os.path.join(cdir, f"t{i:02d}_inicio.png"))
                    self.verificar()
                    carpeta_v = os.path.join(cdir, f"t{i:02d}_r{ronda}")
                    if not os.path.isdir(carpeta_v) or not any(f.endswith(".png") for f in os.listdir(carpeta_v)):
                        loras_toma = list(loras_video)
                        extra = ""
                        ef = efectos.get(t.get("efecto", "ninguno"))
                        if ef:
                            loras_toma.append([loras.nombre_comfy(ef["id"]), ef.get("peso", 1.0)])
                            extra = ef.get("activador", "") + " "
                        prompt = (f"{extra}{estilo_video}. {t['imagen']} {t['movimiento']} "
                                  + ("The characters talk with expressive mouth movements. " if t["dialogo"] else "")
                                  + ("Fast, energetic, dramatic motion. " if t.get("intensidad", 3) >= 4 else ""))
                        g = workflows.video(self.cfg["modelos"], self.cfg, prompt,
                                            self.subir(os.path.join(cdir, f"t{i:02d}_inicio.png")),
                                            cuadros_para(t["dur"], self.cfg["fps"]), random.randint(1, 2**48),
                                            loras=loras_toma)
                        inicio = time.time()
                        self.comfy.ejecutar(g, carpeta_v)
                        log(f"  toma {i + 1}/{len(tomas)}: {round(time.time() - inicio)} s")
                    t.setdefault("versiones", []).append({"carpeta": carpeta_v, "nota": None})
                    guardar(ruta_estado, c)
                sin_revisar = [(t, v) for t in tomas for v in t.get("versiones", []) if v["nota"] is None]
                if not sin_revisar:
                    if not pendientes:
                        break
                    continue
                if not self.cfg.get("revisar_con_critico", True):
                    for t, v in sin_revisar:
                        v["nota"] = 10
                        t["nota"], t["elegida"] = 10, v["carpeta"]
                    guardar(ruta_estado, c)
                    break
                log("El crítico revisa las tomas")
                self.pensar()
                for k, (t, v) in enumerate(sin_revisar):
                    i = tomas.index(t)
                    self.prog.etapa("critica", k, len(sin_revisar), f"toma {i + 1}/{len(tomas)}")
                    self.verificar()
                    try:
                        r = director.criticar(self.llm, t, montaje.extraer_cuadros(v["carpeta"]))
                        v["nota"], v["problemas"] = int(r["nota"]), r["problemas"]
                    except Exception as e:
                        v["nota"], v["problemas"] = 6, f"sin revisión: {e}"
                    mejor = max(t["versiones"], key=lambda x: x["nota"] or 0)
                    t["nota"], t["elegida"] = mejor["nota"], mejor["carpeta"]
                    log(f"  toma {i + 1}: nota {v['nota']} "
                        f"{('— ' + v['problemas']) if v['nota'] < minima else ''}")
                guardar(ruta_estado, c)
            for t in tomas:
                if t.get("versiones"):
                    t["elegida"] = t.get("elegida") or t["versiones"][-1]["carpeta"]
            c["estado"] = "video"; c["tiempos"]["video"] = round(time.time() - t2)
            guardar(ruta_estado, c)

        # 4. Edición dinámica
        if c["estado"] == "video":
            log("Editando el capítulo")
            self.verificar()
            t3 = time.time()
            W, H = self.cfg["resolucion_final"]
            fps = self.cfg["fps"]
            tmp = os.path.join(cdir, "tmp")
            os.makedirs(tmp, exist_ok=True)
            sfx = montaje.efectos(os.path.join(RAIZ, ".sfx"))
            zooms = ["empuje", "alejar", "fijo"]
            giro = random.randrange(3)
            segs, eventos, reloj = [], [], 0.0
            for i, t in enumerate(tomas):
                self.prog.etapa("montaje", i, len(tomas) + 2, f"toma {i + 1}/{len(tomas)}")
                mp4 = os.path.join(tmp, f"toma{i:02d}.mp4")
                montaje.cuadros_a_video(t["elegida"], mp4, fps)
                seg = os.path.join(tmp, f"seg{i:02d}.mp4")
                inten = t.get("intensidad", 3)
                zoom = "golpe" if inten >= 4 else zooms[(i + giro) % len(zooms)]
                montaje.segmento(mp4, t["audio"], t["dur"], W, H, fps, seg, inten, zoom, sfx, corte=i > 0)
                segs.append(seg)
                inicio = reloj + montaje.LEAD
                for (wav, d), dl in zip(t["audio"], t["dialogo"]):
                    eventos.append((inicio, d, dl["texto"], inten >= 4))
                    inicio += d + montaje.GAP
                reloj += t["dur"]
            self.prog.etapa("montaje", len(tomas), len(tomas) + 2, "gancho, subtítulos y música")
            mitad = len(tomas) // 2
            clave = max(range(mitad, len(tomas)), key=lambda k: (tomas[k].get("intensidad", 3), len(tomas[k]["audio"])))
            teaser = os.path.join(tmp, "teaser.mp4")
            dur_t = min(montaje.TEASER, tomas[clave]["dur"])
            montaje.adelanto(segs[clave], sfx, teaser, dur_t)
            ini_clave = sum(t["dur"] for t in tomas[:clave])
            eventos_t = [(a - ini_clave, min(d, dur_t - (a - ini_clave)), x, True)
                         for a, d, x, _ in eventos if ini_clave <= a < ini_clave + dur_t - 0.2]
            eventos = eventos_t + [(a + dur_t, d, x, k) for a, d, x, k in eventos]
            ultimo = num == len(s["capitulos"])
            fin = os.path.join(tmp, "cierre.mp4")
            montaje.cierre(segs[-1], sfx, fin, W, H)
            total = dur_t + reloj + 1.4
            ass = os.path.join(tmp, "subs.ass")
            montaje.subtitulos(eventos, s["titulo"], num, dur_t + 0.1, total, 1.4, ultimo, W, H, ass,
                               cartel=c.get("cartel_lugar", ""))
            final = os.path.join(cdir, f"capitulo{num:02d}.mp4")
            montaje.unir([teaser] + segs + [fin], ass, os.path.join(RAIZ, "musica"), final + ".nuevo.mp4", tmp)
            os.replace(final + ".nuevo.mp4", final)
            montaje.miniatura(final, os.path.join(cdir, "miniatura.jpg"), seg=dur_t + 0.6)
            shutil.rmtree(tmp, ignore_errors=True)
            for t in tomas:   # se borran las versiones descartadas para ahorrar espacio
                for v in t.get("versiones", []):
                    if v["carpeta"] != t["elegida"]:
                        shutil.rmtree(v["carpeta"], ignore_errors=True)
                t["versiones"] = [v for v in t.get("versiones", []) if v["carpeta"] == t["elegida"]]
            if self.cfg.get("compactar_tomas", True):   # PNG → video casi sin pérdida: ~10 veces menos espacio
                ahorro = 0
                for t in tomas:
                    try:
                        ahorro += montaje.compactar(t["elegida"], fps)
                    except Exception as e:
                        log(f"  no se pudo compactar {t['elegida']}: {e}")
                if ahorro:
                    log(f"Tomas compactadas: {ahorro // 1048576} MB liberados")
            c.update({"estado": "listo", "video": final, "duracion": round(montaje.duracion(final), 1),
                      "terminado": time.time(), "version": c.get("version", 0) + 1})
            c["tiempos"]["montaje"] = round(time.time() - t3)
            c["tiempos"]["total"] = round(time.time() - self.prog.d.get("inicio", t3)) \
                if c.get("version", 1) > 1 else sum(v for k, v in c["tiempos"].items() if k != "total")
            guardar(ruta_estado, c)
            s = leer(os.path.join(carpeta, "serie.json"), s)
            while len(s["resumenes"]) < num:
                s["resumenes"].append("")
            s["resumenes"][num - 1] = f"Capítulo {num}: {c['resumen']}"
            if num not in s["hechos"]:
                s["hechos"].append(num)
            s["terminada"] = len(s["hechos"]) >= len(s["capitulos"]) or s.get("descartada", False)
            guardar(os.path.join(carpeta, "serie.json"), s)
            log(f"Listo: «{s['titulo']}» capítulo {num} ({c['tiempos'].get('total', 0) // 60} min)")

    # ---------- trabajos pedidos desde la web ----------
    def atender(self, o):
        carpeta = os.path.join(SERIES, os.path.basename(str(o.get("carpeta", ""))))
        s = leer(os.path.join(carpeta, "serie.json"))
        if not s:
            return
        num = int(o.get("numero") or 0)
        cdir = os.path.join(carpeta, f"cap{num:02d}")
        c = leer(os.path.join(cdir, "capitulo.json"))
        tipo = o["tipo"]
        if tipo == "regenerar_capitulo" and num:
            log(f"Rehaciendo el capítulo {num} de «{s['titulo']}» desde cero")
            shutil.rmtree(cdir + "_anterior", ignore_errors=True)
            if os.path.isdir(cdir):
                os.rename(cdir, cdir + "_anterior")
            try:
                self.capitulo(carpeta, s, num)
                shutil.rmtree(cdir + "_anterior", ignore_errors=True)
            except Cancelado:
                shutil.rmtree(cdir, ignore_errors=True)
                if os.path.isdir(cdir + "_anterior"):
                    os.rename(cdir + "_anterior", cdir)
                raise
        elif tipo == "rehacer_tomas" and c:
            elegidas = [int(i) for i in o.get("tomas", []) if 0 <= int(i) < len(c["tomas"])]
            con_imagen = bool(o.get("imagen"))
            log(f"Rehaciendo tomas {[i + 1 for i in elegidas]} del capítulo {num}"
                + (" (imagen y video)" if con_imagen else ""))
            for i in elegidas:
                t = c["tomas"][i]
                for v in t.get("versiones", []):
                    shutil.rmtree(v["carpeta"], ignore_errors=True)
                for k in ("versiones", "nota", "elegida", "simplificada_ronda"):
                    t.pop(k, None)
                if con_imagen:
                    try:
                        os.remove(os.path.join(cdir, f"t{i:02d}_inicio.png"))
                    except OSError:
                        pass
            c["estado"] = "voces" if con_imagen else "escenas"
            guardar(os.path.join(cdir, "capitulo.json"), c)
            self.capitulo(carpeta, s, num)
        elif tipo == "reeditar" and c and c.get("estado") == "listo":
            log(f"Reeditando el capítulo {num}")
            c["estado"] = "video"
            guardar(os.path.join(cdir, "capitulo.json"), c)
            self.capitulo(carpeta, s, num)
        elif tipo == "continuar" and c:
            self.capitulo(carpeta, s, num)
        elif tipo == "portada":
            self.prog.empezar(f"Nueva portada de «{s['titulo']}»", os.path.basename(carpeta))
            self.arte_serie(carpeta, s, rehacer_portada=True)

    def manejar_cancelacion(self):
        o = self.cancelar_pedido or {}
        self.cancelar_pedido = None
        for orden in self.ordenes():
            if orden["tipo"] in ("cancelar", "descartar_serie"):
                os.remove(orden["_ruta"])
        carpeta = os.path.join(SERIES, os.path.basename(str(o.get("carpeta") or self.prog.d.get("carpeta") or "")))
        num = self.prog.d.get("numero")
        if o.get("tipo") == "descartar_serie" or o.get("descartar"):
            s = leer(os.path.join(carpeta, "serie.json"))
            if s:
                s["terminada"] = s["descartada"] = True
                guardar(os.path.join(carpeta, "serie.json"), s)
                log(f"Serie descartada: {s['titulo']}")
        elif num and o.get("rehacer", True):
            c = leer(os.path.join(carpeta, f"cap{num:02d}", "capitulo.json"))
            if c and c.get("estado") != "listo" and not c.get("version"):
                shutil.rmtree(os.path.join(carpeta, f"cap{num:02d}"), ignore_errors=True)
                log(f"Capítulo {num} cancelado: se empezará de nuevo con otro guion")
        self.comfy.liberar()

    def ciclo(self, uno=False):
        while True:
            try:
                self.verificar()
                for o in self.ordenes():   # descartar series que no se están generando ahora
                    if o["tipo"] == "descartar_serie":
                        os.remove(o["_ruta"])
                        ruta_s = os.path.join(SERIES, os.path.basename(str(o.get("carpeta", ""))), "serie.json")
                        s = leer(ruta_s)
                        if s:
                            s["terminada"] = s["descartada"] = True
                            guardar(ruta_s, s)
                            log(f"Serie descartada: {s['titulo']}")
                trabajos = [o for o in self.ordenes() if o["tipo"] not in ("cancelar", "descartar_serie")]
                if trabajos:
                    o = trabajos[0]
                    os.remove(o["_ruta"])
                    self.atender(o)
                    continue
                carpeta, s = self.serie_activa()
                if not s:
                    carpeta, s = self.crear_serie()
                self.capitulo(carpeta, s)
                self.prog.terminar()
                if uno:
                    return
            except Cancelado:
                log("Cancelado desde la web")
                self.manejar_cancelacion()
                self.prog.terminar("Cancelado")
            except KeyboardInterrupt:
                self.prog.terminar("Detenido")
                raise
            except Exception:
                log("ERROR:\n" + traceback.format_exc())
                self.prog.terminar("Error: reintento en 2 minutos")
                if uno:
                    raise
                time.sleep(120)


def main():
    cfg = cargar_config()
    import web
    if len(sys.argv) > 1 and sys.argv[1] == "web":
        web.servir(RAIZ, cfg["puerto_web"])
        return
    threading.Thread(target=web.servir, args=(RAIZ, cfg["puerto_web"]), daemon=True).start()
    log(f"Web de series en http://localhost:{cfg['puerto_web']}")
    Studio(cfg).ciclo(uno="--uno" in sys.argv)


if __name__ == "__main__":
    main()
