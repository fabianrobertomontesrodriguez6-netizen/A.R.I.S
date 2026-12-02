"""Saber descargado de GitHub (una vez; después, sin internet), en A.R.I.S/datos/github:

- tldr-pages (CC BY 4.0): chuletas de comandos en español → «cómo uso tar», «ejemplos de chmod».
- TheAlgorithms (MIT; los de C y JavaScript, GPL-3.0): algoritmos ya escritos y probados → «hazme una
  búsqueda binaria en java». ARIS no inventa el código: lo copia del repositorio y dice de dónde y con qué licencia.
- pyjokes (BSD-3): chistes de programadores en español → «cuéntame un chiste».
Los libros de learnxinyminutes (CC BY-SA 3.0) van a tu biblioteca: ahí los lee como cualquier otro libro.
"""
import ast
import json
import os
import random
import re

from .. import config
from ..texto import plano
from . import ErrorHabilidad, Respuesta, habilidad

GITHUB = os.path.join(config.DATOS_PROYECTO, "github")


# --- comandos: tldr ---------------------------------------------------------------------------------------

def pagina_tldr(cmd):
    cmd = plano(cmd).lower().strip(" ?.¿")
    for base in ("pages.es", "pages"):
        for so in ("common", "linux"):
            r = os.path.join(GITHUB, "tldr", base, so, f"{cmd}.md")
            if os.path.isfile(r):
                return r, base == "pages.es"
    return None, False


def _tldr_a_texto(md):
    lineas, ejemplos, desc = md.splitlines(), [], []
    titulo = lineas[0].lstrip("# ").strip() if lineas else ""
    i = 0
    while i < len(lineas):
        l = lineas[i].strip()
        if l.startswith(">") and "Más información" not in l and "More information" not in l:
            desc.append(l.lstrip("> ").strip())
        elif l.startswith("- "):
            explicacion = re.sub(r"\[(\w)\]", r"\1", l[2:].rstrip(":"))
            j = i + 1
            while j < len(lineas) and not lineas[j].strip().startswith("`"):
                j += 1
            if j < len(lineas):
                orden = lineas[j].strip().strip("`")
                orden = re.sub(r"\{\{\[([^\]|]+)\|[^\]]+\]\}\}", r"\1", orden)          # {{[-C|--directory]}} → -C
                orden = re.sub(r"\{\{(.+?)\}\}", r"\1", orden)
                ejemplos.append((explicacion, orden))
                i = j
        i += 1
    return titulo, " ".join(desc), ejemplos


@habilidad("comando", "explicarte un comando de la terminal con ejemplos", "cómo uso tar", requiere=True)
def comando(ctx, cmd, frase=None):
    ruta, espanol = pagina_tldr(cmd)
    if not ruta:
        if frase:                    # no era un comando: «ejemplos de listas» o «cómo uso las listas» van a tus libros
            if plano(frase).lower().startswith("ejemplo"):
                return ctx.ejecutar("ejemplo", {"tema": cmd})
            return ctx.ejecutar("libros_buscar", {"pregunta": frase})
        raise ErrorHabilidad(f"No conozco el comando «{cmd}». Mira «man {cmd}» en la terminal.")
    titulo, desc, ejemplos = _tldr_a_texto(open(ruta, encoding="utf-8").read())
    ctx.ultima_intencion, ctx.tema_actual = "comando", titulo
    texto = f"{titulo}: {desc}\n\n" + "\n\n".join(f"- {e}:\n    {o}" for e, o in ejemplos[:8])
    texto += "\n\n(Chuleta de tldr-pages" + ("" if espanol else ", en inglés porque no está traducida") + ", CC BY 4.0.)"
    voz = f"{titulo}: {desc} Te dejo {len(ejemplos[:8])} ejemplos en pantalla."
    return Respuesta(texto, voz=voz)


# --- algoritmos: TheAlgorithms ---------------------------------------------------------------------------

