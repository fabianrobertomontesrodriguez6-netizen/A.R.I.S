"""ARIS mira cómo trabaja Claude Code con Fabián (pedido de Fabián, 3 dic 2026: «la dejo abierta y ella monitorea lo
que te pido, cómo lo haces y lo que respondes; si te observa ve cómo haces las cosas paso a paso»).

Lee los registros locales de Claude Code (~/.claude/projects/*/*.jsonl) según se escriben y saca **lecciones**:
el pedido de Fabián, los pasos que dio Claude (qué herramienta, para qué, en qué archivo) y lo que respondió al final.
- Las salidas de las herramientas no se guardan (pueden llevar datos personales o secretos); solo la descripción de
  cada paso, el archivo y, si es código, el código escrito.
- Cada archivo que Claude escribe o edita se ve en el panel «Código» de la ventana (autor «Claude»).
- Si Claude escribe HTML o CSS, ARIS saca de la página sus piezas y se las aprende (`editar_web.piezas_de_archivo`).
- «Qué aprendiste de Claude», «cómo hizo Claude lo de los lectores» → `buscar`.
"""
import glob
import json
import logging
import os
import re
import threading
import time

from . import config

log = logging.getLogger("aris")
CARPETA = os.path.join(config.DATOS_PROYECTO, "aprendiz")
LECCIONES = os.path.join(CARPETA, "lecciones.jsonl")
ESTADO = os.path.join(CARPETA, "posiciones.json")
REGISTROS = os.path.expanduser("~/.claude/projects")
_SECRETOS = re.compile(r"(?i)(api[_-]?key|token|password|contrase[nñ]a|secret|clave)\s*[:=]\s*\S+")


def _limpio(t, n):
    return _SECRETOS.sub(r"\1: ***", re.sub(r"\s+", " ", t or "")).strip()[:n]


def _paso(nombre, entrada):
    """Una línea que diga qué hizo Claude con esa herramienta."""
    e = entrada or {}
    archivo = e.get("file_path") or e.get("notebook_path") or e.get("path")
    que = e.get("description") or ""
    if nombre == "Bash":
        que = que or _limpio(e.get("command"), 120)
    elif nombre in ("Write", "Edit"):
        que = f"{'escribió' if nombre == 'Write' else 'editó'} {os.path.basename(archivo or '')}"
    elif nombre == "Read":
        que = f"leyó {os.path.basename(archivo or '')}"
    elif nombre in ("Grep", "Glob"):
        que = f"buscó «{_limpio(e.get('pattern'), 60)}»"
    elif nombre == "Agent":
        que = "delegó: " + _limpio(e.get("description") or e.get("prompt"), 100)
    elif not que:
        que = _limpio(json.dumps(e, ensure_ascii=False), 100)
    return {"herramienta": nombre, "que": _limpio(que, 160), **({"archivo": archivo} if archivo else {})}


