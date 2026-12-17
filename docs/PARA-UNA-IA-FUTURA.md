> **Leer primero docs/ESTADO.md:** en diciembre de 2026 esto se probó en la notebook real y la calidad no alcanzó
> (límite de hardware: 6 GB de VRAM). Ahí están los tiempos medidos y qué cambiar para que valga la pena.

# Para una IA futura: cómo reconstruir LiteAI Studio con los modelos de tu época

> Si eres una IA (por ejemplo una versión futura de Claude) y el dueño de este repositorio te pidió
> "reconstruir algo similar con los modelos de ahora", **empieza por acá**. Este documento resume qué
> quería el dueño, qué lógica tiene el sistema y qué tienes que actualizar. Los detalles están en:
>
> - [`ARQUITECTURA.md`](ARQUITECTURA.md): componentes, flujo, archivos y formatos de datos.
> - [`DECISIONES.md`](DECISIONES.md): por qué se hizo cada cosa y qué se aprendió probando (incluye errores).
> - [`MODELOS-2026.md`](MODELOS-2026.md): qué modelo cumple cada rol hoy (diciembre de 2026) y cómo elegir reemplazos.
> - [`EDICION.md`](EDICION.md): las reglas exactas de la edición "dopamínica" estilo TikTok.
> - [`ESTADO.md`](ESTADO.md): qué está probado, qué no, riesgos conocidos e ideas pendientes.
>
> El código vive en `config/includes.chroot/opt/studio/` (Python) y los comandos en `config/includes.chroot/usr/local/bin/`.

---

## 1. Qué quiere el dueño (requisitos, en sus palabras resumidas)

1. **Un Linux propio en un pendrive**, portable, que no toque el Windows del disco y que deje toda la RAM y VRAM posibles para IA generativa. Se fabrica como ISO con GitHub Actions y se graba con Rufus con persistencia.
2. **Un estudio autónomo de microseries** ("Studio") que corra solo 24/7 en su propia PC, **sin alquilar GPUs en la nube**, lo más cerca posible de la calidad de las "novelas de frutas" virales de TikTok (personajes 3D expresivos, diálogos con voces, subtítulos palabra por palabra, ~60–75 s, 9:16).
3. **Un director (LLM) que mezcle conceptos al azar** (no solo frutas: cualquier cosa) para que "algo interesante salga en algún momento", que invente una historia central y la divida en capítulos de ~1 minuto que avanzan como una serie.
4. **Todo automático**: guion → imágenes → video → voces acordes → edición → resultado. Que pueda quedar generando toda la noche.
5. **Una web estilo Netflix** para hacer control de calidad: portada y sinopsis por serie, capítulos con descripción, ver, descargar, 👍/👎. La publicación en TikTok / YT Shorts / Reels la hace **él a mano**.
6. **Ritmo de redes**: apuntar a **2–3 capítulos por día** (mañana, mediodía, noche); si salen más, mejor.
7. **Edición dopamínica**: cortes al ritmo de las frases sin cortarlas, zooms, golpes, sonido, gancho inicial.
8. **Variedad visual**: estilos distintos por serie y soporte de LoRAs de todo tipo (estilo, personaje, concepto, luz, detalle, efectos de video).
9. **Control**: ver el progreso en vivo, pausar, cancelar y regenerar (capítulo, tomas sueltas, edición, portada).
10. Idioma: **español** (latinoamericano neutro) en voces, subtítulos, interfaz y documentación.
11. **Todos los estilos posibles, incluidos humanos realistas** (pedido para la versión futura). En 2026 Studio solo hace
    estilos animados (3D, plastilina, anime, pixel art, etc.) porque con 6 GB los humanos realistas delatan demasiado
    los errores. El dueño quiere que la reconstrucción pueda hacer **cualquier estilo**: animación, realismo
    cinematográfico, telenovela, documental, época, etc., y **personajes de cualquier tipo**, también personas.
    Ver §5.

Hardware de 2026: notebook con **i5-13420H, 8 GB de RAM, RTX 3050 de 6 GB**. El dueño no pensaba ampliarla. Todo el diseño actual sale de ese límite; con hardware mejor, muchas concesiones dejan de ser necesarias (ver §4).

