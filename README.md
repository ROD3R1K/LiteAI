# LiteAI — Linux liviano en pendrive para IA

Sistema basado en **Debian 13** que arranca desde un pendrive, **no toca tu Windows** y deja la mayor cantidad posible de RAM y VRAM para la IA. Trae **LiteAI Studio**: un estudio autónomo que inventa, anima, edita y te muestra microseries listas para TikTok, Shorts y Reels.

| | Windows 11 | LiteAI (escritorio) | LiteAI (modo servidor) |
|---|---|---|---|
| RAM usada en reposo | ~3–4 GB | ~350 MB | ~200 MB |
| VRAM usada por el escritorio | algo | 0 (usa la gráfica Intel) | 0 |

> **Documentación técnica** (cómo funciona, por qué, qué está probado y cómo reconstruirlo con modelos nuevos):
> [`docs/PARA-UNA-IA-FUTURA.md`](docs/PARA-UNA-IA-FUTURA.md) es el punto de partida.

---

## Pasos, de principio a fin

### A. Fabricar la ISO (gratis, en la nube, ~40 min)

1. Entra en github.com, crea un repositorio nuevo (por ejemplo `LiteAI`), privado si quieres.
2. Descomprime `LiteAI.zip` en tu PC y sube **todo el contenido de la carpeta LiteAI** al repositorio, incluida la carpeta oculta `.github`.
   - Desde la web: *Add file → Upload files* y arrastra las carpetas. Si Windows no te muestra `.github`, activa *Vista → Elementos ocultos*.
3. Pestaña **Actions** → *Construir ISO de LiteAI* → **Run workflow**. (Si te pide activar Actions, acepta.)
4. Cuando aparezca el tilde verde, entra en esa ejecución y descarga **LiteAI-iso**. Es un `.zip` con el `.iso` adentro (~1,5 GB). Descomprímelo.

> Si sale una cruz roja, descarga **build-log** de la misma página y pásamelo: lo corrijo.

### B. Grabar el pendrive (64 GB)

1. Descarga **Rufus** (rufus.ie) en Windows.
2. Elige el pendrive y el `.iso`.
3. En **Tamaño de la partición persistente** pon el máximo (~55 GB). Ahí se guarda todo: programas, modelos y series.
4. *Empezar*. Si pregunta, elige **modo imagen ISO**. Se borra todo lo que tenía el pendrive.

### C. Preparar la notebook (una sola vez)

1. **Windows:** Panel de control → Opciones de energía → *Elegir el comportamiento de los botones* → desactiva **Inicio rápido**. Así el disco de Windows se puede usar desde LiteAI.
2. **BIOS:** reinicia, entra a la BIOS (F2 o Supr al encender, según la marca) y desactiva **Secure Boot**. Sin esto la NVIDIA no funciona.
3. Si el disco de Windows tiene **BitLocker / cifrado de dispositivo**, LiteAI no podrá abrirlo (todo lo demás funciona igual).

### D. Primer arranque

1. Con el pendrive en un **puerto USB 3** (azul), enciende y pulsa la tecla del menú de arranque (F12, F9, F8 o Esc). Elige el pendrive.
2. Aparece un menú de 5 segundos: **Enter** = escritorio, **s** = modo servidor, **t** = terminal.
3. Conéctate al Wi-Fi: ícono de red en la barra (o `nmtui` en modo servidor).
4. Usuario `user`, contraseña `live`.

### E. (Recomendado) Usar el disco interno para los datos

Los pendrives comunes escriben muy lento (el de prueba, ~3 MB/s), y Studio escribe mucho. Conviene guardar Studio y
los modelos en el disco interno, sin tocar Windows:

1. En Windows: Administración de discos → clic derecho en C: → **Reducir volumen** → unos 58000 MB.
2. En LiteAI, en la terminal:
   `curl -fsSL https://raw.githubusercontent.com/ROD3R1K/LiteAI/main/preparar-disco | sudo bash`
   Crea la partición **LITEAI-DATOS** en ese espacio y muda ahí todo lo que el sistema guarda (la persistencia):
   el pendrive solo arranca y todo lo demás va al disco interno, mucho más rápido.

Para deshacerlo y devolverle el espacio a Windows: [`docs/DESHACER.md`](docs/DESHACER.md).

### F. Instalar y arrancar Studio