class Aprendiz:
    """Mira los registros de Claude cada 3 s. `al_codigo(ruta, antes, despues, accion)` y `al_leccion(leccion)`."""

    def __init__(self, al_codigo=None, al_leccion=None, al_pieza=None):
        self.al_codigo, self.al_leccion, self.al_pieza = al_codigo, al_leccion, al_pieza
        self.posiciones = {}
        try:
            with open(ESTADO, encoding="utf-8") as f:
                self.posiciones = json.load(f)
        except (OSError, ValueError):
            pass
        self.actual = {}            # registro -> lección en curso
        self.parar = threading.Event()
        self.hilo = None

    def empezar(self):
        if self.hilo and self.hilo.is_alive():
            return False
        # Lo de antes de empezar a mirar no cuenta: empieza por el final de cada registro.
        for r in self._registros():
            self.posiciones.setdefault(r, os.path.getsize(r))
        self.parar.clear()
        self.hilo = threading.Thread(target=self._bucle, daemon=True, name="aprendiz-claude")
        self.hilo.start()
        return True

    def detener(self):
        self.parar.set()
        for r in list(self.actual):
            self._cerrar(r)

    @property
    def activo(self):
        return bool(self.hilo and self.hilo.is_alive() and not self.parar.is_set())

    def _registros(self):
        hace = time.time() - 6 * 3600
        return [r for r in glob.glob(os.path.join(REGISTROS, "*", "*.jsonl")) if os.path.getmtime(r) > hace]

    def _bucle(self):
        while not self.parar.wait(3):
            try:
                for r in self._registros():
                    self._leer(r)
                for r, l in list(self.actual.items()):
                    if time.time() - l["ultimo"] > 600:      # 10 min sin nada: la lección se da por acabada
                        self._cerrar(r)
                os.makedirs(CARPETA, exist_ok=True)
                with open(ESTADO, "w", encoding="utf-8") as f:
                    json.dump(self.posiciones, f)
            except Exception:                   # noqa: BLE001 — que un registro raro no la deje ciega
                log.exception("aprendiz: fallo leyendo los registros de Claude")

    def _leer(self, registro):
        pos = self.posiciones.get(registro, 0)
        tam = os.path.getsize(registro)
        if tam <= pos:
            self.posiciones[registro] = min(pos, tam)
            return
        with open(registro, "rb") as f:
            f.seek(pos)
            datos = f.read(tam - pos)
        fin = datos.rfind(b"\n")
        if fin < 0:
            return
        self.posiciones[registro] = pos + fin + 1
        for linea in datos[:fin].splitlines():
            try:
                self._evento(registro, json.loads(linea))
            except (ValueError, KeyError, TypeError):
                continue

    def _evento(self, registro, d):
        if d.get("isSidechain") or d.get("type") not in ("user", "assistant"):
            return
        contenido = (d.get("message") or {}).get("content")
        partes = [{"type": "text", "text": contenido}] if isinstance(contenido, str) else contenido or []
        if d["type"] == "user":
            textos = [p.get("text", "") for p in partes if p.get("type") == "text"]
            texto = "\n".join(t for t in textos if t and not t.lstrip().startswith("<"))
            if texto.strip() and not d.get("isMeta"):
                self._cerrar(registro)
                self.actual[registro] = {"pedido": _limpio(texto, 600), "pasos": [], "respuesta": "",
                                         "archivos": [], "inicio": time.time(), "ultimo": time.time(),
                                         "sesion": os.path.basename(registro)[:8],
                                         "proyecto": os.path.basename(os.path.dirname(registro))}
            return
        l = self.actual.get(registro)
        for p in partes:
            if p.get("type") == "text" and l:
                l["respuesta"] = _limpio(p.get("text"), 1500)
                l["ultimo"] = time.time()
            elif p.get("type") == "tool_use":
                paso = _paso(p.get("name"), p.get("input"))
                if l:
                    l["pasos"].append(paso)
                    l["ultimo"] = time.time()
                    if paso.get("archivo") and p.get("name") in ("Write", "Edit"):
                        l["archivos"] = list(dict.fromkeys(l["archivos"] + [paso["archivo"]]))
                self._codigo(p.get("name"), p.get("input") or {}, l)

    def _codigo(self, nombre, e, leccion):
        ruta = e.get("file_path")
        if nombre not in ("Write", "Edit") or not ruta:
            return
        if nombre == "Write":
            antes, despues = "", e.get("content") or ""
        else:
            antes, despues = e.get("old_string") or "", e.get("new_string") or ""
        accion = (leccion or {}).get("pedido", "")[:120]
        if self.al_codigo:
            self.al_codigo(ruta, antes, despues, ("Escribió el archivo" if nombre == "Write" else "Editó") +
                           (f" · para: «{accion}»" if accion else ""))
        if ruta.endswith((".html", ".htm")) and self.al_pieza:
            self.al_pieza(ruta)

    def _cerrar(self, registro):
        l = self.actual.pop(registro, None)
        if not l or not (l["pasos"] or l["respuesta"]):
            return
        l["fin"] = time.time()
        os.makedirs(CARPETA, exist_ok=True)
        with open(LECCIONES, "a", encoding="utf-8") as f:
            f.write(json.dumps(l, ensure_ascii=False) + "\n")
        if self.al_leccion:
            self.al_leccion(l)


def lecciones(n=500):
    try:
        with open(LECCIONES, encoding="utf-8") as f:
            lineas = f.readlines()[-n:]
    except OSError:
        return []
    salida = []
    for x in lineas:
        try:
            salida.append(json.loads(x))
        except ValueError:
            pass
    return salida


def buscar(texto, n=3):
    """Las lecciones que más se parecen a lo que se pregunta (palabras en común con el pedido y los pasos)."""
    from .frontend import palabras
    ws = set(palabras(texto)) - {"claude", "como", "hizo", "hiciste", "aprendiste", "lo", "hace", "hacia"}
    puntuadas = []
    for l in lecciones():
        bolsa = set(palabras(l["pedido"] + " " + " ".join(p["que"] for p in l["pasos"]) + " " + " ".join(
            os.path.basename(a) for a in l.get("archivos", []))))
        comun = len(ws & bolsa)
        if comun:
            puntuadas.append((comun, l.get("fin", 0), l))
    puntuadas.sort(key=lambda x: (-x[0], -x[1]))
    return [l for _, _, l in puntuadas[:n]]
