# Decisiones y lecciones aprendidas (diciembre de 2026)

Cada punto dice **qué se decidió**, **por qué**, y si fue **medido**, **leído** (fuente externa) o **supuesto**.

## Sistema operativo

- **Debian 13 + Openbox en un pendrive con persistencia** en lugar de instalar Linux en el disco: el dueño quería conservar Windows intacto y poder llevarlo a otra PC. Con Openbox el escritorio usa ~350 MB de RAM y el modo servidor ~200 MB, contra ~6,4 GB que mostraba su Windows en reposo (captura del Administrador de tareas). *Medido en su PC (Windows); estimado para LiteAI.*
- **zram** (60 %, zstd, `vm.swappiness=150`) para sobrevivir a los picos de memoria con 8 GB.
- **El escritorio sobre la gráfica integrada** para no gastar VRAM de la NVIDIA.
- **GitHub Actions** para fabricar la ISO: el dueño no tenía Linux para correr `live-build`.
- **SSH apagado por defecto** y `activar-ssh` obliga a cambiar la contraseña `live`.

## Por qué no se usó X

- **MiniMax-H3 (video con audio) y modelos parecidos**: el transformador INT8 pesaba ~20–32 GB más un codificador de 25 GB; pensados para 24 GB de VRAM. Imposible en 6 GB/8 GB. *Leído en las fichas de Hugging Face.*
- **Alquilar GPU en la nube**: el dueño lo descartó explícitamente.
- **FLUX 3 Klein**: licencia no comercial y 50 pasos. Se eligió **FLUX.2 Klein 4B** (Apache-2.0, destilado a 4 pasos).
- **RIFE (interpolación)**: Wan 2.2 5B ya genera 24 fps; no aportaba.
- **XTTS-v2**: licencia no comercial. Se eligió **Kokoro** (Apache-2.0, corre en CPU).
- **Perfiles automáticos por hardware**: se diseñaron pero se quitaron para mantener el sistema simple (ver `PARA-UNA-IA-FUTURA.md` §4).

## Modelos y memoria

- **Todo en fila, un modelo a la vez**, en tandas por etapa: con 6 GB de VRAM no entran dos modelos juntos. El LLM se descarga después de cada llamada (`keep_alive: 0`) y ComfyUI se vacía (`/free`) antes de usar el LLM y entre imagen y video.
- **GGUF** (ComfyUI-GGUF) para que los modelos entren: Klein Q5_K_M (2,9 GB), Qwen3-4B Q4_K_M (2,3 GB), Wan 2.2 5B Q4_K_M (3,2 GB), umt5 Q4_K_M (3,4 GB).
- **Lección — pico de RAM con umt5 (MEDIDO)**: ComfyUI-GGUF descomprime la tabla de palabras de umt5 (256 384 × 4096 ≈ 1.050 M de valores) de una vez; con el paso intermedio en float32 el pico pasaba de 8 GB y el sistema mataba a ComfyUI (pasó en la prueba, en una máquina de 7 GB). `parche_gguf.py` la descomprime por partes de 8192 filas directo a float16: el pico bajó a ~5,7 GB y la generación terminó.
- **Lección — Wan 2.2 TI2V 5B no sirve en baja resolución (MEDIDO + LEÍDO)**: el plan inicial era generar a 384×672 y reescalar. Una prueba a 160×288 dio imágenes destruidas desde el segundo cuadro, y la documentación indica que el modelo está ajustado para 720p a 24 fps. Se genera directo en **704×1280** y la velocidad se gana con la **LoRA turbo** (4 pasos, CFG 1).
- **Real-ESRGAN ×2 / SeedVR2** quedan como opciones (`mejorar_detalle`), útiles solo si se baja la resolución o con más VRAM.
- **LoRAs con GGUF (MEDIDO)**: las 7 LoRAs del paquete cargan con `LoraLoaderModelOnly` sobre modelos GGUF. Pixel art deja 6 claves sin cargar y el cómic 10 (capas de modulación); el resto, 0.

## Director (LLM)

