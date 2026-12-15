"""Noticiero sin internet: base temporal, artículos de muestra y una IA falsa servida en local."""
import json, os, tempfile, threading, unittest
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

from noticias import agentes, analisis, analitica, api, base, cola, ia, produccion, programador, recolector

RSS = '''<?xml version="1.0"?><rss version="2.0"><channel><item><title>Abren un puente en Azua</title><link>https://ejemplo.do/a?utm_source=x</link>
<description>&lt;p&gt;Costó &lt;b&gt;RD$40 millones&lt;/b&gt;.&lt;/p&gt;&lt;script&gt;x()&lt;/script&gt;</description><pubDate>Mon, 14 Dec 2026 10:00:00 -0400</pubDate><category>Nacionales</category></item></channel></rss>'''
TEXTO = {'a': 'El ministro de Obras Públicas inauguró ayer el puente sobre el río Vía en Azua. La obra costó RD$40 millones y tiene 120 metros de largo. Beneficiará a varias comunidades agrícolas de la provincia.',
         'b': 'Un nuevo puente quedó abierto en la provincia Azua tras nueve meses de trabajos. La estructura tiene 120 metros de largo, y la obra costó RD$40 millones según las autoridades del sector.'}


class FalsaIA(BaseHTTPRequestHandler):
    """Responde como un servidor compatible con OpenAI, según el agente que pregunta."""
    respuestas, pedidos = {}, []

    def do_POST(self):
        d = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        sistema = d['messages'][0]['content']
        self.pedidos.append(d)
        r = next((v for k, v in self.respuestas.items() if k in sistema), {})
        b = json.dumps({'choices': [{'message': {'content': '```json\n' + json.dumps(r() if callable(r) else r) + '\n```'}}]}).encode()
        self.send_response(200)
        self.send_header('Content-Length', str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass


class Base(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.td.cleanup)
        videos = Path(self.td.name) / 'videos'
        for p in (mock.patch.dict(os.environ, AVITECH_DATOS=self.td.name), mock.patch.object(produccion, 'VIDEOS', videos), mock.patch.object(recolector, 'completar', lambda i, f=0: base.fila('SELECT texto FROM news_articles WHERE id=?', i)['texto'])):
            p.start()
            self.addCleanup(p.stop)
        api.preparar()

    def nota(self, fuente, n, titular='Inauguran puente de 120 metros en Azua', texto=None):
        return recolector.guardar(fuente, [{'titular': titular, 'url': f'https://ejemplo.do/{n}', 'resumen': titular + ' con fondos públicos.', 'texto': texto or TEXTO[n], 'autor': '', 'publicado': base.ahora(), 'actualizado': None, 'secciones': ['Nacionales']}])

    def noticia(self):
        fs = [f['id'] for f in base.filas("SELECT id FROM news_sources WHERE tipo='medio' LIMIT 2")]
        self.nota(fs[0], 'a')
        self.nota(fs[1], 'b')
        analisis.procesar()
        analisis.puntuar()
        ks = {a['cluster_id'] for a in base.filas('SELECT cluster_id FROM news_articles')}
        self.assertEqual(len(ks), 1, 'dos notas del mismo hecho forman un acontecimiento')
        return ks.pop()

    def verificada(self, hechos=None):
        k = self.noticia()
        arts = {a['id']: dict(a, source_id=a['source_id'], fuente_tipo='medio') for a in base.filas('SELECT * FROM news_articles')}
        i, j = sorted(arts)
        self.ids = (i, j)
        r = {'hechos': hechos or [{'afirmacion': 'La obra costó RD$40 millones.', 'tipo': 'hecho', 'atribuido_a': '', 'citas': [{'articulo': i, 'cita': 'La obra costó RD$40 millones'}, {'articulo': j, 'cita': 'la obra costó RD$40 millones'}]},
                                  {'afirmacion': 'El puente mide 120 metros.', 'tipo': 'hecho', 'atribuido_a': '', 'citas': [{'articulo': i, 'cita': 'tiene 120 metros de largo'}, {'articulo': j, 'cita': 'tiene 120 metros de largo'}]}],
             'fecha_acontecimiento': '', 'contradicciones': [], 'resumen_neutral': 'x'}
        return k, agentes._guardar_hechos(k, r, arts)

    def proyecto(self):
        k, _ = self.verificada()
        pid = produccion.crear([k])
        hs = [h['id'] for h in agentes.hechos([k])]
        self.escenas = [{'narracion': 'Azua tiene un puente nuevo.', 'hechos': [hs[1]], 'visual': {'tipo': 'titular', 'titulo': 'Puente nuevo en Azua', 'icono': 'obra'}},
                        {'narracion': 'La obra costó 40 millones de pesos.', 'hechos': [hs[0]], 'visual': {'tipo': 'dato', 'valor': 'RD$40 millones', 'etiqueta': 'Costo de la obra', 'icono': 'dinero'}},
                        {'narracion': '¿Qué opinas?', 'hechos': [], 'visual': {'tipo': 'cierre', 'titulo': '¿Qué opinas?'}}]
        produccion.guardar_guion(pid, 'Puente nuevo en Azua', self.escenas, 'usuario')
        return k, pid

    def listo(self):
        """Proyecto con control, textos y un video simulado de esta misma versión."""
        k, pid = self.proyecto()
        self.assertTrue(produccion.controlar(pid, con_ia=False), produccion.ultimo_control(pid))
        d = produccion.VIDEOS / produccion.proyecto(pid)['carpeta'] / 'salida'
        d.mkdir(parents=True)
        (d / 'video.mp4').write_bytes(b'x')
        produccion._estado(pid, huella_video='estandar:' + produccion.huella(pid), estado='revision')
        base.hacer("INSERT INTO publications(project_id,plataforma,titulo,descripcion) VALUES(?,'tiktok','t','d')", pid)
        return k, pid


class Recoleccion(Base):
    def test_rss_limpio_y_sin_seguimiento(self):
        n = recolector.leer_rss(RSS.encode())[0]
        self.assertIn('RD$40 millones', n['resumen'])
        self.assertNotIn('<', n['resumen'])
        self.assertNotIn('x()', n['resumen'])
        self.assertNotIn('utm_source', recolector.canonica(n['url']))

    def test_no_duplica_y_guarda_el_historial(self):
        f = base.fila("SELECT id FROM news_sources WHERE tipo='medio'")['id']
        self.assertEqual(len(self.nota(f, 'a')[0]), 1)
        self.assertEqual(self.nota(f, 'a'), ([], []))
        self.assertEqual(len(self.nota(f, 'a', texto='La obra costó RD$55 millones, corrigió el ministerio esta tarde.')[1]), 1)
        self.assertIn('40', base.fila("SELECT antes FROM article_history WHERE campo='texto'")['antes'])

    def test_rechaza_direcciones_internas(self):
        for u in ('http://127.0.0.1/x', 'http://localhost:8765/', 'http://192.168.1.1/', 'file:///c:/x', 'http://[::1]/'):
            with self.assertRaises(ValueError, msg=u):
                recolector.descargar(u)


class Verificacion(Base):
    def test_dos_medios_confirman(self):
        _, r = self.verificada()
        self.assertEqual((r['estado'], r['confirmadas']), ('verificada', 2))

    def test_cita_inventada_y_cifra_alterada_se_rechazan(self):
        k = self.noticia()
        arts = {a['id']: dict(a, fuente_tipo='medio') for a in base.filas('SELECT * FROM news_articles')}
        i = min(arts)
        agentes._guardar_hechos(k, {'hechos': [{'afirmacion': 'Hubo heridos.', 'tipo': 'hecho', 'atribuido_a': '', 'citas': [{'articulo': i, 'cita': 'dejó varios heridos graves'}]},
                                              {'afirmacion': 'La obra costó RD$400 millones.', 'tipo': 'hecho', 'atribuido_a': '', 'citas': [{'articulo': i, 'cita': 'La obra costó RD$40 millones'}]},
                                              {'afirmacion': 'El contratista robó.', 'tipo': 'acusacion', 'atribuido_a': '', 'citas': [{'articulo': i, 'cita': 'La obra costó RD$40 millones'}]}],
                                   'fecha_acontecimiento': '', 'contradicciones': [], 'resumen_neutral': ''}, arts)
        self.assertEqual([h['estado'] for h in agentes.hechos([k], False)], ['sin_respaldo', 'rechazado', 'rechazado'])
        self.assertEqual(analisis.grupo(k)['estado'], 'no_verificada')
        with self.assertRaises(ValueError):
            produccion.producir(produccion.crear([k]))

    def test_acusacion_no_se_cuenta_como_condena(self):
        ev = [{'cita': 'el fiscal lo acusa de estafa', 'titular': 'Acusan a un hombre'}]
        h = {1: {'id': 1, 'afirmacion': 'El fiscal lo acusa de estafa.', 'tipo': 'acusacion', 'estado': 'confirmado', 'atribuido_a': 'el fiscal', 'evidencia': ev}}
        grave = lambda t: any(x['grave'] for x in agentes.problemas_escenas([{'narracion': t, 'hechos': [1], 'visual': {}}], h))
        self.assertTrue(grave('Es culpable de estafa.'))
        self.assertFalse(grave('El fiscal lo acusa de estafa.'))


    def test_avisa_de_fechas_relativas_y_fuente_unica_una_sola_vez(self):
        h = {1: {'id': 1, 'afirmacion': 'Abre el puente.', 'tipo': 'hecho', 'estado': 'una_fuente', 'atribuido_a': '', 'evidencia': []}}
        ver = lambda *ts: [x['texto'] for x in agentes.problemas_escenas([{'narracion': t, 'hechos': [1], 'visual': {}} for t in ts], h)]
        self.assertIn('desde manana', ver('Según Hoy Digital, abre desde mañana.')[0])
        self.assertEqual(ver('Según Diario Libre, abre el puente.', 'El puente abre por la mañana.'), [])
        self.assertEqual(len(ver('Abre el puente.')), 1)


class Produccion(Base):
    def test_control_bloquea_una_cifra_cambiada(self):
        _, pid = self.proyecto()
        self.escenas[1]['narracion'] = 'La obra costó 90 millones de pesos.'
        produccion.guardar_guion(pid, 'Puente', self.escenas, 'usuario')
        self.assertFalse(produccion.controlar(pid, con_ia=False))
        self.assertEqual(produccion.proyecto(pid)['estado'], 'bloqueado')
        with self.assertRaisesRegex(ValueError, 'control editorial'):
            produccion.exportar(pid)

    def test_aprobar_exige_persona_comprobaciones_y_version_exacta(self):
        _, pid = self.listo()
        todo = list(produccion.CONFIRMA)
        for quien, conf in (('', todo), ('Ana', todo[:2])):
            with self.assertRaises(ValueError):
                produccion.aprobar(pid, quien, conf)
        self.escenas[0]['narracion'] = 'Azua estrena puente.'
        produccion.guardar_guion(pid, 'Puente', self.escenas, 'usuario')
        with self.assertRaisesRegex(ValueError, 'Falta'):
            produccion.aprobar(pid, 'Ana', todo)

    def test_publicar_exige_aprobacion(self):
        _, pid = self.listo()
        with self.assertRaises(ValueError):
            produccion.publicada(pid, 'tiktok', '')
        produccion.aprobar(pid, 'Ana', list(produccion.CONFIRMA))
        produccion.publicada(pid, 'tiktok', 'https://ejemplo.com/v')
        self.assertEqual(produccion.proyecto(pid)['estado'], 'publicado')
        with self.assertRaises(ValueError):
            produccion.borrar(pid)
        self.assertEqual(produccion.retractar(pid, 'Ana', 'El costo era otro.')['retirar'], ['https://ejemplo.com/v'])

    def test_noticia_cambiada_invalida_aunque_se_verifique_otra_vez(self):
        k, pid = self.listo()
        self.assertEqual(produccion.impedimentos(pid), [])
        a = base.fila('SELECT * FROM news_articles WHERE id=?', self.ids[0])
        self.nota(a['source_id'], 'a', texto='La obra costó RD$55 millones, corrigió el ministerio esta tarde en Azua.')
        self.assertTrue(produccion.proyecto(pid)['desactualizado'])
        arts = {x['id']: dict(x, fuente_tipo='medio') for x in base.filas('SELECT * FROM news_articles')}
        c = [{'articulo': self.ids[0], 'cita': 'La obra costó RD$55 millones'}]
        agentes._guardar_hechos(k, {'hechos': [{'afirmacion': 'La obra costó RD$55 millones.', 'tipo': 'hecho', 'atribuido_a': '', 'citas': c}, {'afirmacion': 'El ministerio corrigió el costo.', 'tipo': 'hecho', 'atribuido_a': '', 'citas': c}],
                                   'fecha_acontecimiento': '', 'contradicciones': [], 'resumen_neutral': ''}, arts)
        self.assertEqual(produccion.proyecto(pid)['desactualizado'], '')
        self.assertIn('vigente', ' '.join(produccion.impedimentos(pid)))
        with self.assertRaises(ValueError):
            produccion.aprobar(pid, 'Ana', list(produccion.CONFIRMA))

    def test_fuentes_llevan_de_cada_frase_al_articulo(self):
        _, pid = self.proyecto()
        doc, arts = produccion._fuentes(pid)
        self.assertIn('https://ejemplo.do/a', doc)
        self.assertIn('«La obra costó RD$40 millones»', doc)
        self.assertEqual(len(arts), 2)

    def test_vista_previa_de_cada_tipo_de_escena(self):
        _, pid = self.proyecto()
        for n in (1, 2, 3):
            self.assertTrue(produccion.vista(pid, n, ancho=180).startswith(b'\x89PNG'))


class Inteligencia(Base):
    def setUp(self):
        super().setUp()
        FalsaIA.pedidos.clear()
        s = HTTPServer(('127.0.0.1', 0), FalsaIA)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        base.guardar_ajustes({'ia': {'proveedor': 'compatible', 'url': f'http://127.0.0.1:{s.server_port}/v1', 'modelo': 'prueba'}})
        self.esq = agentes.OBJ(['x'], x={'type': 'integer', 'maximum': 5})

    def test_valida_reintenta_y_no_repite_llamadas(self):
        rs = iter([{'x': 9}, {'x': 3}])
        FalsaIA.respuestas = {'prueba': lambda: next(rs)}
        self.assertEqual(ia.pedir('r', 'prueba', 'a', self.esq), {'x': 3})
        self.assertEqual(ia.pedir('r', 'prueba', 'a', self.esq), {'x': 3})
        self.assertEqual(len(FalsaIA.pedidos), 2)
        self.assertIn('rechazada', FalsaIA.pedidos[1]['messages'][1]['content'])

    def test_limite_diario(self):
        base.guardar_ajustes({'ia': {'max_llamadas_dia': 0}})
        with self.assertRaises(ia.SinIA):
            ia.pedir('r', 'prueba', 'a', self.esq)

    def test_modo_manual_espera_y_continua(self):
        base.guardar_ajustes({'ia': {'proveedor': 'manual'}})
        with self.assertRaises(ia.NecesitaManual) as e:
            ia.pedir('r', 'prueba', 'a', self.esq)
        with self.assertRaises(ValueError):
            ia.responder(e.exception.id, '{"x": "no"}')
        ia.responder(e.exception.id, 'Claro:\n```json\n{"x": 4}\n```')
        self.assertEqual(ia.pedir('r', 'prueba', 'a', self.esq), {'x': 4})


class Cola(Base):
    def correr(self, f, **k):
        with mock.patch.dict(cola.TAREAS, prueba=('Prueba', f)):
            i = cola.poner('prueba', **k)
            while (j := cola.siguiente()):
                cola.ejecutar(j)
        return base.fila('SELECT * FROM render_jobs WHERE id=?', i)

    def test_exito_error_y_reintento(self):
        self.assertEqual(self.correr(lambda a, d: {'n': 1})['estado'], 'hecho')

        def red(a, d):
            raise ValueError('El servidor no respondió')

        def editorial(a, d):
            raise ValueError('El control bloqueó el guion')
        r = self.correr(red, datos={'a': 1})
        self.assertEqual(r['estado'], 'pendiente')
        self.assertGreater(r['no_antes'], 0)
        self.assertEqual(self.correr(editorial, datos={'a': 2})['estado'], 'error')

    def test_no_repite_una_tarea_igual(self):
        self.assertEqual(cola.poner('actualizar'), cola.poner('actualizar'))

    def test_cancelar_en_marcha(self):
        def f(a, d):
            cola.cancelar(1)
            a(50, 'sigo')
            self.fail('debió detenerse')
        self.assertEqual(self.correr(f)['estado'], 'cancelado')

    def test_recupera_tras_un_cierre(self):
        i = cola.poner('actualizar')
        cola.siguiente()
        cola.recuperar()
        self.assertEqual(base.fila('SELECT estado FROM render_jobs WHERE id=?', i)['estado'], 'pendiente')


class Programador(Base):
    def test_apagado_no_hace_nada_y_encendido_recupera_lo_reciente(self):
        hoy = datetime.now(base.RD).replace(hour=8, minute=0, second=0, microsecond=0)
        self.assertEqual(programador.revisar(hoy), [])
        base.guardar_ajustes({'automatizacion': {'activa': True}})
        self.assertEqual(programador.revisar(hoy), ['recopilar', 'clasificar', 'verificar', 'guiones', 'videos'])
        self.assertEqual(programador.revisar(hoy), [])
        self.assertEqual(programador.revisar(hoy + timedelta(days=1, hours=15)), ['tarde', 'resumen'])  # 23:00: lo de la mañana ya caducó

    def test_ninguna_tarea_automatica_aprueba_ni_publica(self):
        import inspect
        self.assertNotRegex(inspect.getsource(cola) + inspect.getsource(programador), r'aprobar\(|publicada\(')


class Analitica(Base):
    def test_importa_sin_inventar(self):
        r = analitica.importar('Título;Vistas;Retención;Fecha\nA;1.234;45,5%;2026-12-01 18:30\nB;;;\nC;malo;;', 'tiktok')
        self.assertEqual(r['importados'], 2)
        self.assertEqual(len(r['errores']), 1)
        a, b = base.filas('SELECT * FROM analytics ORDER BY video')
        self.assertEqual((a['vistas'], a['retencion'], a['hora']), (1234, 45.5, 18))
        self.assertIsNone(b['vistas'])
        self.assertEqual(analitica.informe()['consejos'], [])
        with self.assertRaises(ValueError):
            analitica.importar('a,b\n1,2')


class Datos(Base):
    def test_respaldo_y_ajustes_validados(self):
        self.assertTrue(Path(base.respaldar()).stat().st_size > 10000)
        for malo in ({'pesos': {'impacto': 90}}, {'nada': 1}, {'ia': {'modelo': 5}}):
            with self.assertRaises(ValueError, msg=str(malo)):
                base.guardar_ajustes(malo)


if __name__ == '__main__':
    unittest.main()
