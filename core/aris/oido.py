"""Oído de ARIS: micrófono -> Vosk (local) -> núcleo. Provisional hasta aris-audio en C++.

Se ejecuta con el Python del entorno virtual, que es donde está instalado Vosk.
"""
import json
import re
import subprocess
import sys
import time

from . import config
from .texto import plano

# "aris" no está en el vocabulario de Vosk: lo transcribe como alguna de estas palabras.
ACTIVACION = re.compile(r"^(?:(?:oye|hey|ok|hola) )?(?:aris|aries|ares|arias|harris|iris|a ris)\b ?")
VENTANA = 8.0     # segundos que sigue atenta tras oír solo "ARIS"
FRECUENCIA = 16000


def extraer_orden(texto, atenta=False):
    """De una transcripción a (orden, solo_activacion).
    orden es None si la frase no iba dirigida a ARIS."""
    t = re.sub(r"\s+", " ", texto.strip().lower())
    m = ACTIVACION.match(plano(t))     # plano() conserva la longitud: sirve para cortar t
    if m:
        resto = t[m.end():].strip()
        return (resto, False) if resto else (None, True)
    return (t, False) if atenta and t else (None, False)


def transcribir(flujo, frecuencia=FRECUENCIA):
    """Genera cada frase terminada que Vosk reconoce en un flujo de audio PCM de 16 bits mono."""
    from vosk import KaldiRecognizer, Model, SetLogLevel
    SetLogLevel(-1)
    rec = KaldiRecognizer(Model(config.VOSK), frecuencia)
    while True:
        datos = flujo.read(4000)
        if not datos:
            break
        if rec.AcceptWaveform(datos):
            texto = json.loads(rec.Result()).get("text", "")
            if texto:
                yield texto
    texto = json.loads(rec.FinalResult()).get("text", "")
    if texto:
        yield texto


def escuchar(fuente=None, frecuencia=FRECUENCIA):
    import signal

    from .cliente import Cliente

    def terminar(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, terminar)     # para soltar el micrófono al cerrar
    estado = {"sorda_hasta": 0.0, "atenta_hasta": 0.0}

    def al_recibir(m):
        # Mientras ARIS habla no se escucha a sí misma (duración estimada de la frase).
        if m["tipo"] == "decir":
            d = m["datos"]
            estado["sorda_hasta"] = time.time() + 1.0 + len(d.get("voz") or d.get("texto", "")) / 13

    try:
        cliente = Cliente(origen="audio", al_recibir=al_recibir)
    except OSError:
        sys.exit("ARIS no está en marcha. Arráncala antes con:  ./aris-consola servir")
    mic = subprocess.Popen(
        fuente or ["arecord", "-q", "-r", str(frecuencia), "-f", "S16_LE", "-c", "1", "-t", "raw"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    print("Escuchando. Di «ARIS» y la orden (Ctrl+C para salir).", flush=True)
    try:
        for texto in transcribir(mic.stdout, frecuencia):
            ahora = time.time()
            if ahora < estado["sorda_hasta"]:
                continue
            orden, solo_activacion = extraer_orden(texto, ahora < estado["atenta_hasta"])
            if solo_activacion:
                estado["atenta_hasta"] = ahora + VENTANA
                cliente.enviar("estado", {"estado": "escuchando"})
                print("(te escucho)", flush=True)
            elif orden:
                estado["atenta_hasta"] = 0.0
                print(f"oído: {orden}", flush=True)
                respuesta = cliente.preguntar(orden)
                al_recibir({"tipo": "decir", "datos": {"voz": cliente.ultima_voz}})
                print(f"ARIS: {respuesta}", flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        mic.terminate()
        cliente.cerrar()
