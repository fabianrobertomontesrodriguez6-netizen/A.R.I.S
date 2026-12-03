"""Buscar archivos y mandarlos a la papelera."""
import os
import re
import time

from ..intenciones import ORDINALES
from ..texto import clave, plano
from . import ROJO, ErrorHabilidad, habilidad

_IGNORAR = {"node_modules", "__pycache__", "venv", "snap", "proc", "sys"}


def buscar_en_disco(ctx, nombre, limite=10, presupuesto=4.0):
    """Archivos y carpetas cuyo nombre contiene todas las palabras pedidas."""
    palabras = clave(nombre).split()
    if not palabras:
        return []
    fin = time.monotonic() + presupuesto
    encontrados = []
    for carpeta, subcarpetas, archivos in os.walk(ctx.raiz_busqueda):
        subcarpetas[:] = [d for d in subcarpetas if not d.startswith(".") and d not in _IGNORAR]
        for n in subcarpetas + archivos:
            k = clave(n)
            if all(p in k for p in palabras):
                encontrados.append(os.path.join(carpeta, n))
                if len(encontrados) >= limite:
                    return encontrados
        if time.monotonic() > fin:
            break
    return encontrados


def listar_resultados(ctx, rutas, titulo):
    ctx.ultimos_resultados = list(rutas)
    lineas = [f"{i}. {r}" for i, r in enumerate(rutas, 1)]
    return f"{titulo}:\n" + "\n".join(lineas) + "\nDi «abre el 1» para abrir uno."


def resolver_ruta(ctx, texto):
    """De lo que dijo el usuario a una ruta real y única."""
    ruta = os.path.expanduser(texto.strip())
    if os.path.isabs(ruta) and os.path.lexists(ruta):
        return os.path.abspath(ruta)
    encontrados = buscar_en_disco(ctx, texto)
    if not encontrados:
        raise ErrorHabilidad(f"No encontré «{texto}».")
    if len(encontrados) > 1:
        raise ErrorHabilidad(
            listar_resultados(ctx, encontrados, f"Hay varios «{texto}», dime la ruta completa"))
    return encontrados[0]


@habilidad("buscar", "buscar un archivo o carpeta", "busca el archivo presupuesto", requiere=True)
def buscar(ctx, nombre):
    encontrados = buscar_en_disco(ctx, nombre)
    if not encontrados:
        return f"No encontré nada llamado «{nombre}»."
    return listar_resultados(ctx, encontrados, f"Encontré {len(encontrados)}")


@habilidad("abrir_resultado", "abrir un resultado de la última búsqueda", "abre el 2",
           requiere=True, accion=True)
def abrir_resultado(ctx, n):
    k = plano(n).lower()
    formato = {"pdf": (".pdf",), "word": (".docx", ".doc", ".odt"), "docx": (".docx",), "odt": (".odt",)}.get(k)
    if formato:                                  # «la de pdf» después de «hay varios: el .docx y el .pdf»
        ruta = next((r for r in ctx.ultimos_resultados if r.lower().endswith(formato)), None)
        if not ruta:
            raise ErrorHabilidad(f"En la última búsqueda no hay ninguno en {k.upper() if k != 'word' else 'Word'}.")
        from .trabajo import abrir_archivo
        return abrir_archivo(ctx, ruta)
    i = ORDINALES.get(k) or int(k)
    if not 1 <= i <= len(ctx.ultimos_resultados):
        raise ErrorHabilidad("No tengo ese número en la última búsqueda.")
    ruta = ctx.ultimos_resultados[i - 1]
    ctx.sistema.lanzar(["xdg-open", ruta])
    return f"Abriendo {ruta}."


_LO_QUE_CREASTE = re.compile(r"^(?:el |ese |este )?(?:proyecto )?(?:que (?:creaste|acabas de crear|hiciste|has creado)"
                             r"|ultimo proyecto(?: que creaste)?)$")


def _creado_por_mi(ctx, ruta):
    """«el proyecto que creaste» → la carpeta del último proyecto que creé."""
    if not _LO_QUE_CREASTE.match(plano(ruta).lower().strip()):
        return None
    r = ctx.memoria.ultima_reversa("crear_proyecto")
    if not r or not os.path.isdir(r.get("ruta", "")):
        raise ErrorHabilidad("No recuerdo ningún proyecto creado por mí que siga existiendo.")
    return r["ruta"]


def _preparar_papelera(ctx, ruta):
    real = _creado_por_mi(ctx, ruta) or resolver_ruta(ctx, ruta)
    from .proyectos import raiz_proyectos
    permitidas = [os.path.abspath(ctx.raiz_busqueda), os.path.abspath(raiz_proyectos(ctx))]
    if not any(real != r and real.startswith(r + os.sep) for r in permitidas):
        raise ErrorHabilidad(f"No toco nada fuera de tu carpeta personal ni de tus proyectos: {real}")
    return {"ruta": real}, f"mover a la papelera {real}"


@habilidad("papelera", "mandar un archivo a la papelera", "borra el archivo borrador viejo",
           nivel=ROJO, requiere=True, preparar=_preparar_papelera)
def papelera(ctx, ruta):
    if not os.path.lexists(ruta):
        raise ErrorHabilidad(f"Ya no existe {ruta}.")
    rc, salida = ctx.sistema.ejecutar(["gio", "trash", ruta])
    if rc != 0:
        raise ErrorHabilidad(f"No pude mandarlo a la papelera: {salida}")
    return f"He mandado a la papelera {ruta}.", {"tipo": "restaurar_papelera", "ruta": ruta}


def _preparar_vaciar(ctx):
    return {}, "vaciar la papelera (lo que hay dentro se borra para siempre)"


@habilidad("papelera_vaciar", "vaciar la papelera", "vacía la papelera", nivel=ROJO,
           preparar=_preparar_vaciar)
def papelera_vaciar(ctx):
    rc, salida = ctx.sistema.ejecutar(["gio", "trash", "--empty"])
    if rc != 0:
        raise ErrorHabilidad(f"No pude vaciar la papelera: {salida}")
    return "Papelera vaciada."