from ..intenciones import ALGORITMOS, PATRON_ALGORITMOS  # noqa: E402  (la gramática también los usa)
_REPOS = {"Python": ("Python", (".py",), "MIT"), "C": ("C", (".c",), "GPL-3.0"), "C++": ("C-Plus-Plus", (".cpp", ".cc"), "MIT"),
          "Java": ("Java", (".java",), "MIT"), "JavaScript": ("JavaScript", (".js",), "GPL-3.0"), "PHP": ("PHP", (".php",), "MIT")}
_indice = None


def _normal(nombre):
    return re.sub(r"[^a-z0-9]", "", nombre.lower())


def indice():
    """{lenguaje: [(nombre normalizado, ruta)]}, guardado en datos/github/algoritmos.json."""
    global _indice
    if _indice is not None:
        return _indice
    cache = os.path.join(GITHUB, "algoritmos.json")
    try:
        _indice = json.load(open(cache, encoding="utf-8"))
        return _indice
    except (OSError, ValueError):
        pass
    _indice = {}
    for lenguaje, (repo, exts, _) in _REPOS.items():
        base = os.path.join(GITHUB, "algoritmos", repo)
        filas = []
        for carpeta, subs, archivos in os.walk(base):
            subs[:] = [d for d in subs if not d.startswith(".") and "test" not in d.lower()]
            for a in archivos:
                if a.endswith(exts) and "test" not in a.lower():
                    filas.append((_normal(os.path.splitext(a)[0]), os.path.relpath(os.path.join(carpeta, a), GITHUB)))
        _indice[lenguaje] = filas
    try:
        json.dump(_indice, open(cache, "w", encoding="utf-8"))
    except OSError:
        pass
    return _indice


def _clave_algoritmo(que):
    k = plano(que).lower()
    for patron, clave in ALGORITMOS.items():
        if re.search(rf"\b(?:{patron})\b", k):
            return patron.split("|")[0].replace(" ?", " "), clave
    return None, None


def _limpiar_codigo(texto, lenguaje, maximo=70):
    lineas = texto.replace("\t", "    ").splitlines()
    if lenguaje == "Python":                                     # sin los ejemplos de doctest larguísimos
        salida, en_ejemplos = [], False
        for l in lineas:
            if re.match(r"\s*(?:Examples?|>>>)", l):
                en_ejemplos = True
            if en_ejemplos and re.match(r'\s*"""', l):
                en_ejemplos = False
            if not en_ejemplos:
                salida.append(l)
        lineas = salida
    texto = "\n".join(lineas)
    # El primer comentario largo (licencia, javadoc en inglés): sus 3 primeras líneas bastan.
    m = re.search(r"(?s)(/\*\*?.*?\*/|\"\"\".*?\"\"\")", texto)
    if m and m.group(1).count("\n") > 6 and texto[:m.start()].count("\n") < 12:
        cab = m.group(1).splitlines()
        cierre = "*/" if cab[0].lstrip().startswith("/*") else '"""'
        texto = texto[:m.start()] + "\n".join(cab[:4] + ["    " + cierre if cierre == '"""' else " " + cierre]) + texto[m.end():]
    lineas = texto.splitlines()
    while lineas and not lineas[0].strip():
        lineas.pop(0)
    if len(lineas) > maximo:
        lineas = lineas[:maximo] + [f"... ({len(lineas) - maximo} líneas más en el archivo)"]
    return "\n".join(lineas)


@habilidad("algoritmo", "darte un algoritmo ya escrito (búsquedas, ordenamientos, estructuras…)",
           "hazme una búsqueda binaria en java", requiere=True)