- **Gemma 4 E4B** (6,6 GB en Ollama, entra parcialmente en VRAM): el más capaz que entra; acepta imágenes, así que también hace de crítico.
- **Siempre JSON con esquema** (`format` de Ollama) y **saneado en código**: ids de personajes en minúsculas sin espacios, diálogos solo de personajes existentes, efectos solo de la lista, límites de cantidad.
- **Mezcla de conceptos**: se sortea un valor por categoría (`ingredientes` en `config.json`: tipo de personajes, género, ambiente, giro) más el estilo visual; el director inventa 5 ideas y se queda con la de mejor "gancho" (autoevaluado). Se le pasan títulos previos para que no repita y los que gustaron / no gustaron.
- **Descripciones visuales en inglés** (los modelos de imagen/video entienden mejor), diálogos en español.
- **Ritmo TikTok desde el guion**: 18–24 tomas de 1,5–3 s, intensidad 1–5 con picos frecuentes, primera toma con conflicto inmediato.

## Consistencia visual

- **Fichas de personaje + edición multirreferencia de Klein** (`ReferenceLatent` encadenado): en la prueba, el personaje mantuvo gorra, buzo y cadenas al pasar de la ficha a una escena nueva. *Medido (a 256 px en CPU).*
- La escena anterior se usa como referencia extra si el `lugar` coincide, para mantener el decorado.
- El modelo de video parte de esa imagen (imagen→video), así que hereda personajes y estilo.

## Voces

- **Kokoro** con `lang_code="e"`: solo 3 voces españolas (`ef_dora`, `em_alex`, `em_santa`); para variedad se **mezcla** cada una con una voz inglesa del mismo género (peso 0,55–0,75) y se cambia velocidad y tono según la edad (tono con `asetrate`+`atempo` en ffmpeg).
- **Lección — dependencias (MEDIDO)**: con Python 3.13, `pip install kokoro` intentó compilar spaCy 4 dev y falló; además `transformers` 5 rompe Kokoro 0.7.x. Restricciones: `spacy<4`, `thinc<9`, `transformers<5`. Para el fonetizador se usa `espeakng-loader` (trae espeak-ng sin apt). Las voces mezcladas se registran con nombre en `pipeline.voices` (pasar el tensor directo falla).
- Kokoro generó 4,5 s de audio en 1,6 s con 2 núcleos de CPU. *Medido.*
- Venv separado del de ComfyUI para que no choquen las versiones de numpy/transformers.

## Edición

Ver `EDICION.md`. Lecciones: los subtítulos de más de ~12 caracteres se salían del cuadro a 720 px → se agrupa por largo y se escala el texto si hace falta. `zoompan` se aplica sobre la imagen ampliada 1,5× para reducir el temblor de los zooms lentos.

## Lección — paquetes "recomendados" (MEDIDO en la notebook real)

Con `--apt-recommends false` la ISO queda más liviana, pero `network-manager` trae **wpasupplicant** solo como
*recomendado*: sin él, el Wi-Fi aparece como "no disponible" aunque el driver (rtw89, Realtek RTL8852BE) cargue bien.
Se agregaron a mano `wpasupplicant`, `wireless-regdb`, `rfkill`, `pciutils` y `usbutils`. Al reconstruir: revisar
los *Recommends* de cada paquete clave (red, audio, sonido, energía) o no desactivarlos.

## Web y control

- **Sin dependencias** (http.server) y con soporte de `Range` para que el navegador pueda adelantar los videos.
- **Órdenes como archivos** en una carpeta: simple, atómico y sobrevive a reinicios.
- La cancelación se revisa entre pasos y durante la espera de ComfyUI (que se interrumpe con `/interrupt`).
- **Lección**: una clase CSS compartida (`.mini`) hizo que los botones se vieran como miniaturas; se separaron los nombres (`.minia`).

## nouveau se adelanta al driver NVIDIA (HP Victus, RTX 3050)
En el hardware real, el initrd del live carga `nouveau` antes que `nvidia-current`, que entonces no puede tomar la GPU
("GPU is already bound to nouveau"). Solución: `modprobe.blacklist=nouveau nouveau.modeset=0` en la línea de arranque
(auto/config). Ojo: en Debian el módulo se llama `nvidia-current`, así que `modprobe nvidia` dice "not found" aunque esté.

