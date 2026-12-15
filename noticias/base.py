"""Base de datos SQLite del noticiero: migraciones, respaldos, ajustes y auditoría."""
import json, os, sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RD = timezone(timedelta(hours=-4), 'America/Santo_Domingo')  # sin horario de verano; evita depender de tzdata en Windows

# Cada elemento es una versión. No edites una ya publicada: añade otra al final.
MIGRACIONES = ["""
CREATE TABLE news_sources(id TEXT PRIMARY KEY, nombre TEXT NOT NULL, tipo TEXT NOT NULL CHECK(tipo IN('medio','oficial','manual')), metodo TEXT NOT NULL,
  url TEXT NOT NULL, confianza INTEGER NOT NULL DEFAULT 70 CHECK(confianza BETWEEN 0 AND 100), activa INTEGER NOT NULL DEFAULT 1, nota TEXT NOT NULL DEFAULT '',
  ultima_consulta TEXT, ultimo_estado TEXT, ultimas_noticias INTEGER);
CREATE TABLE news_clusters(id INTEGER PRIMARY KEY, titulo TEXT NOT NULL, categoria TEXT NOT NULL DEFAULT 'Actualidad nacional', provincia TEXT, municipio TEXT,
  estado TEXT NOT NULL DEFAULT 'pendiente' CHECK(estado IN('pendiente','verificada','parcial','no_verificada','descartada')), fecha_acontecimiento TEXT,
  banderas TEXT NOT NULL DEFAULT '{}', creado TEXT NOT NULL, actualizado TEXT NOT NULL, verificado TEXT);
CREATE TABLE news_articles(id INTEGER PRIMARY KEY, uid TEXT NOT NULL UNIQUE, source_id TEXT NOT NULL REFERENCES news_sources(id), cluster_id INTEGER REFERENCES news_clusters(id) ON DELETE SET NULL,
  url TEXT NOT NULL UNIQUE, titular TEXT NOT NULL, resumen TEXT NOT NULL DEFAULT '', texto TEXT NOT NULL DEFAULT '', autor TEXT, publicado TEXT, actualizado TEXT, recopilado TEXT NOT NULL,
  categoria TEXT, secciones TEXT NOT NULL DEFAULT '[]', provincia TEXT, municipio TEXT, entidades TEXT NOT NULL DEFAULT '[]', opinion INTEGER NOT NULL DEFAULT 0,
  copia_de INTEGER REFERENCES news_articles(id) ON DELETE SET NULL);
CREATE INDEX i_art_cluster ON news_articles(cluster_id); CREATE INDEX i_art_fecha ON news_articles(publicado); CREATE INDEX i_art_fuente ON news_articles(source_id);
CREATE TABLE article_history(id INTEGER PRIMARY KEY, article_id INTEGER NOT NULL REFERENCES news_articles(id) ON DELETE CASCADE, cuando TEXT NOT NULL, campo TEXT NOT NULL, antes TEXT, despues TEXT);
CREATE TABLE fact_checks(id INTEGER PRIMARY KEY, cluster_id INTEGER NOT NULL REFERENCES news_clusters(id) ON DELETE CASCADE, afirmacion TEXT NOT NULL,
  tipo TEXT NOT NULL CHECK(tipo IN('hecho','declaracion','acusacion','opinion','preliminar','no_verificable')), atribuido_a TEXT NOT NULL DEFAULT '',
  estado TEXT NOT NULL CHECK(estado IN('confirmado','una_fuente','sin_respaldo','rechazado')), nota TEXT NOT NULL DEFAULT '', creado TEXT NOT NULL, vigente INTEGER NOT NULL DEFAULT 1);
CREATE INDEX i_fact_cluster ON fact_checks(cluster_id);
CREATE TABLE fact_evidence(id INTEGER PRIMARY KEY, fact_id INTEGER NOT NULL REFERENCES fact_checks(id) ON DELETE CASCADE, article_id INTEGER NOT NULL REFERENCES news_articles(id), cita TEXT NOT NULL);
CREATE INDEX i_evid_fact ON fact_evidence(fact_id);
CREATE TABLE editorial_scores(cluster_id INTEGER PRIMARY KEY REFERENCES news_clusters(id) ON DELETE CASCADE, total REAL NOT NULL, criterios TEXT NOT NULL, difusion REAL NOT NULL DEFAULT 0, metodo TEXT NOT NULL, motivo TEXT NOT NULL DEFAULT '', calculado TEXT NOT NULL);
CREATE TABLE brand_profiles(id TEXT PRIMARY KEY, nombre TEXT NOT NULL, datos TEXT NOT NULL);
CREATE TABLE voice_profiles(id TEXT PRIMARY KEY, nombre TEXT NOT NULL, proveedor TEXT NOT NULL, voz TEXT NOT NULL, ritmo TEXT NOT NULL DEFAULT '+0%', tono TEXT NOT NULL DEFAULT '+0Hz');
CREATE TABLE characters(id TEXT PRIMARY KEY, nombre TEXT NOT NULL, rol TEXT NOT NULL, voice_id TEXT REFERENCES voice_profiles(id) ON DELETE SET NULL, datos TEXT NOT NULL);
CREATE TABLE video_projects(id INTEGER PRIMARY KEY, cluster_id INTEGER NOT NULL REFERENCES news_clusters(id), carpeta TEXT UNIQUE, titulo TEXT NOT NULL, formato TEXT NOT NULL, calidad TEXT NOT NULL DEFAULT 'estandar',
  brand_id TEXT NOT NULL REFERENCES brand_profiles(id), character_id TEXT REFERENCES characters(id) ON DELETE SET NULL,
  estado TEXT NOT NULL DEFAULT 'nuevo' CHECK(estado IN('nuevo','guion','storyboard','revision','aprobado','publicado','bloqueado','retractado')),
  desactualizado TEXT NOT NULL DEFAULT '', huella_video TEXT NOT NULL DEFAULT '', creado TEXT NOT NULL, actualizado TEXT NOT NULL);
CREATE TABLE project_clusters(project_id INTEGER NOT NULL REFERENCES video_projects(id) ON DELETE CASCADE, cluster_id INTEGER NOT NULL REFERENCES news_clusters(id), orden INTEGER NOT NULL, PRIMARY KEY(project_id, cluster_id));
CREATE TABLE scripts(id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES video_projects(id) ON DELETE CASCADE, version INTEGER NOT NULL, titulo TEXT NOT NULL, autor TEXT NOT NULL, creado TEXT NOT NULL, UNIQUE(project_id, version));
CREATE TABLE storyboards(id INTEGER PRIMARY KEY, script_id INTEGER NOT NULL UNIQUE REFERENCES scripts(id) ON DELETE CASCADE, estilo TEXT NOT NULL DEFAULT 'pulso', creado TEXT NOT NULL);
CREATE TABLE scenes(id INTEGER PRIMARY KEY, storyboard_id INTEGER NOT NULL REFERENCES storyboards(id) ON DELETE CASCADE, n INTEGER NOT NULL, narracion TEXT NOT NULL, visual TEXT NOT NULL DEFAULT '{}', entra TEXT NOT NULL DEFAULT 'zoom', UNIQUE(storyboard_id, n));
CREATE TABLE scene_facts(scene_id INTEGER NOT NULL REFERENCES scenes(id) ON DELETE CASCADE, fact_id INTEGER NOT NULL REFERENCES fact_checks(id), PRIMARY KEY(scene_id, fact_id));
CREATE TABLE quality_checks(id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES video_projects(id) ON DELETE CASCADE, huella TEXT NOT NULL, aprueba INTEGER NOT NULL, hallazgos TEXT NOT NULL, metodo TEXT NOT NULL, creado TEXT NOT NULL);
CREATE TABLE media_assets(id INTEGER PRIMARY KEY, project_id INTEGER REFERENCES video_projects(id) ON DELETE CASCADE, tipo TEXT NOT NULL, ruta TEXT NOT NULL, bytes INTEGER NOT NULL, creado TEXT NOT NULL);
CREATE TABLE render_jobs(id INTEGER PRIMARY KEY, tipo TEXT NOT NULL, datos TEXT NOT NULL DEFAULT '{}', project_id INTEGER REFERENCES video_projects(id) ON DELETE CASCADE,
  estado TEXT NOT NULL DEFAULT 'pendiente' CHECK(estado IN('pendiente','en_curso','hecho','error','cancelado','espera')), progreso REAL NOT NULL DEFAULT 0, mensaje TEXT NOT NULL DEFAULT '',
  intentos INTEGER NOT NULL DEFAULT 0, max_intentos INTEGER NOT NULL DEFAULT 1, no_antes REAL NOT NULL DEFAULT 0, creado TEXT NOT NULL, inicio TEXT, fin TEXT, segundos REAL);
CREATE INDEX i_jobs ON render_jobs(estado, id);
CREATE TABLE publications(id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES video_projects(id) ON DELETE CASCADE, plataforma TEXT NOT NULL, titulo TEXT NOT NULL, descripcion TEXT NOT NULL, etiquetas TEXT NOT NULL DEFAULT '[]',
  estado TEXT NOT NULL DEFAULT 'preparada' CHECK(estado IN('preparada','programada','publicada','retirada')), programada TEXT, publicada TEXT, url TEXT, UNIQUE(project_id, plataforma));
CREATE TABLE analytics(id INTEGER PRIMARY KEY, publication_id INTEGER REFERENCES publications(id) ON DELETE SET NULL, plataforma TEXT NOT NULL, video TEXT NOT NULL, fecha TEXT NOT NULL DEFAULT '', categoria TEXT, hora INTEGER, duracion REAL, gancho TEXT,
  vistas INTEGER, reproduccion_media REAL, retencion REAL, finalizacion REAL, comentarios INTEGER, compartidos INTEGER, guardados INTEGER, seguidores INTEGER, importado TEXT NOT NULL, UNIQUE(plataforma, video, fecha));
CREATE TABLE automation_jobs(id TEXT PRIMARY KEY, nombre TEXT NOT NULL, hora TEXT NOT NULL, tarea TEXT NOT NULL, activa INTEGER NOT NULL DEFAULT 1, ultima TEXT);
CREATE TABLE settings(clave TEXT PRIMARY KEY, valor TEXT NOT NULL);
CREATE TABLE audit_logs(id INTEGER PRIMARY KEY, cuando TEXT NOT NULL, quien TEXT NOT NULL, accion TEXT NOT NULL, objeto TEXT NOT NULL, detalle TEXT NOT NULL DEFAULT '');
CREATE TABLE ai_calls(id INTEGER PRIMARY KEY, clave TEXT NOT NULL UNIQUE, rol TEXT NOT NULL, proveedor TEXT NOT NULL, estado TEXT NOT NULL CHECK(estado IN('hecho','error','espera')), pedido TEXT NOT NULL, esquema TEXT NOT NULL, respuesta TEXT, error TEXT, segundos REAL, creado TEXT NOT NULL);
CREATE TABLE http_cache(url TEXT PRIMARY KEY, etag TEXT, modificado TEXT, consultado REAL NOT NULL, cuerpo BLOB);
"""]


