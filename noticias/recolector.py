"""Consulta las fuentes con respeto: robots.txt, pausas por sitio, caché condicional y sin saltar muros de pago."""
import hashlib, html, ipaddress, json, re, socket, time, unicodedata, urllib.error, urllib.request, urllib.robotparser
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit
from . import base

AGENTE = 'Mozilla/5.0 (compatible; LectorRSS/1.0)'
TOPE = 6_000_000
_ultima, _robots = {}, {}


class SinPermiso(ValueError):
    pass


# ---------------------------------------------------------------- red

def _publica(url):
    """Solo http(s) hacia direcciones públicas: un enlace pegado no puede apuntar a la red local."""
    p = urlsplit(url)
    if p.scheme not in ('http', 'https') or not p.hostname:
        raise ValueError('El enlace debe empezar por http:// o https://')
    try:
        dirs = socket.getaddrinfo(p.hostname, None)
    except OSError:
        raise ValueError('No se encontró ese sitio. Revisa el enlace o la conexión.')
    for x in dirs:
        if not ipaddress.ip_address(x[4][0].split('%')[0]).is_global:
            raise ValueError('Ese enlace apunta a una red privada.')


class _Redirige(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, nueva):
        _publica(nueva)
        return super().redirect_request(req, fp, code, msg, headers, nueva)


_abridor = urllib.request.build_opener(_Redirige)


def _pausa(p):
    sitio, reglas = p.netloc, _robots[f'{p.scheme}://{p.netloc}'][1]
    minimo = max(base.ajustes()['recoleccion']['pausa_por_sitio'], float(reglas.crawl_delay(AGENTE) or 0))
    espera = _ultima.get(sitio, -1e9) + minimo - time.monotonic()
    if espera > 0:
        time.sleep(min(espera, 30))
    _ultima[sitio] = time.monotonic()


def _permitido(url):
    p = urlsplit(url)
    raiz = f'{p.scheme}://{p.netloc}'
    if raiz not in _robots or time.time() - _robots[raiz][0] > 43200:
        rp = urllib.robotparser.RobotFileParser()
        try:
            _publica(raiz)
            with _abridor.open(urllib.request.Request(raiz + '/robots.txt', headers={'User-Agent': AGENTE}), timeout=15) as f:
                rp.parse(f.read(500_000).decode('utf-8', 'replace').splitlines())
        except urllib.error.HTTPError as e:
            if e.code in (401, 403) or e.code >= 500:
                rp.disallow_all = True  # el sitio no deja leer sus reglas: no se insiste
            else:
                rp.allow_all = True
        except OSError:
            raise ValueError('El sitio no responde.')
        _robots[raiz] = (time.time(), rp)
        _ultima[p.netloc] = time.monotonic()
    return _robots[raiz][1].can_fetch(AGENTE, url)


def descargar(url, frescura=0):
    """Devuelve los bytes de `url`. Con `frescura` (segundos) reutiliza la copia reciente sin consultar el sitio."""
    previo = base.fila('SELECT * FROM http_cache WHERE url=?', url)
    if previo and previo['cuerpo'] and time.time() - previo['consultado'] < frescura:
        return previo['cuerpo']
    _publica(url)
    if not _permitido(url):
        raise SinPermiso('El robots.txt del sitio no permite consultarlo.')
    cab = {'User-Agent': AGENTE, 'Accept': 'application/rss+xml,application/xml,text/html;q=0.8', 'Accept-Language': 'es'}
    if previo and previo['cuerpo']:
        cab.update({k: v for k, v in (('If-None-Match', previo['etag']), ('If-Modified-Since', previo['modificado'])) if v})
    _pausa(urlsplit(url))
    try:
        with _abridor.open(urllib.request.Request(url, headers=cab), timeout=25) as f:
            cuerpo = f.read(TOPE + 1)
            if len(cuerpo) > TOPE:
                raise ValueError('La respuesta es demasiado grande.')
            datos = (url, f.headers.get('ETag'), f.headers.get('Last-Modified'), time.time(), cuerpo)
    except urllib.error.HTTPError as e:
        if e.code == 304 and previo:
            base.hacer('UPDATE http_cache SET consultado=? WHERE url=?', time.time(), url)
            return previo['cuerpo']
        raise ValueError(f'El sitio respondió con el error {e.code}.')
    except OSError as e:
        raise ValueError(f'No se pudo conectar ({type(e).__name__}).')
    base.hacer('INSERT OR REPLACE INTO http_cache VALUES(?,?,?,?,?)', *datos)
    return cuerpo


