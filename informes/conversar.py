"""Habla con la ARIS abierta, frase a frase, como lo haría Fabián (por su socket, igual que la ventana).
Uso:  ~/.local/share/aris/venv/bin/python conversar.py frases.txt    (una frase por línea; # comenta)"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core"))
from aris.cliente import Cliente  # noqa: E402

c = Cliente(origen="estudio")
for linea in open(sys.argv[1], encoding="utf-8"):
    f = linea.strip()
    if not f or f.startswith("#"):
        continue
    t0 = time.monotonic()
    r = c.preguntar(f, timeout=90) or "(sin respuesta)"
    if os.environ.get("PRIVADO") and r.startswith("De: "):    # un correo: cabeceras sí, el texto no
        cab, _, cuerpo = r.partition("\n\n")
        r = cab + f"\n[texto del correo oculto: {len(cuerpo)} caracteres]"
    print(f"> {f}   [{time.monotonic() - t0:.1f} s]\n  " + r.replace("\n", "\n  ")[:700] + "\n", flush=True)
    time.sleep(float(os.environ.get("PAUSA", "1.5")))      # que dé tiempo a oírla
c.cerrar()
