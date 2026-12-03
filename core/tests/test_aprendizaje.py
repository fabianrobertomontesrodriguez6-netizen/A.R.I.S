"""Aprender cada hora, correcciones, memoria por fechas y seguridad al abrir."""
import os
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from unittest import mock

import numpy as np

from aris import aprendizaje
from aris.habilidades.basicas import rango_de
from aris.red import Red
from test_nucleo import Base


class Correcciones(Base):
    def test_eso_significa_entra_en_el_entrenamiento(self):
        self.assertIn("No te entendí", self.di("dame el parte"))
        self.di("eso significa cómo está el sistema")
        self.assertIn(("dame el parte", "estado"), self.aris.pares_entrenamiento())

    def test_orden_con_datos_no_generaliza(self):
        # «abre firefox» lleva un dato: queda como habilidad exacta, no como ejemplo de «abrir».
        self.di("xyzzy navegador zorro")
        self.di("eso significa abre firefox")
        self.assertEqual([c for c in self.aris.memoria.correcciones() if c["etiqueta"] == "abrir"], [])

    def test_confirmacion_implicita_y_no_eso_no(self):
        frase = "necesito el firefox"                       # la entiende por parecido, no por gramática
        self.di(frase)
        self.di("qué hora es")                              # sigo con otra cosa: acertó
        self.assertIn((frase, "abrir"), [(c["frase"], c["etiqueta"]) for c in self.aris.memoria.correcciones()])
        self.di(frase)
        r = self.di("no, eso no")
        self.assertIn("entendí mal", r)
        self.assertIn("necesito el firefox", [d["frase"] for d in self.aris.memoria.dudas("nueva")])
        self.assertIn("Entendido", self.di("eso significa qué hora es"))


class CicloDeCadaHora(Base):
    def test_toca_cada_hora_y_con_el_pc_quieto(self):
        self.aris.ultimo_uso = time.monotonic() - 600
        self.assertTrue(aprendizaje.toca(self.aris))
        self.aris.memoria.ajustar("ultimo_aprendizaje", str(time.time() - 1800))
        self.assertFalse(aprendizaje.toca(self.aris))
        self.aris.memoria.ajustar("ultimo_aprendizaje", str(time.time() - 3700))
        self.aris.ultimo_uso = time.monotonic()
        self.assertFalse(aprendizaje.toca(self.aris))       # me estás usando: espero

    def test_sin_nada_nuevo_no_reentrena(self):
        r = aprendizaje.ciclo(self.aris)
        self.assertEqual((r["nuevas"], r["reentrenada"]), (0, False))

    def test_reentrena_y_acepta(self):
        self.di("dame el parte")
        self.di("eso significa cómo está el sistema")
        r = aprendizaje.ciclo(self.aris)
        self.assertTrue(r["reentrenada"])
        self.assertTrue(r["aceptada"])
        self.assertEqual(self.aris.memoria.correcciones_nuevas(), 0)

    def test_descarta_lo_implicito_si_empeora(self):
        self.aris.memoria.correccion("ponme musica", "hora", "implicita")
        medidas = iter([(10, 10, []), (5, 10, [])])           # antes 10/10, después 5/10
        with mock.patch.object(aprendizaje, "medir", lambda *a, **k: next(medidas)), \
                mock.patch.object(aprendizaje, "leer_frases", lambda: [("x", "y")] * 10):
            r = aprendizaje.ciclo(self.aris)
        self.assertFalse(r["aceptada"])
        self.assertNotIn(("ponme musica", "hora"), self.aris.pares_entrenamiento())

    def test_medir(self):
        bien, total, fallos = aprendizaje.medir(self.aris, [("qué hora es", "hora"), ("sube el volumen", "volumen/*"),
                                                            ("hoy estoy cansado", "nada")])
        self.assertEqual((bien, total), (3, 3), fallos)

    def test_el_archivo_de_frases_se_lee(self):
        frases = aprendizaje.leer_frases()
        self.assertGreater(len(frases), 50)
        self.assertTrue(all(e for _, e in frases))