1. Abre una terminal y escribe `instalar-studio`. Instala ComfyUI, baja los modelos (~13 GB), Ollama con Gemma 4, las voces y (si dices que sí) el paquete inicial de LoRAs (~1,4 GB). Tarda según tu internet; si se corta, vuelve a ejecutarlo y sigue donde quedó.
2. Escribe `studio` (o usa el botón de la barra). Empieza a crear series solo y no para.
3. Abre las series en `http://localhost:8080`, o desde el celular con la dirección que muestra al arrancar (misma red Wi-Fi).
4. Para dejarlo trabajando de noche con toda la memoria libre: reinicia, elige **s** (modo servidor) y luego la opción **1**.

---

## LiteAI Studio

### Cómo trabaja cada capítulo

Todo va en fila, un modelo por vez, para que entre en 6 GB de VRAM y 8 GB de RAM:

1. **Director** (Gemma 4 E4B): sortea ingredientes (tipo de personajes, género, ambiente, giro y **estilo visual**), inventa 5 ideas, elige la de mejor gancho y escribe 18–24 tomas cortas con ritmo de TikTok, marcando la intensidad de cada una.
2. **Voces** (Kokoro, en la CPU): una voz propia por personaje. La duración de cada toma sale de su frase, sin silencios muertos.
3. **Escenas** (FLUX.2 Klein 4B): fichas de cada personaje y la imagen inicial de cada toma usando esas fichas, para que se vean siempre iguales.
4. **Animación** (Wan 2.2 5B + LoRA turbo de 4 pasos) en 704×1280.
5. **Crítico** (Gemma 4 mirando cuadros): nota a cada toma; repite las malas hasta 3 veces y se queda con la mejor.
6. **Edición dinámica** (ffmpeg), ver abajo.

### Edición dinámica

- **Gancho:** abre con 1,8 s del momento más intenso del capítulo y un destello, y recién después empieza la historia.
- **Cortes al ritmo de las frases:** cada toma dura exactamente su diálogo; las tomas de reacción duran 1,4–1,8 s. Nunca corta una frase a la mitad.
- **Movimiento en cada plano:** acercamiento lento, alejamiento o golpe de zoom; sacudida y destello blanco en los picos de intensidad.
- **Sonido:** "whoosh" en los cortes, golpe grave en los momentos fuertes, subida en el gancho. La música baja sola cuando alguien habla. Volumen final normalizado para redes (−14 LUFS).
- **Subtítulos:** 1–2 palabras que saltan; en amarillo e inclinados cuando gritan.
- **Retención:** barra de progreso abajo y cierre con "CONTINUARÁ..." (o "FIN" en el último capítulo).

### Estilos y LoRAs

Cada serie sale con un estilo sorteado, que se mantiene en todos sus capítulos:

- **11 estilos sin LoRA** (solo con la descripción): animación 3D, plastilina, juguetes de vinilo, anime, papel recortado, low poly, acuarela, cómic a color, noir 3D, fieltro y cinemática de videojuego.
- **Paquete inicial de LoRAs** (todas Apache-2.0, uso comercial permitido): pixel art, anime ilustrado, cómic en tinta, manuscrito medieval y arte espacial retro para las imágenes; para el video, el efecto "prensa hidráulica" (el director lo usa en 1–2 tomas donde la historia lo pide) y el look de película de 1900.

Tipos de LoRA que entiende Studio:

| Modelo | Tipo | Cómo se usa |
|---|---|---|
| Imagen (FLUX.2 Klein 4B) | `estilo` | Entra en el sorteo de estilos de cada serie. |
| | `concepto` / `personaje` | El director la suma a una serie solo si encaja con la historia. |
| | `luz` | Se aplica a algunas series al azar. |
| | `detalle` | Siempre activa en todas las imágenes. |
| Video (Wan 2.2 TI2V 5B) | `efecto` / `movimiento` | El director la pone en las tomas que lo justifican. |
| | `color` | Se aplica a algunas series al azar. |

Para agregar más: `studio-loras agregar USUARIO/REPOSITORIO` (de Hugging Face; también acepta una URL o un archivo `.safetensors` que hayas bajado de Civitai). Te pregunta el tipo, la palabra clave y la fuerza. Tienen que ser para **FLUX.2 Klein 4B** o **Wan 2.2 TI2V 5B**. `studio-loras` lista lo instalado y `studio-loras quitar ID` borra una. En `~/Studio/config.json`, `"estilo_fijo": "lora:pixel-art"` (o `"base:plastilina"`, etc.) obliga a usar un solo estilo.

