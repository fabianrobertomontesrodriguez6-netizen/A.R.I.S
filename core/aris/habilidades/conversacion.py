"""Seguir la conversación: «¿y en PHP?», «¿por qué?», «dame un ejemplo», «repite», «otra vez»."""
import ast
import builtins
import re

from ..texto import plano
from . import ErrorHabilidad, Respuesta, habilidad

_PARTIR = re.compile(r"^(?P<sujeto>.+?)\s+(?:en|con|para|usando|desde)\s+(?P<contexto>.+)$", re.I)
_ARTICULO = re.compile(r"^(?:(?:el|la|los|las|un|una|unos|unas|lo)\s+)", re.I)
_CODIGO = re.compile(r"(?m)(^\s*(?:>>>|\$ |\.\.\. |def |class |import |for |if |print\(|git |\w+\s*=\s*\S)|[{};]\s*$)")


def _partir(tema):
    m = _PARTIR.match(tema or "")
    return (m["sujeto"], m["contexto"]) if m else (tema or "", None)


@habilidad("seguimiento", "seguir con el tema anterior", "¿y en PHP?")
def seguimiento(ctx, x, modo):
    from ..intenciones import interpretar
    x = re.sub(r"(?i)^y\s+", "", x).strip(" ,.")
    if modo != "pregunta":
        orden = interpretar(x)                     # «y abre firefox», «y la hora»
        if orden and orden[0] != "seguimiento":
            return ctx.ejecutar(*orden)
    intencion, tema = getattr(ctx, "ultima_intencion", None), getattr(ctx, "tema_actual", None)
    if not tema:
        if modo == "pregunta":
            raise ErrorHabilidad("¿Sobre qué? Pregúntame algo primero, por ejemplo «qué es una lista».")
        return ctx.ejecutar("definir", {"tema": _ARTICULO.sub("", x)})
    x_limpio = _ARTICULO.sub("", x)
    if intencion == "plantilla_codigo":             # «hazme un bucle for en php» -> «¿y en python?», «¿y un while?»
        if modo == "contexto":
            return ctx.ejecutar("plantilla_codigo", {"que": tema, "lenguajes": x_limpio})
        from .plantillas import _lenguajes, _que
        if _lenguajes(x_limpio) and not _que(x_limpio):
            return ctx.ejecutar("plantilla_codigo", {"que": tema, "lenguajes": x_limpio})
        if _que(x_limpio):
            return ctx.ejecutar("plantilla_codigo", {"que": x_limpio})
    sujeto, contexto = _partir(tema)
    if modo == "contexto":                          # «qué es una lista en python» -> «¿y en PHP?»
        nuevo = f"{sujeto} en {x_limpio}"
    elif modo == "sujeto":                          # -> «¿y las tuplas?»
        nuevo = f"{x_limpio} en {contexto}" if contexto else x_limpio
    else:                                           # -> «¿por qué?», «¿para qué sirve?»
        return ctx.ejecutar("libros_buscar", {"pregunta": f"{x} {tema}"})
    if intencion in ("libros_tema", "examen"):
        return ctx.ejecutar(intencion, {"tema": x_limpio if modo == "sujeto" else nuevo})
    if intencion == "libros_buscar" and modo == "contexto":
        pregunta = re.sub(r"\s+(?:en|con|para|usando|desde)\s+\S+(?:\s+\S+)?$", "", tema)
        return ctx.ejecutar("libros_buscar", {"pregunta": f"{pregunta} en {x_limpio}"})
    return ctx.ejecutar("definir", {"tema": nuevo})


# --- ejemplos de código sacados de los libros ------------------------------------------------------
_LENGUAJE = [("Python", "py", r"python"), ("PHP", "php", r"php"), ("JavaScript", "js", r"javascript|js\b"),
             ("C#", "cs", r"c#|c sharp"), ("Bash", "sh", r"bash|terminal|consola")]
_NUMEROS = {"un": 1, "una": 1, "dos": 2, "un par de": 2, "tres": 3, "cuatro": 4, "cinco": 5, "unos": 2, "algunos": 3}


def _lenguaje(texto):
    t = (texto or "").lower()
    return next(((n, e) for n, e, p in _LENGUAJE if re.search(rf"\b(?:en )?(?:{p})\b", t)), (None, None))


