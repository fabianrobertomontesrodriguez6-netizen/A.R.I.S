"""Refinar lo que ARIS recibe y descartar la basura, antes de responder y antes de guardarlo en su biblioteca.

Pedido de Fabián (2 dic 2026). Sin LLM: son reglas y puntos, como el resto de ARIS. La IA externa (Groq) solo
REPASA, y solo antes de guardar: dice «sí» o «no» a si un texto responde a la pregunta; no escribe nada que se guarde.

Qué se tira:
- **Artículos de otro tema**: el título nombra mucho más de lo que preguntaste (preguntas «por qué el cielo es
  azul» y sale «Día Internacional del Aire Limpio por un cielo azul»). Basta con que lo que preguntaste cubra
  al menos la mitad del título.
- **Frases que no dicen nada**: preguntas retóricas («¿cómo y por qué elegir uno u otro?»), frases que remiten a
  otra parte («como veremos más adelante…») o que solo anuncian («en este capítulo veremos…»).
- **Otro lenguaje**: si preguntas por Python, las frases de PHP, Java… bajan de puntos.
- **Respuestas que no encajan con la pregunta**: a «por qué» le sirve una causa («porque», «debido a», «se
  debe a»); a «qué diferencia hay» le sirve un contraste («a diferencia de», «mientras que», «en cambio»).

Lo que se descarta se apunta en datos/usuario/descartes-informacion.md (para que Fabián lo vea y ARIS no lo olvide).
"""
import json
import logging
import os
import re
import threading
import time

from . import config
from .texto import clave

log = logging.getLogger("aris")
DIARIO = os.path.join(config.DATOS, "descartes-informacion.md")
_cerrojo = threading.Lock()

_VACIAS = {"que", "quien", "quienes", "cual", "cuales", "como", "donde", "cuando", "por", "porque", "para", "con",
           "sin", "sobre", "una", "uno", "unos", "unas", "los", "las", "del", "el", "la", "lo", "de", "en", "es", "son",
           "fue", "era", "se", "un", "y", "o", "a", "al", "mi", "tu", "su", "hay", "entre", "diferencia", "diferencias",
           "explicame", "dime", "cuentame", "significa", "sirve", "funciona", "hace", "hacer", "puedo", "the", "of"}

LENGUAJES = {"python": r"python", "php": r"php", "java": r"java(?!script)", "javascript": r"javascript|js|node\.?js",
             "c#": r"c#|csharp", "c++": r"c\+\+", "ruby": r"ruby", "perl": r"perl", "rust": r"rust",
             "kotlin": r"kotlin", "swift": r"swift", "visual basic": r"visual basic|vb\.net"}

# Frases que no responden nada por sí solas.
_RELLENO = re.compile(
    r"^(?:en (?:este|el siguiente|el proximo) (?:capitulo|apartado|seccion|tema)|a continuacion (?:veremos|vamos)"
    r"|como (?:veremos|vimos|ya (?:hemos )?visto|se (?:vera|vio|ha visto))|veamos|vamos a ver|ahora (?:veremos|vamos)"
    r"|antes de (?:empezar|continuar|seguir)|en resumen,? en este)\b")
_REMITE = re.compile(r"\b(?:mas adelante|en el capitulo \d+|en la seccion \d|vease|ver (?:la )?(?:figura|tabla|seccion)"
                     r"|ejercicio \d|figura \d|tabla \d)\b")

