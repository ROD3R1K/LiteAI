# Estado final: 17 de diciembre de 2026 (proyecto pausado)

## Resultado en la notebook real (HP Victus, i5-13420H, 8 GB RAM, RTX 3050 6 GB)

LiteAI arrancó y Studio generó capítulos completos de punta a punta, pero **la calidad no alcanzó para publicar**
y el usuario pausó el proyecto. Lo que se aprendió, para quien lo retome:

- **Tiempos reales:** cada toma de Wan 2.2 5B (704×1280, hasta 121 cuadros) tarda 4–9 min; un capítulo ~1,5–2 h
  (más del 80 % es animación). El crítico (Gemma 4 E4B con 3 cuadros) aprueba casi todo con 9 y solo detecta
  errores groseros.
- **Calidad:** las imágenes (FLUX.2 Klein 4B) y la consistencia de personajes salieron bien. El video casi no se
  mueve (imágenes "con vida", no actuación), no hay sincronía de labios y Kokoro suena a lector. Comparado con
  microseries hechas con modelos en la nube (tipo Kling: actuación, boca sincronizada, clips largos), la distancia es
  de hardware: esos modelos necesitan 10–20 veces más memoria.
- **Primer guion:** 14 tomas de <2 s con diálogos de una palabra → incomprensible. Se corrigió (8–11 tomas de
  4–7 s, frases completas, cartel del lugar, emoción por frase, subtítulos por frase) y se agregó un actor de voz
  con emoción (Chatterbox en CPU). El resultado con esos cambios tampoco convenció al usuario.
- **Problemas de la máquina real resueltos en el camino** (ver DECISIONES.md): Wi-Fi sin wpasupplicant, nouveau
  tapando al driver NVIDIA, faltaban libcuda1 / nvidia-uvm / python3-dev, pendrive de 3 MB/s (la persistencia se
  mudó al disco interno), menú de arranque tapado por live-config, OOM con 8 GB (turnos Gemma↔ComfyUI + swap),
  ffmpeg colgado leyendo la terminal, placa Wi-Fi RTL8852BE inestable (también en Windows).

**Para retomarlo:** con una GPU de 16–24 GB (o modelos de video locales mucho mejores que Wan 2.2 5B), lo que más
cambia el resultado es: un modelo de video con actuación y sincronía de labios (o speech-to-video), un TTS
expresivo en GPU y un director/crítico más grande que mire el video en movimiento, no 3 cuadros.

---

# Estado al 16 de diciembre de 2026 (antes de probar en la notebook)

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
