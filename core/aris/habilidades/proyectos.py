"""Proyectos de programación: dónde viven, crearlos con plantilla y abrirlos en el editor."""
import os
import re
from datetime import datetime

from .. import config
from ..texto import clave
from . import AMARILLO, ErrorHabilidad, habilidad

LENGUAJES = {"python": "python", "c++": "cpp", "c mas mas": "cpp", "cpp": "cpp", "c sharp": "csharp",
             "c#": "csharp", "csharp": "csharp", "c": "c"}
EDITORES = {"visual studio code": "code", "vscode": "code", "vs code": "code", "code": "code",
            "kate": "kate", "geany": "geany"}

_GITIGNORE = {"python": "__pycache__/\n*.pyc\n.venv/\n", "cpp": "{exe}\n*.o\n", "c": "{exe}\n*.o\n",
              "csharp": "bin/\nobj/\n"}


def _plantilla(lenguaje, nombre, exe):
    hoy = datetime.now().strftime("%d/%m/%Y")
    if lenguaje == "python":
        return {"main.py": f'"""{nombre}."""\n\n\ndef main():\n    print("Hola desde {nombre}")\n\n\n'
                           f'if __name__ == "__main__":\n    main()\n',
                "README.md": f"# {nombre}\n\nCreado por ARIS el {hoy}.\n\n```\npython3 main.py\n```\n"}
    if lenguaje in ("cpp", "c"):
        cpp = lenguaje == "cpp"
        fuente = "main.cpp" if cpp else "main.c"
        codigo = (f'#include <iostream>\n\nint main() {{\n    std::cout << "Hola desde {nombre}\\n";\n'
                  f'    return 0;\n}}\n') if cpp else \
                 (f'#include <stdio.h>\n\nint main(void) {{\n    printf("Hola desde {nombre}\\n");\n'
                  f'    return 0;\n}}\n')
        comp, flags = ("$(CXX)", "$(CXXFLAGS)") if cpp else ("$(CC)", "$(CFLAGS)")
        make = (("CXX ?= g++\nCXXFLAGS ?= -std=c++17 -Wall -Wextra -O2\n" if cpp else
                 "CC ?= gcc\nCFLAGS ?= -std=c11 -Wall -Wextra -O2\n")
                + f"\n{exe}: {fuente}\n\t{comp} {flags} -o $@ $<\n\n.PHONY: run clean\n"
                f"run: {exe}\n\t./{exe}\n\nclean:\n\trm -f {exe}\n")
        return {fuente: codigo, "Makefile": make,
                "README.md": f"# {nombre}\n\nCreado por ARIS el {hoy}.\n\n```\nmake run\n```\n"}
    if lenguaje == "csharp":
        return {f"{exe}.csproj": '<Project Sdk="Microsoft.NET.Sdk">\n  <PropertyGroup>\n'
                                 '    <OutputType>Exe</OutputType>\n    <TargetFramework>net10.0</TargetFramework>\n'
                                 '    <ImplicitUsings>enable</ImplicitUsings>\n    <Nullable>enable</Nullable>\n'
                                 '  </PropertyGroup>\n</Project>\n',
                "Program.cs": f'Console.WriteLine("Hola desde {nombre}");\n',
                "README.md": f"# {nombre}\n\nCreado por ARIS el {hoy}.\n\n```\ndotnet run\n```\n"}
    raise ErrorHabilidad(f"No tengo plantilla para {lenguaje}.")


def raiz_proyectos(ctx):
    """Tu carpeta de proyectos. Si no me la dijiste, la busco en el disco donde estoy (PROYECTOS, Proyectos…)."""
    guardada = ctx.memoria.ajuste("proyectos")
    if guardada and os.path.isdir(config.reubicar(guardada)):
        return config.reubicar(guardada)
    # La guardada ya no existe (otro disco, otro usuario): la de la unidad donde estoy
    for n in ("PROYECTOS", "Proyectos", "proyectos") if ctx.memoria.ruta == config.BASE_DATOS else ():
        if os.path.isdir(os.path.join(config.UNIDAD, n)):
            return os.path.join(config.UNIDAD, n)
    return os.path.join(ctx.raiz_busqueda, "Proyectos")


def abrir_en_editor(ctx, ruta):
    editor = ctx.memoria.ajuste("editor")
    for e in ([editor] if editor else []) + ["code", "kate", "geany"]:
        if ctx.sistema.existe(e):
            ctx.sistema.lanzar([e, ruta])
            return e
    ctx.sistema.lanzar(["xdg-open", ruta])
    return "el gestor de archivos"


@habilidad("proyectos_ruta", "recordar dónde guardas tus proyectos",
           "mis proyectos están en /media/disco/PROYECTOS", requiere=True, accion=True)
