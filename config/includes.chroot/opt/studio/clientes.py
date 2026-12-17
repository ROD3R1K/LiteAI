"""Clientes mínimos (solo biblioteca estándar) para ComfyUI y Ollama."""
import base64, json, mimetypes, os, shutil, subprocess, time, urllib.request, urllib.error, uuid


def _req(url, data=None, metodo=None, timeout=600, headers=None):
    h = {"Content-Type": "application/json"} if isinstance(data, (dict, list)) else {}
    h.update(headers or {})
    if isinstance(data, (dict, list)):
        data = json.dumps(data).encode()
    r = urllib.request.Request(url, data=data, method=metodo, headers=h)
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        cuerpo = resp.read()
    try:
        return json.loads(cuerpo)
    except ValueError:
        return cuerpo


def vivo(url):
    try:
        urllib.request.urlopen(url, timeout=3)
        return True
    except Exception:
        return False


class ComfyError(RuntimeError):
    pass


class Cancelado(Exception):
    """El usuario pidió cancelar desde la web."""


class Comfy:
    def __init__(self, url, carpeta, log, al_progreso=None, cancelar=None):
        self.url, self.carpeta, self.log = url.rstrip("/"), carpeta, log
        self.proc = None
        self.al_progreso = al_progreso or (lambda v, m: None)
        self.cancelar = cancelar or (lambda: False)
        self.cliente = "studio-" + uuid.uuid4().hex[:8]
        self._ws = None

    def _escuchar(self):
        """Lee el avance (paso 3 de 4, etc.) por el websocket de ComfyUI, si está websocket-client."""
        try:
            import websocket
        except ImportError:
            return
        import threading

        def bucle():
            while True:
                try:
                    ws = websocket.create_connection(
                        self.url.replace("http", "ws", 1) + f"/ws?clientId={self.cliente}", timeout=30)
                    while True:
                        m = ws.recv()
                        if isinstance(m, str):
                            d = json.loads(m)
                            if d.get("type") == "progress":
                                self.al_progreso(d["data"]["value"], d["data"]["max"])
                except Exception:
                    time.sleep(5)
        if not self._ws:
            self._ws = threading.Thread(target=bucle, daemon=True)
            self._ws.start()

    def asegurar(self):
        if vivo(self.url + "/system_stats"):
            self._escuchar()
            return
        py = os.path.join(self.carpeta, "venv/bin/python")
        if not os.path.exists(py):
            raise ComfyError("ComfyUI no está instalado. Ejecuta: instalar-studio")
        self.log("Iniciando ComfyUI...")
        salida = open(os.path.expanduser("~/Studio/comfyui.log"), "a")
        self.proc = subprocess.Popen(
            [py, "main.py", "--listen", "127.0.0.1", "--port", self.url.rsplit(":", 1)[1],
             "--preview-method", "none", "--reserve-vram", "0.4"],
            cwd=self.carpeta, stdin=subprocess.DEVNULL, stdout=salida, stderr=subprocess.STDOUT)
        for _ in range(240):
            if vivo(self.url + "/system_stats"):
                self._escuchar()
                return
            if self.proc.poll() is not None:
                raise ComfyError("ComfyUI se cerró al iniciar (ver ~/Studio/comfyui.log)")
            time.sleep(1)
        raise ComfyError("ComfyUI no respondió a tiempo")

    def subir(self, ruta):
        """Sube una imagen a la carpeta input de ComfyUI y devuelve su nombre."""
        self.asegurar()
        nombre = f"studio_{uuid.uuid4().hex[:10]}{os.path.splitext(ruta)[1]}"
        frontera = uuid.uuid4().hex
        tipo = mimetypes.guess_type(ruta)[0] or "application/octet-stream"
        with open(ruta, "rb") as f:
            contenido = f.read()
        cuerpo = (f"--{frontera}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{nombre}\"\r\n"
                  f"Content-Type: {tipo}\r\n\r\n").encode() + contenido + \
                 f"\r\n--{frontera}\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n--{frontera}--\r\n".encode()
        r = _req(self.url + "/upload/image", cuerpo,
                 headers={"Content-Type": f"multipart/form-data; boundary={frontera}"})
        return r["name"]

    def ejecutar(self, grafo, destino, timeout=4 * 3600):
        """Ejecuta un grafo y copia las imágenes de salida a `destino`. Devuelve las rutas."""
        self.asegurar()   # por si se cerró para dejarle la RAM al director
        try:
            r = _req(self.url + "/prompt", {"prompt": grafo, "client_id": self.cliente})
        except urllib.error.HTTPError as e:
            raise ComfyError("Grafo rechazado: " + e.read().decode()[:1500])
        pid = r["prompt_id"]
        inicio = time.time()
        while time.time() - inicio < timeout:
            if self.cancelar():
                try:
                    _req(self.url + "/queue", {"delete": [pid]}, timeout=10)
                    _req(self.url + "/interrupt", {}, timeout=10)
                except Exception:
                    pass
                raise Cancelado()
            h = _req(f"{self.url}/history/{pid}")
            if pid in h:
                info = h[pid]
                estado = info.get("status", {})
                if estado.get("status_str") == "error":
                    msgs = [m for m in estado.get("messages", []) if m[0] == "execution_error"]
                    raise ComfyError("Error en ComfyUI: " + json.dumps(msgs)[:1500])
                if estado.get("completed", True):
                    return self._copiar(info["outputs"], destino)
            time.sleep(2)
        raise ComfyError("Tiempo de espera agotado")

    def _copiar(self, salidas, destino):
        os.makedirs(destino, exist_ok=True)
        rutas = []
        for nodo in salidas.values():
            for img in nodo.get("images", []):
                origen = os.path.join(self.carpeta, img.get("type", "output"), img.get("subfolder", ""), img["filename"])
                final = os.path.join(destino, f"{len(rutas):05d}.png")
                shutil.move(origen, final)
                rutas.append(final)
        return rutas

    def liberar(self):
        """Descarga todos los modelos de la VRAM y la RAM."""
        try:
            _req(self.url + "/free", {"unload_models": True, "free_memory": True}, timeout=30)
            time.sleep(2)
        except Exception:
            pass

    def detener(self):
        """Cierra ComfyUI del todo (libera también su RAM). Con 8 GB, Gemma y ComfyUI van por turnos."""
        if self.proc and self.proc.poll() is None:
            self.log("Cerrando ComfyUI para que piense el director...")
            self.proc.terminate()
            try:
                self.proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
            self.proc = None
            time.sleep(2)
        else:
            self.liberar()


