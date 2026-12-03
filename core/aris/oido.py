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
# Con el micrófono del portátil (ruido de ventilador) también sale «paris», «haris», «arís», «a ris», «hay ris»…
ACTIVACION = re.compile(r"^(?:(?:oye|hey|ok|hola|eh|ey|vale|bueno) )?(?:aris|aries|ares|arias|harris|haris|paris|"
                        r"iris|a ris|ha ris|hay ris|ariz|aris|arist|alis|aristas?|aria|arias|aires|harry)\b,? ?")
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


def transcribir(flujo, frecuencia=FRECUENCIA, al_oir_voz=None):
    """Genera cada frase terminada que Vosk reconoce en un flujo de audio PCM de 16 bits mono.
    `al_oir_voz()` se llama en cuanto empieza a reconocer palabras (antes de que la frase acabe)."""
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
        elif al_oir_voz and json.loads(rec.PartialResult()).get("partial"):
            al_oir_voz()
    texto = json.loads(rec.FinalResult()).get("text", "")
    if texto:
        yield texto


def escuchar(fuente=None, frecuencia=FRECUENCIA):
    import signal

    from .cliente import Cliente

    def terminar(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, terminar)     # para soltar el micrófono al cerrar
    # Al encender el micrófono queda atenta unos segundos: se puede hablar sin decir «ARIS» primero.
    estado = {"sorda_hasta": 0.0, "atenta_hasta": time.time() + VENTANA, "aviso_voz": 0.0}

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
    cliente.enviar("estado", {"estado": "escuchando"})

    def al_oir_voz():
        """La esfera se pone «Te escucho» mientras habla alguien: se ve que el micrófono capta."""
        ahora = time.time()
        if ahora >= estado["sorda_hasta"] and ahora - estado["aviso_voz"] > 3:
            estado["aviso_voz"] = ahora
            cliente.enviar("estado", {"estado": "escuchando"})
    try:
        for texto in transcribir(mic.stdout, frecuencia, al_oir_voz):
            ahora = time.time()
            if ahora < estado["sorda_hasta"]:
                print(f"(oí mientras hablaba yo, lo ignoro: {texto})", flush=True)
                continue
            orden, solo_activacion = extraer_orden(texto, ahora < estado["atenta_hasta"])
            if solo_activacion:
                estado["atenta_hasta"] = ahora + VENTANA
                cliente.enviar("estado", {"estado": "escuchando"})
                print("(te escucho)", flush=True)
            elif not orden:
                print(f"(oí «{texto}», pero no empieza por «ARIS»)", flush=True)
                cliente.enviar("estado", {"estado": "reposo"})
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
