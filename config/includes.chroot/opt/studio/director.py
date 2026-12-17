"""El director: inventa series mezclando conceptos, escribe capítulos y revisa tomas."""
import json, random

SISTEMA = (
    "Eres el director creativo de un estudio de microseries verticales para TikTok, YouTube Shorts y Reels. "
    "Escribes en español latinoamericano neutro, con diálogos naturales y con personalidad (como actores de doblaje), "
    "mucho conflicto, giros y ganchos. Cada personaje habla distinto según su carácter. "
    "El estilo visual es siempre animación 3D de película (estilo de largometraje animado), con personajes muy expresivos. "
    "Las descripciones visuales para los modelos de imagen y video van SIEMPRE en inglés, concretas y visuales. "
    "Evitas violencia gráfica, contenido sexual, marcas registradas y personajes con derechos de autor. "
    "Respondes solo con el JSON pedido."
)

_txt = {"type": "string"}
_int = {"type": "integer"}

ESQ_IDEAS = {"type": "object", "required": ["ideas"], "properties": {"ideas": {
    "type": "array", "minItems": 3, "maxItems": 6, "items": {
        "type": "object", "required": ["titulo", "premisa", "gancho", "puntaje_gancho"],
        "properties": {"titulo": _txt, "premisa": _txt, "gancho": _txt, "puntaje_gancho": _int}}}}}

ESQ_SERIE = {"type": "object",
             "required": ["titulo", "sinopsis", "genero", "personajes", "capitulos", "prompt_portada"],
             "properties": {
                 "titulo": _txt, "sinopsis": _txt, "genero": _txt, "prompt_portada": _txt,
                 "personajes": {"type": "array", "minItems": 2, "maxItems": 4, "items": {
                     "type": "object",
                     "required": ["id", "nombre", "descripcion_visual", "personalidad", "voz_genero", "voz_edad",
                                  "voz_estilo"],
                     "properties": {"id": _txt, "nombre": _txt, "descripcion_visual": _txt, "personalidad": _txt,
                                    "voz_estilo": {"type": "string", "enum": [
                                        "normal", "grave", "ronca", "aguda", "chillona", "suave", "rapida", "lenta"]},
                                    "voz_genero": {"type": "string", "enum": ["masculina", "femenina"]},
                                    "voz_edad": {"type": "string", "enum": ["nino", "joven", "adulto", "mayor"]}}}},
                 "capitulos": {"type": "array", "minItems": 3, "maxItems": 8, "items": {
                     "type": "object", "required": ["numero", "idea"],
                     "properties": {"numero": _int, "idea": _txt}}}}}

EMOCIONES = ["neutral", "alegre", "enojado", "gritando", "triste", "miedo", "susurro", "burlon", "sorprendido",
             "orgulloso", "nervioso"]

ESQ_CAPITULO = {"type": "object", "required": ["titulo", "descripcion", "cartel_lugar", "tomas", "resumen"], "properties": {
    "titulo": _txt, "descripcion": _txt, "resumen": _txt, "cartel_lugar": _txt,
    "tomas": {"type": "array", "minItems": 7, "maxItems": 12, "items": {
        "type": "object", "required": ["personajes", "lugar", "plano", "imagen", "movimiento", "dialogo", "intensidad"],
        "properties": {
            "personajes": {"type": "array", "items": _txt, "maxItems": 3},
            "lugar": _txt, "plano": {"type": "string", "enum": ["primer plano", "plano medio", "plano general"]},
            "imagen": _txt, "movimiento": _txt, "intensidad": {"type": "integer", "minimum": 1, "maximum": 5},
            "dialogo": {"type": "array", "maxItems": 2, "items": {
                "type": "object", "required": ["personaje", "texto", "emocion"],
                "properties": {"personaje": _txt, "texto": _txt,
                               "emocion": {"type": "string", "enum": EMOCIONES}}}}}}}}}


def limpiar_texto(t, nombres=()):
    """Quita indicaciones de actuación que el modelo a veces mete en el diálogo: (susurro), [grita], *ríe*, 'Ana:'."""
    import re
    t = re.sub(r"\([^)]*\)|\[[^\]]*\]|\*[^*]*\*", " ", t)
    for n in nombres:
        if n and t.strip().lower().startswith(n.lower() + ":"):
            t = t.strip()[len(n) + 1:]
    return re.sub(r"\s+", " ", t).strip(" -—")

ESQ_CRITICA = {"type": "object", "required": ["nota", "problemas"], "properties": {
    "nota": _int, "problemas": _txt}}


# Qué parte de la serie castiga cada motivo de "no me gusta" (sin motivo: castiga todo, como antes).
MOTIVOS = {
    "historia": ["genero", "ambiente", "giro"],
    "personajes": ["personajes"],
    "estilo": ["estilo_id", "estilo"],
    "voces": [],    # no toca el sorteo: lo usa voces.asignar
    "ritmo": [],    # no toca el sorteo: se le avisa al director
}
NOMBRE_MOTIVO = {"historia": "la historia", "personajes": "los personajes", "estilo": "el estilo visual",
                 "voces": "las voces", "ritmo": "el ritmo"}


