"""Ayudante de código: pasa los analizadores reales a tus archivos y te explica los errores en español.

No entiende la lógica de tu programa: detecta lo que detectan php -l, Python (compilar + pyflakes),
bash -n / shellcheck, gcc/g++, node --check y dotnet build, y lo traduce con ejemplos de tus libros.
"""
import os
import re

from ..texto import clave
from . import ErrorHabilidad, Respuesta, habilidad

LENGUAJES = {".php": "PHP", ".py": "Python", ".sh": "Bash", ".bash": "Bash", ".c": "C", ".h": "C",
             ".cpp": "C++", ".cc": "C++", ".cxx": "C++", ".hpp": "C++", ".cs": "C#", ".js": "JavaScript",
             ".mjs": "JavaScript", ".cjs": "JavaScript"}
_IGNORAR = {"node_modules", "__pycache__", "venv", ".venv", "bin", "obj", "build", "dist", "vendor"}
_MAX_ARCHIVOS = 40

# (lenguaje o "*", patrón sobre el mensaje original, explicación con {1}, {2}…, tema para buscar en libros)
_TRADUCCIONES = [
    # PHP
    ("PHP", r"unexpected end of file", "El archivo termina antes de tiempo: seguramente falta cerrar una "
                                       "llave «}» o un paréntesis.", "llaves bloques"),
    ("PHP", r'unexpected token "(.+?)", expecting "(.+?)"', "Aparece «{1}» donde esperaba «{2}».", None),
    ("PHP", r'unexpected (?:identifier|variable) "(.+?)"', "No esperaba «{1}» aquí.", "punto y coma"),
    ("PHP", r'unexpected token "(.+?)"', "No esperaba «{1}» aquí.", None),
    ("PHP", r'unexpected double-quoted string', "Sobra o falta una comilla doble «\"».", "cadenas"),
    ("PHP", r"Cannot redeclare (?:function )?(\S+)", "La función «{1}» está declarada dos veces.", None),
    # Python
    ("Python", r"expected ':'", "Falta «:» al final de la línea (después de if, for, while, def, class…).",
     "sentencia if"),
    ("Python", r"unexpected indent", "Sangría inesperada: esta línea tiene más espacios de la cuenta.",
     "sangría indentación"),
    ("Python", r"unindent does not match", "La sangría no coincide con ningún bloque: revisa espacios y "
                                           "tabuladores.", "sangría indentación"),
    ("Python", r"expected an indented block", "Después de esta línea tiene que ir un bloque con sangría.",
     "sangría indentación"),
    ("Python", r"'(.)' was never closed", "Abriste «{1}» y no lo cerraste.", None),
    ("Python", r"unmatched '(.)'", "Sobra un «{1}» que nunca se abrió.", None),
    ("Python", r"unterminated (?:triple-quoted )?string literal", "Una cadena de texto no tiene comillas de cierre.",
     "cadenas"),
    ("Python", r"Missing parentheses in call to '(\w+)'", "Faltan paréntesis: en Python 3 se escribe {1}(…).",
     "función print"),
    ("Python", r"Perhaps you forgot a comma", "Sintaxis no válida: ¿falta una coma?", None),
    ("Python", r"cannot assign to", "No se puede asignar a eso: ¿querías comparar con «==»?", "operadores comparación"),
    ("Python", r"invalid syntax", "Sintaxis no válida en esta línea.", None),
    ("Python", r"'(.+?)' imported but unused", "Importas «{1}» pero no lo usas.", None),
    ("Python", r"undefined name '(.+?)'", "Usas «{1}» sin haberlo definido: ¿está mal escrito o falta importarlo?",
     "variables"),
    ("Python", r"local variable '(.+?)' is assigned to but never used", "La variable «{1}» recibe un valor pero "
                                                                         "nunca se usa.", None),
    ("Python", r"redefinition of unused '(.+?)' from line (\d+)", "Vuelves a definir «{1}» (ya estaba en la línea "
                                                                  "{2}) sin haberlo usado.", None),
    ("Python", r"f-string is missing placeholders", "La f-string no tiene ningún {…}: sobra la f.", None),
    ("Python", r"'(.+?)' may be undefined, or defined from star imports", "«{1}» puede no existir: viene de un "
                                                                           "«import *».", None),
    # C y C++
    ("*C", r"expected '(.+?)' or '(.+?)' before '(.+?)'", "Falta «{1}» o «{2}» antes de «{3}».", None),
    ("*C", r"expected '(.+?)' before '(.+?)'", "Falta «{1}» antes de «{2}».", None),
    ("*C", r"expected '(.+?)'", "Falta «{1}».", None),
    ("*C", r"'(.+?)' (?:was not declared in this scope|undeclared)", "«{1}» no está declarado aquí: ¿mal escrito, "
                                                                     "o falta el #include?", None),
    ("*C", r"implicit declaration of function '(.+?)'", "Usas la función «{1}» sin declararla: ¿falta el "
                                                        "#include?", None),
    ("*C", r"unused variable '(.+?)'", "La variable «{1}» no se usa.", None),
    ("*C", r"(.+?): No such file or directory", "No encuentro el archivo «{1}» del #include.", None),
    ("*C", r"control reaches end of non-void function", "La función debe devolver un valor y puede terminar sin "
                                                        "«return».", None),
    ("*C", r"no return statement in function returning non-void", "La función debe devolver un valor y no tiene "
                                                                  "«return».", None),
    ("*C", r"comparison of integer expressions of different signedness", "Comparas un número con signo con uno "
                                                                         "sin signo.", None),
    # C#
    ("C#", r"CS1002", "Falta un punto y coma «;».", None),
    ("C#", r"CS1513", "Falta una llave de cierre «}».", None),
    ("C#", r"CS1026", "Falta un paréntesis de cierre «)».", None),
    ("C#", r"CS0103: The name '(.+?)' does not exist", "El nombre «{1}» no existe aquí: ¿mal escrito o fuera de "
                                                       "su bloque?", None),
    ("C#", r"CS0246: The type or namespace name '(.+?)'", "No encuentro el tipo «{1}»: ¿falta un using o una "
                                                          "referencia?", None),
    ("C#", r"CS0029: Cannot implicitly convert type '(.+?)' to '(.+?)'", "No se puede convertir «{1}» en «{2}» "
                                                                          "sin hacerlo explícito.", None),
    ("C#", r"CS0168: The variable '(.+?)' is declared but never used", "Declaras «{1}» pero no la usas.", None),
    ("C#", r"CS8618", "Una propiedad que no admite null se queda sin valor en el constructor.", None),
    # JavaScript
    ("JavaScript", r"Unexpected end of input", "El archivo termina antes de tiempo: falta cerrar algo.", None),
    ("JavaScript", r"missing \) after argument list", "Falta cerrar un paréntesis «)».", None),
    ("JavaScript", r"Unexpected token '(.+?)'", "No esperaba «{1}» aquí.", None),
    ("JavaScript", r"Unexpected number", "No esperaba un número aquí.", None),
    ("JavaScript", r"Unexpected string", "No esperaba un texto entre comillas aquí.", None),
    ("JavaScript", r"Invalid or unexpected token", "Hay un carácter no válido: ¿comillas sin cerrar?", None),
    ("JavaScript", r"Unexpected identifier '?(\w*)", "No esperaba «{1}» aquí: ¿falta una coma o un operador?", None),
    # Bash (shellcheck)
    ("Bash", r"SC2086", "Pon la variable entre comillas dobles: con espacios en el valor fallaría.", None),
    ("Bash", r"SC2034: (\S+) appears unused", "La variable «{1}» no se usa.", None),
    ("Bash", r"SC2164", "Usa «cd … || exit» por si la carpeta no existe.", None),
    ("Bash", r"SC2148", "Falta la primera línea #!/bin/bash.", None),
]


