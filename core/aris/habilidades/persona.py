"""Quién eres y cómo quieres que te trate: «me llamo Fabián», «llámame Señor», «¿cómo me llamo?».

Se guarda en los ajustes de la memoria (`usuario_nombre`, `usuario_trato`) y ARIS lo usa al saludar,
al despedirse y al dar las gracias; no en cada frase, para no sonar empalagosa."""
import random
import re

from ..texto import plano
from . import ErrorHabilidad, habilidad

# Cómo escribes tú lo que en voz suena distinto: sin «ñ» en el teclado, abreviaturas…
_FORMAS = {"senior": "Señor", "senor": "Señor", "sr": "Señor", "señor": "Señor", "mr": "Mister",
           "mister": "Mister", "jefe": "Jefe", "boss": "Jefe", "senora": "Señora", "señora": "Señora",
           "sra": "Señora", "don": "Don", "doña": "Doña", "dona": "Doña", "profe": "Profe"}
_SOBRA = re.compile(r"(?i)[\s,.]*(?:recuerdalo|recuérdalo|apuntalo|apúntalo|no lo olvides|acuerdate|acuérdate"
                    r"|por favor|porfa|plis|desde ahora|a partir de ahora|de ahora en adelante)[\s,.!]*$")


def _bonito(palabra):
    w = palabra.strip(" ,.;:!¡¿?«»\"'")
    return _FORMAS.get(plano(w).lower(), w[:1].upper() + w[1:])


def _tratos(texto):
    """«Senior o Mr» → ["Señor", "Mister"]."""
    texto = _SOBRA.sub("", texto or "")
    partes = re.split(r"(?i)\s*(?:,|\bo\b|\bu\b|\by\b|/)\s*", texto)
    salida = []
    for p in partes:
        p = re.sub(r"(?i)^(?:de|como|el|la)\s+", "", p.strip())
        if p and len(p.split()) <= 3:
            b = " ".join(_bonito(w) for w in p.split()) if plano(p).lower() not in _FORMAS else _bonito(p)
            if b not in salida:
                salida.append(b)
    return salida


def _nombre_limpio(nombre):
    nombre = _SOBRA.sub("", nombre or "").strip(" ,.;:!¡¿?")
    ws = nombre.split()
    if not ws or len(ws) > 3:
        return None
    return " ".join(w[:1].upper() + w[1:] for w in ws)


def nombre_usuario(ctx):
    return ctx.memoria.ajuste("usuario_nombre")


def trato(ctx):
    """Cómo dirigirse a ti («Señor», «Fabián»), o None si no me lo has dicho."""
    import json
    t = ctx.memoria.ajuste("usuario_trato")
    if t:
        try:
            opciones = json.loads(t)
        except ValueError:
            opciones = [t]
        if opciones:
            return random.choice(opciones) if getattr(ctx, "variar", False) else opciones[0]
    return nombre_usuario(ctx)


def con_trato(ctx, frase, siempre=False):
    """«Buenas tardes.» → «Buenas tardes, Señor.» Solo a veces, salvo que `siempre`."""
    t = trato(ctx)
    if not t or not (siempre or not getattr(ctx, "variar", False) or random.random() < 0.5):
        return frase
    m = re.match(r"^(.*?)([.!?¡¿]*)$", frase)
    return f"{m.group(1)}, {t}{m.group(2)}"


def _guardar_tratos(ctx, tratos):
    import json
    ctx.memoria.ajustar("usuario_trato", json.dumps(tratos, ensure_ascii=False))


def _y(cosas):
    return cosas[0] if len(cosas) == 1 else ", ".join(cosas[:-1]) + " o " + cosas[-1]


@habilidad("nombre", "aprender cómo te llamas", "me llamo Fabián", accion=True)
def nombre(ctx, nombre, trato=None):
    limpio = _nombre_limpio(nombre)
    if not limpio:
        raise ErrorHabilidad("No pillé bien tu nombre. Dímelo así: «me llamo Fabián».")
    ctx.memoria.ajustar("usuario_nombre", limpio)
    tratos = _tratos(trato) if trato else []
    if tratos:
        _guardar_tratos(ctx, tratos)
        return f"Encantada, {limpio}. Te llamaré {_y(tratos)}."
    return f"Encantada, {limpio}. Ya no se me olvida."


@habilidad("trato", "aprender cómo quieres que te llame", "llámame Señor", accion=True)
def trato_ajustar(ctx, trato):
    tratos = _tratos(trato)
    if not tratos:
        raise ErrorHabilidad("¿Cómo quieres que te llame? Por ejemplo: «llámame Señor».")
    _guardar_tratos(ctx, tratos)
    if len(tratos) > 1:
        return f"Hecho. Te llamaré {_y(tratos)}, según me salga."
    return f"Hecho, {tratos[0]}."


@habilidad("quien_soy", "decirte cómo te llamas", "cómo me llamo")
def quien_soy(ctx):
    n, t = nombre_usuario(ctx), trato(ctx)
    if not n and not t:
        return "Aún no me has dicho tu nombre. Dímelo así: «me llamo …»."
    if n and t and t != n:
        return f"Te llamas {n}, y me pediste que te llamara {t}."
    return f"Te llamas {n or t}."