def trozos_de_codigo(texto, lenguaje=None):
    """Los bloques de código de un pasaje, listos para un archivo: «>>> x = (1, 2)» → «x = (1, 2)» y lo que
    Python responde, como comentario."""
    bloques, actual = [], []
    for linea in texto.split("\n"):
        crudo = linea.rstrip()
        s = crudo.strip()
        es = bool(s) and (s.startswith((">>>", "... ")) or (crudo.startswith(("   ", "\t")) and _CODIGO.search(crudo))
                          or (actual and crudo.startswith(("   ", "\t"))))
        if es:
            actual.append(crudo)
        elif actual:
            bloques.append(actual)
            actual = []
    if actual:
        bloques.append(actual)
    salida = []
    for b in bloques:
        sangria = min(len(x) - len(x.lstrip()) for x in b if x.strip())
        lineas, doctest = [], any(x.strip().startswith(">>>") for x in b)
        for x in b:
            x = x[sangria:]
            if doctest and x.strip().startswith("Traceback"):
                for j in range(len(lineas) - 1, -1, -1):          # la línea que lo provocó: comentada
                    if not lineas[j].startswith("#"):
                        lineas[j] = "# " + lineas[j] + "   # ← esto da error a propósito"
                        break
            if doctest:
                if x.startswith(">>> "):
                    x = x[4:]
                elif x.startswith(">>>"):
                    x = x[3:]
                elif x.startswith("... "):
                    x = x[4:]
                elif x.strip():
                    x = "# → " + x.strip()          # lo que responde Python
            lineas.append(x)
        codigo = "\n".join(lineas).strip("\n")
        if not (2 <= len(codigo) <= 900) or len(lineas) > 18:
            continue
        if lenguaje == "Python" and re.search(r"[{};]\s*$|<\?php|\$\w+\s*=|console\.log", codigo, re.M):
            continue                            # no es Python
        salida.append(codigo)
    return salida


# Cómo se reconoce en el código cada concepto (lo nombre el texto o no).
_FIRMAS = [(r"tupla|tuple", r"\(\s*[^()]*,[^()]*\)|\btuple\(|=\s*[^=\n(\[{]+,\s*\S"),
           (r"diccionar|dict", r"\{[^{}]*:[^{}]*\}|\bdict\(|\.items\(\)|\.keys\(\)|\.get\("),
           (r"lista|list", r"\[[^\[\]]*\]|\.append\(|\blist\("), (r"conjunto|set", r"\bset\(|\{[^{}:]+\}"),
           (r"funci", r"\bdef \w+\("), (r"clase|objeto|poo", r"\bclass \w+"), (r"bucle for|\bfor\b", r"\bfor \w+ in\b"),
           (r"while", r"\bwhile\b"), (r"cadena|string|texto", r"[\"'][^\"'\n]+[\"']"),
           (r"excepci|error|try", r"\btry:|\bexcept\b"), (r"archivo|fichero", r"\bopen\(")]


def _firma(tema):
    t = (tema or "").lower()
    return next((re.compile(f) for c, f in _FIRMAS if re.search(c, t)), None)


def _raiz(tema):
    ws = [w for w in re.findall(r"\w+", (tema or "").lower()) if len(w) > 3 and w not in
          ("python", "javascript", "como", "ejemplo", "ejemplos", "sobre", "para", "usar")]
    return [w[:max(4, len(w) - 2)] for w in ws]


def _sirve(codigo, ext):
    """Un ejemplo útil: al menos 2 líneas de código de verdad y, si es Python, que compile."""
    lineas = [x for x in codigo.splitlines() if x.strip() and not x.strip().startswith(("#", "//"))]
    if len(lineas) < 2 or re.search(r"(?m)^\s+(?:pass|\.\.\.)\s*$", codigo):
        return False                    # trivial, o con el cuerpo vacío
    if ext == "py":
        try:
            arbol = ast.parse(codigo)
        except (SyntaxError, ValueError):
            return False
        return not _sueltos(arbol)
    return True


def _sueltos(arbol):
    """Nombres que el código usa sin definirlos (p. ej. una `o` que venía de otra parte del libro)."""
    definidos, usados = set(dir(builtins)), set()
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Name):
            (usados if isinstance(nodo.ctx, ast.Load) else definidos).add(nodo.id)
        elif isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            definidos.add(nodo.name)
        elif isinstance(nodo, ast.arg):
            definidos.add(nodo.arg)
        elif isinstance(nodo, ast.alias):
            definidos.add((nodo.asname or nodo.name).split(".")[0])
        elif isinstance(nodo, ast.ExceptHandler) and nodo.name:
            definidos.add(nodo.name)
    return usados - definidos


