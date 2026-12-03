"""Protocolo de mensajes entre procesos: un objeto JSON por línea (UTF-8).

Cada mensaje: {"id", "tipo", "origen", "datos"} y, si responde a otro, "re".
"""
import json
import uuid

TIPOS = {
    "texto_oido",            # audio/ui -> core   {"texto"}
    "decir",                 # core -> audio/ui   {"texto"}
    "estado",                # cualquiera         {"estado": reposo|escuchando|pensando|hablando}
    "aviso",                 # core -> ui         {"texto", "habilidad"}
    "pedir_aprobacion",      # core -> ui         {"pendiente", "descripcion", "habilidad"}
    "pendiente_cerrado",     # core -> ui         {"pendiente", "estado": aprobado|rechazado}
    "respuesta_aprobacion",  # ui -> core         {"pendiente", "aprobado"}
    "evento_sensor",         # sensores -> core   {"sensor", ...}
    "accion_root",           # core -> root       {"accion", "parametros"}
    "resultado",             # root -> core       {"ok", "salida"}
    "error",                 # cualquiera         {"texto"}
    "contexto",              # core -> ui         {"carpeta", "archivo", "tema", "pista"}: dónde está mirando ARIS
    "plan",                  # core -> ui         {"frase", "hecho": a|b, "a": [pasos], "b": [pasos] | None}
    "pedir_contexto",        # ui -> core         {}: la ventana se acaba de conectar
    "codigo",                # core -> ui         {"archivo", "autor": ARIS|Fabián|Claude, "accion", "mas", "menos",
                             #                     "lineas": [diff]}: un archivo de código que se escribió
}


class ErrorProtocolo(ValueError):
    pass


def crear(tipo, origen, datos=None, re=None):
    if tipo not in TIPOS:
        raise ErrorProtocolo(f"tipo desconocido: {tipo}")
    m = {"id": uuid.uuid4().hex[:12], "tipo": tipo, "origen": origen, "datos": datos or {}}
    if re:
        m["re"] = re
    return m


def codificar(m):
    return (json.dumps(m, ensure_ascii=False) + "\n").encode("utf-8")


def decodificar(linea):
    if isinstance(linea, bytes):
        linea = linea.decode("utf-8", "replace")
    try:
        m = json.loads(linea)
    except json.JSONDecodeError as e:
        raise ErrorProtocolo(f"JSON inválido: {e}") from None
    if not isinstance(m, dict) or m.get("tipo") not in TIPOS:
        raise ErrorProtocolo("mensaje sin tipo válido")
    if not isinstance(m.get("datos", {}), dict):
        raise ErrorProtocolo("'datos' debe ser un objeto")
    m.setdefault("id", uuid.uuid4().hex[:12])
    m.setdefault("origen", "desconocido")
    m.setdefault("datos", {})
    return m