def limpiar_cache(dias=3):
    base.hacer('DELETE FROM http_cache WHERE consultado<?', time.time() - dias * 86400)


# ---------------------------------------------------------------- lectura

MESES = {m: i for i, m in enumerate('ene feb mar abr may jun jul ago sep oct nov dic'.split(), 1)} | {'jan': 1, 'apr': 4, 'aug': 8, 'dec': 12}


def fecha(t):
    """Fecha de un feed en hora dominicana (ISO) o None si no se entiende."""
    t = html.unescape(html.unescape(t or '')).strip()
    d = None
    try:
        d = datetime.fromisoformat(t.replace('Z', '+00:00'))
    except ValueError:
        m = re.search(r'(\d{1,2})\s+([a-záéíóú]{3})\w*\.?\s+(\d{4})(?:\s+(\d{1,2}):(\d{2}))?', t.lower())
        try:
            d = parsedate_to_datetime(t)
        except (ValueError, TypeError, IndexError):
            if m and m[2] in MESES:
                d = datetime(int(m[3]), MESES[m[2]], int(m[1]), int(m[4] or 0), int(m[5] or 0), tzinfo=timezone.utc)
    if not d:
        return None
    if not d.tzinfo:
        d = d.replace(tzinfo=base.RD)
    return d.astimezone(base.RD).isoformat(timespec='seconds')


class _Texto(HTMLParser):
    BLOQUES = ('p', 'div', 'li', 'br', 'h1', 'h2', 'h3', 'h4', 'blockquote', 'tr')
    MUDOS = ('script', 'style', 'figure', 'form', 'noscript')

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.t, self.mudo = [], 0

    def handle_starttag(self, tag, a):
        self.mudo += tag in self.MUDOS
        if tag in self.BLOQUES:
            self.t.append('\n')

    def handle_endtag(self, tag):
        self.mudo -= tag in self.MUDOS and self.mudo > 0
        if tag in self.BLOQUES:
            self.t.append('\n')

    def handle_data(self, d):
        if not self.mudo:
            self.t.append(d)


def limpio(h, tope=20000):
    p = _Texto()
    p.feed(h or '')
    p.close()
    lineas = (re.sub(r'[ \t\r\xa0]+', ' ', x).strip() for x in ''.join(p.t).split('\n'))
    return unicodedata.normalize('NFC', '\n'.join(x for x in lineas if x))[:tope]


def _xml(b):
    if re.search(rb'<!ENTITY', b[:20000], re.I):
        raise ValueError('El archivo contiene definiciones no permitidas.')
    try:
        return ET.fromstring(b.lstrip())
    except ET.ParseError:
        raise ValueError('La fuente no devolvió un XML legible.')


def _nombre(x):
    return x.tag.rsplit('}', 1)[-1] if isinstance(x.tag, str) else ''


def _hijo(x, *nombres):
    for n in nombres:
        for h in x:
            if _nombre(h) == n and (h.text or '').strip():
                return h.text.strip()
    return ''


def _linea(t):
    return limpio(t, 300).replace('\n', ' ')


def leer_rss(b, sitio=''):
    r = []
    for x in _xml(b).iter():
        if _nombre(x) not in ('item', 'entry'):
            continue
        enlace = _hijo(x, 'link') or next((h.get('href') for h in x if _nombre(h) == 'link' and h.get('href')), '')
        cuerpo = next((h.text for h in x if _nombre(h) == 'encoded' and h.text), '')
        r.append({'titular': _linea(_hijo(x, 'title')), 'url': urljoin(sitio, html.unescape(enlace)), 'resumen': limpio(_hijo(x, 'description', 'summary'), 1500), 'texto': limpio(cuerpo),
                  'autor': _hijo(x, 'creator', 'author') or None, 'publicado': fecha(_hijo(x, 'pubDate', 'published', 'date', 'updated')), 'actualizado': fecha(_hijo(x, 'updated', 'modified')),
                  'secciones': [h.text.strip() for h in x if _nombre(h) == 'category' and (h.text or '').strip()][:8]})
    return r


def leer_sitemap(b, sitio=''):
    r = []
    for x in _xml(b):
        n = next((h for h in x if _nombre(h) == 'news'), None)
        if n is None:
            continue
        url = _hijo(x, 'loc')
        r.append({'titular': _linea(_hijo(n, 'title')), 'url': url, 'resumen': '', 'texto': '', 'autor': None, 'publicado': fecha(_hijo(n, 'publication_date')), 'actualizado': fecha(_hijo(x, 'lastmod')),
                  'secciones': [s.replace('-', ' ') for s in urlsplit(url).path.rstrip('/').split('/')[1:-1] if not re.search(r'\d{4}', s)][:3]})
    return r


