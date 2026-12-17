"""Web estilo Netflix para revisar las series (solo biblioteca estándar)."""
import hmac, json, os, re, secrets, subprocess, sys, threading, time, uuid, urllib.parse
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
                "archivado": c.get("archivado", False), "limpio": c.get("limpio", False),
                "mb": _tam_mb(os.path.join(base, nombre, f"cap{n:02d}")),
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
    cel = _leer(os.path.join(raiz, "celular.json"), {})
    return {"series": lista, "actividad": actividad, "progreso": progreso, "cola": cola,
            "pausado": os.path.exists(os.path.join(raiz, "pausa")),
            "celular": cel if cel and time.time() - cel.get("t", 0) < 900 else None}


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


# ---------------- Liberar espacio ----------------
def _tam_mb(carpeta):
    total = 0
    for r, _, fs in os.walk(carpeta):
        for f in fs:
            try:
                total += os.path.getsize(os.path.join(r, f))
            except OSError:
                pass
    return round(total / 1048576)


def archivar(raiz, carpeta, numero, borrar_video):
    """Borra los materiales de un capítulo terminado (tomas, imágenes, voces) y, si se pide, también el video.
    Se conservan capitulo.json y la miniatura: la serie sigue igual y el director no pierde la historia."""
    import shutil
    numero = int(numero)
    cdir = os.path.join(raiz, "series", os.path.basename(carpeta), f"cap{numero:02d}")
    ruta_c = os.path.join(cdir, "capitulo.json")
    c = _leer(ruta_c)
    if not c or c.get("estado") != "listo":
        return {"error": "Solo se pueden limpiar capítulos terminados"}
    prog = _leer(os.path.join(raiz, "progreso.json"), {})
    if prog.get("activo") and prog.get("carpeta") == os.path.basename(carpeta) and prog.get("numero") == numero:
        return {"error": "Ese capítulo se está generando ahora"}
    antes = _tam_mb(cdir)
    conservar = {"capitulo.json", "miniatura.jpg"}
    if not borrar_video:
        conservar.add(f"capitulo{numero:02d}.mp4")
    for nombre in os.listdir(cdir):
        if nombre in conservar:
            continue
        ruta = os.path.join(cdir, nombre)
        shutil.rmtree(ruta, ignore_errors=True) if os.path.isdir(ruta) else os.remove(ruta)
    c["limpio"] = True
    if borrar_video:
        c["archivado"] = True
    _guardar(ruta_c, c)
    return {"ok": True, "liberado_mb": antes - _tam_mb(cdir)}


# ---------------- Tiempos ----------------
NOMBRES_FASE = {"serie": "Inventar serie", "personajes": "Personajes", "portada": "Portada", "guion": "Guion",
                "voces": "Voces", "escenas": "Escenas", "video": "Animación", "critica": "Crítico",
                "montaje": "Montaje"}


def tiempos(raiz):
    """Agrupa ~/Studio/tiempos.jsonl por trabajo y calcula promedios de los capítulos terminados."""
    trabajos, actual = [], None
    try:
        lineas = open(os.path.join(raiz, "tiempos.jsonl"), encoding="utf-8").read().splitlines()
    except OSError:
        lineas = []
    for ln in lineas:
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        if actual is None or actual["trabajo"] != r.get("trabajo"):
            actual = {"trabajo": r.get("trabajo"), "carpeta": r.get("carpeta"), "numero": r.get("numero"),
                      "fecha": r.get("fecha"), "fases": {}, "total": None, "fin": None}
            trabajos.append(actual)
        if r["fase"] == "TOTAL":
            actual.update({"total": r["seg"], "fin": r.get("fin")})
            actual = None
        else:
            actual["fases"][r["fase"]] = actual["fases"].get(r["fase"], 0) + r["seg"]
    caps = [t for t in trabajos if t["numero"] and t["fin"] == "ok"][-10:]
    promedio = {}
    for t in caps:
        for f, v in t["fases"].items():
            promedio.setdefault(f, []).append(v)
    promedio = {f: round(sum(v) / len(v)) for f, v in promedio.items()}
    total = round(sum(t["total"] for t in caps) / len(caps)) if caps else None
    return {"trabajos": trabajos[-40:][::-1], "promedio": promedio, "promedio_total": total,
            "capitulos_medidos": len(caps), "nombres": NOMBRES_FASE}


# ---------------- Sistema y consola ----------------
def _correr(cmd, timeout=10):
    try:
        r = subprocess.run(cmd, shell=isinstance(cmd, str), capture_output=True, text=True, timeout=timeout,
                           stdin=subprocess.DEVNULL, start_new_session=True)
        return (r.stdout + r.stderr).strip()
    except Exception as e:
        return f"({e})"


