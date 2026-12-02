"""Cerebro neuronal: la red de numpy, las intenciones, el etiquetador y el redactor."""
import os
import tempfile
import unittest

import numpy as np

from aris.cerebro import Etiquetador, quitar_conector
from aris.intenciones import interpretar
from aris.red import Red, rasgo
from aris.texto import limpiar
from test_nucleo import Base


class TestRed(unittest.TestCase):
    def test_aprende_y_se_guarda(self):
        datos = [("abre firefox", 0), ("abre el navegador", 0), ("cierra firefox", 1), ("cierra eso", 1)] * 20
        f = lambda s: [rasgo(w, 4096) for w in s.split()]
        red = Red(2, dim=4096).entrenar([f(s) for s, _ in datos], [c for _, c in datos], epocas=8)
        self.assertEqual(list(red.probabilidades([f("abre vscode"), f("cierra vscode")]).argmax(1)), [0, 1])
        with tempfile.TemporaryDirectory() as d:
            red.guardar(os.path.join(d, "r"), huella="x")
            otra, extra = Red.cargar(os.path.join(d, "r.npz"))
        self.assertEqual(extra["huella"], "x")
        self.assertTrue(np.allclose(otra.probabilidades([f("abre kate")]), red.probabilidades([f("abre kate")])))


class TestEntender(Base):
    def test_lo_que_no_es_una_orden_no_dispara_ninguna(self):
        for frase in ("creo que me falta un punto y coma", "hoy estoy cansado de tanto estudiar",
                      "el programa se cuelga al guardar"):
            self.assertIn("No te entendí", self.di(frase), frase)
        self.assertEqual(self.sis.lanzados, [])

    def test_las_ordenes_siguen_funcionando(self):
        self.assertRegex(self.di("dame la hora porfa"), r"^Son las")
        self.assertEqual(self.di("callate ya aris"), "(me callo)")

    def test_rellena_el_dato_sin_preguntar(self):
        frase = "necesito el firefox"
        self.assertIsNone(interpretar(limpiar(frase)))      # la gramática no la entiende: lo hace el cerebro
        self.assertEqual(self.di(frase), "Abriendo firefox.")
        self.assertEqual(self.sis.lanzados[-1], ["/usr/bin/firefox"])

    def test_no_confunde_abrir_y_cerrar(self):
        c = self.aris.clasificador
        for frase, esperada in (("necesito el firefox", "abrir"), ("usa firefox", "abrir"),
                                ("quita el spotify", "cerrar"), ("cierralo", "cerrar")):
            etq, sim = c.clasificar(limpiar(frase))
            self.assertEqual(etq, esperada, frase)
            self.assertGreaterEqual(sim, 0.57, frase)
        for frase in ("no necesito el navegador", "pon spotify"):
            etq, sim = c.clasificar(limpiar(frase))
            self.assertFalse(etq == "cerrar" and sim >= 0.55, frase)    # nunca cierra sin que se lo pidas
        self.assertLess(c.clasificar(limpiar("no necesito el navegador"))[1], 0.55)

    def test_un_objeto_generico_no_es_un_dato(self):
        self.assertEqual(self.di("quiero abrir un programa"), "¿Qué abro?")


class TestEtiquetador(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.e = Etiquetador(None)

    def test_extrae_el_dato(self):
        casos = [("me abres el vscode porfa", "abrir", "vscode"),
                 ("oye aris abreme visual studio code", "abrir", "visual studio code"),
                 ("donde deje las fotos de la boda", "buscar", "las fotos de la boda"),
                 ("apunta que el examen es el jueves", "recordar", "el examen es el jueves"),
                 ("quiero seguir con el proyecto tienda online", "abrir_proyecto", "tienda online"),
                 ("cierra el spotify ya", "cerrar", "spotify")]
        for frase, intencion, dato in casos:
            self.assertEqual(self.e.extraer(frase, intencion), dato, frase)

    def test_sin_dato(self):
        self.assertIsNone(self.e.extraer("busca un archivo", "buscar"))
        self.assertIsNone(self.e.extraer("hola", "orden_que_no_existe"))


class RedactorFalso:
    def conector(self, anterior, frase):
        return "Por ejemplo, " if "print" in frase else None


class TestRedactar(Base):
    def test_quitar_conector(self):
        self.assertEqual(quitar_conector("Por ejemplo, una lista vacía es falsa."),
                         ("ejemplo", "Una lista vacía es falsa."))
        self.assertEqual(quitar_conector("Sin embargo no siempre."), ("contraste", "No siempre."))
        self.assertEqual(quitar_conector("Una tupla es inmutable."), ("ninguno", "Una tupla es inmutable."))

    def test_unir_usa_el_conector_de_la_red(self):
        from aris.habilidades.libros import unir
        self.aris.redactor = RedactorFalso()
        self.assertEqual(unir(self.aris, "Las funciones agrupan código.", "Una función puede llamar a print."),
                         "Por ejemplo, una función puede llamar a print.")
        self.assertEqual(unir(self.aris, "Las funciones agrupan código.", "Devuelven un valor."),
                         "Además, devuelven un valor.")     # la red no está segura: como siempre
        self.aris.redactor = None
        self.assertEqual(unir(self.aris, "A.", "Devuelven un valor."), "Además, devuelven un valor.")

if __name__ == "__main__":
    unittest.main()