def _traducir(lenguaje, mensaje):
    m_plano = mensaje.replace("‘", "'").replace("’", "'")
    for leng, patron, plantilla, tema in _TRADUCCIONES:
        if leng not in ("*", lenguaje) and not (leng == "*C" and lenguaje in ("C", "C++")):
            continue
        m = re.search(patron, m_plano)
        if m:
            texto = plantilla
            for i, g in enumerate(m.groups(), 1):
                texto = texto.replace("{" + str(i) + "}", g or "")
            return texto, tema
    return mensaje.strip(), None


def _problema(linea, tipo, lenguaje, mensaje):
    texto, tema = _traducir(lenguaje, mensaje)
    return {"linea": linea, "tipo": tipo, "texto": texto, "original": mensaje.strip(), "tema": tema}


# --- analizadores -------------------------------------------------------------------------------

def _python(ctx, ruta):
    problemas = []
    with open(ruta, encoding="utf-8", errors="replace") as f:
        fuente = f.read()
    try:
        compile(fuente, ruta, "exec")
    except SyntaxError as e:
        return [_problema(e.lineno, "error", "Python", e.msg)]
    try:
        from pyflakes import api, reporter
    except ImportError:
        return problemas

    class Recoger(reporter.Reporter):
        def __init__(self):
            pass

        def unexpectedError(self, nombre, msg):
            problemas.append(_problema(None, "error", "Python", str(msg)))

        def syntaxError(self, nombre, msg, linea, col, texto):
            problemas.append(_problema(linea, "error", "Python", msg))

        def flake(self, m):
            problemas.append(_problema(m.lineno, "aviso", "Python", m.message % m.message_args))

    api.check(fuente, ruta, Recoger())
    return problemas + _ruff(ruta, {p["linea"] for p in problemas})


