"""Registro de habilidades: lo que ARIS sabe hacer, cada una con su nivel de permiso."""
from dataclasses import dataclass
from typing import Callable, Optional

VERDE = "verde"         # lo hace sola
AMARILLO = "amarillo"   # lo hace y avisa
ROJO = "rojo"           # espera aprobación


class Respuesta(str):
    """Texto para la pantalla que puede llevar una versión distinta para la voz (sin código,
    sin rutas, sin citas largas)."""

    def __new__(cls, texto, voz=None):
        r = super().__new__(cls, texto)
        r.voz = voz
        return r


class ErrorHabilidad(Exception):
    """Fallo esperado; su mensaje se le dice tal cual al usuario."""


@dataclass
class Habilidad:
    nombre: str
    fn: Callable
    nivel: str
    descripcion: str        # en infinitivo: "abrir un programa o archivo"
    ejemplo: str
    requiere: bool          # necesita parámetros
    accion: bool            # se anota en el registro de acciones
    preparar: Optional[Callable]


def variar(ctx, opciones, **datos):
    """Una forma de decirlo, para no sonar siempre igual. En las pruebas, siempre la primera."""
    import random
    elegida = random.choice(opciones) if getattr(ctx, "variar", False) else opciones[0]
    return elegida.format(**datos)


def seguir_en_fondo(ctx):
    """La habilidad deja el trabajo en otro hilo (un video, un entrenamiento…): su tarea sigue «en curso»
    al responder. Devuelve cerrar(estado, detalle) para apuntar cómo acabó: hecha, fallida o cancelada."""
    tid = getattr(ctx, "tarea_actual", None)
    ctx.tarea_en_fondo = True

    def cerrar(estado="hecha", detalle=None):
        if tid:
            ctx.memoria.tarea_cerrar(tid, estado, detalle and str(detalle)[:300])
    return cerrar


REGISTRO = {}


def habilidad(nombre, descripcion, ejemplo, nivel=VERDE, requiere=False, accion=False,
              preparar=None):
    def deco(fn):
        REGISTRO[nombre] = Habilidad(nombre, fn, nivel, descripcion, ejemplo, requiere,
                                     accion or nivel != VERDE, preparar)
        return fn
    return deco


# Cada módulo registra sus habilidades al importarse.
from . import (archivos, basicas, codigo, conversacion, correo, equipo, escritorio, github, libros, mapa,  # noqa: E402,F401
               idiomas, persona, plantillas, proyectos, repos, saber, tareas, utiles, videos, web,
               documentos, ia_externa, progreso, trabajo, cartas, paginas)
