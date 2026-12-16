# Estado al 16 de diciembre de 2026

El sistema se desarrolló en un entorno **sin GPU** (Linux en la nube, 2 núcleos, 7 GB de RAM). Por eso hay partes probadas de verdad, partes probadas con modelos simulados y partes sin probar.

## Probado de verdad (en CPU, con los modelos reales)

- Imagen con FLUX.2 Klein 4B GGUF: ficha de personaje y escena nueva con la ficha como referencia (el personaje se mantuvo).
- Grafo de video Wan 2.2 5B GGUF + LoRA turbo + Real-ESRGAN: corre de punta a punta (la calidad no se pudo evaluar a la resolución mínima usada en CPU).
- Las 7 LoRAs del paquete inicial cargan sobre los modelos GGUF.
- Pico de RAM al cargar el video con el parche de umt5: ~5,7 GB.
- Voces Kokoro en español con voces mezcladas y cambio de tono.
- Edición completa con ffmpeg: gancho, zooms, sacudidas, destellos, efectos de sonido, subtítulos, barra de progreso, cierre, música con sidechain, −14/−16 LUFS.
- `live-build` acepta `auto/config` con la versión de trixie; todos los paquetes existen en trixie.

## Probado con modelos simulados (`pruebas/simulacion.py`)

Ciclo completo de una serie: sorteo de estilo (incluida una LoRA), guion con efectos, voces reales, escenas, video, crítico con rondas de reintento, edición, web. También: órdenes de rehacer tomas y reeditar, cancelación a mitad de un capítulo (se rehace con otro guion), progreso con pasos de ComfyUI, API de la web y capturas de la interfaz.

## Sin probar

- **La ISO completa** construida en GitHub Actions y arrancando en la notebook real.
- **Tiempos y calidad reales en la RTX 3050** (estimado 3–5 h por capítulo).
- **Calidad de los guiones de Gemma 4 E4B** y del crítico con imágenes reales.
- Progreso por websocket contra ComfyUI real (el código está; se probó con eventos simulados).
- SeedVR2 dentro del grafo de video.
- Varias LoRAs encadenadas a la vez en GPU.

## Riesgos conocidos

- 8 GB de RAM es el mínimo: si otra cosa usa memoria (navegador abierto con muchas pestañas), ComfyUI puede cerrarse. Por eso existe el modo servidor.
- El driver NVIDIA de Debian 13 (550) no soporta RTX serie 50; en placas pre-Turing (GTX 10) no hay soporte de los módulos abiertos.
- Secure Boot debe estar desactivado (módulos DKMS sin firmar).
- BitLocker impide abrir el disco de Windows; Inicio rápido lo deja solo de lectura.
- Escribir mucho en un pendrive barato lo desgasta; conviene un pendrive USB 3 bueno o un SSD externo.
- Las LoRAs de pixel art y cómic dejan 6 y 10 claves sin cargar (capas de modulación); funcionan, pero el efecto puede ser algo menor.

## Ideas pendientes (en orden de impacto)

0. **Pedido para la versión futura:** todos los estilos posibles, incluidos humanos realistas (ver `PARA-UNA-IA-FUTURA.md` §5).
1. Medir tiempos reales y ajustar pasos/intentos/tomas para 2–3 capítulos por día.
2. Perfiles automáticos por hardware (ver `PARA-UNA-IA-FUTURA.md` §4).
3. Sincronía de labios o modelo de video con audio.
4. Entrenar LoRAs de personaje para las series que funcionen (con las imágenes que ya generó Studio).
5. Alineación exacta de subtítulos.
6. Estadísticas de redes → realimentar el sorteo (hoy solo cuentan los 👍/👎 del dueño).
