"""Estudio de ARIS: cuánto entiende, cuánto tarda, cuánta CPU y RAM gasta y cuántos parámetros tiene.

Uso:  ~/.local/share/aris/venv/bin/python estudio.py [--sin-examen]
Habla con la ARIS que esté abierta (por su socket, como la ventana) y mide sus procesos. Guarda una línea
en «Informes ARIS/estudio/historial.jsonl» (fuera de ARIS) para ver la evolución hora a hora, e imprime el resultado en JSON.
"""
import glob
import json
import os
import subprocess
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
ARIS = os.path.dirname(AQUI)
sys.path.insert(0, os.path.join(ARIS, "core"))
from aris import config  # noqa: E402

# Los informes y su historial viven fuera de ARIS, en la misma unidad: «<unidad>/Informes ARIS».
INFORMES = os.environ.get("ARIS_INFORMES") or os.path.join(os.path.dirname(ARIS), "Informes ARIS")
HISTORIAL = os.path.join(INFORMES, "estudio", "historial.jsonl")
# Frases de uso real para medir la rapidez (no cambian entre horas, para poder comparar).
FRASES = ["hola", "qué hora es", "cómo está el sistema", "qué es una tupla", "cómo creo una rama en git",
          "hazme un hola mundo en python", "qué tengo hoy", "qué libros tienes", "qué recordatorios tengo",
          "asdf qwer", "estoy cansado", "¿tengo correos nuevos?"]


# --- parámetros -----------------------------------------------------------------------------------------

def _onnx(ruta):
    import numpy as np
    import onnx
    m = onnx.load(ruta, load_external_data=False)
    return sum(int(np.prod(t.dims)) for t in m.graph.initializer)


def parametros():
    """{nombre: (parámetros, cómo se contó)}."""
    import numpy as np
    salida = {}
    for r in sorted(glob.glob(os.path.join(config.CEREBRO, "*.npz"))):
        with np.load(r, allow_pickle=False) as z:
            n = sum(z[k].size for k in z.files if not k.startswith(("meta_", "extra_json", "x_")))
        salida[f"red {os.path.basename(r)[:-4]}"] = (int(n), "contado")
    try:                                   # el lineal sobre el sentido se entrena al arrancar: W y b
        from aris.intenciones import EJEMPLOS
        etiquetas = len({e for e in EJEMPLOS}) + 1
        salida["red lineal (sentido)"] = (384 * etiquetas + etiquetas, "contado (384 × etiquetas)")
    except Exception:
        pass
    sentido = os.path.join(config.SENTIDO, "model_quantized.onnx")
    if os.path.isfile(sentido):
        salida["sentido MiniLM-L12 (ONNX)"] = (_onnx(sentido), "contado")
    if os.path.isfile(config.VOZ):
        salida["voz Piper"] = (_onnx(config.VOZ), "contado")
    mdl = os.path.join(config.VOSK, "am", "final.mdl")
    if os.path.isfile(mdl):
        salida["oído Vosk (acústico)"] = (os.path.getsize(mdl) // 4, "estimado: tamaño / 4 bytes")
    return salida


# --- procesos en marcha ----------------------------------------------------------------------------------

def procesos():
    """Procesos de ARIS: núcleo, oído, voz y ventana."""
    salida = {}
    for p in glob.glob("/proc/[0-9]*/cmdline"):
        try:
            cmd = open(p, "rb").read().replace(b"\0", b" ").decode(errors="replace")
        except OSError:
            continue
        pid = int(p.split("/")[2])
        if pid == os.getpid():
            continue
        if "-m aris servir" in cmd:
            salida[pid] = "núcleo"
        elif "-m aris escuchar" in cmd:
            salida[pid] = "oído"
        elif "piper" in cmd and "aris" in cmd.lower():
            salida[pid] = "voz"
        elif cmd.split(" ")[0].endswith("/ARIS"):
            salida[pid] = "ventana"
    return salida


def _rss_mb(pid):
    try:
        for l in open(f"/proc/{pid}/status"):
            if l.startswith("VmRSS"):
                return int(l.split()[1]) / 1024
    except OSError:
        return None


def _cpu_ticks(pid):
    try:
        campos = open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()
        return int(campos[11]) + int(campos[12])
    except OSError:
        return None


def uso(segundos=10):
    """RAM (MB) y CPU media (% de un núcleo) de cada proceso durante unos segundos en reposo."""
    ps = procesos()
    t0 = {pid: _cpu_ticks(pid) for pid in ps}
    time.sleep(segundos)
    hz = os.sysconf("SC_CLK_TCK")
    salida = {}
    for pid, nombre in ps.items():
        t1 = _cpu_ticks(pid)
        if t1 is None or t0[pid] is None:
            continue
        salida[nombre] = {"pid": pid, "ram_mb": round(_rss_mb(pid) or 0), "cpu_pct": round(100 * (t1 - t0[pid]) / hz / segundos, 1)}
    with open("/proc/meminfo") as f:
        m = {l.split(":")[0]: int(l.split()[1]) for l in f}
    salida["_equipo"] = {"ram_libre_mb": m["MemAvailable"] // 1024, "ram_total_mb": m["MemTotal"] // 1024,
                         "carga_1min": os.getloadavg()[0]}
    return salida


# --- rapidez hablando con la ARIS abierta ------------------------------------------------------------------

def rapidez():
    from aris.cliente import Cliente
    try:
        c = Cliente(origen="estudio")
    except OSError:
        return None
    nucleo = next((pid for pid, n in procesos().items() if n == "núcleo"), None)
    filas = []
    try:
        for f in FRASES:
            t0 = time.monotonic()
            c0 = _cpu_ticks(nucleo) if nucleo else None
            r = c.preguntar(f, timeout=60)
            dt = time.monotonic() - t0
            pico = _rss_mb(nucleo) if nucleo else None
            filas.append({"frase": f, "segundos": round(dt, 2), "respuesta": (r or "")[:160].replace("\n", " "),
                          "ram_mb_despues": round(pico) if pico else None,
                          "cpu_s": round((_cpu_ticks(nucleo) - c0) / os.sysconf("SC_CLK_TCK"), 2) if c0 is not None else None})
    finally:
        c.cerrar()
    return filas


# --- acierto ---------------------------------------------------------------------------------------------

def examen():
    """Los dos exámenes, en otro proceso (carga su propio núcleo)."""
    r = subprocess.run([config.VENV_PYTHON, "-m", "aris", "medir"], cwd=os.path.join(ARIS, "core"),
                       capture_output=True, text=True, timeout=900, env=dict(os.environ, PYTHONPATH=os.path.join(ARIS, "core")))
    import re
    aciertos = re.findall(r"Acierto: (\d+)/(\d+)", r.stdout)
    fallos = re.findall(r"✗ «(.+?)»: esperaba (\S+), entendí (\S+)", r.stdout)
    return {"fijo": aciertos[0] if aciertos else None, "nuevas": aciertos[1] if len(aciertos) > 1 else None,
            "fallos": fallos}


def main():
    datos = {"fecha": time.strftime("%Y-%m-%d %H:%M"), "parametros": parametros(), "uso_reposo": uso(),
             "rapidez": rapidez()}
    if "--sin-examen" not in sys.argv:
        datos["examen"] = examen()
    os.makedirs(os.path.dirname(HISTORIAL), exist_ok=True)
    with open(HISTORIAL, "a", encoding="utf-8") as f:
        f.write(json.dumps(datos, ensure_ascii=False) + "\n")
    print(json.dumps(datos, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
