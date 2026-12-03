"""Diario de descartes: lo que ARIS tira al aprender de la IA, y volver a intentarlo.

Pedido de Fabián (2 dic 2026): que ARIS apunte en un diario lo que desecha al entrenarse con la IA (Groq) y que lo
reentrene después («reentrena lo que descartaste»), recalibrando de paso su red neuronal.

Qué se tira y qué se hace con ello:
- **examen**: frases que coinciden con los exámenes. Se apuntan (cuántas y alguna de muestra) pero NUNCA se
  reentrenan: el examen tiene que seguir siendo honesto.
- **repetidas / largas**: ya eran ejemplos suyos o pasan de 120 letras. Solo se cuentan.
- **sin_json / sin_llegar**: órdenes para las que la IA no dio frases (respuesta rota o se acabó el límite gratuito).
  Al reentrenar se le vuelven a pedir a la IA solo esas.
- **rechazada**: la tanda entera se tiró porque la red con ella empeoraba en un examen. Al reentrenar se prueba
  otra vez y, si el examen FIJO empeora, se quitan las frases que lo rompen (las de la orden que confundió, o las
  más parecidas a la frase rota) y se prueba de nuevo, hasta 3 rondas. El examen de frases nuevas solo decide si
  se acepta: no se mira qué frases falla, para que siga siendo honesto.
  Una frase que fracasa en 3 reentrenos se desecha del todo (queda en el diario).

Archivos (en datos/ia/, fuera de git):
- diario-descartes.md: el diario para leer (una entrada por tanda y por reentreno).
- descartes.json: lo pendiente de reentrenar ({"frases": [[frase, orden, motivo, fecha, intentos]],
  "ordenes": [orden, …]}).
"""
import json
import logging
import os
import re
import threading
import time

from . import config
from .texto import plano

log = logging.getLogger("aris")
CARPETA = os.path.join(config.DATOS_PROYECTO, "ia")
DIARIO = os.path.join(CARPETA, "diario-descartes.md")
PENDIENTES = os.path.join(CARPETA, "descartes.json")
RONDAS = 3                  # rondas de quitar culpables por reentreno
MAX_INTENTOS = 3            # reentrenos fallidos antes de desechar una frase del todo
_cerrojo = threading.Lock()

MOTIVOS = {"examen": "coincidían con un examen (no se reentrenan nunca)", "repetidas": "ya eran ejemplos míos",
           "largas": "demasiado largas", "sin_json": "la IA no dio una respuesta válida",
           "sin_llegar": "no llegué a pedirlas (límite de la IA)", "rechazada": "empeoraban un examen"}


# --- leer y guardar --------------------------------------------------------------------------------------

def cargar():
    try:
        with open(PENDIENTES, encoding="utf-8") as f:
            d = json.load(f)
        return {"frases": [list(x) for x in d.get("frases", [])], "ordenes": list(d.get("ordenes", []))}
    except (OSError, ValueError):
        return {"frases": [], "ordenes": []}


def _guardar(d):
    os.makedirs(CARPETA, exist_ok=True)
    tmp = PENDIENTES + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, PENDIENTES)


def escribir(titulo, lineas):
    """Añade una entrada al diario."""
    os.makedirs(CARPETA, exist_ok=True)
    nuevo = not os.path.exists(DIARIO)
    with open(DIARIO, "a", encoding="utf-8") as f:
        if nuevo:
            f.write("# Diario de descartes de ARIS\n\nLo que tiré al aprender de la IA y qué pasó al reentrenarlo.\n")
        f.write(f"\n## {time.strftime('%Y-%m-%d %H:%M')} — {titulo}\n\n")
        for linea in lineas:
            f.write(f"- {linea}\n")


def resumen():
    """(frases pendientes, órdenes pendientes, {motivo: n})."""
    d = cargar()
    motivos = {}
    for x in d["frases"]:
        motivos[x[2]] = motivos.get(x[2], 0) + 1
    return len(d["frases"]), len(d["ordenes"]), motivos


def ultimas_entradas(n=3):
    try:
        with open(DIARIO, encoding="utf-8") as f:
            texto = f.read()
    except OSError:
        return []
    return [e.strip() for e in texto.split("\n## ")[1:]][-n:]


# --- apuntar lo que se tira -------------------------------------------------------------------------------

