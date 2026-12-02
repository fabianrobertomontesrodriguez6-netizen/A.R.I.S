"""Mis tareas sin terminar: lo que se cortó, falló o quedó a medias, para retomarlo o descartarlo."""
import os

from aris.habilidades import REGISTRO, ErrorHabilidad, habilidad, seguir_en_fondo
from aris.memoria import Memoria
from aris.nucleo import Nucleo
from test_nucleo import Base


class Tareas(Base):
    def test_a_medias_y_retomar(self):
        self.assertEqual(self.di("abre"), "¿Qué abro?")
        self.di("qué hora es")                                  # me fui a otra cosa: queda a medias
        r = self.di("¿qué quedó pendiente?")
        self.assertIn("Tareas sin terminar:", r)
        self.assertIn("1. abrir un programa, archivo o carpeta", r)
        self.assertIn("te pregunté «¿Qué abro?»", r)
        self.assertEqual(self.di("retoma la tarea 1"), "¿Qué abro?")
        self.di("firefox")
        self.assertIn(["/usr/bin/firefox"], self.sis.lanzados)
        self.assertIn("No hay nada pendiente", self.di("qué tareas quedaron a medias"))

    def test_respondida_no_queda_pendiente(self):
        self.di("abre")
        self.di("firefox")
        self.assertIn("No hay nada pendiente", self.di("qué quedó pendiente"))

    def test_no_quiero_la_descarta(self):
        self.di("abre")
        self.assertEqual(self.di("no"), "Vale, lo dejo.")
        self.assertEqual(self.aris.memoria.tareas_sin_terminar(), [])

    def test_interrumpida_al_arrancar(self):
        m = self.aris.memoria
        tid = m.tarea_crear("abrir", {"objetivo": "firefox"}, "abrir un programa (firefox)")
        m._x("UPDATE tareas SET pid = 999999999 WHERE id = ?", (tid,))       # una ARIS que ya no existe
        otra = Nucleo(Memoria(m.ruta), self.sis, self.casa, biblioteca=None, sentido=None, wikipedia=None)
        self.addCleanup(otra.memoria.cerrar)
        self.assertEqual(m.tarea(tid)["estado"], "interrumpida")
        self.assertIn("Quedó 1 tarea sin terminar", otra.procesar("hola"))
        r = otra.procesar("qué dejaste sin terminar")
        self.assertIn("se cortó", r)
        r = otra.procesar("retoma la tarea 1")
        self.assertIn("Retomo: abrir un programa (firefox).", r)
        self.assertIn(["/usr/bin/firefox"], self.sis.lanzados)
        self.assertEqual(m.tarea(tid)["estado"], "retomada")

    def test_una_aris_viva_no_se_interrumpe(self):
        m = self.aris.memoria
        tid = m.tarea_crear("video_hacer", {}, "grabar y montar un video")      # pid de este proceso (vivo)
        Nucleo(m, self.sis, self.casa, biblioteca=None, sentido=None, wikipedia=None)
        self.assertEqual(m.tarea(tid)["estado"], "en_curso")

    def test_fallida_y_descartar(self):
        @habilidad("prueba_rota", "hacer algo que falla", "rompe", accion=True)
        def rota(ctx):
            raise RuntimeError("se cayó la red")
        self.addCleanup(REGISTRO.pop, "prueba_rota")
        self.assertIn("Algo falló", self.aris.ejecutar("prueba_rota", {}))
        r = self.di("qué tareas tengo pendientes")
        self.assertIn("hacer algo que falla", r)
        self.assertIn("falló — se cayó la red", r)
        self.assertIn("Descartada", self.di("descarta la tarea 1"))
        self.assertIn("No hay nada pendiente", self.di("qué quedó pendiente"))

    def test_explicaciones_no_son_tareas(self):
        self.di("abre el programa que no existe xyz")              # ErrorHabilidad: no deja rastro
        self.assertEqual(self.aris.memoria.tareas_sin_terminar(), [])

    def test_en_fondo(self):
        cierres = []

        @habilidad("prueba_larga", "hacer algo largo", "larga", accion=True)
        def larga(ctx):
            cierres.append(seguir_en_fondo(ctx))
            return "Empiezo."
        self.addCleanup(REGISTRO.pop, "prueba_larga")
        self.aris.ejecutar("prueba_larga", {})
        self.assertIn("en marcha ahora", self.di("qué quedó pendiente"))
        cierres[0]("hecha")
        self.assertIn("No hay nada pendiente", self.di("qué quedó pendiente"))

    def test_descartar_todas_y_aprobaciones(self):
        for _ in range(2):                                   # la misma pregunta dos veces: una sola tarea
            self.di("abre")
            self.di("qué hora es")
        self.assertEqual(self.di("busca"), "¿Qué busco?")
        self.di("qué hora es")
        self.di("vacía la papelera")                              # espera aprobación
        r = self.di("qué quedó pendiente")
        self.assertIn("Esperando tu aprobación", r)
        self.assertIn("1. abrir", r)
        self.assertIn("2. buscar", r)
        self.assertIn("Descartadas 2 tareas", self.di("olvida todas las tareas"))
        self.assertEqual(self.aris.memoria.tareas_sin_terminar(), [])
