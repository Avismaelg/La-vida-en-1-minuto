"""Rutas del panel /noticias. studio.py comprueba antes que la petición venga del propio equipo."""
import json, re, tempfile, threading
from pathlib import Path
from . import agentes, analisis, analitica, base, cola, fuentes, ia, personajes, produccion, programador, recolector

PAGINA = base.RAIZ / 'web' / 'noticias.html'
_lista = threading.Lock()
_sembrada = set()


def preparar():
    with _lista:
        if str(base.carpeta()) not in _sembrada:
            fuentes.sembrar()
            personajes.sembrar()
            programador.sembrar()
            _sembrada.add(str(base.carpeta()))


def iniciar():
    """Al abrir el programa: base lista, respaldo diario y cola en marcha."""
    preparar()
    d = base.carpeta() / 'respaldos'
    if not list(d.glob(f"noticias-{base.ahora()[:10].replace('-', '')}*.db")):
        base.respaldar('diario')
    cola.arrancar()


# ---------------------------------------------------------------- lectura

def _panel(q):
    hoy = base.ahora()[:10]
    n = lambda sql, *p: base.fila(sql, *p)['n']
    return {'hoy': hoy, 'recopiladas': n('SELECT COUNT(*) n FROM news_articles WHERE recopilado>=?', hoy), 'verificadas': n("SELECT COUNT(*) n FROM news_clusters WHERE estado='verificada' AND verificado>=?", hoy),
            'pendientes': n("SELECT COUNT(*) n FROM news_clusters WHERE estado='pendiente' AND actualizado>=?", hoy), 'guiones': n("SELECT COUNT(DISTINCT project_id) n FROM scripts WHERE creado>=?", hoy),
            'videos': n("SELECT COUNT(*) n FROM render_jobs WHERE tipo IN('producir','exportar','resumen') AND estado='hecho' AND fin>=?", hoy), 'revision': n("SELECT COUNT(*) n FROM video_projects WHERE estado='revision'"),
            'en_curso': n("SELECT COUNT(*) n FROM render_jobs WHERE estado IN('en_curso','pendiente','espera')"), 'errores': n("SELECT COUNT(*) n FROM render_jobs WHERE estado='error' AND fin>=?", hoy),
            'render_medio': base.fila("SELECT AVG(segundos) n FROM (SELECT segundos FROM render_jobs WHERE tipo IN('producir','exportar') AND estado='hecho' ORDER BY id DESC LIMIT 10)")['n'],
            'ultima': base.fila('SELECT MAX(ultima_consulta) n FROM news_sources')['n'], 'selecciones': analisis.selecciones(), **_estado(q)}


def _estado(q):
    """Consulta ligera que la página repite cada pocos segundos."""
    return {'recursos': cola.recursos(), 'ia': ia.disponible(), 'automatico': base.ajustes()['automatizacion']['activa'], 'manuales': base.fila("SELECT COUNT(*) n FROM ai_calls WHERE estado='espera'")['n'],
            'tareas': [_tarea(x) for x in base.filas("SELECT * FROM render_jobs WHERE estado IN('en_curso','pendiente','espera') OR fin>=? ORDER BY id DESC LIMIT 12", base.ahora()[:10])]}


def _tarea(x):
    return {**x, 'nombre': cola.TAREAS.get(x['tipo'], (x['tipo'],))[0], 'datos': json.loads(x['datos'])}


def _noticia(q):
    k = int(q['id'])
    arts = base.filas('SELECT a.id, titular, resumen, a.url, autor, publicado, a.actualizado, recopilado, copia_de, entidades, s.nombre medio, s.tipo, s.confianza FROM news_articles a JOIN news_sources s ON s.id=a.source_id WHERE cluster_id=? ORDER BY publicado', k)
    for a in arts:
        a['entidades'] = json.loads(a['entidades'])
        a['historial'] = base.filas('SELECT cuando, campo, antes, despues FROM article_history WHERE article_id=? ORDER BY id DESC LIMIT 10', a['id'])
        for h in a['historial']:
            h['antes'], h['despues'] = (h['antes'] or '')[:300], (h['despues'] or '')[:300]
    return {'noticia': analisis.grupo(k), 'articulos': arts, 'hechos': agentes.hechos([k], False)}