class _Pagina(HTMLParser):
    """Metadatos (Open Graph, JSON-LD) y párrafos de un artículo público."""
    FUERA = ('aside', 'nav', 'footer', 'form', 'figure')

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta, self.ld, self.p, self.titulo = {}, [], [], ''
        self.en, self.buf, self.art, self.mudo = None, [], 0, 0

    def handle_starttag(self, tag, a):
        a = dict(a)
        if tag == 'meta' and a.get('content'):
            self.meta.setdefault((a.get('property') or a.get('name') or '').lower(), a['content'])
        elif tag == 'script':
            self.en, self.buf = ('ld' if 'ld+json' in (a.get('type') or '') else 'nada'), []
        elif tag in self.FUERA:
            self.mudo += 1
        elif tag == 'article':
            self.art += 1
        elif tag in ('p', 'title') and not self.mudo:
            self.en, self.buf = tag, []

    def handle_endtag(self, tag):
        if tag == 'script':
            if self.en == 'ld':
                self.ld.append(''.join(self.buf))
            self.en = None
        elif tag in self.FUERA:
            self.mudo = max(0, self.mudo - 1)
        elif tag == 'article':
            self.art = max(0, self.art - 1)
        elif tag == self.en:
            t = re.sub(r'\s+', ' ', ''.join(self.buf)).strip()
            if tag == 'title':
                self.titulo = self.titulo or t
            elif len(t) > 40:
                self.p.append((self.art > 0, t))
            self.en = None

    def handle_data(self, d):
        if self.en and not (self.mudo and self.en == 'p'):
            self.buf.append(d)


def _nodos(x):
    if isinstance(x, list):
        for y in x:
            yield from _nodos(y)
    elif isinstance(x, dict):
        yield x
        yield from _nodos(x.get('@graph', []))


def leer_pagina(b, url):
    p = _Pagina()
    p.feed(b.decode('utf-8', 'replace'))
    nota = {}
    for t in p.ld:
        try:
            for n in _nodos(json.loads(t, strict=False)):
                if not nota and re.search('Article|BlogPosting', str(n.get('@type'))):
                    nota = n
        except ValueError:
            pass
    if str(nota.get('isAccessibleForFree', True)).lower() == 'false':
        raise SinPermiso('El artículo es solo para suscriptores.')
    cuerpo = limpio(str(nota.get('articleBody') or ''))
    parrafos = '\n'.join(dict.fromkeys([t for a, t in p.p if a] or [t for _, t in p.p]))
    autor = nota.get('author')
    autor = autor[0] if isinstance(autor, list) and autor else autor
    m = p.meta
    return {'titular': _linea(str(nota.get('headline') or m.get('og:title') or p.titulo)), 'url': url, 'resumen': limpio(m.get('og:description') or m.get('description') or '', 1500),
            'texto': unicodedata.normalize('NFC', max(cuerpo, parrafos, key=len))[:20000], 'autor': (autor.get('name') if isinstance(autor, dict) else autor and str(autor)) or m.get('author'),
            'publicado': fecha(str(nota.get('datePublished') or m.get('article:published_time') or '')), 'actualizado': fecha(str(nota.get('dateModified') or m.get('article:modified_time') or '')),
            'secciones': [m['article:section']] if m.get('article:section') else []}


# ---------------------------------------------------------------- guardado

def canonica(url):
    """Dirección sin rastreadores ni fragmento, para reconocer el mismo artículo."""
    p = urlsplit(url.strip())
    q = [(k, v) for k, v in parse_qsl(p.query) if not re.match(r'utm_|fbclid|gclid|ref$', k)]
    return urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path.rstrip('/') or '/', urlencode(q), ''))


