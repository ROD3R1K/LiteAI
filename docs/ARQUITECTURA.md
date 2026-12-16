# Arquitectura

## Piezas

| Pieza | Dónde | Qué hace |
|---|---|---|
| **ISO LiteAI** | `auto/config`, `config/` | Debian 13 "trixie" live con `live-build`: Openbox mínimo, NVIDIA, zram, persistencia, scripts propios. |
| **Fabricación** | `.github/workflows/construir-iso.yml` | GitHub Actions construye la ISO en un contenedor `debian:trixie` con `--privileged` y la sube como artefacto. |
| **Comandos** | `config/includes.chroot/usr/local/bin/` | `instalar-ia`, `ia`, `instalar-studio`, `studio`, `studio-loras`, `montar-windows`, `modo-servidor`, `estado`, `activar-ssh`, `claude-terminal`. |
| **Studio** | `config/includes.chroot/opt/studio/` | El estudio autónomo (Python 3.13, solo biblioteca estándar salvo voces). |

### Módulos de Studio (`opt/studio/`)

| Archivo | Responsabilidad |
|---|---|
| `studio.py` | Orquestador: bucle infinito, serie activa, capítulo por etapas, órdenes de la web, cancelación, pausa, progreso. |
| `director.py` | Prompts y esquemas JSON del LLM: sorteo de ingredientes, ideas, biblia de serie, guion por tomas, crítica de tomas. |
| `workflows.py` | Grafos de ComfyUI en formato API: imagen (texto→imagen y edición con referencias) y video (imagen→video + reescalado opcional). Cadena de LoRAs. |
| `clientes.py` | Clientes HTTP mínimos de ComfyUI (subir imagen, ejecutar, esperar, liberar memoria, progreso por websocket, interrumpir) y de Ollama (respuesta JSON con esquema, `keep_alive: 0`). |
| `voces.py` | TTS Kokoro en CPU: asigna a cada personaje una voz mezclada (voz española + otra) con velocidad y tono por edad. |
| `montaje.py` | Edición con ffmpeg: duración de tomas, zoom/sacudida/destello, efectos de sonido generados, gancho, cierre, subtítulos ASS, música con sidechain, normalización. |
| `loras.py` | Biblioteca de estilos y LoRAs (`~/Studio/loras/`), sorteo de estilo por serie, efectos de video para el director, CLI `studio-loras`. |
| `web.py` + `web/index.html` | Servidor HTTP (stdlib) y SPA estilo Netflix: catálogo, progreso, cola, órdenes, reproducción con Range. |
| `config.json` | Valores por defecto (modelos, pasos, resoluciones, ingredientes del sorteo). |
| `estilos.json` | Estilos que se logran solo con texto. |
| `catalogo_loras.json` | Paquete inicial de LoRAs (repo, archivo, tipo, activador, peso, licencia). |
| `parche_gguf.py` | Parche a ComfyUI-GGUF para cargar el codificador umt5 sin pico de RAM (ver DECISIONES). |

### Servicios externos (locales)

- **ComfyUI** en `~/IA/ComfyUI` (venv propio con PyTorch CUDA) + nodo **ComfyUI-GGUF**. Studio lo arranca si no está corriendo (`127.0.0.1:8188`).
- **Ollama** (`127.0.0.1:11434`) con el director (Gemma 4 E4B en 2026). Cada llamada usa `keep_alive: 0` para descargarlo de la VRAM al terminar.
- **Kokoro** dentro del venv de Studio (`~/Studio/.venv`, PyTorch CPU).

## Flujo de un capítulo (`Studio.capitulo`)

Estados guardados en `capitulo.json["estado"]`, en orden: *(sin archivo)* → `guion` → `voces` → `escenas` → `video` → `listo`.

1. **Arte de la serie** (si falta): ficha de cada personaje (768×1024, fondo gris, cuerpo entero) y portada (768×1152) con referencias.
2. **Guion**: `director.escribir_capitulo` → 12–26 tomas (se piden 18–24) con `personajes`, `lugar`, `plano`, `imagen` (inglés), `movimiento` (inglés), `dialogo` (0–2 frases cortas en español), `intensidad` 1–5 y `efecto` (id de LoRA de video o `ninguno`).
3. **Voces** → `t{i}_v{j}.wav`; `dur` de cada toma = `LEAD + habla + GAP·(n−1) + COLA` (o 1,4–1,8 s si no hay diálogo), máx. 6,5 s.
4. **Escenas** → `t{i}_inicio.png` (720×1280) con FLUX.2 Klein + referencias: fichas de hasta 2 personajes y la escena anterior si es el mismo `lugar`.
5. **Video** en rondas: ronda 0 anima todas las tomas; el crítico (LLM con visión, 3 cuadros) pone nota; las de nota < `nota_minima` se reaniman (hasta `intentos_por_toma`). Cada versión queda en `t{i}_r{ronda}/00000.png…`; se elige la de mejor nota.
6. **Edición** (ver `EDICION.md`) → `capitulo{NN}.mp4` + `miniatura.jpg`. Se borran las versiones descartadas.

Cuadros de video por toma: `4·k+1` entre 33 y 121 (Wan necesita longitudes 4k+1), a 24 fps.

Liberación de memoria: `comfy.liberar()` (POST `/free`) antes de cada uso del LLM y al pasar de imágenes a video; `voces.liberar()` al terminar las voces.

## Carpetas y archivos de datos (`~/Studio/`)

