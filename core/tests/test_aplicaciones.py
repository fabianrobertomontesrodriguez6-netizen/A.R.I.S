"""Abrir programas por lo que hacen: «el editor de video» → el que haya instalado; si no hay, None/lista vacía."""
import os
import tempfile
import unittest

from aris import aplicaciones


def _ficha(carpeta, archivo, texto):
    with open(os.path.join(carpeta, archivo), "w", encoding="utf-8") as f:
        f.write("[Desktop Entry]\nType=Application\n" + texto + "\n[Desktop Action nuevo]\nName=Nueva ventana\n")


class PorLoQueHace(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        c = self.d.name
        _ficha(c, "org.shotcut.Shotcut.desktop", "Name=Shotcut\nGenericName=Video Editor\n"
               "Categories=AudioVideo;Video;AudioVideoEditing;")
        _ficha(c, "vlc.desktop", "Name=VLC\nCategories=AudioVideo;Video;Player;")
        _ficha(c, "juk.desktop", "Name=JuK\nCategories=AudioVideo;Audio;Player;")
        _ficha(c, "oculto.desktop", "Name=Oculto\nNoDisplay=true\nCategories=AudioVideoEditing;Video;")
        _ficha(c, "ssr.desktop", "Name=SimpleScreenRecorder\nKeywords=screen recorder;screencast;\n"
               "Categories=AudioVideo;Video;Recorder;")
        self.antes = aplicaciones.DIRS
        aplicaciones.DIRS = [c]
        aplicaciones._fichas.cache_clear()

    def tearDown(self):
        aplicaciones.DIRS = self.antes
        aplicaciones._fichas.cache_clear()
        self.d.cleanup()

    def nombres(self, t):
        r = aplicaciones.por_lo_que_hace(t)
        return r and (r[0], [f["nombre"] for f in r[1]])

    def test_por_su_papel(self):
        self.assertEqual(self.nombres("el editor de video"), ("editor de video", ["Shotcut"]))
        self.assertEqual(self.nombres("un programa para grabar la pantalla")[1], ["SimpleScreenRecorder"])
        self.assertEqual(self.nombres("el reproductor")[1][0], "VLC")      # el de video antes que el de música

    def test_no_tienes_ninguno(self):
        self.assertEqual(self.nombres("el editor de audio"), ("editor de audio", []))
        self.assertEqual(self.nombres("la hoja de calculo")[1], [])

    def test_un_nombre_no_es_un_papel(self):
        self.assertIsNone(aplicaciones.por_lo_que_hace("firefox"))
        self.assertIsNone(aplicaciones.por_lo_que_hace("mis fotos de cuba"))

    def test_su_ventana(self):
        f = aplicaciones.fichas()[[x["nombre"] for x in aplicaciones.fichas()].index("Shotcut")]
        self.assertTrue(aplicaciones.es_su_ventana(f, {"clase": "shotcut shotcut"}))
        self.assertFalse(aplicaciones.es_su_ventana(f, {"clase": "konsole konsole"}))


if __name__ == "__main__":
    unittest.main()