def afecta(v, categoria):
    """¿Esta valoración cambia el peso de esta categoría de ingrediente?"""
    if v["valor"] > 0 or not v.get("motivos"):
        return True
    return any(categoria in MOTIVOS.get(m, []) for m in v["motivos"])


def elegir_ingredientes(ingredientes, valoraciones):
    """Sortea un ingrediente por categoría. Lo de series con 'me gusta' pesa más; con 'no me gusta', menos
    (solo en las partes que fallaron, si se dijo el motivo)."""
    pesos = {}
    for v in valoraciones:
        for cat, ing in v.get("ingredientes", {}).items():
            if afecta(v, cat):
                pesos[ing] = pesos.get(ing, 1.0) * (1.8 if v["valor"] > 0 else 0.5)
    elegidos = {}
    for cat, opciones in ingredientes.items():
        elegidos[cat] = random.choices(opciones, weights=[pesos.get(o, 1.0) for o in opciones])[0]
    return elegidos


def nueva_serie(llm, cfg, memoria, log, estilo="", conceptos=None):
    ing = elegir_ingredientes(cfg["ingredientes"], memoria.get("valoraciones", []))
    if estilo:
        ing["estilo visual"] = estilo
    previas = [s["titulo"] for s in memoria.get("series", [])][-40:]
    gustaron = [v["titulo"] for v in memoria.get("valoraciones", []) if v["valor"] > 0][-10:]
    no = [v["titulo"] + (f" (no gustó: {', '.join(NOMBRE_MOTIVO.get(m, m) for m in v['motivos'])})"
                         if v.get("motivos") else "")
          for v in memoria.get("valoraciones", []) if v["valor"] < 0][-10:]
    log(f"Mezclando conceptos: {ing}")
    ideas = llm.json(SISTEMA, (
        f"Inventa 5 ideas de microserie distintas combinando de forma original estos ingredientes: {ing}. "
        "Cada idea debe enganchar en los primeros 3 segundos y poder contarse en capítulos de 1 minuto. "
        f"Series ya hechas (no repitas): {previas}. Al público le gustaron: {gustaron}. No le gustaron: {no}. "
        "puntaje_gancho va de 1 a 10 y sé exigente."), ESQ_IDEAS, temperatura=1.1)["ideas"]
    mejor = max(ideas, key=lambda i: (i.get("puntaje_gancho", 0), random.random()))
    log(f"Idea elegida: {mejor['titulo']} — {mejor['premisa']}")
    esquema = json.loads(json.dumps(ESQ_SERIE))
    extra = ""
    if conceptos:
        esquema["properties"]["loras_concepto"] = {"type": "array", "maxItems": 2,
                                                   "items": {"type": "string", "enum": list(conceptos)}}
        extra = (f" Puedes sumar hasta 2 elementos visuales especiales SOLO si encajan con la historia "
                 f"(si no, deja 'loras_concepto' vacío): {conceptos}.")
    serie = llm.json(SISTEMA, (
        f"Desarrolla esta idea como serie de {cfg['capitulos_por_serie']} capítulos de un minuto: {mejor}. "
        "Personajes: entre 2 y 4, con personalidades MUY distintas entre sí (uno arrogante, otro nervioso, otro "
        "calmado, etc.). 'id' en minúsculas sin espacios. 'descripcion_visual' en inglés: especie u objeto, "
        "colores, ropa y accesorios exactos, para dibujarlos siempre iguales. 'voz_estilo' según el personaje "
        "(un villano grande: grave o ronca; uno pequeño o nervioso: aguda o chillona); que no se repita entre ellos. "
        "Cada capítulo avanza la historia y termina en suspenso; el último cierra la historia. "
        "prompt_portada en inglés: póster vertical de la serie con los personajes, sin texto." + extra), esquema)
    serie["ingredientes"] = ing
    serie["capitulos"] = serie["capitulos"][:cfg["capitulos_por_serie"]]
    ids = set()
    for p in serie["personajes"]:
        p["id"] = "".join(c for c in p["id"].lower() if c.isalnum()) or f"p{len(ids)}"
        while p["id"] in ids:
            p["id"] += "x"
        ids.add(p["id"])
    return serie