def anotar_generacion(notas):
    """Lo que generar() tiró al pedir frases (notas: examen, repetidas, largas, sin_json, sin_llegar)."""
    with _cerrojo:
        d = cargar()
        for e in notas.get("sin_json", []) + notas.get("sin_llegar", []):
            if e not in d["ordenes"]:
                d["ordenes"].append(e)
        _guardar(d)
    lineas = []
    if notas.get("examen"):
        muestra = ", ".join(f"«{f}»" for f, _ in notas["examen"][:3])
        lineas.append(f"{len(notas['examen'])} {MOTIVOS['examen']}: {muestra}")
    for clave in ("repetidas", "largas"):
        if notas.get(clave):
            lineas.append(f"{notas[clave]} {MOTIVOS[clave]}")
    for clave in ("sin_json", "sin_llegar"):
        if notas.get(clave):
            lineas.append(f"{len(notas[clave])} órdenes sin frases, porque {MOTIVOS[clave]}: "
                          + ", ".join(notas[clave][:12]) + (" …" if len(notas[clave]) > 12 else "")
                          + ". Se las vuelvo a pedir al reentrenar.")
    if lineas:
        escribir("frases que tiré al pedirlas a la IA", lineas)


def anotar_rechazo(pares, resultado, rotas):
    """La tanda entera se tiró porque empeoraba un examen: se guarda para reentrenarla."""
    ahora = time.strftime("%Y-%m-%d %H:%M")
    with _cerrojo:
        d = cargar()
        ya = {(x[0], x[1]) for x in d["frases"]}
        for f, e in pares:
            if (f, e) not in ya:
                d["frases"].append([f, e, "rechazada", ahora, 0])
        _guardar(d)
    f, n = resultado["fijo"], resultado["nuevas"]
    lineas = [f"Tiré las {len(pares)} frases de la tanda: examen fijo {f[0]} → {f[1]} de {f[2]}, "
              f"frases nuevas {n[0]} → {n[1]} de {n[2]}.", "Las guardo para reentrenarlas («reentrena lo que descartaste»)."]
    if rotas:
        lineas.append("Frases del examen fijo que dejé de entender: "
                      + "; ".join(f"«{fr}» (esperaba {esp}, entendí {obt})" for fr, esp, obt in rotas[:8]))
    escribir("tanda de la IA rechazada", lineas)


def importar_tanda_vieja(memoria):
    """La tanda que se rechazó antes de existir el diario (sigue en datos/ia/entrenamiento.json): una sola vez."""
    from . import ia
    if memoria.ajuste("descartes_importado") == "1" or memoria.ajuste("usar_ia") == "1":
        return 0
    memoria.ajustar("descartes_importado", "1")
    try:
        with open(ia.CACHE, encoding="utf-8") as f:
            pares = [tuple(p) for p in json.load(f)["pares"]]
        r = json.loads(memoria.ajuste("ia_resumen") or "{}")
    except (OSError, ValueError, KeyError):
        return 0
    if not pares or r.get("aceptada") is not False or "fijo" not in r:
        return 0
    anotar_rechazo(pares, r, [])
    return len(pares)


# --- reentrenar lo descartado y recalibrar la red ---------------------------------------------------------

def _palabras(f):
    return set(re.findall(r"[a-z0-9ñ]+", plano(f).lower()))


def _parecidas(frase, candidatos, umbral=0.5):
    w = _palabras(frase)
    salida = set()
    for c in candidatos:
        v = _palabras(c[0])
        if w and v and len(w & v) / len(w | v) >= umbral:
            salida.add(c)
    return salida


def culpables(rotas, candidatos):
    """Qué frases candidatas quitar porque rompen el examen fijo: las de la orden que confundió y, si la red dejó
    de ver una orden («nada»), las más parecidas a la frase rota."""
    malas = {obt for _, _, obt in rotas if obt not in ("nada", "macro")}
    quitar = {c for c in candidatos if c[1] in malas}
    for frase, _, obt in rotas:
        if obt in ("nada", "macro"):
            quitar |= _parecidas(frase, candidatos)
    return quitar


