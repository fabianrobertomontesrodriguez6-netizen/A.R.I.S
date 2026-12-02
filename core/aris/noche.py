"""Trabajo nocturno: con el PC quieto, ARIS repasa lo que no entendió durante el día, pone al día
la biblioteca (libros nuevos, búsqueda por significado, mapa de conceptos) y al día siguiente
te pregunta por sus dudas."""
import logging
import threading
import time
from datetime import date, datetime

from .intenciones import EJEMPLOS

log = logging.getLogger("aris")
MACRO = "macro:"
INACTIVO = 20 * 60          # segundos sin hablarle antes de ponerse a trabajar
_trabajando = threading.Lock()


def toca(nucleo, ahora=None):
    """Una vez al día, a partir de las 2 de la madrugada y con el PC sin usar un rato.
    Si el PC estuvo apagado de noche, lo hace en el primer rato libre del día."""
    ahora = ahora or datetime.now()
    hecho = nucleo.memoria.ajuste("ultima_noche")
    return (ahora.hour >= 2 and hecho != date.today().isoformat()
            and time.monotonic() - nucleo.ultimo_uso > INACTIVO and not _trabajando.locked())


def preparar_dudas(nucleo):
    """Agrupa las frases no entendidas que significan lo mismo y busca qué orden pudo ser cada una."""
    m = nucleo.memoria
    nuevas = m.dudas("nueva") + m.dudas("saltada")
    if not nuevas:
        return 0
    grupos = []
    sentido = nucleo.sentido
    vecs = sentido.frases([d["clave"] for d in nuevas]) if sentido else None
    for i, d in enumerate(nuevas):
        for g in grupos:
            j = g[0]
            parecidas = (float(vecs[i] @ vecs[j]) >= 0.85) if vecs is not None else d["clave"] == nuevas[j]["clave"]
            if parecidas:
                g.append(i)
                break
        else:
            grupos.append([i])
    for g in grupos:
        miembros = [nuevas[i] for i in g]
        rep = max(miembros, key=lambda d: d["veces"])
        for d in miembros:
            if d is not rep:
                m.duda_cambiar(d["id"], "agrupada")
        m.duda_cambiar(rep["id"], "lista", sugerencia=_sugerir(nucleo, rep["frase"]),
                       veces=sum(d["veces"] for d in miembros))
    return len(grupos)


def _sugerir(nucleo, frase):
    """La orden más parecida, aunque no llegue al umbral para hacerla sin preguntar."""
    etq, sim = nucleo.clasificador.clasificar(frase)
    if not etq or sim < 0.40:
        return None
    if etq.startswith(MACRO):
        return {"intencion": etq, "comando": etq[len(MACRO):]}
    nombre, _, valor = etq.partition("/")
    from .intenciones import PARAMETRO_FIJO
    fijos = {PARAMETRO_FIJO[nombre]: valor} if valor else {}
    if nucleo._faltan(nombre, fijos) or not EJEMPLOS.get(etq):
        return None
    return {"intencion": etq, "comando": EJEMPLOS[etq][0]}


def trabajo_nocturno(nucleo):
    if not _trabajando.acquire(blocking=False):
        return
    try:
        inicio = time.time()
        n = preparar_dudas(nucleo)
        b = nucleo.biblioteca
        if b:
            b.sincronizar()
            b.vectorizar()
            mapa = getattr(nucleo, "mapa", None)
            if mapa:
                if not mapa.al_dia():
                    mapa.construir(nucleo.memoria.todos_los_hechos())
                else:
                    mapa.anadir_hechos(nucleo.memoria.todos_los_hechos())
        from .cerebro import redactor_al_dia
        redactor_al_dia(nucleo)                 # el redactor, al día con los libros
        nucleo.memoria.ajustar("ultima_noche", date.today().isoformat())
        log.info("trabajo nocturno hecho en %.0f s: %d dudas preparadas", time.time() - inicio, n)
    except Exception:
        log.exception("fallo en el trabajo nocturno")
    finally:
        _trabajando.release()


def en_fondo(nucleo):
    threading.Thread(target=trabajo_nocturno, args=(nucleo,), daemon=True).start()