```
~/Studio/
  config.json            solo las claves que el usuario quiera cambiar (se mezcla sobre /opt/studio/config.json)
  memoria.json           {"series": [{titulo, carpeta, ingredientes}], "valoraciones": [{carpeta, titulo, valor, ingredientes}]}
  progreso.json          lo que se está haciendo ahora (lo lee la web)
  pausa                  si existe, Studio espera
  ordenes/*.json         cola de pedidos de la web (uno por archivo, se procesan en orden)
  studio.log, comfyui.log
  musica/                mp3/ogg/wav opcionales para el fondo
  loras/<id>/            archivo .safetensors + lora.json
  .sfx/                  whoosh.wav, golpe.wav, subida.wav (generados)
  series/<slug>/
    serie.json
    portada.png
    personajes/<id>.png
    capNN/
      capitulo.json
      tNN_inicio.png, tNN_vJ.wav, tNN_rR/ (cuadros PNG)
      capituloNN.mp4, miniatura.jpg
```

### `serie.json` (resumen)

```json
{
  "titulo": "...", "sinopsis": "...", "genero": "...", "prompt_portada": "(inglés)",
  "personajes": [{"id": "tosty", "nombre": "Tosty", "descripcion_visual": "(inglés, detallada)",
                  "personalidad": "...", "voz_genero": "femenina", "voz_edad": "joven",
                  "voz": {"base": "ef_dora", "mezcla": "af_bella", "peso": 0.62, "velocidad": 1.12, "tono": 1.06}}],
  "capitulos": [{"numero": 1, "idea": "..."}],
  "ingredientes": {"personajes": "...", "genero": "...", "ambiente": "...", "giro": "...", "estilo visual": "...", "estilo_id": "base:pixar"},
  "loras_concepto": [],
  "visual": {"estilo_id": "lora:pixel-art", "nombre": "Pixel art", "prompt": "(activadores + descripción de estilo)",
             "prompt_video": "...", "imagen": [["studio/pixel-art.safetensors", 1.0]], "video": [], "extras": []},
  "creada": 0, "terminada": false, "descartada": false, "hechos": [1, 2], "resumenes": ["Capítulo 1: ..."]
}
```

### `capitulo.json` (resumen)

```json
{
  "numero": 1, "titulo": "...", "descripcion": "...", "resumen": "(para la continuidad)",
  "estado": "listo", "version": 1, "publicado": false, "video": "...", "duracion": 62.4,
  "tiempos": {"voces": 40, "escenas": 900, "video": 9000, "montaje": 120, "total": 10060},
  "tomas": [{"personajes": ["tosty"], "lugar": "kitchen", "plano": "primer plano", "imagen": "...",
             "movimiento": "...", "intensidad": 4, "efecto": "ninguno",
             "dialogo": [{"personaje": "tosty", "texto": "¡Voy a ser chef!"}],
             "audio": [["/ruta/t00_v0.wav", 1.42]], "dur": 1.9,
             "versiones": [{"carpeta": ".../t00_r0", "nota": 8, "problemas": ""}], "elegida": ".../t00_r0", "nota": 8}]
}
```

### Órdenes (`ordenes/*.json`)

`{"tipo": ..., "carpeta": "<slug>", "numero": N, "tomas": [i...], "imagen": bool}` con tipos:

| Tipo | Efecto |
|---|---|
| `cancelar` | Interrumpe lo actual (ComfyUI `/interrupt`). Si era un capítulo nuevo, se borra y se rehace con otro guion. |
| `descartar_serie` | Marca la serie `descartada` y `terminada`; la web además la valora con −1. |
| `regenerar_capitulo` | Rehace un capítulo desde el guion; el anterior se conserva hasta que el nuevo está listo. |
| `rehacer_tomas` | Borra las versiones de esas tomas (y la imagen inicial si `imagen`) y continúa el pipeline desde ahí. |
| `reeditar` | Vuelve a `estado: video` y solo rehace la edición (zooms y destellos cambian al azar). |
| `portada` | Genera otra portada. |
| `continuar` | Retoma un capítulo que quedó a medias. |

### `progreso.json`

`{"activo", "trabajo", "carpeta", "numero", "etapa", "nombre_etapa", "detalle", "i", "n", "paso": [v, max], "porcentaje", "restante", "vista", "inicio", "actualizado"}`. El porcentaje global pondera etapas: guion 0–4, voces 4–8, escenas 8–28, video+crítica 28–92, edición 92–100. `paso` llega por el websocket de ComfyUI (`progress`).

## API de la web (`web.py`, puerto 8080)

| Método y ruta | Uso |
|---|---|
| `GET /` | La SPA. |
| `GET /api/estado` | Catálogo de series y capítulos, progreso, cola, pausa, últimas líneas del log. |
| `GET /api/tomas?carpeta=&numero=` | Tomas de un capítulo con imagen, nota, problemas, efecto. |
| `GET /media/<ruta>` | Archivos de `~/Studio` con soporte de `Range` (para poder adelantar los videos). Protegido contra `../`. |
| `POST /api/orden` | Encola una orden (ver tabla). |
| `POST /api/valorar` | `{carpeta, valor: 1 | -1 | 0}` → `memoria.json`. |
| `POST /api/publicado` | `{carpeta, numero, valor}`. |
| `POST /api/pausa` | `{valor: bool}` crea o borra `~/Studio/pausa`. |

## ISO

- `auto/config`: trixie, `main contrib non-free non-free-firmware`, sin instalador, `--apt-recommends false`, parámetros de arranque con `persistence`, español de Argentina, teclado `latam`.
- Paquetes: `config/package-lists/*.list.chroot` (todos verificados contra el índice de trixie en 2026).
- Persistencia: la partición la crea Rufus (etiqueta `persistence`, `/ union`).
- Arranque: autologin en tty1 → `.bash_profile` ofrece escritorio (Openbox + tint2), **modo servidor** (sin escritorio, menú de texto) o terminal.
- El escritorio corre sobre la gráfica integrada; la NVIDIA queda libre para CUDA.