def escribir_capitulo(llm, cfg, serie, numero, resumenes, efectos=None):
    plan = next((c["idea"] for c in serie["capitulos"] if c["numero"] == numero), "continúa la historia")
    personajes = [{k: p[k] for k in ("id", "nombre", "personalidad")} for p in serie["personajes"]]
    ultimo = numero == len(serie["capitulos"])
    esquema = json.loads(json.dumps(ESQ_CAPITULO))
    extra = ""
    if efectos:
        esquema["properties"]["tomas"]["items"]["properties"]["efecto"] = {
            "type": "string", "enum": ["ninguno"] + list(efectos)}
        extra = (" Efectos especiales de video disponibles para 'efecto' (úsalos solo en 1 o 2 tomas donde la "
                 f"historia lo justifique, el resto 'ninguno'): {efectos}.")
    cap = llm.json(SISTEMA, (
        f"Serie: {serie['titulo']}. Sinopsis: {serie['sinopsis']}. Personajes: {personajes}. "
        f"Capítulos anteriores: {resumenes or 'ninguno, este es el primero'}. "
        f"Escribe el capítulo {numero} de {len(serie['capitulos'])} (plan: {plan}). "
        f"{'Es el último: cierra la historia.' if ultimo else 'Termina con un gancho para el siguiente.'} "
        f"Duración total unos {cfg['duracion_capitulo_seg']} segundos, contado como una escena de película: "
        "entre 8 y 11 tomas de 4 a 7 segundos cada una. "
        "La historia se cuenta con el DIÁLOGO: frases completas y naturales, con personalidad, que dejen claro quién "
        "es cada uno, qué quiere y qué está en juego. La PRIMERA frase ya plantea el conflicto (por ejemplo una queja, "
        "una amenaza o una pregunta urgente), sin presentaciones aburridas. "
        "Casi todas las tomas tienen diálogo: 1 o 2 frases de 6 a 16 palabras, en total unas 15 palabras por toma "
        "como máximo. Solo 1 o 2 tomas pueden ser de reacción sin diálogo. "
        "En 'texto' va SOLO lo que se dice en voz alta: nada de indicaciones entre paréntesis, corchetes ni nombres; "
        "la forma de decirlo va en 'emocion' (enojado, gritando, susurro, burlon, miedo, etc.). "
        "Usa signos ¡! y ¿? y puntos suspensivos para que la voz actúe. "
        "'cartel_lugar': nombre corto del lugar donde pasa (2 a 4 palabras en español, ej. 'Salón del Líder'). "
        "'intensidad' de 1 (calma) a 5 (grito, golpe, revelación), con un pico fuerte cerca del final. "
        "En cada toma: 'personajes' con ids (máx. 3), 'lugar' en inglés, 'imagen' en inglés describiendo la escena "
        "(poses, expresiones, ambiente, luz), 'movimiento' en inglés con UNA acción física clara y visible que pase "
        "durante la toma (golpear la mesa, señalar, empujar, caerse, girarse, levantar algo; si habla: 'talking "
        "expressively with clear mouth movement') y como mucho un movimiento de cámara simple." + extra), esquema)
    validos = {p["id"] for p in serie["personajes"]}
    nombres = [p["nombre"] for p in serie["personajes"]] + [p["id"] for p in serie["personajes"]]
    tomas = []
    for t in cap["tomas"][:12]:
        t["personajes"] = [p for p in t.get("personajes", []) if p in validos][:3]
        t["intensidad"] = max(1, min(5, int(t.get("intensidad", 3) or 3)))
        if t.get("efecto") not in (efectos or {}):
            t["efecto"] = "ninguno"
        for d in t.get("dialogo", []):
            d["texto"] = limpiar_texto(d.get("texto", ""), nombres)
            if d.get("emocion") not in EMOCIONES:
                d["emocion"] = "neutral"
        t["dialogo"] = [d for d in t.get("dialogo", []) if d.get("personaje") in validos and d["texto"]][:2]
        tomas.append(t)
    cap["tomas"] = tomas
    cap["cartel_lugar"] = limpiar_texto(cap.get("cartel_lugar", ""))[:40]
    return cap


ESQ_SIMPLIFICAR = {"type": "object", "required": ["movimiento"], "properties": {"movimiento": _txt}}


def simplificar(llm, toma, problemas):
    """Reescribe el movimiento de una toma que salió mal, más simple, para el siguiente intento."""
    return llm.json(
        "Eres un director de animación que conoce los límites de los modelos de video por IA. Respondes solo JSON.",
        (f"Una toma de video generada por IA no salió bien. La imagen inicial es: {toma['imagen']}. "
         f"El movimiento pedido era: {toma['movimiento']}. El supervisor de calidad dijo: {problemas}. "
         "El modelo de video (Wan 2.2 5B) anima bien acciones físicas simples y claras, pero falla con efectos "
         "sutiles, transformaciones conceptuales y movimientos de cámara complejos o combinados. "
         "Reescribe 'movimiento' en inglés, en una o dos frases cortas, para que se vea claramente en pantalla y "
         "conserve la intención de la historia: usa una sola acción física visible (gestos, giros, brillos, "
         "temblores, partículas, expresión de la cara) y, si hace falta cámara, solo una: static, slow push-in o "
         "slow pan. No cambies personajes ni lugar."),
        ESQ_SIMPLIFICAR, temperatura=0.4)["movimiento"]


def criticar(llm, toma, cuadros):
    return llm.json(
        "Eres un supervisor de calidad de animación 3D. Respondes solo JSON.",
        ("Estas imágenes son el inicio, el medio y el final de una toma de video generada por IA. "
         f"Debía mostrar: {toma['imagen']} / {toma['movimiento']}. "
         "Pon una nota de 1 a 10: baja mucho si hay cuerpos deformes, caras derretidas, miembros de más, "
         "objetos que aparecen o desaparecen, o si no se parece a lo pedido. "
         "En 'problemas' describe brevemente los defectos."),
        ESQ_CRITICA, imagenes=cuadros, temperatura=0.2)
