"""Carga en caliente: arrancar con la red guardada, cambiarla al terminar de entrenar y recargar el código."""
import os
import tempfile
import threading
import time
import unittest
from unittest import mock

from aris import cerebro, recarga
from aris.red import Red


def _red_falsa(n):
    return Red(n, dim=64, emb=4, oculta=4)


class TestArranqueSinEsperar(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        cerebro._memoria_proceso.clear()

    def test_usa_la_red_vieja_y_la_cambia_en_caliente(self):
        vieja = _red_falsa(2)
        vieja.guardar(os.path.join(self.dir, "prueba"), huella="vieja", etiquetas=["a", "b"])
        listo = threading.Event()
        nueva = _red_falsa(3)

        def entrenar():
            listo.wait(5)                   # entrenar «tarda»: mientras, ya se responde con la vieja
            return nueva, {"etiquetas": ["a", "b", "c"]}

        red, extra = cerebro._con_cache("prueba", "nueva", self.dir, entrenar, viejo=True)
        self.assertTrue(extra.get("viejo"))
        self.assertEqual(red.n_clases, 2)
        puesto = {}
        cerebro._al_dia_en_fondo("prueba", "nueva", self.dir, entrenar, lambda r, e: puesto.update(red=r))
        listo.set()
        for _ in range(50):
            if puesto:
                break
            time.sleep(0.1)
        self.assertIs(puesto.get("red"), nueva)
        _, guardada = Red.cargar(os.path.join(self.dir, "prueba.npz"))
        self.assertEqual(guardada["huella"], "nueva")

    def test_sin_red_guardada_entrena_al_momento(self):
        red, extra = cerebro._con_cache("otra", "h", self.dir, lambda: (_red_falsa(2), {}), viejo=True)
        self.assertFalse(extra.get("viejo"))

    def test_en_la_aris_de_verdad_no_acumula_redes_viejas(self):
        for h in ("1", "2", "3"):
            cerebro._con_cache("acumula", h, self.dir, lambda: (_red_falsa(2), {}))
        self.assertEqual([k for k in cerebro._memoria_proceso if k[0] == "acumula"], [("acumula", "3")])


class _NucleoLibre:
    tarea_actual = None
    ultimo_uso = -1e9

    class memoria:
        @staticmethod
        def _q(*_):
            return []


class TestVigia(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.archivo = os.path.join(self.dir, "x.py")
        with open(self.archivo, "w") as f:
            f.write("a = 1\n")
        self.p = mock.patch.object(recarga, "CARPETA", self.dir)
        self.p.start()
        self.addCleanup(self.p.stop)

    def _cambiar(self):
        with open(self.archivo, "w") as f:
            f.write("a = 2\n")
        t = time.time() + 5
        os.utime(self.archivo, (t, t))

    def test_sin_cambios_no_recarga(self):
        self.assertFalse(recarga.Vigia().toca(_NucleoLibre()))

    def test_recarga_cuando_el_codigo_queda_quieto_y_esta_libre(self):
        v = recarga.Vigia()
        self._cambiar()
        with mock.patch.object(recarga, "QUIETO", 0), mock.patch.object(recarga, "codigo_sano", return_value=(True, "")):
            self.assertFalse(v.toca(_NucleoLibre()))     # acaba de cambiar: espera a que se quede quieto
            self.assertTrue(v.toca(_NucleoLibre()))

    def test_no_recarga_si_esta_ocupada(self):
        v = recarga.Vigia()
        self._cambiar()
        ocupado = _NucleoLibre()
        ocupado.tarea_actual = 7
        with mock.patch.object(recarga, "QUIETO", 0), mock.patch.object(recarga, "codigo_sano", return_value=(True, "")):
            v.toca(ocupado)
            self.assertFalse(v.toca(ocupado))

    def test_codigo_roto_no_recarga_ni_reintenta(self):
        v = recarga.Vigia()
        self._cambiar()
        with mock.patch.object(recarga, "QUIETO", 0), \
                mock.patch.object(recarga, "codigo_sano", return_value=(False, "SyntaxError")) as sano:
            v.toca(_NucleoLibre())
            self.assertFalse(v.toca(_NucleoLibre()))
            self.assertFalse(v.toca(_NucleoLibre()))
            self.assertEqual(sano.call_count, 1)

    def test_el_codigo_real_de_aris_importa_bien(self):
        self.p.stop()
        ok, salida = recarga.codigo_sano()
        self.p.start()
        self.assertTrue(ok, salida)


if __name__ == "__main__":
    unittest.main()