def _proyecto(q):
    pid = int(q['id'])
    p, g = produccion.proyecto(pid), produccion.guion(pid)
    salida = produccion.VIDEOS / p['carpeta'] / 'salida'
    return {'proyecto': p, 'guion': g, 'huella': produccion.huella(pid), 'control': produccion.ultimo_control(pid), 'impedimentos': produccion.impedimentos(pid), 'hechos': agentes.hechos(p['clusters'], False),
            'noticias': [analisis.grupo(k) for k in p['clusters']], 'archivos': sorted(f.name for f in salida.glob('*') if f.name in produccion.ARCHIVOS) if salida.is_dir() else [],
            'publicaciones': [{**x, 'etiquetas': json.loads(x['etiquetas'])} for x in base.filas('SELECT * FROM publications WHERE project_id=? ORDER BY id', pid)], 'confirma': produccion.CONFIRMA,
            'versiones': base.filas('SELECT version, autor, creado FROM scripts WHERE project_id=? ORDER BY version DESC LIMIT 12', pid)}


LEER = {
    'panel': _panel, 'estado': _estado, 'noticia': _noticia, 'proyecto': _proyecto,
    'noticias': lambda q: {'noticias': analisis.grupos(q.get('categoria', ''), q.get('provincia', ''), q.get('estado', ''), q.get('texto', ''), 80)},
    'tendencias': lambda q: {'temas': analisis.tendencias(), 'categorias': base.filas("SELECT categoria, COUNT(*) n FROM news_clusters WHERE actualizado>=? GROUP BY 1 ORDER BY 2 DESC", base.ahora()[:10])},
    'proyectos': lambda q: {'proyectos': base.filas("SELECT p.*, k.categoria, (SELECT COUNT(*) FROM project_clusters WHERE project_id=p.id) noticias FROM video_projects p JOIN news_clusters k ON k.id=p.cluster_id ORDER BY p.id DESC LIMIT 100")},
    'opciones': lambda q: {'categorias': analisis.TODAS, 'provincias': sorted(analisis.PROVINCIAS), 'formatos': {k: v[0] for k, v in agentes.FORMATOS.items()}, 'calidades': list(produccion.CALIDADES), 'visuales': agentes.VISUALES, 'obliga': agentes.OBLIGA,
                           'iconos': agentes.ICONOS, 'lugares': agentes.LUGARES, 'animos': agentes.ANIMOS, 'plataformas': agentes.PLATAFORMAS},
    'personajes': lambda q: {'personajes': [{**c, 'datos': json.loads(c['datos'])} for c in base.filas('SELECT * FROM characters ORDER BY rowid')], 'voces': base.filas('SELECT * FROM voice_profiles ORDER BY rowid')},
    'fuentes': lambda q: {'fuentes': base.filas('SELECT s.*, (SELECT COUNT(*) FROM news_articles WHERE source_id=s.id) total FROM news_sources s ORDER BY tipo, nombre')},
    'ajustes': lambda q: {'ajustes': base.ajustes(), 'marca': json.loads(base.fila('SELECT datos FROM brand_profiles WHERE id=?', base.ajustes()['marca'])['datos']), 'ia': ia.disponible()},
    'automatizacion': lambda q: {'tareas': base.filas('SELECT * FROM automation_jobs ORDER BY hora'), 'activa': base.ajustes()['automatizacion']['activa']},
    'cola': lambda q: {'tareas': [_tarea(x) for x in base.filas('SELECT * FROM render_jobs ORDER BY id DESC LIMIT 80')]},
    'publicaciones': lambda q: {'publicaciones': [{**x, 'etiquetas': json.loads(x['etiquetas'])} for x in base.filas("SELECT u.*, p.titulo proyecto, p.estado estado_proyecto FROM publications u JOIN video_projects p ON p.id=u.project_id ORDER BY COALESCE(programada, publicada, p.creado) DESC, u.id LIMIT 200")]},
    'recursos': lambda q: {'archivos': base.filas('SELECT m.*, p.titulo FROM media_assets m JOIN video_projects p ON p.id=m.project_id ORDER BY m.id DESC LIMIT 200'), 'musica': sorted(f.name for f in produccion.motor.MEDIA.glob('*') if f.suffix in produccion.motor.AUDIOS)},
    'analitica': lambda q: analitica.informe(),
    'auditoria': lambda q: {'registros': base.filas('SELECT * FROM audit_logs ORDER BY id DESC LIMIT 100')},
    'pedidos': lambda q: {'espera': base.filas("SELECT id, rol, pedido, creado FROM ai_calls WHERE estado='espera' ORDER BY id"), 'ultimos': base.filas("SELECT rol, proveedor, estado, error, segundos, creado FROM ai_calls WHERE estado!='espera' ORDER BY id DESC LIMIT 25")},
}