def carpeta():
    return Path(os.environ.get('AVITECH_DATOS') or RAIZ / 'datos')


def ahora():
    return datetime.now(RD).isoformat(timespec='seconds')


def _preparar(c):
    v = c.execute('PRAGMA user_version').fetchone()[0]
    if v > len(MIGRACIONES):
        raise RuntimeError('La base de datos es de una versión más nueva del programa.')
    if 0 < v < len(MIGRACIONES):
        respaldar('antes-de-migrar')
    for n in range(v, len(MIGRACIONES)):
        try:
            c.executescript(f'BEGIN IMMEDIATE;{MIGRACIONES[n]};PRAGMA user_version={n + 1};COMMIT;')
        except sqlite3.Error:
            if c.in_transaction:
                c.execute('ROLLBACK')
            if c.execute('PRAGMA user_version').fetchone()[0] <= n:  # si no, otro proceso migró a la vez
                raise


_listas = set()


@contextmanager
def abrir():
    """Conexión con transacción: confirma al salir bien y deshace si hay un error."""
    f = carpeta() / 'noticias.db'
    f.parent.mkdir(parents=True, exist_ok=True)
    nueva = not f.exists()
    c = sqlite3.connect(f, timeout=20, isolation_level=None)
    c.row_factory = sqlite3.Row
    try:
        c.execute('PRAGMA foreign_keys=ON')
        if nueva or str(f) not in _listas:
            c.execute('PRAGMA journal_mode=WAL')
            _preparar(c)
            _listas.add(str(f))
        c.execute('BEGIN')
        yield c
        c.execute('COMMIT')
    except BaseException:
        if c.in_transaction:
            c.execute('ROLLBACK')
        raise
    finally:
        c.close()


