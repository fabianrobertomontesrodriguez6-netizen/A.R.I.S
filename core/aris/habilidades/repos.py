"""Tus repositorios: hacer commit (con aprobación), subir los cambios (con aprobación), ver qué cambiaste,
y entender un proyecto: de qué va, en qué está hecho, dónde se define algo y buscar dentro.

El mensaje del commit se propone a partir de los cambios reales (sin LLM): «Añade login.php; actualiza index.php».
Nada se hace sin que lo apruebes: el commit y el push son de nivel rojo.
"""
import os
import re
import subprocess
from collections import Counter

from ..texto import clave, plano
from . import ROJO, ErrorHabilidad, Respuesta, habilidad

_EXT = {".py": "Python", ".php": "PHP", ".js": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript", ".jsx": "JavaScript",
        ".c": "C", ".h": "C", ".cpp": "C++", ".hpp": "C++", ".cc": "C++", ".cs": "C#", ".java": "Java", ".kt": "Kotlin",
        ".go": "Go", ".rs": "Rust", ".rb": "Ruby", ".html": "HTML", ".css": "CSS", ".scss": "CSS", ".sql": "SQL",
        ".sh": "Bash", ".gd": "GDScript", ".lua": "Lua", ".swift": "Swift", ".dart": "Dart", ".vue": "Vue"}
_IGNORAR = {".git", "node_modules", "vendor", "__pycache__", "venv", ".venv", "bin", "obj", "build", "dist", ".godot",
            ".idea", ".vscode", "target", "Library", "Temp", "third_party", "thirdparty", "external", "extern", "deps",
            "Generated", "generated", "packages"}
_GENERADO = re.compile(r"\.pb\.|_pb2\.py$|\.g\.cs$|\.designer\.cs$|\.min\.(?:js|css)$|generated", re.I)