def algoritmo(ctx, que, lenguajes=None):
    from .plantillas import _lenguajes
    nombre, clave = _clave_algoritmo(que)
    if not clave:
        raise ErrorHabilidad("No tengo ese algoritmo. Tengo ordenamientos (burbuja, quicksort, merge sort…), búsquedas, "
                             "Fibonacci, primos, MCD, pilas, colas, listas enlazadas, árboles, Dijkstra, BFS, DFS…")
    pedidos = [l for l in _lenguajes(lenguajes or que) if l in _REPOS] or \
        ([ctx.lenguaje_actual] if getattr(ctx, "lenguaje_actual", None) in _REPOS else ["Python"])
    claves = clave.split("|")
    idx = indice()
    lenguaje = pedidos[0]
    candidatos = [(n, r) for n, r in idx.get(lenguaje, []) if any(c in n for c in claves)]
    if not candidatos:
        otros = [l for l in _REPOS if any(any(c in n for c in claves) for n, _ in idx.get(l, []))]
        raise ErrorHabilidad(f"No tengo «{nombre}» en {lenguaje}." + (f" Lo tengo en: {', '.join(otros)}." if otros else ""))
    n, r = min(candidatos, key=lambda x: (0 if x[0] in claves else 1, len(x[0]), len(x[1])))
    ruta = os.path.join(GITHUB, r)
    codigo = _limpiar_codigo(open(ruta, encoding="utf-8", errors="replace").read(), lenguaje)
    licencia = _REPOS[lenguaje][2]
    ctx.lenguaje_actual = lenguaje
    ctx.ultima_intencion, ctx.tema_actual = "algoritmo", nombre
    ext = {"Python": "python", "C": "c", "C++": "cpp", "Java": "java", "JavaScript": "javascript", "PHP": "php"}[lenguaje]
    aviso = (" Ojo: es GPL-3.0; si lo copias en un proyecto tuyo, ese proyecto debe ser GPL también."
             if licencia.startswith("GPL") else "")
    texto = (f"{nombre.capitalize()} en {lenguaje} (de TheAlgorithms, {r.split('/', 2)[-1]}, licencia {licencia}):\n\n"
             f"```{ext}\n{codigo}\n```{aviso}")
    return Respuesta(texto, voz=f"Te dejo en pantalla {nombre} en {lenguaje}, sacado de TheAlgorithms.{aviso}")


# --- chistes: pyjokes --------------------------------------------------------------------------------------

_chistes = None