def ejemplos_de_codigo(ctx, tema, n):
    from .libros import bib
    lenguaje, ext = _lenguaje(tema)
    lenguaje, ext = lenguaje or "Python", ext or "py"
    raices, firma = _raiz(tema), _firma(tema)
    from .ejemplos_base import propios
    mios = [(c, {"titulo": "ejemplos propios de ARIS"}) for c in propios(tema, lenguaje)]
    if len(mios) >= n:
        return lenguaje, ext, mios[:n]
    pasajes = bib(ctx).buscar(f"ejemplo de {tema}", limite=25)
    vistos, elegidos = set(), []
    for d in pasajes:
        for c in trozos_de_codigo(d["texto"], lenguaje):
            k = re.sub(r"\s+", "", c)
            if k in vistos:
                continue
            vistos.add(k)
            if not _sirve(c, ext or "py"):
                continue                        # trivial o roto (p. ej. perdió la sangría al sacarlo del PDF)
            if firma is not None and not firma.search(c):
                continue                        # no es código de eso
            puntos = sum(r in c.lower() for r in raices) * 2 + sum(r in d["texto"].lower() for r in raices) \
                + (3 if firma is not None else 0) - (2 if c.count("\n") > 10 else 0)
            if puntos > 0:
                elegidos.append((puntos, len(elegidos), c, d))
    elegidos.sort(key=lambda x: (-x[0], x[1]))
    return lenguaje, ext, (mios + [(c, d) for _, _, c, d in elegidos])[:n]


@habilidad("ejemplo", "darte un ejemplo de lo que hablamos", "dame un ejemplo")
def ejemplo(ctx, tema=None, tema2=None, n=None):
    from .libros import _leer_fragmento, bib
    explicito = tema or tema2
    if explicito and explicito.strip().lower() in ("eso", "esto", "lo mismo", "eso mismo", "lo anterior", "ello"):
        explicito = None                    # «dame un ejemplo de eso»: de lo que hablábamos
    tema = explicito or getattr(ctx, "tema_actual", None)
    if not tema:
        raise ErrorHabilidad("¿Ejemplo de qué? Dime, por ejemplo, «dame un ejemplo de listas en python».")
    cuantos = _NUMEROS.get((n or "").lower()) or (int(n) if (n or "").isdigit() else None)
    lenguaje, ext, hallados = ejemplos_de_codigo(ctx, tema, min(cuantos or 1, 6))
    if hallados:
        bonito = re.sub(r"\s+en (?:python|php|javascript|js|c#|bash)\b", "", tema, flags=re.I).strip()
        if explicito:
            ctx.tema_actual, ctx.ultima_intencion = explicito, "definir"
        ctx.ultimas_fuentes = [f"«{d['titulo']}»" for _, d in hallados]
        ctx.ultimo_codigo = {"tema": bonito, "lenguaje": lenguaje, "ext": ext, "bloques": [c for c, _ in hallados]}
        cabeza = (f"Aquí tienes {len(hallados)} ejemplos de {bonito} en {lenguaje}:" if len(hallados) > 1
                  else f"Aquí tienes un ejemplo de {bonito} en {lenguaje}:")
        if cuantos and len(hallados) < cuantos:
            cabeza = f"En mis libros solo encontré {len(hallados)} de {bonito} en {lenguaje}:"
        cuerpo = "\n\n".join(f"```{ext}\n{c}\n```" for c, _ in hallados)
        ctx.oferta = {"pregunta": f"¿Quieres que te haga un archivo .{ext} con "
                                  f"{'estos ejemplos' if len(hallados) > 1 else 'este ejemplo'} para que trabajes con "
                                  f"{'ellos' if len(hallados) > 1 else 'él'}?",
                      "intencion": "archivo_codigo", "params": {}}
        return Respuesta(f"{cabeza}\n\n{cuerpo}",
                         voz=f"Te dejo en pantalla {len(hallados)} ejemplos de {bonito} en {lenguaje}.")
    b = bib(ctx)
    pasajes = b.buscar(f"ejemplo de {tema}", limite=15)
    con_codigo = [d for d in pasajes if len(_CODIGO.findall(d["texto"])) >= 2]
    if not (con_codigo or pasajes):
        raise ErrorHabilidad(f"No encontré ejemplos de «{tema}» en tus libros.")
    d = (con_codigo or pasajes)[0]
    if explicito:
        ctx.tema_actual, ctx.ultima_intencion = explicito, "definir"
    ctx.lectura = {"resultados": [dict(x, frase=x["texto"][:200], extra=None) for x in (con_codigo or pasajes)],
                   "i": 0}
    ctx.modo = "libros"
    r = _leer_fragmento(ctx, d, intro=f"Un ejemplo de «{tema}». ")
    return Respuesta(str(r), voz=f"Te dejo en pantalla un ejemplo de {tema}, de {d['titulo']}.")