def _git(ctx, carpeta, *args, timeout=20):
    """git de verdad (sin pasar por el sistema falso de las pruebas: es solo lectura o va aprobado)."""
    try:
        r = subprocess.run(["git", "-C", carpeta, *args], capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ErrorHabilidad(f"No pude usar git: {e}") from None
    return r.returncode, (r.stdout + r.stderr).rstrip()      # rstrip: «git status» empieza con espacios útiles


def _proyecto(ctx, nombre=None):
    """La carpeta de la que hablamos: la nombrada, la de trabajo o el último proyecto abierto."""
    if nombre and not re.fullmatch(r"(?i)\s*(?:este|el|mi|del|de este)?\s*(?:proyecto|repo|repositorio|codigo)?\s*", plano(nombre)):
        n = re.sub(r"(?i)^(?:el |mi |del |de |este )?(?:proyecto |repo |repositorio )?", "", nombre.strip())
        if os.path.isdir(os.path.expanduser(n)):
            return os.path.abspath(os.path.expanduser(n))
        from .proyectos import _buscar_proyecto
        return _buscar_proyecto(ctx, n)
    c = ctx.memoria.ajuste("carpeta_trabajo")
    if c and os.path.isdir(c):
        return c
    raise ErrorHabilidad("¿En qué proyecto? Dime «abre el proyecto X» o «trabajo en /ruta» y vuelve a pedírmelo.")


def _raiz_git(ctx, carpeta):
    rc, salida = _git(ctx, carpeta, "rev-parse", "--show-toplevel")
    if rc != 0:
        raise ErrorHabilidad(f"{os.path.basename(carpeta)} no es un repositorio git, así que no hay commits que hacer ni "
                             "cambios que contar. Si quieres uno, en su carpeta: git init.")
    return salida.splitlines()[-1]


def _cambios(ctx, raiz):
    rc, salida = _git(ctx, raiz, "status", "--porcelain=v1", "-uall")
    filas = []
    for l in salida.splitlines():
        if len(l) < 4:
            continue
        estado, ruta = l[:2], l[3:].strip('"')
        if " -> " in ruta:
            ruta = ruta.split(" -> ")[1]
        tipo = "nuevo" if "?" in estado or "A" in estado else "borrado" if "D" in estado else \
            "renombrado" if "R" in estado else "cambiado"
        filas.append((tipo, ruta))
    return filas


def mensaje_commit(cambios):
    """Un mensaje claro a partir de los cambios: «Añade login.php y estilos.css; actualiza index.php»."""
    grupos = {"nuevo": [], "cambiado": [], "borrado": [], "renombrado": []}
    for tipo, ruta in cambios:
        grupos[tipo].append(os.path.basename(ruta))

    def lista(xs):
        xs = sorted(set(xs))
        if len(xs) > 3:
            return f"{', '.join(xs[:2])} y {len(xs) - 2} archivos más"
        return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " y " + xs[-1]
    partes = []
    for tipo, verbo in (("nuevo", "Añade"), ("cambiado", "Actualiza"), ("renombrado", "Renombra"), ("borrado", "Elimina")):
        if grupos[tipo]:
            partes.append(f"{verbo if not partes else verbo.lower()} {lista(grupos[tipo])}")
    return "; ".join(partes) or "Cambios"


def _preparar_commit(ctx, proyecto=None, mensaje=None):
    raiz = _raiz_git(ctx, _proyecto(ctx, proyecto))
    cambios = _cambios(ctx, raiz)
    if not cambios:
        raise ErrorHabilidad(f"No hay cambios que guardar en {os.path.basename(raiz)}.")
    mensaje = (mensaje or "").strip(" «»\"'") or mensaje_commit(cambios)
    return ({"raiz": raiz, "mensaje": mensaje},
            f"hacer commit en {os.path.basename(raiz)} de {len(cambios)} archivo{'s' if len(cambios) > 1 else ''} "
            f"con el mensaje «{mensaje}»")


@habilidad("git_commit", "hacer commit de tus cambios", "haz commit", nivel=ROJO, preparar=_preparar_commit)
def git_commit(ctx, raiz=None, mensaje=None, proyecto=None):
    if not raiz:
        params, _ = _preparar_commit(ctx, proyecto, mensaje)
        raiz, mensaje = params["raiz"], params["mensaje"]
    rc, salida = _git(ctx, raiz, "add", "-A")
    if rc != 0:
        raise ErrorHabilidad(f"git add falló: {salida[-200:]}")
    rc, salida = _git(ctx, raiz, "commit", "-m", mensaje)
    if rc != 0:
        if "user.email" in salida or "Please tell me who you are" in salida:
            raise ErrorHabilidad("Git no sabe tu nombre: en una terminal escribe "
                                 "git config --global user.name \"Tu nombre\" y git config --global user.email tu@correo")
        raise ErrorHabilidad(f"git commit falló: {salida[-200:]}")
    _, h = _git(ctx, raiz, "rev-parse", "--short", "HEAD")
    return f"Commit hecho en {os.path.basename(raiz)} ({h}): «{mensaje}». Di «sube los cambios» para hacer push."


def _preparar_push(ctx, proyecto=None):
    raiz = _raiz_git(ctx, _proyecto(ctx, proyecto))
    rc, remotos = _git(ctx, raiz, "remote")
    if not remotos.strip():
        raise ErrorHabilidad(f"{os.path.basename(raiz)} no tiene un repositorio remoto (GitHub…) al que subir.")
    _, rama = _git(ctx, raiz, "branch", "--show-current")
    return {"raiz": raiz}, f"subir (push) la rama {rama} de {os.path.basename(raiz)} a {remotos.split()[0]}"


@habilidad("git_push", "subir tus commits al repositorio remoto", "sube los cambios", nivel=ROJO, preparar=_preparar_push)
def git_push(ctx, raiz=None, proyecto=None):
    raiz = raiz or _preparar_push(ctx, proyecto)[0]["raiz"]
    rc, salida = _git(ctx, raiz, "push", timeout=90)
    if rc != 0:
        raise ErrorHabilidad(f"El push falló: {salida[-250:]}")
    return f"Cambios subidos: {os.path.basename(raiz)}."


@habilidad("git_estado", "contarte qué has cambiado en un proyecto", "qué cambié hoy")
def git_estado(ctx, proyecto=None, cuando=None):
    raiz = _raiz_git(ctx, _proyecto(ctx, proyecto))
    nombre = os.path.basename(raiz)
    cambios = _cambios(ctx, raiz)
    desde = "midnight" if plano(cuando or "hoy") in ("hoy", "") else "yesterday.midnight" if "ayer" in plano(cuando) else "1 week ago"
    _, log = _git(ctx, raiz, "log", f"--since={desde}", "--pretty=format:%h %ad %s", "--date=format:%H:%M")
    lineas = [f"En {nombre}:"]
    if log.strip():
        lineas.append("Commits " + ("de hoy" if desde == "midnight" else "recientes") + ":")
        lineas += [f"- {l}" for l in log.splitlines()[:10]]
    else:
        lineas.append("Ningún commit " + ("hoy." if desde == "midnight" else "en ese tiempo."))
    if cambios:
        c = Counter(t for t, _ in cambios)
        lineas.append(f"Sin guardar: {len(cambios)} archivo{'s' if len(cambios) > 1 else ''} "
                      f"({', '.join(f'{n} {t}' + ('s' if n > 1 else '') for t, n in c.items())}):")
        lineas += [f"- {t}: {r}" for t, r in cambios[:12]]
        lineas.append(f"Mensaje que propondría: «{mensaje_commit(cambios)}». Di «haz commit» para guardarlos.")
    else:
        lineas.append("No hay cambios sin guardar.")
    return "\n".join(lineas)


# --- entender un proyecto --------------------------------------------------------------------------------

def _archivos(raiz, maximo=4000):
    salida = []
    for carpeta, subs, archivos in os.walk(raiz):
        subs[:] = [d for d in subs if d not in _IGNORAR and d.lower() not in _IGNORAR and not d.startswith(".")]
        for a in archivos:
            salida.append(os.path.join(carpeta, a))
            if len(salida) >= maximo:
                return salida
    return salida


@habilidad("proyecto_info", "contarte de qué va un proyecto", "de qué va el proyecto CoopLANDsII")
def proyecto_info(ctx, proyecto=None):
    raiz = _proyecto(ctx, proyecto)
    nombre = os.path.basename(raiz)
    archivos = _archivos(raiz)
    lenguajes = Counter(_EXT[os.path.splitext(a)[1].lower()] for a in archivos
                        if os.path.splitext(a)[1].lower() in _EXT and not _GENERADO.search(a))
    propios = [a for a in archivos if not _GENERADO.search(a)]
    lineas = [f"{nombre}: {'más de ' if len(archivos) >= 4000 else ''}{len(archivos)} archivos."]
    if lenguajes:
        lineas.append("Hecho en: " + ", ".join(f"{l} ({n})" for l, n in lenguajes.most_common(5)) + ".")
    especiales = {"project.godot": "un juego de Godot", "package.json": "un proyecto de Node.js", "composer.json":
                  "un proyecto PHP con Composer", "requirements.txt": "un proyecto Python", "pyproject.toml": "un proyecto Python",
                  "Cargo.toml": "un proyecto Rust", "CMakeLists.txt": "un proyecto C/C++ con CMake", "pom.xml": "un proyecto Java (Maven)",
                  "go.mod": "un proyecto Go", "Dockerfile": "con Docker"}
    tipos = [v for k, v in especiales.items() if os.path.exists(os.path.join(raiz, k))] + \
            [v for k, v in (("*.csproj", "un proyecto C# (.NET)"), ("*.sln", "una solución de Visual Studio"))
             if any(a.endswith(k[1:]) for a in archivos)]
    if tipos:
        lineas.append("Parece " + " y ".join(dict.fromkeys(tipos)) + ".")
    readme = next((os.path.join(raiz, f) for f in os.listdir(raiz) if f.lower().startswith("readme")), None)
    if readme:
        try:
            texto = open(readme, encoding="utf-8", errors="replace").read()
        except OSError:
            texto = ""
        parrafos = [p.strip() for p in re.split(r"\n\s*\n", re.sub(r"(?m)^#+\s*", "", texto)) if p.strip()
                    and not p.strip().startswith(("![", "[!", "<", "```"))]
        if parrafos:
            lineas.append("Según su README: " + " ".join(parrafos[:2])[:500])
    if os.path.isdir(os.path.join(raiz, ".git")):
        _, ultimo = _git(ctx, raiz, "log", "-1", "--pretty=format:%s (%ar)")
        if ultimo:
            lineas.append(f"Último commit: {ultimo}.")
    grandes = sorted((a for a in propios if os.path.splitext(a)[1].lower() in _EXT), key=os.path.getsize, reverse=True)[:5]
    if grandes:
        lineas.append("Archivos de código principales: " + ", ".join(os.path.relpath(a, raiz) for a in grandes) + ".")
    from .codigo import fijar_carpeta_trabajo
    fijar_carpeta_trabajo(ctx, raiz)
    return Respuesta("\n".join(lineas), voz=" ".join(lineas[:3]))


_DEFINE = {   # cómo se define algo en cada lenguaje
    "Python": r"^\s*(?:async\s+)?(?:def|class)\s+{n}\b", "PHP": r"\b(?:function|class|interface|trait)\s+{n}\b",
    "JavaScript": r"\b(?:function\s+{n}\b|class\s+{n}\b|(?:const|let|var)\s+{n}\s*=)", "TypeScript": r"\b(?:function|class|interface|type)\s+{n}\b",
    "C": r"^\s*[\w\*\s]+\b{n}\s*\([^;]*$", "C++": r"(?:^\s*[\w:\*&<>\s]+\b{n}\s*\([^;]*$|\b(?:class|struct)\s+{n}\b)",
    "C#": r"\b(?:class|struct|interface|enum|void|public|private|protected|static)[^;=]*\b{n}\s*[\({:<]",
    "Java": r"\b(?:class|interface|enum|void|public|private|protected|static)[^;=]*\b{n}\s*[\({<]",
    "GDScript": r"^\s*(?:func|class_name|class|signal|var|const)\s+{n}\b", "Go": r"^\s*(?:func|type)\s+(?:\([^)]*\)\s*)?{n}\b",
    "Rust": r"\b(?:fn|struct|enum|trait|impl)\s+{n}\b", "Bash": r"^\s*(?:function\s+)?{n}\s*\(\)",
}


@habilidad("codigo_definicion", "decirte dónde se define algo en tu proyecto", "dónde se define la clase Jugador", requiere=True)
def codigo_definicion(ctx, nombre, proyecto=None):
    raiz = _proyecto(ctx, proyecto)
    n = re.escape(nombre.strip(" ()«»\"'`").split()[-1])
    hallados = []
    for a in _archivos(raiz):
        lenguaje = _EXT.get(os.path.splitext(a)[1].lower())
        if lenguaje not in _DEFINE:
            continue
        patron = re.compile(_DEFINE[lenguaje].format(n=n), re.I if lenguaje in ("PHP",) else 0)
        try:
            for i, l in enumerate(open(a, encoding="utf-8", errors="replace"), 1):
                if patron.search(l):
                    hallados.append((os.path.relpath(a, raiz), i, l.strip()[:120]))
        except OSError:
            continue
    if not hallados:
        return f"No encuentro dónde se define «{nombre}» en {os.path.basename(raiz)}. Di «busca {nombre} en el proyecto»."
    ctx.ultimos_resultados = [os.path.join(raiz, r) for r, _, _ in hallados]
    ctx.ultimo_error = {"archivo": os.path.join(raiz, hallados[0][0]), "linea": hallados[0][1]}
    texto = f"«{nombre}» se define en:\n" + "\n".join(f"- {r}, línea {i}: {l}" for r, i, l in hallados[:10])
    return Respuesta(texto, voz=f"Se define en {hallados[0][0]}, línea {hallados[0][1]}.")


@habilidad("codigo_buscar", "buscar un texto dentro de tu proyecto", "busca conectar en el proyecto", requiere=True)
def codigo_buscar(ctx, texto, proyecto=None):
    raiz = _proyecto(ctx, proyecto)
    q = texto.strip(" «»\"'`")
    hallados = []
    for a in _archivos(raiz):
        if os.path.splitext(a)[1].lower() not in _EXT and not a.endswith((".md", ".txt", ".json", ".xml", ".yml", ".yaml", ".tscn")):
            continue
        try:
            for i, l in enumerate(open(a, encoding="utf-8", errors="replace"), 1):
                if q.lower() in l.lower():
                    hallados.append((os.path.relpath(a, raiz), i, l.strip()[:110]))
        except OSError:
            continue
        if len(hallados) > 200:
            break
    if not hallados:
        return f"«{q}» no aparece en {os.path.basename(raiz)}."
    porarchivo = Counter(r for r, _, _ in hallados)
    texto = (f"«{q}» aparece {len(hallados)} veces en {len(porarchivo)} archivos de {os.path.basename(raiz)}:\n"
             + "\n".join(f"- {r}, línea {i}: {l}" for r, i, l in hallados[:12]))
    return Respuesta(texto, voz=f"Aparece {len(hallados)} veces en {len(porarchivo)} archivos. Te lo dejo en pantalla.")