TIPOS = {
    "por_que": re.compile(r"^(?:y )?(?:por ?que|a que se debe|cual es (?:la causa|el motivo|la razon))\b"),
    "diferencia": re.compile(r"\b(?:diferencias?|distinto|distingue|se diferencia|comparar?|versus|vs)\b"),
    "como": re.compile(r"^(?:y )?como (?:se |puedo |hago |hacer |funciona|recorr|cre|us)"),
    "que_es": re.compile(r"^(?:y )?(?:que (?:es|son|significa)|quien (?:es|fue|era)|definicion)\b"),
}
ENCAJA = {
    "por_que": re.compile(r"\b(?:porque|debido a|se debe|a causa de|ya que|puesto que|por eso|por ello|por lo que"
                          r"|causa|provoca|produce|hace que|gracias a|dispers\w*|origen|razon)\b"),
    "diferencia": re.compile(r"\b(?:a diferencia|mientras que|en cambio|en lugar de|sin embargo|por el contrario"
                             r"|diferencia|distint\w*|no (?:se )?pued\w+|pero|inmutable|mutable|ambos|ambas"
                             r"|mas rapid\w*|mas lent\w*)\b"),
    "como": re.compile(r"\b(?:se usa|usa|utiliza|escribe|llama|recorre|para \w+|con el metodo|con la funcion"
                       r"|paso|primero|luego|despues|ejemplo|sintaxis|for |in )\b"),
    "que_es": re.compile(r"\b(?:es (?:un|una|el|la)|son (?:unos|unas|los|las)?|se (?:llama|denomina|define|conoce)"
                         r"|consiste|significa|se refiere|fue (?:un|una))\b"),
}


def palabras(texto):
    return [w for w in clave(texto).split() if len(w) >= 3 and w not in _VACIAS]


def _misma(a, b):
    """Misma palabra, aunque cambie el plural o el género («tuplas» y «tupla», «negros» y «negro»)."""
    if a == b:
        return True
    n = min(len(a), len(b))
    return n >= 4 and a[:n - 1] == b[:n - 1] and abs(len(a) - len(b)) <= 2


def tipo_pregunta(pregunta):
    k = clave(pregunta)
    for tipo, patron in TIPOS.items():
        if patron.search(k):
            return tipo
    return None


def lenguaje_pedido(texto):
    t = " " + (texto or "").lower() + " "
    for nombre, patron in LENGUAJES.items():
        if re.search(rf"(?<![\w#+])(?:{patron})(?![\w#+])", t):
            return nombre
    return None


# --- documentos de internet ------------------------------------------------------------------------------

def titulo_pertinente(pregunta, titulo):
    """¿El artículo trata de lo que preguntaste? Lo que preguntaste tiene que cubrir al menos la mitad del título
    (sin lo que va entre paréntesis) y el título tiene que nombrar alguna palabra tuya."""
    t = palabras(re.sub(r"\([^)]*\)", " ", titulo))
    p = palabras(pregunta)
    if not t or not p:
        return True
    cubre = sum(1 for w in t if any(_misma(w, x) for x in p))
    return cubre >= 1 and cubre / len(t) >= 0.5


def frase_basura(frase):
    """Motivo por el que la frase no sirve como respuesta, o None."""
    f = frase.strip()
    k = clave(f)
    if not k:
        return "vacía"
    if re.match(r"^(?:fuente|licencia|consultado por aris)\b", k):
        return "es la ficha de la fuente, no el contenido"
    if f.endswith("?") or (f.startswith("¿") and f.rstrip(".").endswith("?")):
        return "es una pregunta, no una respuesta"
    if _RELLENO.search(k):
        return "solo anuncia lo que viene"
    if _REMITE.search(k):
        return "remite a otra parte del libro"
    return None


def puntos(frase, pregunta):
    """Ajuste de puntos de una frase como respuesta a la pregunta (negativo = peor, muy negativo = basura)."""
    if frase_basura(frase):
        return -20.0
    k = clave(frase)
    ajuste = 0.0
    pedido = lenguaje_pedido(pregunta)
    if pedido:
        otro = lenguaje_pedido(frase)
        if otro and otro != pedido:
            ajuste -= 8.0                      # preguntaste por Python y esto habla de PHP
    tipo = tipo_pregunta(pregunta)
    if tipo and ENCAJA[tipo].search(" " + k + " "):
        ajuste += 2.5
    return ajuste