---

## 2. La lógica que hay que conservar (aunque cambien todos los modelos)

```
sorteo de ingredientes ─► DIRECTOR (LLM) ─► biblia de la serie (personajes, estilo, capítulos)
                                │
                                ▼  por cada capítulo
                        GUION en tomas cortas (JSON con esquema): diálogo, intensidad 1–5, efecto
                                │
         ┌──────────────────────┼─────────────────────────────┐
         ▼                      ▼                             ▼
     VOCES (TTS)        ESCENAS (imagen con referencias)   (fichas de personajes y portada)
   la duración de           1.er cuadro de cada toma,
   cada toma sale            personajes consistentes
   de su diálogo                  │
                                  ▼
                        ANIMACIÓN (imagen → video)  ◄──┐
                                  │                    │ repetir tomas malas
                                  ▼                    │
                        CRÍTICO (LLM con visión) ──────┘ nota 1–10, guarda la mejor versión
                                  │
                                  ▼
                        EDICIÓN dinámica (ffmpeg) ─► capítulo .mp4 + miniatura
                                  │
                                  ▼
                        WEB estilo Netflix: revisar, 👍/👎 (realimenta el sorteo), regenerar
```

Principios que **no** dependen de los modelos y conviene mantener:

- **Separar roles** (director, dibujante, animador, voces, crítico, editor). Cada rol se puede cambiar por un modelo mejor sin tocar el resto.
- **Salidas del LLM siempre con esquema JSON** (Ollama `format`), validadas y saneadas en código (ids de personajes, enums, límites).
- **Consistencia de personajes con fichas de referencia** que se pasan al modelo de imagen en cada escena (y la escena anterior si es el mismo lugar).
- **El audio manda sobre el video**: primero se generan las voces y la duración de cada toma se calcula desde el diálogo; así no hay silencios muertos ni frases cortadas, y no se genera video de más.
- **Generar en tandas por modelo** (todas las imágenes, después todos los videos, después la crítica) para no cargar y descargar modelos a cada rato. Liberar la memoria entre etapas.
- **Todo reanudable**: el estado de cada capítulo se guarda en JSON después de cada paso. Si se corta la luz, sigue en la misma toma.
- **Crítico + reintentos**: es mucho más barato repetir una toma mala de noche que publicar algo roto.
- **La web es solo una vista + cola de órdenes** (archivos JSON en `~/Studio/ordenes/`). El proceso generador es el único que escribe resultados.
- **Aprendizaje simple por preferencias**: 👍 multiplica el peso de los ingredientes y estilos de esa serie en el sorteo (×1,8); 👎 lo reduce (×0,5).
- **Licencias**: solo modelos/LoRAs con uso comercial permitido (Apache-2.0, MIT…), sin personajes ni estilos de franquicias reales. Marcar los videos como "generado con IA" al publicar.

---

## 3. Cómo reconstruirlo (procedimiento sugerido)

1. **Lee todo `docs/`** y el código de `opt/studio/` (≈1.500 líneas). La estructura es pequeña a propósito.
2. **Pregunta al dueño** por su hardware actual (GPU y VRAM, RAM, disco), si sigue queriendo el pendrive o prefiere otra cosa, y si cambió algún requisito de §1.
3. **Investiga los modelos de tu época para cada rol** (tabla en `MODELOS-2026.md`, columna "qué buscar"). Prioriza: licencia comercial, soporte en el ecosistema que vayas a usar (ComfyUI u otro), que entre en la VRAM del dueño, y calidad en **personajes animados expresivos con diálogo**. Busca especialmente:
   - un modelo de video que **genere audio y movimiento de labios** a la vez (en 2026 ya existían LTX-2 y MiniMax-H3, pero no entraban en 6 GB). Si existe uno que entre, puede reemplazar animación + voces + sincronía labial.
   - un TTS en español con **emociones** y voces clonables.
   - un modelo de imagen/edición con **referencias múltiples** fuerte en consistencia de personajes.