def reentrenar(nucleo, al_terminar=None, abrir=None):
    """Reentrena con lo descartado y recalibra la red: entrena una red nueva con todo (lo de siempre + lo
    descartado), se examina y quita culpables hasta 3 rondas. Solo se queda con la red si no empeora en ninguno de
    los dos exámenes. Devuelve el resumen (None si ya estaba aprendiendo)."""
    from . import aprendizaje, ia
    from .aprendizaje import FRASES_NUEVAS, TOLERANCIA, leer_frases, medir
    from .cerebro import Cerebro
    if not aprendizaje._trabajando.acquire(blocking=False):
        return None
    m = nucleo.memoria
    try:
        importar_tanda_vieja(m)
        d = cargar()
        fijo, nuevas = leer_frases(), leer_frases(FRASES_NUEVAS)
        r = {"regeneradas": 0, "probadas": 0, "aceptadas": 0, "quitadas": 0, "desechadas": 0, "aceptada": None}
        lineas = []
        # 1. Las órdenes que se quedaron sin frases: pedírselas otra vez a la IA (solo esas).
        if d["ordenes"] and ia.configurada():
            notas = {}
            try:
                nuevos = ia.generar(nucleo, abrir=abrir, etiquetas=list(d["ordenes"]), notas=notas, guardar=False)
                r["regeneradas"] = len(nuevos)
                with _cerrojo:
                    d = cargar()
                    hechas = set(notas.get("pedidas", []))
                    d["ordenes"] = [e for e in d["ordenes"] if e not in hechas]
                    ya = {(x[0], x[1]) for x in d["frases"]}
                    ahora = time.strftime("%Y-%m-%d %H:%M")
                    d["frases"] += [[f, e, "regenerada", ahora, 0] for f, e in nuevos if (f, e) not in ya]
                    _guardar(d)
                anotar_generacion(notas)
                lineas.append(f"Le pedí otra vez a la IA las órdenes que se quedaron sin frases: {len(nuevos)} frases.")
            except ia.SinIA as e:
                lineas.append(f"No pude pedir a la IA las {len(d['ordenes'])} órdenes sin frases: {e}")
        candidatos = {(x[0], x[1]) for x in d["frases"]}
        r["probadas"] = len(candidatos)
        base = nucleo.pares_entrenamiento()
        a_fijo, a_nuevas = medir(nucleo, fijo), medir(nucleo, nuevas)
        r["fijo"], r["nuevas"] = [a_fijo[0], a_fijo[0], len(fijo)], [a_nuevas[0], a_nuevas[0], len(nuevas)]
        if not candidatos:
            lineas.append(f"No tenía nada descartado. Mi red está al día: examen fijo {a_fijo[0]}/{len(fijo)}, "
                          f"frases nuevas {a_nuevas[0]}/{len(nuevas)}.")
            r["aceptada"] = None
        else:
            antes_mal = {f for f, _, _ in a_fijo[2]}
            quitadas = set()
            for ronda in range(1, RONDAS + 1):
                cand = Cerebro(nucleo.sentido, nucleo.carpeta_cerebro, nucleo.biblioteca)
                cand.entrenar(base + sorted(candidatos))
                d_fijo, d_nuevas = medir(nucleo, fijo, cand), medir(nucleo, nuevas, cand)
                r["fijo"][1], r["nuevas"][1] = d_fijo[0], d_nuevas[0]
                ok = d_fijo[0] >= a_fijo[0] - TOLERANCIA * len(fijo) and d_nuevas[0] >= a_nuevas[0]
                lineas.append(f"Ronda {ronda}: {len(candidatos)} frases; examen fijo {a_fijo[0]} → {d_fijo[0]}, "
                              f"frases nuevas {a_nuevas[0]} → {d_nuevas[0]}" + (": me la quedo." if ok else "."))
                if ok:
                    break
                rotas = [x for x in d_fijo[2] if x[0] not in antes_mal]
                quitar = culpables(rotas, candidatos)
                if rotas:
                    lineas.append("  Rompían: " + "; ".join(f"«{f}» ({esp} → {obt})" for f, esp, obt in rotas[:6]))
                if not quitar:
                    lineas.append("  No encuentro qué frases lo empeoran sin mirar el examen honesto: paro aquí.")
                    break
                quitadas |= quitar
                candidatos -= quitar
                lineas.append(f"  Quito {len(quitar)} frases de las órdenes que confundí.")
                cand = None
                if not candidatos:
                    break
            r["aceptada"] = bool(ok and candidatos)
            with _cerrojo:
                d = cargar()
                if r["aceptada"]:
                    ia.guardar_aceptadas(m, sorted(candidatos))
                    with nucleo._lock:
                        nucleo.clasificador = cand
                    r["aceptadas"] = len(candidatos)
                    fallidas = quitadas
                else:
                    fallidas = quitadas | candidatos
                restantes = []
                for x in d["frases"]:
                    clave = (x[0], x[1])
                    if r["aceptada"] and clave in candidatos:
                        continue
                    if clave in fallidas:
                        x[4] += 1
                        if x[4] >= MAX_INTENTOS:
                            r["desechadas"] += 1
                            continue
                    restantes.append(x)
                d["frases"] = restantes
                _guardar(d)
            r["quitadas"] = len(quitadas)
            if r["aceptada"]:
                lineas.append(f"Me quedo con {r['aceptadas']} frases y con la red recalibrada.")
            else:
                lineas.append("No me quedo con nada: la red recalibrada empeoraba. Lo intento otro día.")
            if r["desechadas"]:
                lineas.append(f"Desecho del todo {r['desechadas']} frases que ya fallaron {MAX_INTENTOS} veces.")
        pend = cargar()
        r["pendientes"] = len(pend["frases"])
        r["ordenes_pendientes"] = len(pend["ordenes"])
        lineas.append(f"Quedan pendientes {r['pendientes']} frases y {r['ordenes_pendientes']} órdenes sin frases.")
        escribir("reentreno de lo descartado y recalibración de la red", lineas)
        m.ajustar("descartes_resumen", json.dumps(r))
        log.info("descartes: %s", r)
        if al_terminar:
            al_terminar(r)
        return r
    except Exception:
        log.exception("fallo al reentrenar lo descartado")
        return None
    finally:
        aprendizaje._trabajando.release()