def proyectos_ruta(ctx, ruta):
    r = os.path.abspath(os.path.expanduser(ruta.strip()))
    if not os.path.isdir(r):
        raise ErrorHabilidad(f"No existe la carpeta {r}.")
    ctx.memoria.ajustar("proyectos", r)
    if not config.en_la_unidad(r):
        return (f"Entendido: tus proyectos están en {r}. Ojo: no está en el disco donde vivo ({config.UNIDAD}), así "
                "que si me llevas a otro PC no los encontraré. Mejor ponlos en mi mismo disco.")
    return f"Entendido: tus proyectos están en {r}."


@habilidad("editor_ajuste", "elegir tu editor de código", "mi editor es kate", requiere=True,
           accion=True)
def editor_ajuste(ctx, editor):
    e = EDITORES.get(clave(editor))
    if not e or not ctx.sistema.existe(e):
        raise ErrorHabilidad(f"No tengo «{editor}». Puedo usar: "
                             + ", ".join(sorted({v for v in EDITORES.values() if ctx.sistema.existe(v)})))
    ctx.memoria.ajustar("editor", e)
    return f"A partir de ahora abro el código con {editor}."


@habilidad("crear_proyecto", "crear un proyecto de programación",
           "crea un proyecto de python llamado calculadora", nivel=AMARILLO, requiere=True)
def crear_proyecto(ctx, nombre, lenguaje=None):
    leng = "python" if not lenguaje else \
        LENGUAJES.get(lenguaje.lower().strip()) or LENGUAJES.get(clave(lenguaje))
    if not leng:
        raise ErrorHabilidad("Sé crear proyectos de Python, C, C++ y C#.")
    nombre = nombre.strip(" .,")
    carpeta = re.sub(r"[^\w\-]+", "_", nombre).strip("_")
    if not carpeta:
        raise ErrorHabilidad("Dime un nombre para el proyecto.")
    exe = re.sub(r"[^A-Za-z0-9_]", "", carpeta) or "programa"
    if leng == "csharp":
        exe = exe[:1].upper() + exe[1:]
    raiz = raiz_proyectos(ctx)
    ruta = os.path.join(raiz, carpeta)
    if os.path.exists(ruta):
        raise ErrorHabilidad(f"Ya existe {ruta}. Di «abre el proyecto {nombre}».")
    os.makedirs(ruta)
    archivos = _plantilla(leng, nombre, exe)
    archivos[".gitignore"] = _GITIGNORE[leng].format(exe=exe)
    for nombre_archivo, contenido in archivos.items():
        with open(os.path.join(ruta, nombre_archivo), "w", encoding="utf-8") as f:
            f.write(contenido)
    if ctx.sistema.existe("git"):
        ctx.sistema.ejecutar(["git", "init", "-q", ruta])
    editor = abrir_en_editor(ctx, ruta)
    legible = {"python": "Python", "cpp": "C++", "c": "C", "csharp": "C#"}[leng]
    return (f"Proyecto de {legible} creado en {ruta} y abierto en {editor}.",
            {"tipo": "borrar_carpeta", "ruta": ruta})


def _buscar_proyecto(ctx, nombre):
    raiz = raiz_proyectos(ctx)
    if not os.path.isdir(raiz):
        raise ErrorHabilidad(f"No existe {raiz}. Dime «mis proyectos están en …».")
    k = clave(nombre).replace(" ", "")
    dirs = [d for d in os.listdir(raiz) if os.path.isdir(os.path.join(raiz, d)) and not d.startswith(".")]
    exactos = [d for d in dirs if clave(d).replace(" ", "") == k]
    parecidos = exactos or [d for d in dirs if k and k in clave(d).replace(" ", "")]
    if not parecidos:
        raise ErrorHabilidad(f"No encontré ningún proyecto «{nombre}» en {raiz}.")
    if len(parecidos) > 1:
        raise ErrorHabilidad("¿Cuál?\n" + "\n".join(f"- {d}" for d in sorted(parecidos)))
    return os.path.join(raiz, parecidos[0])


@habilidad("abrir_proyecto", "abrir un proyecto en el editor", "abre el proyecto aris", requiere=True,
           accion=True)
def abrir_proyecto(ctx, nombre):
    ruta = _buscar_proyecto(ctx, nombre)
    from .codigo import fijar_carpeta_trabajo
    fijar_carpeta_trabajo(ctx, ruta)
    editor = abrir_en_editor(ctx, ruta)
    return f"Abriendo {os.path.basename(ruta)} en {editor}."


@habilidad("proyectos", "listar tus proyectos", "qué proyectos tengo")
def proyectos(ctx):
    raiz = raiz_proyectos(ctx)
    if not os.path.isdir(raiz):
        return f"Aún no sé dónde están tus proyectos. Dime «mis proyectos están en …»."
    dirs = sorted((d for d in os.listdir(raiz) if os.path.isdir(os.path.join(raiz, d))
                   and not d.startswith(".")),
                  key=lambda d: -os.path.getmtime(os.path.join(raiz, d)))
    if not dirs:
        return f"No hay proyectos en {raiz}."
    return f"Tus proyectos en {raiz} (los más recientes primero):\n" + "\n".join(f"- {d}" for d in dirs[:15])
