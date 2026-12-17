"""Web estilo Netflix para revisar las series (solo biblioteca estándar)."""
import json, os, re, time, uuid, urllib.parse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

AQUI = os.path.dirname(os.path.abspath(__file__))
TIPOS = {".html": "text/html; charset=utf-8", ".mp4": "video/mp4", ".png": "image/png",
         ".jpg": "image/jpeg", ".js": "text/javascript", ".css": "text/css"}


def _leer(ruta, defecto=None):
    try:
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return defecto


def _guardar(ruta, datos):
    with open(ruta + ".tmp", "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)
    os.replace(ruta + ".tmp", ruta)


def catalogo(raiz):
    mem = _leer(os.path.join(raiz, "memoria.json"), {"valoraciones": []})
    valores = {v["carpeta"]: v["valor"] for v in mem.get("valoraciones", []) if "carpeta" in v}
    motivos = {v["carpeta"]: v.get("motivos", []) for v in mem.get("valoraciones", []) if "carpeta" in v}
    base = os.path.join(raiz, "series")
    lista = []
    for nombre in sorted(os.listdir(base)) if os.path.isdir(base) else []:
        s = _leer(os.path.join(base, nombre, "serie.json"))
        if not s:
            continue
        caps = []
        for n in range(1, len(s.get("capitulos", [])) + 1):
            c = _leer(os.path.join(base, nombre, f"cap{n:02d}", "capitulo.json"))
            plan = next((x["idea"] for x in s["capitulos"] if x["numero"] == n), "")
            if not c:
                caps.append({"numero": n, "titulo": f"Capítulo {n}", "descripcion": plan, "estado": "pendiente"})
                continue
            notas = [t["nota"] for t in c.get("tomas", []) if t.get("nota") is not None]
            listo = c.get("estado") == "listo" and os.path.exists(os.path.join(base, nombre, f"cap{n:02d}", f"capitulo{n:02d}.mp4"))
            caps.append({
                "numero": n, "titulo": c.get("titulo", f"Capítulo {n}"), "descripcion": c.get("descripcion", plan),
                "estado": c.get("estado"), "duracion": c.get("duracion"), "publicado": c.get("publicado", False),
                "calidad": round(sum(notas) / len(notas), 1) if notas else None,
                "minutos": round(c.get("tiempos", {}).get("total", 0) / 60) or None,
                "version": c.get("version", 0), "tomas": len(c.get("tomas", [])),
                "video": f"/media/series/{nombre}/cap{n:02d}/capitulo{n:02d}.mp4?v={c.get('version', 0)}" if listo else None,
                "miniatura": f"/media/series/{nombre}/cap{n:02d}/miniatura.jpg?v={c.get('version', 0)}" if listo else None,
            })
        lista.append({
            "carpeta": nombre, "titulo": s["titulo"], "sinopsis": s["sinopsis"], "genero": s.get("genero", ""),
            "portada": f"/media/series/{nombre}/portada.png" if os.path.exists(os.path.join(base, nombre, "portada.png")) else None,
            "terminada": s.get("terminada", False), "descartada": s.get("descartada", False),
            "creada": s.get("creada", 0), "valor": valores.get(nombre, 0), "motivos": motivos.get(nombre, []),
            "estilo": (s.get("visual") or {}).get("nombre", "Animación 3D"),
            "extras": (s.get("visual") or {}).get("extras", []),
            "personajes": [p["nombre"] for p in s.get("personajes", [])], "capitulos": caps,
        })
    actividad = []
    try:
        with open(os.path.join(raiz, "studio.log"), encoding="utf-8") as f:
            actividad = [l.rstrip() for l in f.readlines()[-6:]]
    except OSError:
        pass
    progreso = _leer(os.path.join(raiz, "progreso.json"), {"activo": False})
    if progreso.get("activo") and time.time() - progreso.get("actualizado", 0) > 900:
        progreso = {"activo": False, "trabajo": "Studio no está corriendo"}
    titulos = {x["carpeta"]: x["titulo"] for x in lista}
    cola = []
    for ruta in sorted(os.listdir(os.path.join(raiz, "ordenes"))) if os.path.isdir(os.path.join(raiz, "ordenes")) else []:
        o = _leer(os.path.join(raiz, "ordenes", ruta))
        if o:
            cola.append({"tipo": o["tipo"], "serie": titulos.get(o.get("carpeta"), ""), "numero": o.get("numero")})
    return {"series": lista, "actividad": actividad, "progreso": progreso, "cola": cola,
            "pausado": os.path.exists(os.path.join(raiz, "pausa"))}


def tomas(raiz, carpeta, numero):
    cdir = os.path.join(raiz, "series", os.path.basename(carpeta), f"cap{int(numero):02d}")
    c = _leer(os.path.join(cdir, "capitulo.json"), {})
    salida = []
    for i, t in enumerate(c.get("tomas", [])):
        img = os.path.join(cdir, f"t{i:02d}_inicio.png")
        v = next((x for x in t.get("versiones", []) if x.get("carpeta") == t.get("elegida")), {})
        salida.append({
            "i": i, "dialogo": " / ".join(d["texto"] for d in t.get("dialogo", [])), "accion": t.get("movimiento", ""),
            "imagen": f"/media/series/{os.path.basename(carpeta)}/cap{int(numero):02d}/t{i:02d}_inicio.png?m={int(os.path.getmtime(img))}"
            if os.path.exists(img) else None,
            "nota": t.get("nota"), "problemas": v.get("problemas", ""), "intensidad": t.get("intensidad", 3),
            "efecto": t.get("efecto", "ninguno"), "dur": t.get("dur")})
    return salida


MOTIVOS = {"historia", "personajes", "estilo", "voces", "ritmo"}
TIPOS_ORDEN = {"cancelar", "descartar_serie", "regenerar_capitulo", "rehacer_tomas", "reeditar", "portada", "continuar"}


def servir(raiz, puerto):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _json(self, datos, codigo=200):
            cuerpo = json.dumps(datos, ensure_ascii=False).encode()
            self.send_response(codigo)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)

        def _archivo(self, ruta):
            if not os.path.isfile(ruta):
                return self.send_error(404)
            tam = os.path.getsize(ruta)
            ini, fin = 0, tam - 1
            rango = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
            if rango and (rango.group(1) or rango.group(2)):
                if rango.group(1):
                    ini = int(rango.group(1))
                    fin = int(rango.group(2)) if rango.group(2) else tam - 1
                else:
                    ini = max(0, tam - int(rango.group(2)))
                fin = min(fin, tam - 1)
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {ini}-{fin}/{tam}")
            else:
                self.send_response(200)
            self.send_header("Content-Type", TIPOS.get(os.path.splitext(ruta)[1], "application/octet-stream"))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(fin - ini + 1))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            with open(ruta, "rb") as f:
                f.seek(ini)
                falta = fin - ini + 1
                try:
                    while falta > 0:
                        bloque = f.read(min(1 << 16, falta))
                        if not bloque:
                            break
                        self.wfile.write(bloque)
                        falta -= len(bloque)
                except (BrokenPipeError, ConnectionResetError):
                    pass

        def do_GET(self):
            ruta = urllib.parse.unquote(urllib.parse.urlparse(self.path).path)
            if ruta in ("/", "/index.html"):
                return self._archivo(os.path.join(AQUI, "web", "index.html"))
            if ruta == "/api/estado":
                return self._json(catalogo(raiz))
            if ruta == "/api/tomas":
                q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                return self._json(tomas(raiz, q.get("carpeta", [""])[0], q.get("numero", ["0"])[0]))
            if ruta.startswith("/media/"):
                destino = os.path.realpath(os.path.join(raiz, ruta[len("/media/"):]))
                if not destino.startswith(os.path.realpath(raiz) + os.sep):
                    return self.send_error(403)
                return self._archivo(destino)
            self.send_error(404)

        def do_POST(self):
            largo = int(self.headers.get("Content-Length", 0))
            try:
                datos = json.loads(self.rfile.read(largo) or b"{}")
            except ValueError:
                return self._json({"error": "json"}, 400)
            if self.path == "/api/pausa":
                marca = os.path.join(raiz, "pausa")
                if datos.get("valor"):
                    open(marca, "w").close()
                elif os.path.exists(marca):
                    os.remove(marca)
                return self._json({"ok": True})
            if self.path == "/api/orden":
                if datos.get("tipo") not in TIPOS_ORDEN:
                    return self._json({"error": "tipo"}, 400)
                orden = {k: datos[k] for k in ("tipo", "carpeta", "numero", "tomas", "imagen", "rehacer") if k in datos}
                os.makedirs(os.path.join(raiz, "ordenes"), exist_ok=True)
                ruta_o = os.path.join(raiz, "ordenes", f"{time.time():.3f}-{uuid.uuid4().hex[:6]}.json")
                _guardar(ruta_o, orden)
                if datos["tipo"] == "descartar_serie":
                    self.path = "/api/valorar"
                    datos["valor"] = -1
                else:
                    return self._json({"ok": True})
            carpeta = os.path.basename(str(datos.get("carpeta", "")))
            sdir = os.path.join(raiz, "series", carpeta)
            s = _leer(os.path.join(sdir, "serie.json"))
            if not s:
                return self._json({"error": "serie"}, 404)
            if self.path == "/api/valorar":
                ruta_m = os.path.join(raiz, "memoria.json")
                mem = _leer(ruta_m, {"series": [], "valoraciones": []})
                mem["valoraciones"] = [v for v in mem.get("valoraciones", []) if v.get("carpeta") != carpeta]
                valor = int(datos.get("valor", 0))
                if valor:
                    motivos = [m for m in datos.get("motivos", []) if m in MOTIVOS] if valor < 0 else []
                    mem["valoraciones"].append({"carpeta": carpeta, "titulo": s["titulo"], "valor": valor,
                                                "ingredientes": s.get("ingredientes", {}), "motivos": motivos,
                                                "voces": [p.get("voz", {}) for p in s.get("personajes", [])]})
                _guardar(ruta_m, mem)
                return self._json({"ok": True})
            if self.path == "/api/publicado":
                ruta_c = os.path.join(sdir, f"cap{int(datos.get('numero', 0)):02d}", "capitulo.json")
                c = _leer(ruta_c)
                if not c:
                    return self._json({"error": "capitulo"}, 404)
                c["publicado"] = bool(datos.get("valor"))
                _guardar(ruta_c, c)
                return self._json({"ok": True})
            self._json({"error": "ruta"}, 404)

    class Servidor(ThreadingHTTPServer):
        daemon_threads = True
        def handle_error(self, request, client_address):
            # El celular corta conexiones a cada rato (pantalla apagada, recarga): no es un error.
            import sys
            if isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
                return
            super().handle_error(request, client_address)

    Servidor(("0.0.0.0", puerto), H).serve_forever()