class MemoriaPorFechas(Base):
    def _accion_el(self, cuando, habilidad, params, resultado):
        with mock.patch("time.time", return_value=cuando.timestamp()):
            self.aris.memoria.accion(habilidad, params, "verde", resultado)

    def test_rangos(self):
        ahora = datetime(2026, 12, 2, 10, 0)              # miércoles
        self.assertEqual(rango_de("ayer", ahora)[:2], (datetime(2026, 12, 1), datetime(2026, 12, 2)))
        self.assertEqual(rango_de("el lunes", ahora)[0], datetime(2026, 11, 30))
        self.assertEqual(rango_de("el miércoles", ahora)[0], datetime(2026, 11, 25))
        self.assertEqual(rango_de("hace tres días", ahora)[0], datetime(2026, 11, 29))
        self.assertEqual(rango_de("esta mañana", ahora)[:2], (datetime(2026, 12, 2, 5), datetime(2026, 12, 2, 12)))

    def test_que_hice_ayer_y_repetirlo(self):
        ayer = datetime.now() - timedelta(days=1)
        self._accion_el(ayer.replace(hour=9), "abrir", {"objetivo": "firefox"}, "Abriendo firefox.")
        self._accion_el(ayer.replace(hour=10), "abrir", {"objetivo": "la terminal"}, "Abriendo la terminal.")
        r = self.di("qué hice ayer")
        self.assertIn("Abriendo firefox", r)
        self.assertIn("haz lo mismo que ayer", r)
        self.assertIn("Hoy todavía no he hecho nada", self.di("qué hiciste hoy"))
        self.sis.lanzados.clear()
        self.di("abre lo que tenía abierto ayer")
        self.assertEqual(self.sis.lanzados, [["/usr/bin/firefox"], ["x-terminal-emulator"]])

    def test_pregunta_cual_si_hay_de_todo(self):
        ayer = datetime.now() - timedelta(days=1)
        self._accion_el(ayer.replace(hour=9), "abrir", {"objetivo": "firefox"}, "Abriendo firefox.")
        self._accion_el(ayer.replace(hour=11), "volumen", {"modo": "subir"}, "Volumen subido 10 por ciento.")
        self.assertIn("¿Cuál repito?", self.di("haz lo mismo que ayer"))
        self.assertIn("Volumen subido", self.di("la 2"))
        self.assertEqual(self.sis.ejecutados[-1][:2], ["pactl", "set-sink-volume"])

    def test_otra_vez_tras_reiniciar(self):
        self._accion_el(datetime.now(), "abrir", {"objetivo": "firefox"}, "Abriendo firefox.")
        self.aris.ultima_orden = None                      # como si ARIS acabara de arrancar
        self.assertEqual(self.di("otra vez"), "Abriendo firefox.")


class Seguridad(Base):
    def test_abrir_no_lanza_ordenes_del_sistema(self):
        self.sis.existe = lambda p: {"poweroff": "/usr/sbin/poweroff", "rm": "/usr/bin/rm"}.get(p)
        self.assertIn("orden del sistema", self.di("abre poweroff"))
        # «ejecuta X» es la consola: lo que borra o apaga no se lanza sin tu «aprueba N»
        for frase in ("ejecuta rm", "ejecuta rm notas.txt", "ejecuta poweroff", "ejecuta ls; rm -rf ~"):
            self.assertIn("aprobación", self.di(frase), frase)
        self.assertEqual(self.sis.lanzados, [])

    def test_red_sin_pickle_y_formato_antiguo(self):
        red = Red(2, dim=64)
        with tempfile.TemporaryDirectory() as d:
            red.guardar(os.path.join(d, "r"), huella="h", etiquetas=["a", "b"])
            _, extra = Red.cargar(os.path.join(d, "r.npz"))
            self.assertEqual(extra, {"huella": "h", "etiquetas": ["a", "b"]})
            np.savez(os.path.join(d, "viejo"), x_huella=np.array("h", dtype=object), **red.p)
            with self.assertRaises(ValueError):
                Red.cargar(os.path.join(d, "viejo.npz"))


if __name__ == "__main__":
    unittest.main()