# Fallos que pyflakes no ve y ruff sí (reglas «bugbear» y errores de pylint), explicados en español.
_RUFF_ES = {
    "B006": "Usas una lista o diccionario como valor por defecto de un parámetro: se comparte entre llamadas. "
            "Pon «None» y créalo dentro de la función.",
    "B007": "La variable del bucle no se usa dentro del bucle: llámala «_» si no la necesitas.",
    "B008": "Llamas a una función en el valor por defecto de un parámetro: solo se ejecuta una vez, al definirla.",
    "B011": "«assert False» desaparece con python -O: lanza una excepción («raise AssertionError»).",
    "B015": "Comparas algo y no usas el resultado: seguramente querías un «assert» o un «if».",
    "B018": "Una expresión suelta que no hace nada: ¿falta asignarla o llamarla?",
    "B023": "La función de dentro del bucle usa la variable del bucle: al llamarla tendrá el último valor.",
    "B904": "Dentro de un «except», lanza la nueva excepción con «raise … from e» para no perder la causa.",
    "E722": "«except:» sin tipo atrapa hasta Ctrl+C: pon «except Exception:».",
}


def _ruff(ruta, ya_vistas):
    """ruff (en el Python de ARIS) con reglas de fallos reales. Sin caché: no deja carpetas en tu proyecto."""
    import json
    import subprocess
    import sys
    try:
        r = subprocess.run([sys.executable, "-m", "ruff", "check", "--isolated", "--no-cache", "--output-format",
                            "json", "--select", "B,PLE,E722", ruta], capture_output=True, text=True, timeout=30)
        hallados = json.loads(r.stdout or "[]")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []
    salida = []
    for h in hallados:
        linea = (h.get("location") or {}).get("row")
        if linea in ya_vistas:
            continue
        codigo = h.get("code") or ""
        texto = _RUFF_ES.get(codigo) or h.get("message", "")
        salida.append({"linea": linea, "tipo": "aviso", "texto": texto, "original": f"{codigo} {h.get('message', '')}",
                       "tema": None})
    return salida


def _php(ctx, ruta):
    rc, salida = ctx.sistema.ejecutar(["php", "-d", "display_errors=1", "-l", ruta])
    if rc == 127:
        raise ErrorHabilidad("Para revisar PHP necesito tener php instalado.")
    problemas = []
    for m in re.finditer(r"(?:PHP )?(Parse error|Fatal error|Warning|Deprecated):\s*(.+?) in .+? on line (\d+)",
                         salida):
        tipo = "aviso" if m.group(1) in ("Warning", "Deprecated") else "error"
        problemas.append(_problema(int(m.group(3)), tipo, "PHP", re.sub(r"^syntax error, ", "", m.group(2))))
    if rc != 0 and not problemas:
        problemas.append(_problema(None, "error", "PHP", salida))
    return problemas


def _gcc(lenguaje):
    def analizar(ctx, ruta):
        comp = "g++" if lenguaje == "C++" else "gcc"
        rc, salida = ctx.sistema.ejecutar([comp, "-fsyntax-only", "-Wall", "-Wextra", "-fdiagnostics-plain-output",
                                           "-fno-diagnostics-color", ruta], timeout=60)
        if rc == 127:
            raise ErrorHabilidad(f"Para revisar {lenguaje} necesito {comp} instalado.")
        problemas = []
        for m in re.finditer(r"^.+?:(\d+):\d+: (error|fatal error|warning): (.+)$", salida, re.M):
            problemas.append(_problema(int(m.group(1)), "aviso" if m.group(2) == "warning" else "error",
                                       lenguaje, re.sub(r"\s*\[-W[\w=-]+\]$", "", m.group(3))))
        return problemas
    return analizar