@habilidad("repetir", "repetirte lo último que dije", "repite")
def repetir(ctx):
    r = getattr(ctx, "ultima_respuesta", None)
    if not r:
        raise ErrorHabilidad("Todavía no te he dicho nada.")
    return r


@habilidad("rehacer", "repetir la última orden", "otra vez")
def rehacer(ctx):
    orden = getattr(ctx, "ultima_orden", None)
    if not orden:                                   # tras reiniciar: la última que quedó registrada
        from .basicas import REPETIBLES
        orden = ctx.memoria.ultima_accion(REPETIBLES)
    if not orden:
        raise ErrorHabilidad("No hay ninguna orden que repetir.")
    return ctx.ejecutar(*orden)


def _nombre_archivo(tema):
    base = re.sub(r"[^a-z0-9]+", "_", plano(tema or "ejemplos").lower()).strip("_")[:40] or "ejemplos"
    return f"{base}_ejemplos"


@habilidad("archivo_codigo", "guardarte en un archivo el código que te acabo de dar", "hazme un archivo con esos ejemplos",
           accion=True)
def archivo_codigo(ctx, ext=None):
    """Escribe el último código que te di en un archivo, en tu carpeta de trabajo (o en Proyectos/Ejemplos de ARIS,
    en el disco de ARIS), lo prueba si es Python y te ofrece abrirlo."""
    import os
    import subprocess
    import time as _t

    from .. import config
    from .codigo import _carpeta_trabajo
    c = getattr(ctx, "ultimo_codigo", None)
    if not c:
        raise ErrorHabilidad("Aún no te he dado ningún código para guardar.")
    ext = (ext or c["ext"]).lstrip(".")
    carpeta = _carpeta_trabajo(ctx) or (os.path.join(config.UNIDAD, "Proyectos", "Ejemplos de ARIS")
                                        if ctx.memoria.ruta == config.BASE_DATOS
                                        else os.path.join(ctx.raiz_busqueda, "Ejemplos de ARIS"))
    os.makedirs(carpeta, exist_ok=True)
    nombre = _nombre_archivo(c["tema"])
    ruta = os.path.join(carpeta, f"{nombre}.{ext}")
    i = 2
    while os.path.exists(ruta):
        ruta = os.path.join(carpeta, f"{nombre}_{i}.{ext}")
        i += 1
    com = {"py": "#", "sh": "#", "php": "//", "js": "//", "cs": "//"}.get(ext, "#")
    partes = [f"{com} Ejemplos de {c['tema']} ({c['lenguaje']}) — ARIS, {_t.strftime('%d/%m/%Y %H:%M')}"]
    for n, b in enumerate(c["bloques"], 1):
        partes.append(f"\n{com} --- Ejemplo {n} ---\n{b}")
    cuerpo = "\n".join(partes).replace("<?php\n", "")
    contenido = ("<?php\n" if ext == "php" else "") + cuerpo + "\n"
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(contenido)
    prueba = ""
    if ext == "py":                         # antes de dártelo, lo pruebo
        try:
            r = subprocess.run([config.VENV_PYTHON, ruta], capture_output=True, text=True, timeout=8,
                               stdin=subprocess.DEVNULL, cwd=carpeta)
            prueba = " Lo ejecuté y funciona." if r.returncode == 0 else (
                " Ojo: al ejecutarlo da un error: " + (r.stderr.strip().splitlines() or ["?"])[-1][:200])
        except subprocess.TimeoutExpired:
            prueba = " Lo ejecuté y se queda esperando (pide datos o es un bucle)."
    ctx.oferta = {"pregunta": "¿Te lo abro?", "intencion": "abrir", "params": {"objetivo": ruta}}
    return Respuesta(f"Listo: {ruta}.{prueba}", voz=f"Listo, te lo dejé en {os.path.basename(carpeta)}.{prueba}")
