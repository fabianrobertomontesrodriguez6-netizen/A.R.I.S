"""Lo añadido el 2 dic 2026: tu nombre y trato, hora en 12 h, código de muestra, salir del examen,
no tomar una frase como dato, modo avión, «borra el proyecto que creaste» y respuestas a lo que no entiende."""
import os
import unittest

from aris.cerebro import CON_SEGURO, Redactor
from aris.habilidades.libros import _calidad
from aris.intenciones import interpretar
from aris.texto import limpiar
from test_nucleo import Base


def entender(frase):
    r = interpretar(limpiar(frase))
    return r[0] if r else None


class Gramatica(unittest.TestCase):
    def test_frases_reales_que_fallaban(self):
        casos = {
            "Mi nombre es Fabian, pero dime Senior o Mr": "nombre",
            "Me llamo Fabian recuerdalo": "nombre",
            "llamame Senior o Mister": "trato",
            "como me llamo": "quien_soy",
            "en formato 12 horas": "hora_formato",
            "chao aris": "charla",
            "te debo una": "charla",
            "Hazme un comando hola mundo con python": "plantilla_codigo",
            "Dime 3 tipos de arquitectura de python": "concepto_tipos",
            "Dime que sabes de Python": "consultar",
            "pon el modo avión": "modo_avion",
            "cállame la pc": "volumen",
            "dilo otra vez": "repetir",
        }
        for frase, esperada in casos.items():
            self.assertEqual(entender(frase), esperada, frase)

    def test_nombre_y_trato_separados(self):
        i, p = interpretar(limpiar("Mi nombre es Fabian, pero dime Senior o Mr"))
        self.assertEqual((p["nombre"], p["trato"]), ("Fabian", "Senior o Mr"))
        self.assertEqual(interpretar(limpiar("me llamo Ana recuerdalo"))[1], {"nombre": "Ana"})

    def test_dime_suelto_no_es_trato(self):
        self.assertEqual(entender("dime la hora"), "hora")

    def test_seguros_contra_ordenes_opuestas(self):
        self.assertFalse(CON_SEGURO["volumen/subir"].search("baja el volumen"))
        self.assertTrue(CON_SEGURO["volumen/bajar"].search("esta muy fuerte"))
        self.assertFalse(CON_SEGURO["aprobar"].search("rechaza el pendiente"))
        self.assertFalse(CON_SEGURO["plantilla_codigo"].search("el codigo ya funciona"))
        self.assertTrue(CON_SEGURO["plantilla_codigo"].search("dame el codigo de una funcion"))

    def test_redactor_no_pone_secuencia_ante_complemento(self):
        class Red:
            def probabilidades(self, X):
                import numpy as np
                p = np.zeros((1, 7))
                p[0, 6] = 0.99          # «secuencia», muy segura
                return p
        r = Redactor(Red())
        self.assertIsNone(r.conector("Algo.", "En Git, es simplemente un apuntador."))
        self.assertIsNotNone(r.conector("Algo.", "El apuntador se mueve."))

    def test_calidad_de_frases(self):
        self.assertEqual(_calidad({"frase": "commit harás que Git prepare los archivos."}), 2)
        self.assertEqual(_calidad({"frase": "Esto básicamente pide a Git un rango."}), 1)
        self.assertEqual(_calidad({"frase": "En Git, es simplemente el apuntador."}), 2)
        self.assertEqual(_calidad({"frase": "Una tupla es una secuencia de valores."}), 0)


class Persona(Base):
    def test_nombre_trato_y_saludo(self):
        self.assertIn("Fabian", self.di("Mi nombre es Fabian, pero dime Senior o Mr"))
        self.assertIn("Señor", self.di("hola"))
        r = self.di("como me llamo")
        self.assertIn("Fabian", r)
        self.assertIn("Señor", r)
        self.assertIn("Hecho, Jefe", self.di("llamame jefe"))

    def test_sin_nombre(self):
        self.assertIn("no me has dicho", self.di("como me llamo"))

    def test_hora_en_12_horas(self):
        r = self.di("en formato 12 horas")
        self.assertRegex(r, r"(?:Son las|Es la) \d{1,2}:\d\d (?:de la|del)")
        self.assertRegex(self.di("qué hora es"), r"(?:de la|del) \w+\.$")
        self.assertRegex(self.di("en formato 24 horas"), r"Son las \d{1,2}:\d\d\.$")


class Plantillas(Base):
    def test_hola_mundo(self):
        r = self.di("hazme un hola mundo con python")
        self.assertIn('print("Hola, mundo")', r)

    def test_varios_lenguajes(self):
        r = self.di("hazme un hola mundo con 3 lenguajes diferentes")
        self.assertEqual(r.count("```") // 2, 3)

    def test_seguimiento(self):
        self.assertIn("<?php", self.di("hazme un bucle for en php"))
        self.assertIn("range(1, 6)", self.di("¿y en python?"))
        self.assertIn("while n <= 5", self.di("¿y un while?"))

    def test_lenguaje_que_no_tengo(self):
        self.assertIn("No tengo «clase» en C", self.di("hazme una clase en c"))


class Conversacion(Base):
    def test_respuesta_que_no_es_el_dato(self):
        proyectos = os.path.join(self.tmp.name, "proyectos")
        os.makedirs(proyectos)
        self.di(f"mis proyectos están en {proyectos}")
        self.assertIn("¿Cómo se llama", self.di("crea un proyecto"))
        r = self.di("dímelo aquí en el chat")
        self.assertIn("no me sirve", r)
        self.assertFalse(os.path.exists(os.path.join(proyectos, "dimelo_aqui_en_el_chat")))

    def test_borra_el_proyecto_que_creaste(self):
        proyectos = os.path.join(self.tmp.name, "proyectos")
        os.makedirs(proyectos)
        self.di(f"mis proyectos están en {proyectos}")
        self.di("crea un proyecto de python llamado prueba")
        r = self.di("borra el proyecto que creaste")
        self.assertIn("Necesito tu aprobación", r)
        self.assertIn(os.path.join(proyectos, "prueba"), r)

    def test_modo_avion_pide_aprobacion(self):
        r = self.di("pon el modo avión")
        self.assertIn("Necesito tu aprobación", r)
        self.assertEqual(self.sis.ejecutados, [])

    def test_charla(self):
        self.assertIn("Hasta luego", self.di("chao aris"))
        self.assertEqual(self.di("te debo una"), "De nada.")
        self.assertIn("gracia", self.di("jajaja"))
