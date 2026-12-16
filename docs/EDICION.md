# Edición dinámica ("dopamínica") — especificación

Implementada en `opt/studio/montaje.py` con ffmpeg. Los números son los valores actuales.

## Ritmo

- **El audio define el corte**: duración de una toma con diálogo = `0,10 s` antes + frases (separadas por `0,08 s`) + `0,30 s` después; mínimo 1,4 s, máximo 6,5 s. **Nunca se corta una frase.**
- **Tomas de reacción** (sin diálogo): `1,3 + 0,1 × intensidad` s (1,4–1,8 s).
- Si el video generado es más corto que la toma, se estira hasta 1,3× y después se congela el último cuadro.
- El guion pide 18–24 tomas de 1,5–3 s, con algo nuevo cada ~2 s, alternando reacciones y tomas habladas.

## Movimiento de cámara (en edición)

Cada toma recibe un zoom con `zoompan` sobre la imagen ampliada 1,5× (menos temblor):

| Tipo | Expresión | Cuándo |
|---|---|---|
| `empuje` | 1 → 1,07 lento | rotación normal |
| `alejar` | 1,08 → 1,01 | rotación normal |
| `fijo` | 1,02 | rotación normal |
| `golpe` | 1,0 tres cuadros y salto a 1,16 que baja a 1,06 en 5 cuadros | intensidad ≥ 4 |

La rotación empieza en un desfase al azar en cada edición (así "Reeditar" da otro resultado).

- **Sacudida** en intensidad ≥ 4: recorte que oscila con seno/coseno y se amortigua en ~0,4 s (amplitud 6–7 px).
- **Destello blanco** de 0,1 s al entrar en tomas de intensidad ≥ 4, y en el 30 % de las de intensidad 3.
- Ajuste de color suave: contraste 1,06, saturación 1,12.

## Sonido

- Efectos **generados con ffmpeg** (sin derechos de autor): `whoosh` (ruido rosa filtrado con fundidos), `golpe` (seno de 48 Hz con caída + clic grave), `subida` (ruido blanco agudo creciente).
- `whoosh` en el corte de entrada de tomas de intensidad ≥ 3 (y en la mitad de las demás); `golpe` en intensidad ≥ 4; `subida` bajo el gancho.
- **Música** opcional (`~/Studio/musica`) al 22 % con **sidechain**: baja sola cuando hay voces.
- **Normalización** final a −14 LUFS (`loudnorm`), el nivel típico de redes.

## Estructura del capítulo

1. **Gancho** (1,8 s): el comienzo de la toma más intensa de la segunda mitad, con la subida de sonido y un destello blanco al final.
2. **Título** arriba durante 1,8 s: nombre de la serie y "PARTE N".
3. Las tomas, una tras otra.
4. **Cierre** (1,4 s): último cuadro congelado, oscurecido y con zoom lento, golpe de sonido y "CONTINUARÁ..." (o "FIN" en el último capítulo).

## Subtítulos (ASS, quemados en el video)

- 1–2 palabras por vez, cortando también en puntuación; máximo ~12 caracteres por grupo (si no, se reduce la escala).
- Fuente DejaVu Sans Bold, 10 % del ancho, borde negro grueso, al 66 % de la altura.
- Cada grupo "salta": escala 70 % → 108 % → 100 % en 140 ms.
- **Amarillo e inclinado** (±2–3°) en tomas de intensidad ≥ 4 o si el grupo tiene "!".
- El tiempo de cada grupo se reparte proporcional a su largo dentro de la duración de la frase (no hay alineación palabra por palabra con el audio; mejora posible: usar los tiempos que da el TTS o un alineador).
- **Barra de progreso** roja de 7 px abajo que se va llenando (retención).

## Ideas no implementadas

- Sincronía de labios (modelo de lip-sync o video con audio nativo).
- Alineación exacta de subtítulos con el audio.
- Cortes en el pico de la forma de onda / al ritmo de la música.
- Variantes del gancho (texto "¿Cómo llegamos acá?", rebobinado).
- Prueba A/B de ganchos usando las estadísticas de las redes.