def _bash(ctx, ruta):
    problemas = []
    rc, salida = ctx.sistema.ejecutar(["bash", "-n", ruta])
    for m in re.finditer(r"^.+?: (?:line|línea) (\d+): (.+)$", salida, re.M):
        problemas.append(_problema(int(m.group(1)), "error", "Bash", m.group(2)))
    if ctx.sistema.existe("shellcheck"):
        _, salida = ctx.sistema.ejecutar(["shellcheck", "-f", "gcc", ruta])
        for m in re.finditer(r"^.+?:(\d+):\d+: (error|warning|note): (.+?) \[(SC\d+)\]$", salida, re.M):
            problemas.append(_problema(int(m.group(1)), "error" if m.group(2) == "error" else "aviso",
                                       "Bash", f"{m.group(4)}: {m.group(3)}"))
    return problemas


def _javascript(ctx, ruta):
    rc, salida = ctx.sistema.ejecutar(["node", "--check", ruta])
    if rc == 127:
        raise ErrorHabilidad("Para revisar JavaScript necesito node instalado.")
    if rc == 0:
        return []
    linea = re.search(r":(\d+)\s*$", salida.split("\n")[0])
    error = re.search(r"^(?:SyntaxError|\w+Error): (.+)$", salida, re.M)
    return [_problema(int(linea.group(1)) if linea else None, "error", "JavaScript",
                      error.group(1) if error else salida)]


def _dotnet():
    propio = os.path.expanduser("~/.dotnet/dotnet")
    return propio if os.path.isfile(propio) else "dotnet"


def _csharp(ctx, ruta):
    carpeta = os.path.dirname(os.path.abspath(ruta)) if os.path.isfile(ruta) else ruta
    proyecto = None
    for _ in range(4):
        cs = [f for f in os.listdir(carpeta) if f.endswith(".csproj")]
        if cs:
            proyecto = os.path.join(carpeta, cs[0])
            break
        carpeta = os.path.dirname(carpeta)
    if not proyecto:
        raise ErrorHabilidad("Para revisar C# necesito el proyecto (.csproj) junto al archivo.")
    rc, salida = ctx.sistema.ejecutar([_dotnet(), "build", proyecto, "-nologo", "-v", "q", "-clp:NoSummary"],
                                      timeout=240)
    if rc == 127:
        raise ErrorHabilidad("Para revisar C# necesito dotnet instalado.")
    problemas, vistos = [], set()
    for m in re.finditer(r"^(.+?)\((\d+),\d+\): (error|warning) (CS\d+: .+?)(?: \[.+\])?$", salida, re.M):
        if os.path.isfile(ruta) and os.path.basename(m.group(1)) != os.path.basename(ruta):
            continue
        clave_ = (m.group(1), m.group(2), m.group(4))
        if clave_ in vistos:
            continue
        vistos.add(clave_)
        p = _problema(int(m.group(2)), "aviso" if m.group(3) == "warning" else "error", "C#", m.group(4))
        p["archivo"] = m.group(1)
        problemas.append(p)
    return problemas


_ANALIZADORES = {"Python": _python, "PHP": _php, "C": _gcc("C"), "C++": _gcc("C++"), "Bash": _bash,
                 "JavaScript": _javascript, "C#": _csharp}


# --- encontrar el archivo ------------------------------------------------------------------------

def _carpeta_trabajo(ctx):
    c = ctx.memoria.ajuste("carpeta_trabajo")
    return c if c and os.path.isdir(c) else None


def fijar_carpeta_trabajo(ctx, carpeta):
    if carpeta and os.path.isdir(carpeta):
        ctx.memoria.ajustar("carpeta_trabajo", os.path.abspath(carpeta))


def _codigo_en(carpeta, recursivo=True):
    salida = []
    for raiz_, dirs, archivos in os.walk(carpeta):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in _IGNORAR)
        for a in sorted(archivos):
            if os.path.splitext(a)[1].lower() in LENGUAJES:
                salida.append(os.path.join(raiz_, a))
        if not recursivo:
            break
    return salida


