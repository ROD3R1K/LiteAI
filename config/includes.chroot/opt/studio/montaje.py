"""Montaje dinámico estilo TikTok con ffmpeg.

- Cortes pegados al diálogo: cada toma dura lo que dura su frase (nunca se corta una frase a la mitad).
- Zoom distinto en cada toma (empuje lento, golpe de zoom o alejamiento), sacudida y destello en los
  momentos intensos, golpes de sonido y "whoosh" en los cortes.
- Gancho inicial: abre con un adelanto del momento más intenso del capítulo.
- Subtítulos por frase (como una serie doblada), cartel del lugar, en amarillo en los picos, y barra de progreso.
- Cierre con "CONTINUARÁ..." (o "FIN"), música que baja sola cuando hablan y volumen normalizado.
"""
import glob, os, random, shutil, subprocess

FUENTE = "DejaVu Sans"
LEAD, GAP, COLA = 0.25, 0.25, 0.5          # segundos: antes de la 1.ª frase, entre frases, después
TEASER = 1.8


def ff(*args):
    # -nostdin y stdin=/dev/null: si no, ffmpeg lee la terminal de la notebook y puede quedar girando para siempre
    try:
        r = subprocess.run(["ffmpeg", "-y", "-nostdin", "-loglevel", "error", *args], capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=1800)
    except subprocess.TimeoutExpired:
        raise RuntimeError("ffmpeg tardó más de 30 minutos y se cortó")
    if r.returncode:
        raise RuntimeError("ffmpeg: " + r.stderr[-1500:])


def duracion(ruta):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", ruta],
                       stdin=subprocess.DEVNULL,
                       capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def duracion_toma(voces, intensidad=3):
    """Duración de una toma según su diálogo. Mínimo ~3,5 s para que la acción se llegue a ver; máximo 7 s
    (el video dura 5 s; hasta 6,5 s se estira apenas y el resto se sostiene en el último cuadro)."""
    if not voces:
        return round(2.8 + 0.2 * intensidad, 2)           # tomas de reacción: 3–3,8 s
    habla = sum(d for _, d in voces) + GAP * (len(voces) - 1)
    return round(min(7.0, max(3.5, LEAD + habla + COLA)), 2)


def cuadros_a_video(carpeta, salida, fps):
    compacto = os.path.join(carpeta, "toma.mp4")
    if not os.path.exists(os.path.join(carpeta, "00001.png")) and os.path.exists(compacto):
        shutil.copyfile(compacto, salida)   # toma ya compactada: los cuadros se guardaron como video
        return
    ff("-framerate", str(fps), "-i", os.path.join(carpeta, "%05d.png"),
       "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", salida)


def compactar(carpeta, fps):
    """Guarda los cuadros PNG de una toma como un video casi sin pérdida y borra los PNG (~1,5 GB → ~120 MB por
    capítulo). La toma se puede seguir reeditando; solo el crítico necesita los PNG, y él ya la revisó."""
    pngs = sorted(glob.glob(os.path.join(carpeta, "*.png")))
    compacto = os.path.join(carpeta, "toma.mp4")
    if not pngs or os.path.exists(compacto):
        return 0
    antes = sum(os.path.getsize(p) for p in pngs)
    ff("-framerate", str(fps), "-i", os.path.join(carpeta, "%05d.png"),
       "-c:v", "libx264", "-preset", "veryfast", "-crf", "12", "-pix_fmt", "yuv420p", compacto + ".tmp.mp4")
    if os.path.getsize(compacto + ".tmp.mp4") < 1000:
        os.remove(compacto + ".tmp.mp4")
        return 0
    os.replace(compacto + ".tmp.mp4", compacto)
    for f in pngs + glob.glob(os.path.join(carpeta, "*_rev.jpg")):
        os.remove(f)
    return antes - os.path.getsize(compacto)


def ajustar_voz(entrada, salida, tono):
    if abs(tono - 1.0) < 0.01:
        ff("-i", entrada, "-ar", "48000", "-ac", "2", salida)
    else:
        ff("-i", entrada, "-af", f"asetrate={int(24000 * tono)},aresample=48000,atempo={1 / tono:.4f}",
           "-ac", "2", salida)


