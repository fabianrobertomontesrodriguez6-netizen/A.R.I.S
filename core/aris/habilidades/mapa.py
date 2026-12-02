"""Razonar un poco con el mapa de conceptos: cada paso, con la frase del libro que lo dice."""
import re

from . import ErrorHabilidad, Respuesta, habilidad

_ART = re.compile(r"^(?:(?:el|la|los|las|un|una|unos|unas|lo)\s+)", re.I)


def _mapa(ctx):
    m = getattr(ctx, "mapa", None)
    if not m or not m.total():
        raise ErrorHabilidad("Todavía no he hecho el mapa de conceptos de tus libros. Lo preparo solo en "
                             "segundo plano; pregúntamelo en un rato.")
    return m


def _fuente(f):
    if f["origen"] == "tu":
        return "me lo dijiste tú"
    partes = [f"«{f['titulo']}»"] if f.get("titulo") else []
    if f.get("pagina"):
        partes.append(f"p. {f['pagina']}")
    return ", ".join(partes) or "tus libros"


def _paso(f):
    verbo = {"es_un": "es", "es": "es", "tiene": "tiene", "sirve_para": "sirve para"}.get(f["rel"], f["rel"])
    return f"{f['sujeto']} {verbo} {f['objeto']}"


def _limpio(t):
    return _ART.sub("", t.strip(" ?¿.,"))


def _explicar(camino):
    lineas = [f"- {_paso(f)} ({_fuente(f)}): «{f['frase']}»" for f in camino]
    return "\n".join(lineas)


@habilidad("concepto_es", "comprobar si una cosa es un tipo de otra", "¿es una lista una secuencia?")
def concepto_es(ctx, a, b):
    m = _mapa(ctx)
    a, b = _limpio(a), _limpio(b)
    ctx.ultima_intencion, ctx.tema_actual = "definir", a
    camino = m.camino_es_un(a, b)
    if camino == []:
        return f"Sí: {a} y {b} son lo mismo."
    if camino:
        cadena = " → ".join([camino[0]["sujeto"]] + [f["objeto"] for f in camino])
        texto = f"Sí. {cadena}.\n" + _explicar(camino)
        if len(camino) > 1:
            texto += "\n(Lo deduzco encadenando esas frases; ninguna lo dice de una vez.)"
        return Respuesta(texto, voz=f"Sí. {'; y '.join(_paso(f) for f in camino)}.")
    reves = m.camino_es_un(b, a)
    if reves:
        return Respuesta(f"Al revés: {b} es un tipo de {a}.\n" + _explicar(reves),
                         voz=f"Al revés: {b} es un tipo de {a}.")
    que = m.que_es(a)
    extra = ""
    if que:
        extra = f" Lo que sé es que {a} es {', '.join(dict.fromkeys(f['objeto'] for f in que[:3]))}."
    return f"No lo encuentro en tus libros: no veo que {a} sea {b}.{extra}"


@habilidad("concepto_tipos", "decirte qué tipos de algo conozco", "¿qué tipos de secuencia hay?")
def concepto_tipos(ctx, b):
    m = _mapa(ctx)
    b = _limpio(b)
    ctx.ultima_intencion, ctx.tema_actual = "definir", b
    tipos = m.tipos_de(b, limite=40)
    prioridad = {l["titulo"]: l["prioridad"] for l in ctx.biblioteca.libros()} if ctx.biblioteca else {}
    tipos.sort(key=lambda f: (-prioridad.get(f.get("titulo"), 1.0), len(f["sujeto"].split()), "." in f["sujeto"]))
    tipos = tipos[:12]
    if not tipos:
        raise ErrorHabilidad(f"No conozco tipos de «{b}» en tus libros.")
    nombres = list(dict.fromkeys(f["sujeto"] for f in tipos))
    lineas = [f"Según tus libros, son {b}: {', '.join(nombres)}."]
    lineas += [f"- {f['sujeto']}: «{f['frase']}» ({_fuente(f)})" for f in tipos[:6]]
    return Respuesta("\n".join(lineas), voz=lineas[0])


@habilidad("concepto_relacion", "contarte qué relación hay entre dos conceptos",
           "¿qué relación hay entre rama y confirmación?")
def concepto_relacion(ctx, a, b):
    m = _mapa(ctx)
    a, b = _limpio(a), _limpio(b)
    ctx.ultima_intencion, ctx.tema_actual = "definir", a
    # ¿comparten un «padre»? («la lista y la tupla son secuencias»)
    padres_a = {f["kh"]: f for f in m.que_es(a)}
    comunes = [(padres_a[f["kh"]], f) for f in m.que_es(b) if f["kh"] in padres_a]
    if comunes:
        fa, fb = comunes[0]
        return Respuesta(f"Las dos cosas son {fa['objeto'].split()[0]}:\n" + _explicar([fa, fb]),
                         voz=f"{a} y {b} son las dos {fa['objeto'].split()[0]}.")
    camino = m.relacion(a, b)
    if not camino:
        return (f"No encuentro relación entre «{a}» y «{b}» en tus libros. Prueba a preguntarme "
                f"qué es cada uno.")
    return Respuesta(f"Así se relacionan {a} y {b}:\n" + _explicar(camino),
                     voz=f"Así se relacionan: {'; '.join(_paso(f) for f in camino)}.")


@habilidad("concepto_mapa", "mostrarte con qué se relaciona un concepto", "mapa de lista")
def concepto_mapa(ctx, a):
    m = _mapa(ctx)
    a = _limpio(a)
    ctx.ultima_intencion, ctx.tema_actual = "definir", a
    vecinos = m.vecinos(a)
    if not vecinos:
        raise ErrorHabilidad(f"«{a}» no aparece en mi mapa de conceptos.")
    grupos = {"es": [], "tipos": [], "tiene": [], "sirve": [], "otros": []}
    for sentido, rel, f in vecinos:
        if rel == "es_un":
            (grupos["es"] if sentido == "sale" else grupos["tipos"]).append(
                f["objeto"] if sentido == "sale" else f["sujeto"])
        elif rel == "tiene" and sentido == "sale":
            grupos["tiene"].append(f["objeto"])
        elif rel == "sirve_para" and sentido == "sale":
            grupos["sirve"].append(f["objeto"])
        else:
            grupos["otros"].append(f"{f['sujeto']} → {f['objeto']}")
    nombres = {"es": "Es", "tipos": "Tipos de", "tiene": "Tiene", "sirve": "Sirve para", "otros": "Aparece con"}
    lineas = [f"Mapa de «{a}»:"]
    for k, valores in grupos.items():
        if valores:
            lineas.append(f"- {nombres[k]}: {', '.join(list(dict.fromkeys(valores))[:6])}")
    return Respuesta("\n".join(lineas), voz=lineas[1] if len(lineas) > 1 else lineas[0])