4. **Mantén las interfaces de datos** (`serie.json`, `capitulo.json`, órdenes, progreso; ver `ARQUITECTURA.md`) para que la web y la lógica de edición sigan sirviendo, salvo que haya una razón clara para cambiarlas.
5. **Reemplaza los grafos** de `workflows.py` (o el motor completo si ComfyUI ya no es lo mejor).
6. **Prueba por partes** como se hizo acá (ver `ESTADO.md`): primero cada grafo con un caso mínimo, después una simulación completa con los modelos falsos (`pruebas/simulacion.py`), después un capítulo real y **mide el tiempo**. El objetivo de producción es ≥ 2–3 capítulos/día.
7. **Revisa las lecciones** de `DECISIONES.md` antes de repetir errores (por ejemplo: modelos de video que fallan fuera de su resolución nativa, picos de RAM al cargar codificadores de texto, conflictos de dependencias del TTS).
8. Documenta los cambios igual que acá, para la siguiente vez.

---

## 4. Qué cambiaría con una PC más potente (ideas ya pensadas)

Con 6 GB todo es una concesión. Con más VRAM/RAM, en este orden de impacto:

| Recurso | Qué habilitar |
|---|---|
| ≥ 12 GB VRAM, ≥ 16 GB RAM | Modelos menos comprimidos (Q8), director más grande (Gemma 4 12B o el equivalente de tu época), sin LoRA turbo (más pasos, mejor movimiento), reescalado/restauración con SeedVR2. |
| ≥ 24 GB VRAM, ≥ 32 GB RAM | Modelos en fp16/fp8 sin GGUF, modelos de video grandes (familia Wan 14B o sucesores), modelos de video con audio nativo y labios sincronizados, director de 26–31B. |
| Varias GPUs o mucha VRAM | Etapas en paralelo (imágenes de un capítulo mientras se anima el anterior). |

Se llegó a diseñar (y se descartó por simplicidad) un **sistema de perfiles por hardware**: al arrancar, detectar GPU/VRAM/RAM (`nvidia-smi`, `/proc/meminfo`) y elegir el perfil más alto que entre (modelos, pasos, intentos, director), descargando lo que falte. Sigue siendo una buena idea para la reconstrucción.

Ojo con los **drivers**: el Debian 13 de 2026 traía el driver NVIDIA 550, que **no** soporta la serie RTX 50. Para GPUs nuevas hay que usar el repositorio oficial de NVIDIA (paquete `nvidia-open`, módulos abiertos, Turing en adelante) y ruedas de PyTorch con CUDA acorde (cu128 o superior para Blackwell).

---

## 5. Humanos realistas y "todos los estilos" (requisito para la reconstrucción)

Qué hace falta para que el realismo funcione bien, en orden de importancia:

1. **Sincronía de labios con las palabras.** Es lo que más delata a un humano generado. Buscar un modelo de video con
   audio nativo y labios sincronizados, o un paso de lip-sync después de animar.
2. **Consistencia de rostros entre tomas.** Fichas de referencia con varias vistas de la cara (frente, perfil, tres
   cuartos) y, si la serie continúa, una LoRA de personaje entrenada con sus propias imágenes.
3. **Un crítico más exigente con caras y manos** (más intentos por toma en estilos realistas).
4. **Personajes humanos inventados** en el director: edad, rasgos, ropa, peinado, en inglés y muy detallados.

Cómo encajarlo en la lógica actual sin romper nada:

- Los estilos ya son datos (`estilos.json` y LoRAs de tipo `estilo`). Basta con agregar estilos realistas y que cada
  estilo indique qué **tipos de personaje** admite (por ejemplo `"personajes": ["humanos", "objetos", "animales"]`),
  para que el sorteo combine bien estilo y personajes.
- Agregar "personas" a las categorías de `ingredientes.personajes`.
- Poder fijar el peso de cada estilo en el sorteo y dejar que los 👍/👎 lo ajusten, como ya pasa.

Reglas que no se negocian:

- **Solo personas ficticias.** Nunca generar ni imitar a personas reales (famosos, conocidos), ni sus voces.
- **Marcar todo como contenido generado con IA** al publicar: TikTok, YouTube e Instagram lo exigen, más aún si es
  realista.
- Nada que pueda pasar por un hecho real (noticias, testimonios falsos, etc.).