## Kokoro en Python 3.13 (Debian trixie)
kokoro 0.9.x declara `Requires-Python <3.13`, así que pip cae a kokoro 0.7.16, que fija `numpy==1.26.4` (sin wheel
para 3.13: intenta compilarlo y falla sin python3-dev). Solución probada: `pip install --ignore-requires-python
--only-binary=numpy "kokoro>=0.9.4"` → kokoro/misaki 0.9.4 con numpy 2.x funcionan bien en 3.13.

## El menú de 5 segundos nunca aparecía
live-config (componente 0140-xinit) crea /etc/profile.d/zz-live-config_xinit.sh, que hace `startx` en tty1 antes de
que corra ~/.bash_profile, así que nuestro menú (escritorio / servidor / terminal) nunca se veía. Solución:
`nox11autologin` en la línea de arranque (mantiene el autologin de consola y desactiva solo ese startx).

## Triton necesita compilar (python3-dev)
Triton (lo usa PyTorch/ComfyUI en la GPU) compila un pequeño módulo en C la primera vez: sin `python3-dev`
(Python.h) y gcc falla con "returned non-zero exit status 1" en triton/backends/nvidia/driver.c. Además CUDA necesita
el módulo `nvidia-current-uvm` cargado (etc/modules-load.d/nvidia-uvm.conf); si no, "CUDA unknown error".

## Swap de 8 GB en el disco interno
En la notebook real (8 GB) el kernel mató un proceso por falta de memoria al pasar de ComfyUI a Gemma (Ollama).
preparar-disco ahora crea /swapfile (8 GB) en LITEAI-DATOS y lo agrega al fstab persistente (pri=10, debajo de zram).

## "No me gusta" con motivo
Al descartar o dar 👎 la web pregunta qué falló: historia, personajes, estilo visual, voces o ritmo (una o varias).
- historia → baja el peso de genero/ambiente/giro; personajes → personajes; estilo → estilo_id.
- voces → no toca el sorteo: `voces.evitar()` baja ×0,3 las voces de mezcla de esa serie.
- ritmo → no toca el sorteo: se le dice a Gemma ("no gustó: el ritmo").
- Sin motivo se castiga todo, como antes. Los 👍 siempre suben todo. Gemma recibe los títulos con su motivo.

## Registro de tiempos y panel Sistema (desde el celular)
- `Progreso` anota cada fase al cerrarla en ~/Studio/tiempos.jsonl (personajes, portada, guion, voces, escenas,
  video, critica, montaje) y una línea TOTAL por trabajo con cómo terminó (ok / cancelado / error / interrumpido).
  La web (⏱ Tiempos) muestra el promedio de los últimos 10 capítulos y el historial con barras por fase.
- ⚙ Sistema: RAM, swap, GPU (temp/VRAM/uso/W), CPU, Wi-Fi, disco; botones fijos (registro, nvidia-smi, red,
  reconectar Wi-Fi, actualizar/reiniciar Studio, reiniciar/apagar) y una consola libre protegida con PIN de 6 cifras
  (~/Studio/.pin, se muestra al abrir Studio; 5 errores bloquean 10 min). Solo se ve en la red local.

## Liberar espacio por capítulo
Cada capítulo terminado muestra cuánto ocupa y dos botones: 🧹 Liberar espacio (borra tomas, imágenes y voces;
queda el video, ya no se puede reeditar) y 🗑 Borrar de la PC (también el video, después de descargarlo).
Siempre se conservan capitulo.json y la miniatura, y nunca se tocan personajes/ ni serie.json: la serie sigue
y el director no pierde la historia. No se puede limpiar el capítulo que se está generando.

## Reintentos con toma simplificada
Wan 2.2 5B falla en efectos sutiles y movimientos de cámara combinados. Antes de cada ronda de reintento, Gemma
reescribe el "movimiento" de las tomas que el crítico bajó de la nota mínima, usando lo que dijo el crítico: una
sola acción física visible y como mucho un movimiento de cámara simple (`director.simplificar`). El original queda
en `movimiento_original`. Se desactiva con `"simplificar_al_reintentar": false`.

