"""Lo que ya funcionaba en AviTech Studio AI y debe seguir funcionando. No usa internet."""
import array, hashlib, json, math, tempfile, threading, unittest, urllib.error, urllib.request
from pathlib import Path
import motor, pelicula, studio

MUESTRA = json.loads(studio.SAMPLE.read_text(encoding='utf-8'))


class Editor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = studio.Servidor(('127.0.0.1', 0), studio.Handler)
        cls.url = f'http://127.0.0.1:{cls.s.server_address[1]}'
        threading.Thread(target=cls.s.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.s.shutdown()
        cls.s.server_close()

    def pedir(self, ruta, datos=None, **cab):
        r = urllib.request.Request(self.url + ruta, None if datos is None else json.dumps(datos).encode(), cab)
        with urllib.request.urlopen(r, timeout=60) as f:
            return f.read()

    def test_pagina_y_muestra(self):
        self.assertIn(b'AviTech Studio AI', self.pedir('/'))
        self.assertEqual(json.loads(self.pedir('/api/sample'))['brand'], 'Mis Cheles')

    def test_plantilla(self):
        p = json.loads(self.pedir('/api/template', {'brand': 'Prueba', 'idea': 'Una idea'}))
        self.assertEqual((p['brand'], len(p['scenes'])), ('Prueba', 5))
        motor.validate(p)

    def test_vista_previa(self):
        self.assertTrue(self.pedir('/api/preview', {'project': MUESTRA, 'index': 0}).startswith(b'\x89PNG'))

    def test_rechaza_otro_origen(self):
        with self.assertRaises(urllib.error.HTTPError) as e:
            self.pedir('/api/sample', Origin='https://ejemplo.com')
        self.assertEqual(e.exception.code, 403)

    def test_ruta_inexistente(self):
        with self.assertRaises(urllib.error.HTTPError) as e:
            self.pedir('/api/nada')
        self.assertEqual(e.exception.code, 404)


class Motor(unittest.TestCase):
    def test_exporta_video_sin_voz(self):
        p = json.loads(json.dumps(MUESTRA))
        p['scenes'] = p['scenes'][:2]
        for s in p['scenes']:
            s['duration'] = 2
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / 'v.mp4'
            motor.render(motor.validate(p), f, 540, 24)
            self.assertGreater(f.stat().st_size, 20000)
            motor.run([motor.ffmpeg(), '-v', 'error', '-i', str(f), '-f', 'null', '-'])


class Pelicula(unittest.TestCase):
    G = {'voz': {'modo': 'edge'}, 'escenas': [{'narracion': 'Hola mundo, esto es.', 'efectos': [{'sonido': 'pop', 'en': 'mundo'}]},
                                             {'narracion': 'Segunda escena breve.', 'entra': 'fundido'}]}
    PALABRAS = [(j * .4, j * .4 + .3, w) for j, w in enumerate('Hola mundo, esto es. Segunda escena breve.'.split())]

    def test_plan_cubre_todo_sin_huecos(self):
        p = pelicula.planificar(self.G, self.PALABRAS, 3)
        self.assertEqual(p[0]['ini'], 0)
        self.assertAlmostEqual(p[0]['fin'], p[1]['ini'])
        self.assertEqual([len(e['palabras']) for e in p], [4, 3])
        self.assertAlmostEqual(pelicula.eventos(p)[0][0], .4 + pelicula.ENTRADA)

    def test_srt(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / 'a.srt'
            pelicula.srt(pelicula.planificar(self.G, self.PALABRAS, 3), f)
            self.assertIn('00:00:00,120 --> ', f.read_text(encoding='utf-8'))

    def test_sonidos(self):
        for n in pelicula.SONIDOS:
            y = pelicula.sonido(n)
            self.assertTrue(len(y) and math.isfinite(float(abs(y).max())), n)

    def test_nombre_de_video_seguro(self):
        with self.assertRaises(ValueError):
            pelicula.leer('../fuera')


if __name__ == '__main__':
    unittest.main()
