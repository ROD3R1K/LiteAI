# Modelos por rol (diciembre de 2026) y cómo reemplazarlos

Los nombres concretos van a envejecer; los **roles** no. Para cada rol: qué se usó, por qué, y qué buscar en el futuro.

| Rol | Modelo usado (archivo) | Tamaño | Licencia | Qué buscar al reemplazarlo |
|---|---|---|---|---|
| **Director / guionista** | Gemma 4 E4B en Ollama (`gemma4:e4b`) | 6,6 GB | Apache-2.0 | LLM local que respete esquemas JSON, escriba bien en español, entienda imágenes (para ser también crítico) y entre en la VRAM. Con más memoria: la versión grande de su época. |
| **Crítico de tomas** | El mismo Gemma 4 E4B con 3 cuadros | — | — | LLM con visión, mejor si acepta video corto. |
| **Imágenes y consistencia** | FLUX.2 Klein 4B destilado, GGUF Q5_K_M (`unsloth/FLUX.2-klein-4B-GGUF`) + codificador Qwen3-4B Q4_K_M (`unsloth/Qwen3-4B-GGUF`) + VAE `Comfy-Org/flux2-dev` | 2,9 + 2,3 + 0,3 GB | Apache-2.0 | Texto→imagen **y edición con varias imágenes de referencia** (personajes iguales en cada escena), pocos pasos, buen estilo animado. |
| **Animación** | Wan 2.2 TI2V 5B GGUF Q4_K_M (`QuantStack/Wan2.2-TI2V-5B-GGUF`) + VAE Wan 2.2 + umt5-xxl GGUF Q4_K_M (`city96/umt5-xxl-encoder-gguf`) + LoRA turbo (`Kijai/WanVideo_comfy`, `Wan22_TI2V_5B_Turbo_lora_rank_64_fp16`) | 3,2 + 1,3 + 3,4 + 0,3 GB | Apache-2.0 | Imagen→video vertical 720p con personajes expresivos, movimiento de boca al hablar, pocos pasos. **Ideal: video + audio + labios sincronizados en un solo modelo** (en 2026: LTX-2, MiniMax-H3; no entraban en 6 GB). |
| **Voces** | Kokoro 82M (`hexgrad/Kokoro-82M`, pip `kokoro`) en CPU | 0,3 GB | Apache-2.0 | TTS en español latino, varias voces o clonación, emociones (gritar, susurrar), que corra en CPU o en poca VRAM. En 2026 también existían Qwen3-TTS, Chatterbox Multilingual, Fish Audio S2 (revisar licencias). |
| **Reescalado rápido** (opcional) | Real-ESRGAN ×2 (`ai-forever/Real-ESRGAN`) | 64 MB | BSD | Reescalador de video rápido y estable entre cuadros. |
| **Restauración de detalle** (opcional) | SeedVR2 3B fp8 (`Comfy-Org/SeedVR2`) | 3,2 GB | Apache-2.0 | Restaurador de video de un paso con consistencia temporal. |
| **Edición** | ffmpeg (libass para subtítulos) | — | LGPL/GPL | Sigue sirviendo; no depende de IA. |
| **Motor de inferencia** | ComfyUI (API) + ComfyUI-GGUF | — | GPL-3.0 | Lo que mejor soporte los modelos nuevos. Si cambia, reescribir `workflows.py` y `clientes.Comfy`. |

## LoRAs del paquete inicial (`catalogo_loras.json`)

Todas Apache-2.0. Verificado que cargan sobre los modelos GGUF.

| Id | Modelo | Tipo | Repo | Activador |
|---|---|---|---|---|
| `pixel-art` | Klein 4B | estilo | `Limbicnation/pixel-art-lora` | `pixel art sprite, 16-bit pixel art` |
| `anime-koni` | Klein 4B | estilo | `Sawata97/flux2_4b_koni_animestyle` | `anime_style` |
| `comic-tinta` | Klein 4B | estilo | `itslenoid/flux2-klein-4b-comic-lora` | `comic illustration, pen and ink, crosshatching` |
| `medieval` | Klein 4B | estilo | `stephenbtl/marginalia-drolleries-klein-4b-lora` | `MRGN_DRLR.` |
| `retro-espacial` | Klein 4B | estilo | `davanstrien/nasa-concept-art-flux2-klein-lora` | `NASA_CONCEPT` |
| `aplastar` | Wan 2.2 5B | efecto | `ostris/wan22_5b_i2v_crush_it_lora` | `crush it` |
| `pelicula-antigua` | Wan 2.2 5B | color | `AlekseyCalvin/HSToric_Color_Wan2.2_5B_LoRA_BySilverAgePoets` | `HST style HD film, early 1900s...` |

Tipos que entiende `loras.py`: imagen → `estilo`, `personaje`, `concepto`, `luz`, `detalle`; video → `efecto`, `movimiento`, `color`. Una LoRA con `"siempre": true` se aplica siempre.

## Estilos sin LoRA (`estilos.json`)

Animación 3D (peso 2 en el sorteo), plastilina, juguetes de vinilo, anime, papel recortado, low poly, acuarela, cómic a color, noir 3D, fieltro, cinemática de videojuego. Son solo texto en inglés que se antepone a cada prompt de imagen y video. Se evitaron nombres de estudios o franquicias reales.

## Ajustes de generación usados

| Ajuste | Valor | Nota |
|---|---|---|
| Imagen | 4 pasos, CFG 1, euler (Flux2Scheduler) | Klein destilado. |
| Video | 704×1280, 4 pasos, CFG 1, euler/simple, shift 8 | Con LoRA turbo. Sin turbo: 20 pasos, CFG 5, uni_pc (plantilla oficial). |
| Cuadros | 33–121 (4k+1) a 24 fps | Según el diálogo. |
| Decodificación | `VAEDecodeTiled` (256 px, 32 cuadros) | Para 6 GB. |
| Crítico | 3 intentos máx., nota mínima 6/10 | |

## Tiempos

No se pudo medir en la GPU real (el desarrollo se hizo en una máquina sin GPU). Estimación previa: 3–5 h por capítulo en una RTX 3050 de 6 GB. **Lo primero que hay que hacer en una reconstrucción es medir** (`capitulo.json → tiempos`) y ajustar pasos, intentos y cantidad de tomas para llegar a ≥ 2–3 capítulos por día.