# ---------------------------------------------------------------- acciones

def _tarea_nueva(d):
    datos = {k: int(d[k]) for k in ('noticia', 'proyecto') if d.get(k)}
    if d.get('calidad'):
        if d['calidad'] not in produccion.CALIDADES:
            raise ValueError('Calidad desconocida.')
        datos['calidad'] = d['calidad']
    return {'tarea': cola.poner(d['tipo'], datos, datos.get('proyecto'))}


def _crear(d):
    pid = produccion.crear([int(k) for k in d['noticias']], d.get('formato'), d.get('calidad'), d.get('personaje'))
    return {'proyecto': pid, 'tarea': cola.poner('producir' if d.get('video') else 'guion', {'proyecto': pid}, pid) if d.get('empezar', True) else None}


def _importar(d):
    a = recolector.importar(str(d['url']))
    analisis.procesar()
    a = base.fila('SELECT cluster_id, titular, opinion FROM news_articles WHERE id=?', a['id'])
    if not a['cluster_id']:
        raise ValueError('Ese enlace es una página de opinión o rutina, no una noticia.')
    analisis.puntuar([a['cluster_id']])
    return {'noticia': a['cluster_id'], 'titular': a['titular']}


def _guardar_guion(d):
    es = [{'narracion': str(e['narracion']), 'visual': agentes.revisar_visual(e['visual'], n) if e.get('visual') else {}, 'entra': e.get('entra'), 'hechos': [int(h) for h in e.get('hechos', [])]} for n, e in enumerate(d['escenas'], 1)]
    produccion.guardar_guion(int(d['proyecto']), str(d['titulo']), es, 'usuario')
    return {'ok': True}


def _descartar(d):
    base.hacer("UPDATE news_clusters SET estado=? WHERE id=?", 'descartada' if d.get('si', True) else 'pendiente', int(d['noticia']))
    base.auditar('usuario', 'descartar' if d.get('si', True) else 'recuperar', d['noticia'])


COLOR = r'#[0-9a-fA-F]{6}'


def _personaje(d):
    i, x = str(d['id']).strip().lower(), d['datos']
    if not re.fullmatch(r'[a-z0-9-]{2,30}', i) or not str(d['nombre']).strip():
        raise ValueError('El identificador lleva minúsculas, números o guiones, y el nombre es obligatorio.')
    if any(not re.fullmatch(COLOR, str(x.get(k, ''))) for k in ('piel', 'pelo', 'ropa', 'pantalon')) or x.get('corbata') and not re.fullmatch(COLOR, x['corbata']):
        raise ValueError('Los colores deben tener el formato #rrggbb.')
    if x.get('peinado') not in ('corto', 'melena', 'rastas'):
        raise ValueError('Peinado desconocido.')
    limpio = {k: x.get(k, '') for k in ('personalidad', 'peinado', 'piel', 'pelo', 'ropa', 'pantalon', 'corbata')} | {'lentes': bool(x.get('lentes'))}
    base.hacer('INSERT INTO characters VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET nombre=excluded.nombre, rol=excluded.rol, voice_id=excluded.voice_id, datos=excluded.datos', i, str(d['nombre'])[:40], str(d.get('rol', ''))[:60], d.get('voice_id') or None, json.dumps(limpio, ensure_ascii=False))


def _voz(d):
    if not re.fullmatch(r'[a-z0-9-]{2,30}', d['id']) or d['proveedor'] not in ('edge', 'system') or d['proveedor'] == 'edge' and not re.fullmatch(r'[A-Za-z]{2,3}-[A-Z]{2}-\w+', d['voz']):
        raise ValueError('Voz no válida. Ejemplo: es-DO-RamonaNeural.')
    if not re.fullmatch(r'[+-]\d{1,2}%', d['ritmo']) or not re.fullmatch(r'[+-]\d{1,2}Hz', d['tono']):
        raise ValueError('El ritmo se escribe como +6% y el tono como -4Hz.')
    base.hacer('INSERT INTO voice_profiles VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET nombre=excluded.nombre, proveedor=excluded.proveedor, voz=excluded.voz, ritmo=excluded.ritmo, tono=excluded.tono', d['id'], d['nombre'][:60], d['proveedor'], d['voz'], d['ritmo'], d['tono'])