def _numeros(nombre):
    return [int(n) for n in re.findall(r"\d+", os.path.splitext(nombre)[0])]


def _resolver(ctx, que):
    """«Ej-7.php», «el 7», «el proyecto aris», «/ruta/x.py», «este» -> ruta de archivo o carpeta."""
    from .archivos import buscar_en_disco, listar_resultados
    que = re.sub(r"(?i)^(?:el|la|los|las|mi|mis|este|esta|ese|esa)\s+", "", que.strip(" .,"))
    que = re.sub(r"(?i)^(?:archivo|fichero|codigo|código|script|programa|ejercicio|carpeta)\s+", "", que)
    trabajo = _carpeta_trabajo(ctx)
    if clave(que) in ("", "este", "eso", "esto", "lo mismo", "otra vez") and getattr(ctx, "ultimo_revisado", None):
        return ctx.ultimo_revisado
    ruta = os.path.expanduser(que)
    if os.path.isabs(ruta) and os.path.exists(ruta):
        return ruta
    m = re.match(r"(?i)^proyecto\s+(.+)$", que)
    if m:
        from .proyectos import _buscar_proyecto
        return _buscar_proyecto(ctx, m.group(1))
    if trabajo:
        if clave(que) in ("carpeta", "todo", "todos", "proyecto", "carpeta actual", "todo el proyecto"):
            return trabajo
        candidatos = _codigo_en(trabajo, recursivo=False) + [
            os.path.join(trabajo, d) for d in sorted(os.listdir(trabajo))
            if os.path.isdir(os.path.join(trabajo, d)) and not d.startswith(".")]
        if que.isdigit():                       # «revisa el 7» -> Ej-7.php
            n = int(que)
            iguales = [c for c in candidatos if n in _numeros(os.path.basename(c))]
            archivos = [c for c in iguales if os.path.isfile(c)]
            if len(archivos) == 1:
                return archivos[0]
            if iguales:
                return iguales[0] if len(iguales) == 1 else _elegir(ctx, iguales, que)
        k = clave(que)
        iguales = [c for c in candidatos if clave(os.path.basename(c)) == k
                   or clave(os.path.splitext(os.path.basename(c))[0]) == k]
        if not iguales:
            iguales = [c for c in candidatos if k and k in clave(os.path.basename(c))]
        if len(iguales) == 1:
            return iguales[0]
        if iguales:
            return _elegir(ctx, iguales, que)
    encontrados = [r for r in buscar_en_disco(ctx, que, limite=10)
                   if os.path.isdir(r) or os.path.splitext(r)[1].lower() in LENGUAJES]
    if len(encontrados) == 1:
        return encontrados[0]
    if encontrados:
        raise ErrorHabilidad(listar_resultados(ctx, encontrados, f"Hay varios «{que}»; dime la ruta completa"))
    donde = f" en {trabajo}" if trabajo else ""
    raise ErrorHabilidad(f"No encontré «{que}»{donde}. Dime la ruta, o «trabajo en /ruta/a/la/carpeta».")


def _elegir(ctx, rutas, que):
    from .archivos import listar_resultados
    raise ErrorHabilidad(listar_resultados(ctx, rutas, f"Hay varios «{que}»; dímelo con su nombre completo"))


# --- presentar ---------------------------------------------------------------------------------

def _lineas_codigo(ruta, n, alrededor=1):
    try:
        with open(ruta, encoding="utf-8", errors="replace") as f:
            lineas = f.read().split("\n")
    except OSError:
        return ""
    ini, fin = max(1, n - alrededor), min(len(lineas), n + alrededor)
    ancho = len(str(fin))
    return "\n".join(f"    {'>' if i == n else ' '} {i:>{ancho}} | {lineas[i - 1].rstrip()}"
                     for i in range(ini, fin + 1))


def _consejo_de_libros(ctx, lenguaje, tema):
    """Una frase de tus libros sobre el tema del error, solo si hay un libro de ese lenguaje."""
    if not tema or not ctx.biblioteca:
        return None
    try:
        libros = [l for l in ctx.biblioteca.libros() if lenguaje.lower() in l["titulo"].lower()]
        if not libros:
            return None
        for r in ctx.biblioteca.responder(f"{tema} {lenguaje}")[:5]:
            if r["cobertura_frase"] >= 0.6 and lenguaje.lower() in r["titulo"].lower():
                return f"En tus libros («{r['titulo']}»): {r['frase']}"
    except Exception:
        return None
    return None