def filas(sql, *p):
    with abrir() as c:
        return [dict(r) for r in c.execute(sql, p)]


def fila(sql, *p):
    r = filas(sql, *p)
    return r[0] if r else None


def hacer(sql, *p):
    with abrir() as c:
        return c.execute(sql, p).lastrowid


def auditar(quien, accion, objeto, detalle=''):
    hacer('INSERT INTO audit_logs(cuando,quien,accion,objeto,detalle) VALUES(?,?,?,?,?)', ahora(), quien, accion, str(objeto), str(detalle)[:2000])


def respaldar(motivo='manual', conservar=10):
    """Copia consistente de la base aunque esté en uso."""
    d = carpeta() / 'respaldos'
    d.mkdir(parents=True, exist_ok=True)
    destino = d / f"noticias-{datetime.now(RD):%Y%m%d-%H%M%S}-{motivo}.db"
    a, b = sqlite3.connect(carpeta() / 'noticias.db'), sqlite3.connect(destino)
    try:
        a.backup(b)
    finally:
        a.close()
        b.close()
    for f in sorted(d.glob('noticias-*.db'))[:-conservar]:
        f.unlink()
    return destino


# ---------------------------------------------------------------- ajustes

EJEMPLO = json.loads(Path(__file__).with_name('config.ejemplo.json').read_text(encoding='utf-8'))