## Tomas compactadas (espacio en disco)
Wan guarda cada toma como ~80–120 PNG de 704×1280 (~1 MB c/u): un capítulo dejaba ~1,5 GB en disco. Al terminar
el montaje, cada toma elegida se guarda como toma.mp4 (x264 CRF 12, casi sin pérdida) y se borran los PNG:
~10 veces menos. `cuadros_a_video` usa toma.mp4 si no hay PNG, así que reeditar sigue funcionando.
Se desactiva con `"compactar_tomas": false`.

## Bug: la consola del celular abría el escritorio
Los comandos de la consola corrían con `bash -l` heredando la terminal de la pantalla 1: ~/.bash_profile creía
estar en tty1, mostraba el menú y a los 5 s hacía `startx`. Ahora se corren con `bash -c`, sin terminal
(stdin=/dev/null, sesión nueva) y con LITEAI_SIN_MENU=1; el menú además exige `[ -t 0 ]`. actualizar-studio
corrige el ~/.bash_profile ya instalado.

## Pasar capítulos al celular por USB
Regla udev (99-liteai-celular.rules) → liteai-celular.service → /usr/local/bin/pasar-al-celular cuando se conecta
un dispositivo MTP (Android en "Transferir archivos"). Monta el celular con jmtpfs, copia cada capítulo terminado
y no archivado a Movies/LiteAI/<serie>/Cap NN - título.mp4, compara el tamaño y, si está completo, lo borra de la
PC con web.archivar (queda capitulo.json y la miniatura). Estado en ~/Studio/celular.json (se ve arriba en la web
y en la pantalla de la notebook). `"borrar_al_pasar_al_celular": false` copia sin borrar.
Instalar en un sistema ya hecho: activar-celular.

## Bug: ffmpeg colgado en la edición (al 116% de CPU para siempre)
ffmpeg heredaba la terminal de la pantalla 1 como entrada: después de que se abrió/cerró el escritorio y de los
reinicios por execv, quedaba girando leyendo esa terminal. El mismo comando con -nostdin tarda 0,9 s.
Arreglo: ff() usa -nostdin + stdin=/dev/null + timeout de 30 min; ComfyUI, Ollama y ffprobe también arrancan con
stdin=/dev/null. "Reiniciar Studio" ahora termina los procesos hijos antes del execv (antes quedaban huérfanos).

## Capítulos con historia (después de ver el primero real)
El primer capítulo real salió de 32 s con 14 tomas de <2 s y diálogos de una palabra ("Son", "Allí"): no se
entendía nada. Comparado con una microserie de referencia (49 s, ~11 planos de 4–5 s, frases completas, cartel del
lugar, acciones físicas claras), el director ahora pide 8–11 tomas de 4–7 s, 1–2 frases completas por toma
(≤ ~15 palabras), conflicto en la primera frase, `cartel_lugar`, una acción física visible por toma y `emocion` por
frase. `limpiar_texto` borra indicaciones como "(susurro)" que se leían en voz alta. Subtítulos por frase
(1–2 renglones) en vez de palabra por palabra. Tomas: mínimo 3,5 s, máximo 7 s (video de 5 s = 121 cuadros).

## Actor de voz: Chatterbox Multilingual (MIT)
Kokoro suena a lector de texto. Chatterbox Multilingual 0.5B (ResembleAI, MIT, pip chatterbox-tts 0.1.7) habla
español con control de emoción (exaggeration / cfg_weight) e imita una muestra de voz. Cada personaje tiene una
muestra hecha con Kokoro + su tono (personajes/<id>_voz.wav); el actor la imita y actúa cada frase según `emocion`
(EMO en voz_chatterbox.py). Corre en ~/Studio/.venv-voz con torch de CPU (~25 s por frase en 2 núcleos; el i5
de 8 núcleos es más rápido) para no pelear por la VRAM ni por versiones con ComfyUI/Kokoro (pide transformers 5.2,
Kokoro necesita <5). Si no está instalado o falla, cada frase cae a Kokoro. `"motor_voz": "kokoro"` lo desactiva.
Instalación: instalar-voz (también desde ⚙ Sistema → 🎙 Instalar actor de voz, en segundo plano).
El pip pinnea torch==2.6 y gradio: se instala con --no-deps y la lista mínima (probado con torch 2.16 CPU, py3.13).
Hay finetune LatAm (es-mx-latam) pero sin loader en el paquete: pendiente.