_CON_PUNTO_Y_COMA = {"PHP", "C", "C++", "C#", "JavaScript"}


def _pista_punto_y_coma(ruta, lenguaje, p):
    """El analizador marca la línea donde se dio cuenta; muchas veces el fallo es un «;» olvidado
    al final de la anterior."""
    if lenguaje not in _CON_PUNTO_Y_COMA or p["tipo"] != "error" or not p["linea"] or p["linea"] < 2 \
            or "«;»" in p["texto"] and "anterior" in p["texto"]:
        return
    try:
        with open(ruta, encoding="utf-8", errors="replace") as f:
            lineas = f.read().split("\n")
    except OSError:
        return
    i = p["linea"] - 2
    while i >= 0 and not lineas[i].strip():
        i -= 1
    if i < 0:
        return
    anterior = re.sub(r"\s*(?://|#).*$", "", lineas[i]).rstrip()
    if anterior and anterior[-1] not in ";{}(,[:.+-*/=&|<>?!\\" and not anterior.lstrip().startswith(("#", "<?")):
        p["texto"] += f" Seguramente falta un «;» al final de la línea {i + 1}."
        p["linea_pista"] = i + 1


def revisar_archivo(ctx, ruta):
    lenguaje = LENGUAJES.get(os.path.splitext(ruta)[1].lower())
    if not lenguaje:
        raise ErrorHabilidad(f"No sé revisar archivos «{os.path.splitext(ruta)[1] or os.path.basename(ruta)}». "
                             f"Sé revisar: {', '.join(sorted(set(LENGUAJES.values())))}.")
    problemas, vistos = [], set()
    for p in _ANALIZADORES[lenguaje](ctx, ruta):
        k = (p["linea"], p["texto"])
        if k not in vistos:              # php -l repite el error por stdout y stderr
            vistos.add(k)
            _pista_punto_y_coma(ruta, lenguaje, p)
            problemas.append(p)
    return lenguaje, problemas


@habilidad("revisar_codigo", "revisar tu código y explicarte los errores", "revisa el archivo Ej-7.php",
           accion=True)
def revisar_codigo(ctx, ruta=None, ruta2=None, ruta3=None):
    ruta = ruta or ruta2 or ruta3
    if not ruta:
        if getattr(ctx, "ultimo_revisado", None):
            ruta = "este"
        else:
            raise ErrorHabilidad("¿Qué archivo o carpeta reviso? Dime, por ejemplo, «revisa Ej-7.php» "
                                 "o «trabajo en /ruta/a/la/carpeta» y luego «revisa el 7».")
    destino = _resolver(ctx, ruta)
    if os.path.isdir(destino):
        return _revisar_carpeta(ctx, destino)
    fijar_carpeta_trabajo(ctx, os.path.dirname(destino))
    ctx.ultimo_revisado = destino
    lenguaje, problemas = revisar_archivo(ctx, destino)
    nombre = os.path.basename(destino)
    ctx.ultimos_errores = [(destino, p.get("linea_pista") or p["linea"]) for p in problemas if p["linea"]]
    if not problemas:
        nota = " (php -l solo ve errores de sintaxis, no de lógica)" if lenguaje == "PHP" else ""
        return f"Revisé {nombre} ({lenguaje}): no encuentro errores{nota}."
    errores = sum(p["tipo"] == "error" for p in problemas)
    avisos = len(problemas) - errores
    resumen = ", ".join(x for x in (f"{errores} {'error' if errores == 1 else 'errores'}" if errores else "",
                                    f"{avisos} {'aviso' if avisos == 1 else 'avisos'}" if avisos else "") if x)
    lineas = [f"Revisé {nombre} ({lenguaje}): {resumen}."]
    for p in problemas[:12]:
        donde = f"Línea {p['linea']}" if p["linea"] else "En el archivo"
        lineas.append(f"- {donde}{' (aviso)' if p['tipo'] == 'aviso' else ''}: {p['texto']}")
        if p["linea"] and not p.get("archivo"):
            lineas.append(_lineas_codigo(destino, p["linea"]))
    if len(problemas) > 12:
        lineas.append(f"… y {len(problemas) - 12} más.")
    consejo = _consejo_de_libros(ctx, lenguaje, problemas[0]["tema"])
    if consejo:
        lineas += ["", consejo]
    lineas += ["", "Di «llévame al error» para abrirlo en el editor en esa línea."]
    primero = problemas[0]
    voz = f"En {os.path.splitext(nombre)[0]} hay {resumen}. " + \
          (f"Línea {primero['linea']}: " if primero["linea"] else "") + primero["texto"]
    return Respuesta("\n".join(lineas), voz=voz)


