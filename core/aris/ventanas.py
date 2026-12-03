"""Las ventanas del escritorio (X11), con python-xlib: sin instalar nada en el sistema.

  lista()                       [{id, titulo, clase, pid}] de las ventanas abiertas
  activa()                      la ventana que tiene el foco
  esperar_nueva(antes, …)       espera a que aparezca una ventana que no estaba (la del programa que acabo de abrir)
  pantalla_completa(v)          la pone a pantalla completa (lo mismo que F11, para cualquier programa)
  maximizar(v), enfocar(v), cerrar(v)
"""
import os
import time

try:
    from Xlib import X, display as _display, protocol
except ImportError:          # sin python-xlib (o sin X11): las habilidades lo dicen claro
    X = _display = protocol = None


class SinVentanas(Exception):
    pass


def _d():
    if _display is None:
        raise SinVentanas("Falta python-xlib (ver instalar.sh).")
    if not os.environ.get("DISPLAY"):
        os.environ["DISPLAY"] = ":0"
    try:
        return _display.Display()
    except Exception as e:
        raise SinVentanas(f"No puedo hablar con el escritorio: {e}") from None


def _prop(d, w, nombre, tipo=None):
    try:
        p = w.get_full_property(d.intern_atom(nombre), tipo if tipo is not None else X.AnyPropertyType)
        return p.value if p else None
    except Exception:
        return None


def _texto(v):
    if v is None:
        return ""
    return v.decode("utf-8", "replace") if isinstance(v, bytes) else str(v)


def lista():
    d = _d()
    try:
        raiz = d.screen().root
        ids = _prop(d, raiz, "_NET_CLIENT_LIST") or []
        salida = []
        for i in ids:
            w = d.create_resource_object("window", i)
            titulo = _texto(_prop(d, w, "_NET_WM_NAME") or _prop(d, w, "WM_NAME"))
            clase = _texto(_prop(d, w, "WM_CLASS")).split("\x00")
            pid = _prop(d, w, "_NET_WM_PID")
            salida.append({"id": int(i), "titulo": titulo, "clase": " ".join(c for c in clase if c).lower(),
                           "pid": int(pid[0]) if pid is not None and len(pid) else None})
        return salida
    finally:
        d.close()


def activa():
    d = _d()
    try:
        v = _prop(d, d.screen().root, "_NET_ACTIVE_WINDOW")
        i = int(v[0]) if v is not None and len(v) else None
    finally:
        d.close()
    return next((w for w in lista() if w["id"] == i), None)


def esperar_nueva(antes, parecido=None, tiempo=12.0):
    """La primera ventana que no estaba en `antes` (ids). `parecido`: texto que tenga en título o clase, o una función
    que diga si es la buena."""
    fin = time.monotonic() + tiempo
    while time.monotonic() < fin:
        nuevas = [w for w in lista() if w["id"] not in antes]
        if callable(parecido):
            nuevas = [w for w in nuevas if parecido(w)] or nuevas
        elif parecido:
            p = parecido.lower()
            nuevas = [w for w in nuevas if p in w["titulo"].lower() or p in w["clase"]] or nuevas
        if nuevas:
            time.sleep(0.6)          # que termine de mapearse antes de tocarla
            return nuevas[-1]
        time.sleep(0.3)
    return None


def _mensaje(wid, tipo, datos):
    d = _d()
    try:
        raiz = d.screen().root
        w = d.create_resource_object("window", wid)
        ev = protocol.event.ClientMessage(window=w, client_type=d.intern_atom(tipo),
                                          data=(32, (list(datos) + [0] * 5)[:5]))
        raiz.send_event(ev, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
        d.flush()
    finally:
        d.close()


def _estado(wid, *estados, quitar=False):
    d = _d()
    try:
        atomos = [d.intern_atom(e) for e in estados] + [0]
    finally:
        d.close()
    _mensaje(wid, "_NET_WM_STATE", [0 if quitar else 1, atomos[0], atomos[1] if len(atomos) > 2 else 0, 1])


def pantalla_completa(v, quitar=False):
    _estado(v["id"], "_NET_WM_STATE_FULLSCREEN", quitar=quitar)


def maximizar(v):
    _estado(v["id"], "_NET_WM_STATE_MAXIMIZED_VERT", "_NET_WM_STATE_MAXIMIZED_HORZ")


def enfocar(v):
    _mensaje(v["id"], "_NET_ACTIVE_WINDOW", [2, X.CurrentTime if X else 0, 0])


def cerrar(v):
    _mensaje(v["id"], "_NET_CLOSE_WINDOW", [X.CurrentTime if X else 0, 2])


def buscar(texto):
    """Ventanas cuyo título o programa contiene el texto."""
    t = (texto or "").lower()
    return [w for w in lista() if t and (t in w["titulo"].lower() or t in w["clase"])]