def chistes():
    global _chistes
    if _chistes is None:
        _chistes = []
        try:
            arbol = ast.parse(open(os.path.join(GITHUB, "pyjokes", "pyjokes", "jokes_es.py"), encoding="utf-8").read())
            for nodo in ast.walk(arbol):
                if isinstance(nodo, ast.List):
                    _chistes += [e.value for e in nodo.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
        except (OSError, SyntaxError):
            pass
    return _chistes


@habilidad("chiste", "contarte un chiste de programadores", "cuéntame un chiste")
def chiste(ctx):
    cs = chistes()
    if not cs:
        raise ErrorHabilidad("No tengo chistes cargados.")
    usados = getattr(ctx, "chistes_usados", set())
    libres = [c for c in cs if c not in usados] or cs
    c = random.choice(libres) if getattr(ctx, "variar", False) else libres[0]
    usados.add(c)
    ctx.chistes_usados = usados
    return c


# --- libros: learnxinyminutes → tu biblioteca --------------------------------------------------------------

GUIAS = {   # archivo en learnxinyminutes/es: (título del libro, cómo empiezan sus comentarios)
    "php.md": ("PHP", ("//", "#")), "javascript.md": ("JavaScript", ("//",)), "typescript.md": ("TypeScript", ("//",)),
    "c.md": ("C", ("//",)), "c++.md": ("C++", ("//",)), "csharp.md": ("C#", ("//",)), "java.md": ("Java", ("//",)),
    "kotlin.md": ("Kotlin", ("//",)), "go.md": ("Go", ("//",)), "rust.md": ("Rust", ("//",)), "dart.md": ("Dart", ("//",)),
    "swift.md": ("Swift", ("//",)), "bash.md": ("Bash", ("#",)), "python.md": ("Python", ("#",)), "ruby.md": ("Ruby", ("#",)),
    "sql.md": ("SQL", ("--",)), "lua.md": ("Lua", ("--",)), "html.md": ("HTML", ("<!--",)), "css.md": ("CSS", ("/*",)),
    "git.md": ("Git", ("#",)), "docker.md": ("Docker", ("#",)), "json.md": ("JSON", ("//",)), "markdown.md": ("Markdown", ("<!--",)),
    "vim.md": ("Vim", ('"',)), "tmux.md": ("tmux", ("#",)), "make.md": ("Make", ("#",)), "powershell.md": ("PowerShell", ("#",)),
}


def _comentario(linea, marcas):
    s = linea.strip()
    for m in marcas + ("/*", "*", "*/"):
        if s.startswith(m) and not (m == "*" and re.match(r"^\*\w", s)):
            texto = s[len(m):].strip().rstrip("*/").strip(" /*#-<!>")
            return texto
    return None


def guia_a_libro(md, titulo, marcas):
    """Una guía de learnxinyminutes («código con comentarios») → libro: los comentarios como texto, el código
    sangrado (así la biblioteca lo reconoce como ejemplo), y los rótulos («/// Tipos ///») como capítulos."""
    md = re.sub(r"(?s)\A---\n.*?\n---\n", "", md)
    salida = [f"# Aprende {titulo} en Y minutos", "",
              f"Guía de {titulo} de learnxinyminutes.com, traducida por su comunidad (licencia CC BY-SA 3.0).", ""]
    en_codigo, parrafo, codigo = False, [], []

    def soltar():
        if parrafo:
            t = " ".join(parrafo).strip()
            if t:
                salida.extend([t if t.endswith((".", ":", "?", "!")) else t + ".", ""])
            parrafo.clear()
        if codigo:
            while codigo and not codigo[-1].strip():
                codigo.pop()
            salida.extend(["    " + l for l in codigo] + [""])
            codigo.clear()
    for linea in md.splitlines():
        if linea.strip().startswith("```"):
            soltar()
            en_codigo = not en_codigo
            continue
        if not en_codigo:
            if linea.startswith("#"):
                soltar()
                salida.extend(["## " + linea.lstrip("# ").strip(), ""])
            elif linea.strip():
                parrafo.append(linea.strip())
            else:
                soltar()
            continue
        c = _comentario(linea, marcas)
        if c is not None:
            if codigo:
                soltar()
            rotulo = re.fullmatch(r"[\W_]*(?:\d+[.)]?\s*)?([A-ZÁÉÍÓÚÑa-záéíóúñ][\w\sáéíóúñ,/()&-]{2,50}?)[\W_]*", c)
            if rotulo and len(c.split()) <= 6 and not c.endswith((".", ",", ":")) and re.match(r"^[\W_]{3,}|.*[\W_]{3,}$",
                                                                                                   linea.strip()):
                salida.extend(["## " + rotulo.group(1).strip(), ""])
            elif c:
                parrafo.append(c)
        elif linea.strip():
            if parrafo:
                soltar()
            codigo.append(linea.rstrip())
        else:
            soltar()
    soltar()
    return re.sub(r"\n{3,}", "\n\n", "\n".join(salida)).strip() + "\n"


@habilidad("importar_guias", "añadir a tu biblioteca las guías de programación de GitHub (learnxinyminutes)",
           "importa las guías de programación", accion=True)
def importar_guias(ctx):
    origen = os.path.join(GITHUB, "learnxinyminutes", "es")
    if not os.path.isdir(origen):
        raise ErrorHabilidad("No tengo descargadas las guías de learnxinyminutes (A.R.I.S/datos/github).")
    destino = ctx.biblioteca.carpeta if ctx.biblioteca else config.BIBLIOTECA
    os.makedirs(destino, exist_ok=True)
    hechas = []
    for archivo, (titulo, marcas) in GUIAS.items():
        r = os.path.join(origen, archivo)
        if not os.path.isfile(r):
            continue
        libro = guia_a_libro(open(r, encoding="utf-8").read(), titulo, marcas)
        with open(os.path.join(destino, f"Aprende {titulo}.md"), "w", encoding="utf-8") as f:
            f.write(libro)
        hechas.append(titulo)
    if ctx.biblioteca:
        ctx.biblioteca.sincronizar_en_fondo()
    return Respuesta(f"Añadí {len(hechas)} guías a tu biblioteca: {', '.join(hechas)}. Las estoy leyendo; en unos minutos "
                     "podrás preguntarme por ellas («cómo se define una función en PHP»).",
                     voz=f"Añadí {len(hechas)} guías de programación a tu biblioteca. Las estoy leyendo.")