def _revisar_carpeta(ctx, carpeta):
    fijar_carpeta_trabajo(ctx, carpeta)
    archivos = _codigo_en(carpeta)
    if not archivos:
        raise ErrorHabilidad(f"No hay código que sepa revisar en {carpeta}.")
    con_csharp = any(a.endswith(".cs") for a in archivos)
    archivos = [a for a in archivos if not a.endswith(".cs")][:_MAX_ARCHIVOS]
    mal, bien, errores_ = [], 0, []
    for a in archivos:
        try:
            _, problemas = revisar_archivo(ctx, a)
        except ErrorHabilidad:
            continue
        if problemas:
            mal.append((a, problemas))
            errores_ += [(a, p["linea"]) for p in problemas if p["linea"]]
        else:
            bien += 1
    if con_csharp:
        try:
            p_cs = _csharp(ctx, carpeta)
            if p_cs:
                mal.append((carpeta + " (C#)", p_cs))
        except ErrorHabilidad:
            pass
    ctx.ultimos_errores = errores_
    nombre = os.path.basename(carpeta.rstrip("/"))
    if not mal:
        return f"Revisé {len(archivos)} archivos de {nombre}: ninguno tiene errores."
    lineas = [f"Revisé {len(archivos)} archivos de {nombre}: {len(mal)} con problemas, {bien} bien."]
    for a, ps in mal[:15]:
        p = ps[0]
        donde = f"línea {p['linea']}: " if p["linea"] else ""
        mas = f" (+{len(ps) - 1})" if len(ps) > 1 else ""
        lineas.append(f"- {os.path.relpath(a, carpeta)}: {donde}{p['texto']}{mas}")
    lineas += ["", "Di «revisa …» con el nombre de uno para ver el detalle."]
    return Respuesta("\n".join(lineas),
                     voz=f"En {nombre} hay {len(mal)} archivos con problemas. Los tienes en pantalla.")


@habilidad("ir_al_error", "abrir el editor en la línea del error", "llévame al error", accion=True)
def ir_al_error(ctx, n=None):
    errores = getattr(ctx, "ultimos_errores", None)
    if not errores:
        raise ErrorHabilidad("No tengo ningún error a mano. Pídeme antes «revisa …».")
    from ..texto import a_numero
    i = (a_numero(n) - 1) if n else 0
    if not 0 <= i < len(errores):
        raise ErrorHabilidad("No tengo ese error.")
    ruta, linea = errores[i]
    editor = ctx.memoria.ajuste("editor") or "code"
    exe = ctx.sistema.existe("code") if clave(editor) in ("code", "visual studio code", "vscode") else None
    if exe:
        ctx.sistema.lanzar([exe, "-g", f"{ruta}:{linea}"])
    elif ctx.sistema.existe("kate") and clave(editor) == "kate":
        ctx.sistema.lanzar(["kate", "-l", str(linea), ruta])
    else:
        from .proyectos import abrir_en_editor
        abrir_en_editor(ctx, ruta)
    return f"Abriendo {os.path.basename(ruta)} en la línea {linea}."


@habilidad("carpeta_trabajo", "recordar en qué carpeta estás trabajando", "trabajo en /home/yo/php/POO",
           accion=True)
def carpeta_trabajo(ctx, ruta):
    destino = os.path.expanduser(ruta.strip())
    if not os.path.isdir(destino):
        from .archivos import buscar_en_disco
        dirs = [r for r in buscar_en_disco(ctx, ruta, limite=10) if os.path.isdir(r)]
        if len(dirs) != 1:
            raise ErrorHabilidad(f"No encontré una única carpeta «{ruta}». Dime la ruta completa.")
        destino = dirs[0]
    fijar_carpeta_trabajo(ctx, destino)
    n = len(_codigo_en(destino, recursivo=False))
    return f"Vale, trabajamos en {destino} ({n} archivos de código). Dime «revisa el 7» o «revisa todo»."