# ---------- efectos de sonido (generados, sin derechos de autor) ----------
def efectos(carpeta):
    os.makedirs(carpeta, exist_ok=True)
    rutas = {k: os.path.join(carpeta, k + ".wav") for k in ("whoosh", "golpe", "subida")}
    if not os.path.exists(rutas["whoosh"]):
        ff("-f", "lavfi", "-i", "anoisesrc=d=0.4:c=pink:a=0.6:r=48000",
           "-af", "highpass=f=400,lowpass=f=5000,afade=t=in:d=0.25:curve=exp,afade=t=out:st=0.25:d=0.15,volume=0.5",
           "-ac", "2", rutas["whoosh"])
    if not os.path.exists(rutas["golpe"]):
        ff("-f", "lavfi", "-i", "sine=f=48:d=0.7:r=48000", "-f", "lavfi", "-i", "anoisesrc=d=0.06:c=brown:a=0.8:r=48000",
           "-filter_complex", "[0]volume=1.6,afade=t=out:st=0.05:d=0.65:curve=exp[a];[1]lowpass=f=900[b];"
                              "[a][b]amix=inputs=2:normalize=0,volume=0.8", "-ac", "2", rutas["golpe"])
    if not os.path.exists(rutas["subida"]):
        ff("-f", "lavfi", "-i", "anoisesrc=d=1.2:c=white:a=0.3:r=48000",
           "-af", "highpass=f=1500,afade=t=in:d=1.1:curve=qsin,afade=t=out:st=1.1:d=0.1,volume=0.35",
           "-ac", "2", rutas["subida"])
    return rutas


