"""«mídete»: ARIS se hace sus dos exámenes de comprensión y apunta la nota (para ver sus avances).

- Examen fijo (tests/frases_reales.txt) y examen honesto de frases nuevas (tests/frases_nuevas.txt, nunca se usa
  para ajustar). Objetivo de Fabián (2 dic 2026): 100 %, o al menos un 98 %, en los dos.
- Cada nota se guarda en el ajuste «examenes» (las últimas 200) y en el registro, para ver la evolución.
"""
import json
import logging
import time

from . import Respuesta, habilidad

log = logging.getLogger("aris")
OBJETIVO = 98.0


def examen(ctx):
    from ..aprendizaje import FRASES_NUEVAS, leer_frases, medir
    fijo = medir(ctx, leer_frases())
    nuevas = medir(ctx, leer_frases(FRASES_NUEVAS))
    return fijo, nuevas


def _pct(bien, total):
    return 100.0 * bien / total if total else 0.0


@habilidad("examinarse", "hacerme mis dos exámenes de comprensión y decirte la nota", "mídete")
def examinarse(ctx):
    (b1, t1, f1), (b2, t2, f2) = examen(ctx)
    p1, p2 = _pct(b1, t1), _pct(b2, t2)
    historial = json.loads(ctx.memoria.ajuste("examenes") or "[]")
    historial.append({"fecha": time.strftime("%Y-%m-%d %H:%M"), "fijo": [b1, t1], "nuevas": [b2, t2]})
    ctx.memoria.ajustar("examenes", json.dumps(historial[-200:]))
    log.info("examen: fijo %d/%d (%.1f %%), frases nuevas %d/%d (%.1f %%)", b1, t1, p1, b2, t2, p2)
    aprobado = p1 >= OBJETIVO and p2 >= OBJETIVO
    antes = historial[-2] if len(historial) > 1 else None
    cambio = ""
    if antes:
        a1, a2 = _pct(*antes["fijo"]), _pct(*antes["nuevas"])
        cambio = f" La vez anterior ({antes['fecha']}): {a1:.0f} % y {a2:.0f} %."
    fallos = "".join(f"\n- «{f}»: esperaba {e}, entendí {o}" for f, e, o in (f1 + f2)[:8])
    texto = (f"Examen fijo: {b1}/{t1} ({p1:.1f} %). Frases nuevas: {b2}/{t2} ({p2:.1f} %). " +
             ("Aprobado: llego al 98 %." if aprobado else f"Aún no llego al {OBJETIVO:.0f} % en los dos.") + cambio +
             (f"\nFallos:{fallos}" if fallos else ""))
    return Respuesta(texto, voz=f"Saqué un {p1:.0f} por ciento en el examen fijo y un {p2:.0f} en las frases nuevas. " +
                     ("Aprobado." if aprobado else "Todavía no llego al noventa y ocho."))