def ajustes():
    """Valores de config.ejemplo.json con los cambios guardados por el usuario encima."""
    r = json.loads(json.dumps(EJEMPLO))
    for x in filas('SELECT clave, valor FROM settings'):
        v = json.loads(x['valor'])
        if x['clave'] not in r:
            continue
        if isinstance(v, dict) and x['clave'] != 'pronuncia':
            r[x['clave']].update(v)
        else:
            r[x['clave']] = v
    return r


def _igual_tipo(a, b, ruta):
    num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)
    if not (num(a) and num(b) or type(a) is type(b)):
        raise ValueError(f'El ajuste «{ruta}» tiene un tipo de dato incorrecto.')
    if num(b) and b < 0:
        raise ValueError(f'El ajuste «{ruta}» no puede ser negativo.')


def guardar_ajustes(cambios, quien='usuario'):
    for k, v in cambios.items():
        if k not in EJEMPLO:
            raise ValueError(f'Ajuste desconocido: {k}')
        _igual_tipo(EJEMPLO[k], v, k)
        if k == 'pronuncia':
            if any(not isinstance(b, str) or len(a.split()) != 1 or len(b.split()) != 1 for a, b in v.items()):
                raise ValueError('En las pronunciaciones, una palabra se cambia por otra sola palabra, sin espacios.')
        elif isinstance(v, dict):
            for q, w in v.items():
                if q not in EJEMPLO[k]:
                    raise ValueError(f'Ajuste desconocido: {k}.{q}')
                _igual_tipo(EJEMPLO[k][q], w, f'{k}.{q}')
    junto = ajustes()
    for k, v in cambios.items():
        junto[k] = {**junto[k], **v} if isinstance(v, dict) and k != 'pronuncia' else v
    if round(sum(junto['pesos'].values())) != 100:
        raise ValueError('Los pesos de la puntuación deben sumar 100.')
    if junto['ia']['proveedor'] not in ('claude', 'compatible', 'manual', 'reglas'):
        raise ValueError('Proveedor de IA desconocido.')
    with abrir() as c:
        for k in cambios:
            c.execute('INSERT INTO settings VALUES(?,?) ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor', (k, json.dumps(junto[k], ensure_ascii=False)))
    auditar(quien, 'ajustes', ','.join(cambios))
    return ajustes()