def sistema(raiz):
    gpu = _correr(["nvidia-smi", "--query-gpu=temperature.gpu,memory.used,memory.total,utilization.gpu,power.draw",
                   "--format=csv,noheader,nounits"])
    temp_cpu = None
    for z in sorted(os.listdir("/sys/class/thermal")) if os.path.isdir("/sys/class/thermal") else []:
        try:
            if "x86_pkg" in open(f"/sys/class/thermal/{z}/type").read():
                temp_cpu = int(open(f"/sys/class/thermal/{z}/temp").read()) // 1000
        except OSError:
            pass
    mem = {}
    for ln in open("/proc/meminfo"):
        k, v = ln.split(":")
        mem[k] = int(v.split()[0]) // 1024
    wifi = _correr("nmcli -t -f ACTIVE,SSID,SIGNAL dev wifi | grep '^yes' | head -1")
    disco = _correr(["df", "-h", "--output=used,size,pcent", raiz]).splitlines()[-1:]
    return {
        "ram": {"usada": mem.get("MemTotal", 0) - mem.get("MemAvailable", 0), "total": mem.get("MemTotal", 0)},
        "swap": {"usada": mem.get("SwapTotal", 0) - mem.get("SwapFree", 0), "total": mem.get("SwapTotal", 0)},
        "gpu": gpu, "temp_cpu": temp_cpu, "wifi": wifi, "disco": disco[0].split() if disco else [],
        "encendida": _correr("uptime -p"), "hora": time.strftime("%H:%M"),
    }


def pin_consola(raiz):
    ruta = os.path.join(raiz, ".pin")
    if not os.path.exists(ruta):
        with open(ruta, "w") as f:
            f.write(f"{secrets.randbelow(10**6):06d}")
        os.chmod(ruta, 0o600)
    return open(ruta).read().strip()


ACCIONES = {
    "log": None,   # se resuelve aparte
    "actualizar": "sudo -n actualizar-studio 2>&1 | tail -20",
    "gpu": "nvidia-smi",
    "red": "nmcli dev status; echo; nmcli -f IN-USE,SSID,SIGNAL dev wifi | head -8",
    "reconectar": "nmcli radio wifi off; sleep 2; nmcli radio wifi on; sleep 8; nmcli -t -f ACTIVE,SSID dev wifi | grep '^yes'",
    "reiniciar_studio": None,
    "instalar_voz": ("command -v instalar-voz >/dev/null || { echo 'Primero tocá Actualizar Studio'; exit; }; "
                     "nohup instalar-voz > ~/Studio/instalar-voz.log 2>&1 < /dev/null & sleep 1; "
                     "echo 'Instalando el actor de voz en segundo plano (~4 GB, puede tardar bastante con tu Wi-Fi).'; "
                     "echo 'Tocá «Ver instalación de voz» para ver cómo va. Studio sigue generando mientras tanto.'"),
    "ver_instalacion": "tail -n 12 ~/Studio/instalar-voz.log 2>/dev/null || echo 'Todavía no se empezó a instalar'",
    "reiniciar": "sudo -n systemctl reboot",
    "apagar": "sudo -n systemctl poweroff",
}


def servir(raiz, puerto):
    pin = pin_consola(raiz)
    print(f"PIN de la consola del celular: {pin}  (también en ~/Studio/.pin)", flush=True)
    fallos = {"n": 0, "hasta": 0.0}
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
            if ruta == "/api/tiempos":
                return self._json(tiempos(raiz))
            if ruta == "/api/sistema":
                return self._json(sistema(raiz))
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
            if self.path == "/api/archivar":
                return self._json(archivar(raiz, str(datos.get("carpeta", "")), datos.get("numero", 0),
                                           bool(datos.get("video"))))
            if self.path == "/api/accion":
                a = datos.get("accion")
                if a not in ACCIONES:
                    return self._json({"error": "accion"}, 400)
                if a == "log":
                    salida = _correr(f"tail -n 40 {raiz}/studio.log; echo; echo '--- ComfyUI ---'; tail -n 15 {raiz}/comfyui.log")
                    return self._json({"salida": salida})
                if a == "reiniciar_studio":
                    def reiniciar():
                        time.sleep(1)
                        # Primero se cierran los procesos hijos (ffmpeg, ComfyUI): si no, quedan huérfanos gastando CPU
                        import signal
                        yo = str(os.getpid())
                        for pid in os.listdir("/proc"):
                            try:
                                if pid.isdigit() and open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()[1] == yo:
                                    os.kill(int(pid), signal.SIGTERM)
                            except (OSError, IndexError):
                                pass
                        time.sleep(3)
                        os.execv(sys.executable, [sys.executable] + sys.argv)
                    threading.Thread(target=reiniciar, daemon=True).start()
                    return self._json({"salida": "Reiniciando Studio… (sigue donde quedó)"})
                return self._json({"salida": _correr(ACCIONES[a], timeout=300)})
            if self.path == "/api/consola":
                if time.time() < fallos["hasta"]:
                    return self._json({"error": "Demasiados intentos. Esperá unos minutos."}, 429)
                if not hmac.compare_digest(str(datos.get("pin", "")), pin):
                    fallos["n"] += 1
                    if fallos["n"] >= 5:
                        fallos.update({"n": 0, "hasta": time.time() + 600})
                    return self._json({"error": "PIN incorrecto"}, 403)
                fallos["n"] = 0
                cmd = str(datos.get("cmd", "")).strip()
                if not cmd:
                    return self._json({"salida": ""})
                try:
                    # Sin terminal y sin login: si no, ~/.bash_profile cree que está en la pantalla 1 y abre el escritorio
                    entorno = dict(os.environ, LITEAI_SIN_MENU="1", TERM="dumb")
                    r = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True, timeout=120,
                                       cwd=os.path.expanduser("~"), stdin=subprocess.DEVNULL,
                                       start_new_session=True, env=entorno)
                    salida = (r.stdout + r.stderr)[-20000:] or f"(sin salida, código {r.returncode})"
                except subprocess.TimeoutExpired:
                    salida = "(cortado: tardó más de 2 minutos)"
                return self._json({"salida": salida})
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