# ---------- subtítulos ----------
def _t(seg):
    h, r = divmod(max(seg, 0), 3600)
    m, s = divmod(r, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _esc(t):
    return t.replace("{", "(").replace("}", ")").replace("\\", "")


def _frases(texto, maximo=52):
    """Corta el diálogo en subtítulos de 1 o 2 renglones: corta en fin de oración, o en coma si ya es larga."""
    grupos, actual = [], []
    for p in texto.split():
        if actual and len(" ".join(actual + [p])) > maximo:
            grupos.append(" ".join(actual)); actual = []
        actual.append(p)
        largo = len(" ".join(actual))
        if (p[-1] in ".!?…" and largo > 14) or (p[-1] in ",;:" and largo > 30):
            grupos.append(" ".join(actual)); actual = []
    if actual:
        grupos.append(" ".join(actual))
    if len(grupos) > 1 and len(grupos[-1]) < 14 and len(grupos[-2]) + len(grupos[-1]) < 62:
        grupos[-2:] = [grupos[-2] + " " + grupos[-1]]      # sin restos sueltos de una palabra
    return grupos


def subtitulos(eventos, titulo, numero, inicio_titulo, total, final, ultimo, ancho, alto, ruta, cartel=""):
    """eventos: [(inicio, duracion, texto, intenso)]. Subtítulos por frase, abajo, como una serie doblada."""
    tam = int(ancho * 0.1)
    borde = max(4, tam // 10)
    lineas = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {ancho}", f"PlayResY: {alto}", "WrapStyle: 0", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding",
        f"Style: Pal,{FUENTE},{tam},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,1,0,0,0,100,100,1,0,1,{borde},3,5,20,20,20,1",
        f"Style: Tit,{FUENTE},{int(tam * 0.5)},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,1,0,0,0,100,100,0,0,1,"
        f"{max(3, borde - 2)},2,8,30,30,{int(alto * 0.06)},1",
        f"Style: Fin,{FUENTE},{int(tam * 0.9)},&H0000FFFF,&H00FFFFFF,&H00000000,&H64000000,1,0,0,0,100,100,2,0,1,{borde},4,5,20,20,20,1",
        f"Style: Frase,{FUENTE},{int(ancho * 0.055)},&H00FFFFFF,&H00FFFFFF,&H00000000,&H78000000,1,0,0,0,100,100,0,0,1,"
        f"{max(3, int(ancho * 0.006))},2,2,40,40,{int(alto * 0.24)},1",
        f"Style: Cartel,DejaVu Serif,{int(ancho * 0.085)},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,1,1,0,0,100,100,1,0,1,"
        f"{max(3, borde - 2)},3,5,30,30,0,1",
        f"Style: Barra,{FUENTE},10,&H000E09E5,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        f"Dialogue: 0,{_t(inicio_titulo)},{_t(inicio_titulo + 1.8)},Tit,,0,0,0,,{{\\fad(150,250)}}{_esc(titulo.upper())}"
        f"\\N{{\\fs{int(tam * 0.36)}}}PARTE {numero}",
        # barra de progreso: se dibuja completa y se va destapando
        f"Dialogue: 0,{_t(0)},{_t(total)},Barra,,0,0,0,,{{\\pos(0,{alto - 7})\\clip(0,0,0,{alto})"
        f"\\t(0,{int(total * 1000)},\\clip(0,0,{ancho},{alto}))\\p1}}m 0 0 l {ancho} 0 {ancho} 7 0 7{{\\p0}}",
        f"Dialogue: 2,{_t(total - final)},{_t(total)},Fin,,0,0,0,,{{\\fscx60\\fscy60\\t(0,180,\\fscx100\\fscy100)}}"
        f"{'FIN' if ultimo else 'CONTINUARÁ...'}",
    ]
    if cartel:   # cartel del lugar, como en las series: aparece después del título
        ini = inicio_titulo + 1.9
        lineas.append(f"Dialogue: 1,{_t(ini)},{_t(ini + 2.2)},Cartel,,0,0,0,,{{\\pos({ancho // 2},{int(alto * 0.4)})"
                      f"\\fad(250,350)}}{_esc(cartel)}")
    for inicio, dur, texto, intenso in eventos:
        grupos = _frases(texto)
        if not grupos:
            continue
        peso = sum(len(g) + 4 for g in grupos)
        t = inicio
        for g in grupos:
            d = dur * (len(g) + 4) / peso
            color = "\\c&H00FFFF&" if intenso else ""
            lineas.append(f"Dialogue: 1,{_t(t)},{_t(t + d)},Frase,,0,0,0,,{{\\fad(60,60){color}}}{_esc(g)}")
            t += d
    with open(ruta, "w", encoding="utf-8") as f:
        f.write("\n".join(lineas) + "\n")


# ---------- tomas ----------
def _zoom(tipo, n):
    """Expresión de zoom por cuadro (on = número de cuadro, n = total)."""
    return {
        "empuje": f"1+0.07*on/{n}",
        "alejar": f"1.08-0.07*on/{n}",
        "golpe": "if(lt(on,3),1.0,1.06+0.10*max(0,1-(on-3)/5))",
        "fijo": "1.02",
    }[tipo]


def segmento(video, voces, dur, ancho, alto, fps, salida, intensidad=3, zoom="empuje", sfx=None, corte=True):
    """Una toma terminada: duración exacta de su diálogo, zoom, sacudida/destello si es intensa,
    voces una tras otra y efectos de sonido."""
    dv = duracion(video)
    n = max(1, int(round(dur * fps)))
    factor = min(1.3, dur / dv) if dv and dur > dv else 1.0
    vf = (f"setpts={factor:.4f}*PTS,fps={fps},tpad=stop_mode=clone:stop_duration={dur:.2f},trim=duration={dur:.2f},"
          f"scale={int(ancho * 1.5)}:{int(alto * 1.5)}:force_original_aspect_ratio=increase:flags=lanczos,"
          f"crop={int(ancho * 1.5)}:{int(alto * 1.5)},"
          f"zoompan=z='{_zoom(zoom, n)}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={ancho}x{alto}:fps={fps}")
    if intensidad >= 4:     # sacudida que se apaga en medio segundo
        a = 6 + 3 * (intensidad - 4)
        vf += (f",crop={ancho - 2 * a - 4}:{alto - 2 * a - 4}:x='{a + 2}+{a}*sin(n*2.3)*exp(-n/9)'"
               f":y='{a + 2}+{a}*cos(n*3.1)*exp(-n/9)',scale={ancho}:{alto}")
    if intensidad >= 4 or (corte and intensidad >= 3 and random.random() < 0.3):
        vf += ",fade=t=in:st=0:d=0.1:color=white"
    vf += ",eq=contrast=1.06:saturation=1.12,setsar=1"

    entradas, filtros, pistas = ["-i", video], [], []
    t = LEAD
    for wav, d in voces:
        k = len(entradas) // 2
        entradas += ["-i", wav]
        filtros.append(f"[{k}:a]adelay={int(t * 1000)}:all=1[a{k}]")
        pistas.append(f"[a{k}]")
        t += d + GAP
    if sfx and corte and (intensidad >= 3 or random.random() < 0.5):
        k = len(entradas) // 2
        entradas += ["-i", sfx["whoosh"]]
        filtros.append(f"[{k}:a]volume=0.5[a{k}]"); pistas.append(f"[a{k}]")
    if sfx and intensidad >= 4:
        k = len(entradas) // 2
        entradas += ["-i", sfx["golpe"]]
        filtros.append(f"[{k}:a]adelay=30:all=1,volume=0.7[a{k}]"); pistas.append(f"[a{k}]")
    k = len(entradas) // 2
    entradas += ["-f", "lavfi", "-t", f"{dur:.2f}", "-i", "anullsrc=r=48000:cl=stereo"]
    pistas.append(f"[{k}:a]")
    af = (";".join(filtros) + ";" if filtros else "") + \
        f"{''.join(pistas)}amix=inputs={len(pistas)}:normalize=0:duration=longest,apad,atrim=duration={dur:.2f}[aout]"
    ff(*entradas, "-filter_complex", f"[0:v]{vf}[vout];{af}", "-map", "[vout]", "-map", "[aout]",
       "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", "-t", f"{dur:.2f}", salida)


def adelanto(segmento_intenso, sfx, salida, dur=TEASER):
    """Gancho: los primeros segundos del momento más intenso, con una subida de sonido."""
    ff("-i", segmento_intenso, "-i", sfx["subida"], "-filter_complex",
       f"[0:v]trim=duration={dur},setpts=PTS-STARTPTS,fade=t=out:st={dur - 0.08}:d=0.08:color=white[v];"
       f"[0:a]atrim=duration={dur},asetpts=PTS-STARTPTS[a0];[1:a]atrim=duration={dur}[a1];"
       f"[a0][a1]amix=inputs=2:normalize=0[a]",
       "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
       "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", salida)


def cierre(ultimo_segmento, sfx, salida, ancho, alto, dur=1.4):
    """Último cuadro congelado y oscurecido para el 'CONTINUARÁ...'."""
    cuadro = salida + ".png"
    ff("-sseof", "-0.1", "-i", ultimo_segmento, "-frames:v", "1", "-update", "1", cuadro)
    ff("-loop", "1", "-t", str(dur), "-i", cuadro, "-i", sfx["golpe"], "-filter_complex",
       f"[0:v]eq=brightness=-0.18:saturation=0.6,zoompan=z='1.04+0.04*on/{int(dur * 30)}':d=1:"
       f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':fps=24:s={ancho}x{alto},setsar=1[v];"
       f"[1:a]apad,atrim=duration={dur}[a]",
       "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
       "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", "-t", str(dur), salida)
    os.remove(cuadro)


def unir(segmentos, ass, musica_dir, salida, carpeta_tmp):
    lista = os.path.join(carpeta_tmp, "lista.txt")
    with open(lista, "w") as f:
        f.writelines(f"file '{os.path.abspath(s)}'\n" for s in segmentos)
    unido = os.path.join(carpeta_tmp, "unido.mp4")
    ff("-f", "concat", "-safe", "0", "-i", lista, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", unido)
    musicas = [m for e in ("mp3", "m4a", "ogg", "wav", "flac") for m in glob.glob(os.path.join(musica_dir, f"*.{e}"))]
    ass_f = ass.replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
    vf = f"subtitles='{ass_f}'"
    norma = "loudnorm=I=-14:TP=-1.5:LRA=11"
    comunes = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart"]
    if musicas:   # la música baja sola cuando hablan (sidechain)
        ff("-i", unido, "-stream_loop", "-1", "-i", random.choice(musicas), "-filter_complex",
           f"[0:v]{vf}[v];[0:a]asplit=2[voz][llave];[1:a]volume=0.22[m];"
           f"[m][llave]sidechaincompress=threshold=0.02:ratio=10:attack=15:release=300[md];"
           f"[voz][md]amix=inputs=2:duration=first:normalize=0,{norma}[a]",
           "-map", "[v]", "-map", "[a]", *comunes, "-shortest", salida)
    else:
        ff("-i", unido, "-vf", vf, "-af", norma, *comunes, salida)


def miniatura(video, salida, seg=1.0):
    ff("-ss", str(seg), "-i", video, "-frames:v", "1", "-vf", "scale=360:-2", salida)


def extraer_cuadros(carpeta_png, n=3):
    pngs = sorted(glob.glob(os.path.join(carpeta_png, "*.png")))
    if not pngs:
        return []
    idx = [0, len(pngs) // 2, len(pngs) - 1][:n]
    salida = []
    for i in idx:
        jpg = pngs[i][:-4] + "_rev.jpg"
        ff("-i", pngs[i], "-vf", "scale=384:-2", jpg)
        salida.append(jpg)
    return salida