### La web

- **Ahora:** qué está haciendo (serie, capítulo, etapa, toma), la última imagen generada, barra de avance, paso actual y tiempo que falta.
- **⏸ Pausar / ▶ Reanudar**, **✕ Cancelar** (un capítulo nuevo se empieza de nuevo con otro guion) y **🗑 Descartar serie**.
- En cada capítulo: ver, descargar, marcar publicado, **↻ Rehacer** (guion nuevo; el anterior se reemplaza recién cuando el nuevo está listo), **✂️ Reeditar** (misma animación, edición nueva) y **🎬 Tomas**: ves cada toma con su nota del crítico, tocas las que no te gustan y eliges rehacer solo el video o también la imagen.
- En cada serie: 👍 / 👎 (el director aprende), **🖼 Nueva portada** y **Descartar**.
- Los pedidos se ponen en cola y se hacen antes de seguir con capítulos nuevos.

### Ajustes (`~/Studio/config.json`)

| Ajuste | Qué cambia |
|---|---|
| `pasos_video` | 4 por defecto (turbo). 6 = algo más prolijo y más lento. |
| `resolucion_video` | `[704, 1280]` por defecto · `[544, 960]` más rápido, combinado con `mejorar_detalle: "rapido"`. |
| `mejorar_detalle` | `"ninguno"` por defecto · `"rapido"` (Real-ESRGAN) · `"seedvr2"` (pule detalle, mucho más lento). |
| `intentos_por_toma` / `nota_minima` | Cuántas veces repite una toma mala y qué nota acepta. |
| `capitulos_por_serie` | 5 por defecto. |
| `ingredientes` | Las listas que mezcla el director: agrega o quita lo que quieras. |

Música de fondo: copia archivos `.mp3` libres de derechos a `~/Studio/musica`.

Si se corta la luz o lo cierras, al volver a abrir `studio` sigue en la misma toma. El registro está en `~/Studio/studio.log`.

> Al publicar, marca los videos como contenido generado con IA: TikTok, YouTube e Instagram lo exigen.

---

## Comandos

| Comando | Qué hace |
|---|---|
| `instalar-studio` | Instala Studio (una vez). |
| `studio` | Genera series sin parar. `studio --uno` hace un solo capítulo; `studio web` solo abre la web. |
| `studio-loras` | Lista, agrega (`agregar`), baja el paquete inicial (`pack`) o quita (`quitar`) LoRAs. |
| `instalar-ia` / `ia` | ComfyUI manual. `ia --red` lo abre para el celular. |
| `montar-windows` | Abre tu disco de Windows en `/mnt/windows` sin borrar nada. |
| `claude-terminal` | Instala y abre **Claude Code** para pedirle cambios al sistema en español. |
| `activar-ssh` | Control desde otra PC (pide una contraseña nueva). |
| `estado` | RAM, zram y VRAM en vivo. |
| `nmtui` | Wi-Fi desde la terminal. |

## Estructura del repositorio

| Carpeta | Contenido |
|---|---|
| `auto/`, `config/` | Configuración de la ISO (live-build): paquetes, archivos del sistema, menú, scripts. |
| `config/includes.chroot/opt/studio/` | Código de Studio (Python). |
| `config/includes.chroot/usr/local/bin/` | Comandos de LiteAI y Studio. |
| `.github/workflows/` | Fabricación de la ISO en GitHub Actions. |
| `docs/` | Arquitectura, decisiones, modelos, edición, estado y guía para reconstruirlo. |
| `pruebas/` | Simulación completa sin GPU y prueba de modelos contra ComfyUI. |

## Personalizar la ISO

- **Programas:** paquetes Debian en `config/package-lists/base.list.chroot`.
- **Teclado:** en `auto/config` cambia `keyboard-layouts=latam` por `es` si tu teclado es de España.
- **Menú y barra:** `config/includes.chroot/etc/skel/.config/openbox/menu.xml` y `.../tint2/tint2rc`.
- Cada cambio subido a GitHub vuelve a fabricar la ISO sola.

> Si grabas una ISO nueva con Rufus se borra el pendrive: copia antes `~/Studio` y `~/IA` (o guarda los modelos en el disco de Windows cuando el instalador lo pregunte).