class Ollama:
    def __init__(self, url, modelo, log):
        self.url, self.modelo, self.log = url.rstrip("/"), modelo, log

    def asegurar(self):
        if vivo(self.url + "/api/tags"):
            return
        self.log("Iniciando Ollama...")
        subprocess.Popen(["ollama", "serve"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            if vivo(self.url + "/api/tags"):
                return
            time.sleep(1)
        raise RuntimeError("Ollama no responde")

    def json(self, sistema, usuario, esquema, imagenes=(), temperatura=0.9, intentos=3):
        """Pide una respuesta JSON que cumpla `esquema`. El modelo se descarga al terminar
        (keep_alive=0) para dejar la memoria libre a la generación de video."""
        mensaje = {"role": "user", "content": usuario}
        if imagenes:
            mensaje["images"] = [base64.b64encode(open(p, "rb").read()).decode() for p in imagenes]
        ultimo = None
        for _ in range(intentos):
            try:
                r = _req(self.url + "/api/chat", {
                    "model": self.modelo, "stream": False, "keep_alive": 0, "format": esquema,
                    "messages": [{"role": "system", "content": sistema}, mensaje],
                    "options": {"temperature": temperatura, "num_ctx": 8192},
                }, timeout=1800)
                return json.loads(r["message"]["content"])
            except (ValueError, KeyError) as e:
                ultimo = e
                self.log(f"Respuesta inválida del director, reintentando ({e})")
        raise RuntimeError(f"El director no devolvió JSON válido: {ultimo}")