def guardar(fuente, notas, dias=None):
    """Inserta o actualiza. Devuelve (nuevas, cambiadas). Un cambio de titular, resumen o texto queda en el historial."""
    limite = (datetime.now(base.RD) - timedelta(days=dias)).isoformat() if dias else ''
    futuro = (datetime.now(base.RD) + timedelta(hours=12)).isoformat()
    nuevas, cambiadas = [], []
    with base.abrir() as c:
        for n in notas:
            if not n['titular'] or not n['url'].startswith('http') or (n['publicado'] or futuro) < limite:
                continue
            if n['publicado'] and n['publicado'] > futuro:
                n = {**n, 'publicado': None}  # fecha imposible: mejor sin fecha que una falsa
            url = canonica(n['url'])
            v = c.execute('SELECT * FROM news_articles WHERE url=?', (url,)).fetchone()
            if not v:
                cur = c.execute('INSERT INTO news_articles(uid,source_id,url,titular,resumen,texto,autor,publicado,actualizado,recopilado,secciones) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                                (hashlib.sha256(url.encode()).hexdigest()[:16], fuente, url, n['titular'], n['resumen'], n['texto'], n['autor'], n['publicado'], n['actualizado'], base.ahora(), json.dumps(n['secciones'], ensure_ascii=False)))
                nuevas.append(cur.lastrowid)
                continue
            cambio = False
            for campo in ('titular', 'resumen', 'texto'):
                if n[campo] and n[campo] != v[campo]:
                    if v[campo]:  # completar un campo vacío no es una modificación del medio
                        c.execute('INSERT INTO article_history(article_id,cuando,campo,antes,despues) VALUES(?,?,?,?,?)', (v['id'], base.ahora(), campo, v[campo], n[campo]))
                        cambio = True
                    c.execute(f'UPDATE news_articles SET {campo}=?, actualizado=? WHERE id=?', (n[campo], n['actualizado'] or base.ahora(), v['id']))
            if cambio:
                cambiadas.append(v['id'])
                c.execute("UPDATE video_projects SET desactualizado=? WHERE id IN(SELECT project_id FROM project_clusters WHERE cluster_id=?) AND estado!='retractado'", (f"«{n['titular'][:80]}» cambió el {base.ahora()[:16].replace('T', ' ')}", v['cluster_id']))
    return nuevas, cambiadas


def recolectar(avisa=lambda x, t: None, solo=None):
    """Consulta todas las fuentes activas. El fallo de una no detiene a las demás."""
    cfg = base.ajustes()['recoleccion']
    fs = base.filas("SELECT * FROM news_sources WHERE activa=1 AND metodo!='ninguno'" + (' AND id=?' if solo else ''), *([solo] if solo else []))
    r = {'nuevas': 0, 'cambiadas': 0, 'fuentes': len(fs), 'errores': []}
    for j, f in enumerate(fs):
        avisa(100 * j / len(fs), f"Consultando {f['nombre']}")
        n = None
        try:
            notas = (leer_rss if f['metodo'] == 'rss' else leer_sitemap)(descargar(f['url'], 120), f['url'])
            if not notas:
                raise ValueError('La fuente no devolvió noticias.')
            a, b = guardar(f['id'], notas[:int(cfg['max_por_fuente'])], cfg['dias_maximos'])
            n, estado = len(notas), 'bien'
            r['nuevas'] += len(a)
            r['cambiadas'] += len(b)
        except ValueError as e:
            estado = str(e)
            r['errores'].append(f"{f['nombre']}: {e}")
        base.hacer('UPDATE news_sources SET ultima_consulta=?, ultimo_estado=?, ultimas_noticias=? WHERE id=?', base.ahora(), estado, n, f['id'])
    limpiar_cache()
    return r


def completar(aid, frescura=3600):
    """Lee la página del artículo si el feed solo trajo el titular o un resumen."""
    a = base.fila('SELECT * FROM news_articles WHERE id=?', aid)
    if len(a['texto']) > 600:
        return a['texto']
    p = leer_pagina(descargar(a['url'], frescura), a['url'])
    if len(p['texto']) <= len(a['texto']):
        return a['texto']
    base.hacer("UPDATE news_articles SET texto=?, resumen=CASE WHEN resumen='' THEN ? ELSE resumen END, autor=COALESCE(autor,?) WHERE id=?", p['texto'], p['resumen'], p['autor'], aid)
    return p['texto']


def importar(url):
    """Añade un enlace pegado por el usuario."""
    url = url.strip()
    p = leer_pagina(descargar(url), url)
    if not p['titular']:
        raise ValueError('No se encontró un titular en esa página.')
    sitio = lambda u: urlsplit(u).netloc.lower().removeprefix('www.')
    f = next((x['id'] for x in base.filas("SELECT id,url FROM news_sources WHERE url!=''") if sitio(x['url']) == sitio(url)), 'manual')
    guardar(f, [p])
    return base.fila('SELECT * FROM news_articles WHERE url=?', canonica(url))