def mejores_frases(parrafos, pregunta, maximo=70, cuantas=3):
    """El resumen de un documento: las frases que mejor responden a la pregunta, sin basura y en su orden.
    Devuelve (texto, encaja): `encaja` es False si es un «por qué» o «diferencia» y ninguna frase da una causa o un
    contraste sobre el tema (entonces el documento no responde lo que preguntaste)."""
    from .biblioteca import _FIN_FRASE
    pedidas = palabras(pregunta)
    tipo = tipo_pregunta(pregunta)
    todas = []
    for p in parrafos:
        for f in _FIN_FRASE.split(p):
            f = f.strip()
            if len(f.split()) >= 4:
                todas.append(f)
    if not todas:
        return "", False
    puntuadas = []
    for i, f in enumerate(todas):
        p = puntos(f, pregunta)
        if p <= -20:
            continue
        tema = sum(1 for w in pedidas if any(_misma(w, x) for x in palabras(f)))
        puntuadas.append((p + 2 * tema - i * 0.15, i, f, tema))
    if not puntuadas:
        return "", False
    encaja = True
    if tipo in ("por_que", "diferencia"):
        utiles = [x for x in puntuadas if x[3] and ENCAJA[tipo].search(" " + clave(x[2]) + " ")]
        encaja = bool(utiles)
        elegidas = sorted(utiles or puntuadas, key=lambda x: -x[0])
    else:
        elegidas = sorted(puntuadas, key=lambda x: x[1])          # una definición: las primeras frases, en orden
    salida, n = [], 0
    for _, i, f, _ in elegidas:
        if n > maximo or len(salida) >= cuantas:
            break
        salida.append((i, f))
        n += len(f.split())
    return " ".join(f for _, f in sorted(salida)), encaja


def documento_util(pregunta, d):
    """(sirve, motivo). Lo de enciclopedias se mira por el título; la documentación de código ya se elige por
    sus nombres. Para «por qué» y «diferencia», además, tiene que contener una causa o un contraste."""
    if d.get("desambiguacion"):
        return True, ""
    if d.get("fuente", "").startswith(("Wikipedia", "DuckDuckGo")) or "vía DuckDuckGo" in d.get("fuente", ""):
        if not titulo_pertinente(pregunta, d["titulo"]):
            return False, f"«{d['titulo']}» habla de otra cosa"
    _, encaja = mejores_frases(d.get("parrafos") or [d.get("texto", "")], pregunta)
    if not encaja:
        texto = [p for p in re.split(r"\n\s*\n", d.get("texto", "")) if p.strip()]
        _, encaja = mejores_frases(texto, pregunta)
        if not encaja:
            return False, f"«{d['titulo']}» no explica {('por qué' if tipo_pregunta(pregunta) == 'por_que' else 'la diferencia')}"
    return True, ""


# --- el repaso de la IA (solo dice sí o no) ------------------------------------------------------------------

REPASO = ("Eres un revisor. Te doy una pregunta y un texto. Responde SOLO con JSON: "
          '{"responde": true|false, "motivo": "<10 palabras como mucho>"}. "responde" es true solo si el texto '
          "contesta de verdad a la pregunta y no tiene errores evidentes.")


def repasar_con_ia(pregunta, texto, abrir=None):
    """True/False según la IA, o None si no hay IA o no respondió (entonces decide ARIS sola)."""
    from . import ia
    if not ia.configurada():
        return None, ""
    try:
        r = ia.preguntar([{"role": "system", "content": REPASO},
                          {"role": "user", "content": f"Pregunta: {pregunta}\n\nTexto:\n{texto[:1500]}"}],
                         temperatura=0, maximo=120, json_pedido=True, abrir=abrir)
        d = json.loads(re.search(r"\{.*\}", r, re.S).group(0))
        return bool(d.get("responde")), str(d.get("motivo", ""))[:120]
    except Exception as e:                  # sin IA, sin cupo, respuesta rota: no bloquea nada
        log.info("refinar: la IA no pudo repasar (%s)", str(e)[:120])
        return None, ""


# --- el diario -----------------------------------------------------------------------------------------------

def anotar(pregunta, que, motivo):
    log.info("refinar: descarto %s (%s) para «%s»", que, motivo, pregunta)
    try:
        with _cerrojo:
            nuevo = not os.path.exists(DIARIO)
            os.makedirs(os.path.dirname(DIARIO), exist_ok=True)
            with open(DIARIO, "a", encoding="utf-8") as f:
                if nuevo:
                    f.write("# Lo que ARIS descartó de lo que recibe\n\nInformación que no se guardó ni se usó, y por qué.\n\n")
                f.write(f"- {time.strftime('%Y-%m-%d %H:%M')} — «{pregunta}»: {que} — {motivo}\n")
    except OSError:
        log.exception("no pude escribir el diario de descartes")
