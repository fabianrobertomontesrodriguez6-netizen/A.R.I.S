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


REGISTRO = {}


def habilidad(nombre, descripcion, ejemplo, nivel=VERDE, requiere=False, accion=False,
              preparar=None):
    def deco(fn):
        REGISTRO[nombre] = Habilidad(nombre, fn, nivel, descripcion, ejemplo, requiere,
                                     accion or nivel != VERDE, preparar)
        return fn
    return deco


from . import archivos, basicas, codigo, conversacion, equipo, libros, mapa, proyectos, saber  # noqa: E402,F401  (se registran al importarse)