def _probar_voz(d):
    """WAV corto con la voz elegida."""
    import motor, wave, io
    v = base.fila('SELECT * FROM voice_profiles WHERE id=?', d['id'])
    if not v:
        raise ValueError('Esa voz no existe.')
    with tempfile.TemporaryDirectory() as td:
        pcm, _, _ = motor.sintetizar(str(d.get('texto') or 'Esto es Pulso RD. La noticia, clara.')[:300], v['proveedor'], v['voz'], v['ritmo'], Path(td), 0, None, v['tono'])
    b = io.BytesIO()
    with wave.open(b, 'wb') as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(motor.HZ)
        f.writeframes(pcm.tobytes())
    return b.getvalue(), 'audio/wav'


def _marca(d):
    m = d['marca']
    if not str(m.get('nombre', '')).strip() or len(m['nombre']) > 24 or any(not re.fullmatch(COLOR, str(m.get(k, ''))) for k in ('oscuro', 'principal', 'acento')):
        raise ValueError('La marca necesita un nombre de hasta 24 letras y tres colores #rrggbb.')
    limpio = {'nombre': m['nombre'].strip(), 'lema': str(m.get('lema', ''))[:50], 'marca_agua': bool(m.get('marca_agua', True)), **{k: m[k] for k in ('oscuro', 'principal', 'acento')}}
    base.hacer('UPDATE brand_profiles SET nombre=?, datos=? WHERE id=?', limpio['nombre'], json.dumps(limpio, ensure_ascii=False), base.ajustes()['marca'])


def _fuente(d):
    if not 0 <= int(d['confianza']) <= 100:
        raise ValueError('La confianza va de 0 a 100.')
    f = base.fila('SELECT metodo FROM news_sources WHERE id=?', d['id'])
    if not f or d['activa'] and f['metodo'] == 'ninguno':
        raise ValueError('Esa fuente no se puede consultar automáticamente.')
    base.hacer('UPDATE news_sources SET activa=?, confianza=? WHERE id=?', int(bool(d['activa'])), int(d['confianza']), d['id'])


def _proyecto_opciones(d):
    if d['calidad'] not in produccion.CALIDADES or not base.fila('SELECT 1 FROM characters WHERE id=?', d['personaje']):
        raise ValueError('Opción no válida.')
    produccion._estado(int(d['proyecto']), calidad=d['calidad'], character_id=d['personaje'])


def _responder(d):
    rol = ia.responder(int(d['id']), str(d['texto']))
    cola.reanudar_espera()
    return {'rol': rol}


HACER = {
    'tarea': _tarea_nueva, 'crear': _crear, 'importar': _importar, 'guion': _guardar_guion, 'descartar': _descartar, 'personaje': _personaje, 'voz': _voz, 'probar_voz': _probar_voz, 'marca': _marca, 'fuente': _fuente,
    'proyecto': _proyecto_opciones, 'responder': _responder,
    'cancelar': lambda d: cola.cancelar(int(d['id'])),
    'aprobar': lambda d: produccion.aprobar(int(d['proyecto']), str(d.get('quien', '')), d.get('confirma', [])),
    'publicada': lambda d: produccion.publicada(int(d['proyecto']), d['plataforma'], str(d.get('url', '')).strip()),
    'programar': lambda d: produccion.programar(int(d['proyecto']), d['plataforma'], str(d.get('cuando', ''))),
    'retractar': lambda d: produccion.retractar(int(d['proyecto']), str(d.get('quien', '')), str(d.get('motivo', ''))),
    'borrar': lambda d: produccion.borrar(int(d['proyecto'])),
    'ajustes': lambda d: (base.guardar_ajustes(d['cambios']), analisis.puntuar() if 'pesos' in d['cambios'] else None) and None,
    'automatico': lambda d: programador.activar(d['activa']),
    'horario': lambda d: programador.cambiar(d['id'], d['hora'], d['activa']),
    'metricas': lambda d: analitica.importar(str(d['csv']), str(d.get('plataforma', ''))),
    'respaldo': lambda d: {'archivo': str(base.respaldar())},
}


def get(ruta, q):
    """Devuelve dict, (bytes, tipo) o Path."""
    preparar()
    if ruta == 'vista':
        return produccion.vista(int(q['proyecto']), int(q['n']), float(q.get('p', .7))), 'image/png'
    if ruta == 'archivo':
        p = produccion.proyecto(int(q['proyecto']))
        f = produccion.VIDEOS / p['carpeta'] / 'salida' / q['nombre']
        if q['nombre'] not in produccion.ARCHIVOS or not f.is_file():
            raise FileNotFoundError
        return f
    return LEER[ruta](q)


def post(ruta, d):
    preparar()
    r = HACER[ruta](d)
    return r if r is not None else {'ok': True}
