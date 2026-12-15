"""Métricas reales importadas por CSV. No estima ni completa: lo que falta queda vacío."""
import csv, io, re
from collections import defaultdict
from statistics import median
from . import base
from .analisis import plano

# columna interna: nombres aceptados en el CSV (sin tildes ni mayúsculas)
COLUMNAS = {'video': 'video titulo title video_title nombre contenido', 'plataforma': 'plataforma platform red', 'fecha': 'fecha date publicado published posted post_time hora_de_publicacion', 'categoria': 'categoria category', 'gancho': 'gancho hook tipo_de_gancho',
            'duracion': 'duracion duration segundos', 'vistas': 'vistas visualizaciones views video_views reproducciones total_views', 'reproduccion_media': 'reproduccion_media average_watch_time tiempo_promedio average_view_duration', 'retencion': 'retencion retention average_percentage_viewed',
            'finalizacion': 'finalizacion completion_rate watched_full_video porcentaje_de_finalizacion', 'comentarios': 'comentarios comments', 'compartidos': 'compartidos shares', 'guardados': 'guardados saves favorites', 'seguidores': 'seguidores new_followers followers suscriptores subscribers'}
ENTEROS = ('vistas', 'comentarios', 'compartidos', 'guardados', 'seguidores')
MINIMO = 3  # videos por grupo para comparar


def _numero(t, entero):
    t = (t or '').strip().replace('%', '').replace(' ', '')
    if not t:
        return None
    if re.fullmatch(r'\d+:\d\d(:\d\d)?', t):
        s = 0
        for p in t.split(':'):
            s = s * 60 + int(p)
        return s
    if entero:
        t = re.sub(r'[.,](?=\d{3}\b)', '', t)
    v = float(t.replace(',', '.'))
    if v < 0:
        raise ValueError('negativo')
    return int(v) if entero else v


def importar(texto, plataforma=''):
    texto = texto.lstrip('﻿')
    sep = max(',;\t', key=texto.split('\n')[0].count)
    filas = csv.DictReader(io.StringIO(texto), delimiter=sep)
    mapa = {}
    for c in filas.fieldnames or []:
        n = re.sub(r'\W+', '_', plano(c or '')).strip('_')
        k = next((k for k, v in COLUMNAS.items() if n in v.split()), None)
        if k and k not in mapa.values():
            mapa[c] = k
    if 'video' not in mapa.values() or 'vistas' not in mapa.values():
        raise ValueError('El CSV necesita al menos una columna «video» y otra «vistas».')
    n, errores = 0, []
    with base.abrir() as c:
        for i, f in enumerate(filas, 2):
            try:
                x = {k: f[o] for o, k in mapa.items()}
                for k in ('duracion', 'reproduccion_media', 'retencion', 'finalizacion', *ENTEROS):
                    if k in x:
                        x[k] = _numero(x[k], k in ENTEROS)
                x['plataforma'] = (x.get('plataforma') or plataforma or 'sin indicar').strip().lower()
                x['video'], x['fecha'] = (x['video'] or '').strip(), (x.get('fecha') or '').strip()
                if not x['video']:
                    raise ValueError('sin nombre de video')
                m = re.search(r'[T ](\d{1,2}):\d\d', x['fecha'])
                x['hora'] = int(m[1]) if m else None
                p = c.execute("SELECT p.id, k.categoria FROM publications p JOIN video_projects v ON v.id=p.project_id JOIN news_clusters k ON k.id=v.cluster_id WHERE p.titulo=? OR v.titulo=? OR (p.url!='' AND p.url=?) LIMIT 1", (x['video'],) * 3).fetchone()
                if p:
                    x['publication_id'], x['categoria'] = p['id'], x.get('categoria') or p['categoria']
                x['importado'] = base.ahora()
                cs = list(x)
                c.execute(f"INSERT INTO analytics({','.join(cs)}) VALUES({','.join('?' * len(cs))}) ON CONFLICT(plataforma,video,fecha) DO UPDATE SET {','.join(f'{k}=excluded.{k}' for k in cs if k not in ('plataforma', 'video', 'fecha'))}", [x[k] for k in cs])
                n += 1
            except (ValueError, TypeError) as e:
                errores.append(f'Línea {i}: {e}')
    return {'importados': n, 'errores': errores[:20]}


def _franja(h):
    return None if h is None else 'madrugada' if h < 6 else 'mañana' if h < 12 else 'tarde' if h < 18 else 'noche'


def _duracion(d):
    return None if d is None else 'hasta 20 s' if d <= 20 else '21-45 s' if d <= 45 else '46-90 s' if d <= 90 else 'más de 90 s'


def informe():
    xs = base.filas('SELECT * FROM analytics')
    for x in xs:
        x['franja'], x['largo'] = _franja(x['hora']), _duracion(x['duracion'])
    grupos, consejos = {}, []
    for nombre, campo in (('categoría', 'categoria'), ('gancho', 'gancho'), ('duración', 'largo'), ('horario', 'franja'), ('plataforma', 'plataforma')):
        g = defaultdict(list)
        for x in xs:
            if x[campo] and x['vistas'] is not None:
                g[x[campo]].append(x)
        med = lambda v, k: (lambda w: round(median(w), 1) if w else None)([x[k] for x in v if x[k] is not None])
        t = sorted(({'valor': k, 'videos': len(v), 'vistas': med(v, 'vistas'), 'retencion': med(v, 'retencion'), 'finalizacion': med(v, 'finalizacion'), 'compartidos': med(v, 'compartidos')} for k, v in g.items()), key=lambda r: -r['vistas'])
        grupos[nombre] = t
        ok = [r for r in t if r['videos'] >= MINIMO]
        if len(ok) >= 2 and ok[0]['vistas'] >= 1.25 * max(1, ok[-1]['vistas']):
            consejos.append(f"Por {nombre}, «{ok[0]['valor']}» tiene una mediana de {ok[0]['vistas']:,.0f} vistas en {ok[0]['videos']} videos, frente a {ok[-1]['vistas']:,.0f} de «{ok[-1]['valor']}» en {ok[-1]['videos']}. Es una asociación, no una prueba de causa.")
    tot = {k: sum(x[k] or 0 for x in xs) for k in ENTEROS}
    return {'videos': len(xs), 'totales': tot, 'grupos': grupos, 'consejos': consejos, 'nota': '' if consejos else f'Aún no hay datos suficientes para recomendar: hacen falta al menos {MINIMO} videos por grupo y diferencias claras.'}
