"""Cola persistente de tareas, de una en una: en un equipo de 8 GB dos exportaciones a la vez agotan la memoria."""
import ctypes, json, sys, threading, time
from . import agentes, analisis, base, ia, produccion, recolector

_despierta = threading.Event()
_hilo = None


class Cancelado(Exception):
    pass


# ---------------------------------------------------------------- recursos

_cpu = [None]


def recursos():
    """RAM libre y uso de CPU desde la consulta anterior (solo Windows; en otros sistemas, None)."""
    if sys.platform != 'win32':
        return {'ram_libre_mb': None, 'ram_total_mb': None, 'cpu': None}

    class M(ctypes.Structure):
        _fields_ = [('largo', ctypes.c_ulong), ('carga', ctypes.c_ulong)] + [(f'x{j}', ctypes.c_ulonglong) for j in range(7)]
    m = M(largo=ctypes.sizeof(M))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    t = [ctypes.c_ulonglong() for _ in range(3)]
    ctypes.windll.kernel32.GetSystemTimes(*map(ctypes.byref, t))
    ocio, nucleo, usuario = (x.value for x in t)
    antes, _cpu[0] = _cpu[0], (ocio, nucleo + usuario)
    total = antes and _cpu[0][1] - antes[1]
    return {'ram_libre_mb': m.x1 // 2 ** 20, 'ram_total_mb': m.x0 // 2 ** 20, 'cpu': round(100 * (1 - (ocio - antes[0]) / total)) if total else None}


# ---------------------------------------------------------------- tareas

def _elegir(n, cfg):
    """Las mejores noticias sin proyecto, primero las categorías prioritarias."""
    prio = cfg['editorial']['categorias_prioritarias']
    g = [x for x in analisis.grupos(limite=200, dias=2) if not x['proyecto'] and (x['total'] or 0) >= cfg['editorial']['puntuacion_minima'] and x['estado'] != 'no_verificada']
    return sorted(g, key=lambda x: (x['categoria'] not in prio, -x['total']))[:n]


def _actualizar(avisa, d):
    r = recolector.recolectar(lambda x, t: avisa(x * .9, t))
    avisa(92, 'Clasificando y agrupando')
    return {**r, **analisis.procesar(), 'puntuadas': analisis.puntuar()}


def _priorizar(avisa, d):
    analisis.procesar()
    analisis.puntuar()
    avisa(30, 'El director editorial está valorando')
    return {'valoradas': agentes.priorizar()}


def _verificar_top(avisa, d):
    cfg, r = base.ajustes(), {}
    g = [x for x in _elegir(int(cfg['produccion']['videos_diarios']) + 3, cfg) if x['estado'] == 'pendiente']
    for j, x in enumerate(g):
        avisa(100 * j / len(g), x['titulo'][:60])
        try:
            r[x['id']] = agentes.verificar(x['id'])['estado']
        except ia.SinIA:
            raise
        except ValueError as e:
            r[x['id']] = str(e)
    return r


def _guiones(avisa, d):
    cfg, r = base.ajustes(), []
    n = int(cfg['produccion']['videos_diarios'])
    for x in [x for x in _elegir(40, cfg) if x['estado'] in ('verificada', 'parcial')][:n]:
        pid = produccion.crear([x['id']], quien='automatización')
        try:
            produccion.producir(pid, lambda p, t: avisa(p, t), hasta='guion')
            r.append(pid)
        except ia.SinIA:
            raise
        except ValueError as e:
            base.auditar('automatización', 'guion fallido', pid, e)
    return {'proyectos': r}


def _videos(avisa, d):
    """Encola la exportación de los proyectos de hoy que superaron el control."""
    ps = base.filas("SELECT id FROM video_projects WHERE estado='storyboard' AND creado>=? AND huella_video=''", base.ahora()[:10])
    for p in ps:
        poner('producir', {'proyecto': p['id']}, p['id'])
    return {'encolados': len(ps)}


def _seguimiento(avisa, d):
    """Busca cambios y vuelve a verificar las noticias que tienen un video sin publicar y cambiaron."""
    r = _actualizar(avisa, d)
    for p in base.filas("SELECT id FROM video_projects WHERE desactualizado!='' AND estado NOT IN('publicado','retractado')"):
        for k in produccion.proyecto(p['id'])['clusters']:
            agentes.verificar(k)
    return r


def _resumen(avisa, d):
    g = [x for x in analisis.grupos(limite=60, dias=1.2) if x['estado'] == 'verificada']
    ks, cats = [], []
    for x in g:  # variedad: como mucho dos de la misma categoría
        if cats.count(x['categoria']) < 2 and len(ks) < 5:
            ks.append(x['id'])
            cats.append(x['categoria'])
    if len(ks) < 2:
        raise ValueError('Hoy no hay suficientes noticias verificadas para un resumen.')
    return produccion.producir(produccion.crear(ks, 'resumen', quien='automatización'), avisa)


def _reescribir(avisa, d):
    """Guion nuevo aunque el anterior fuera válido. Se borra la respuesta guardada para no recibir la misma."""
    base.hacer("DELETE FROM ai_calls WHERE rol IN('guionista','storyboard') AND estado='hecho'")
    avisa(5, 'Escribiendo otro guion')
    produccion.generar_guion(d['proyecto'])
    return produccion.producir(d['proyecto'], avisa, hasta='guion')


TAREAS = {
    'actualizar': ('Recopilar y agrupar noticias', _actualizar),
    'priorizar': ('Clasificar y valorar', _priorizar),
    'verificar_top': ('Verificar las prioritarias', _verificar_top),
    'guiones': ('Escribir los guiones del día', _guiones),
    'videos': ('Exportar los videos del día', _videos),
    'seguimiento': ('Actualizar acontecimientos', _seguimiento),
    'resumen': ('Preparar el resumen diario', _resumen),
    'verificar': ('Verificar una noticia', lambda a, d: agentes.verificar(d['noticia'], a)),
    'producir': ('Producir un video', lambda a, d: produccion.producir(d['proyecto'], a, d.get('calidad'))),
    'guion': ('Escribir el guion', lambda a, d: produccion.producir(d['proyecto'], a, hasta='guion')),
    'reescribir': ('Reescribir el guion', _reescribir),
    'storyboard': ('Diseñar las escenas', lambda a, d: (produccion.generar_storyboard(d['proyecto']), produccion.controlar(d['proyecto']))[1]),
    'control': ('Control editorial', lambda a, d: {'aprueba': produccion.controlar(d['proyecto'])}),
    'exportar': ('Exportar el video', lambda a, d: produccion.exportar(d['proyecto'], d.get('calidad'), a)),
    'corregir': ('Corregir los avisos', lambda a, d: {'aprueba': produccion.corregir(d['proyecto'])}),
    'textos': ('Textos para redes', lambda a, d: produccion.generar_textos(d['proyecto'])),
}


def poner(tipo, datos=None, pid=None, intentos=None):
    if tipo not in TAREAS:
        raise ValueError('Tarea desconocida.')
    datos = json.dumps(datos or {}, sort_keys=True)
    ya = base.fila("SELECT id FROM render_jobs WHERE tipo=? AND datos=? AND estado IN('pendiente','en_curso','espera')", tipo, datos)
    if ya:
        return ya['id']
    r = base.hacer('INSERT INTO render_jobs(tipo,datos,project_id,max_intentos,creado) VALUES(?,?,?,?,?)', tipo, datos, pid, intentos or 1 + int(base.ajustes()['automatizacion']['reintentos']), base.ahora())
    _despierta.set()
    return r


def cancelar(id_):
    base.hacer("UPDATE render_jobs SET estado='cancelado', fin=?, mensaje='Cancelada' WHERE id=? AND estado IN('pendiente','en_curso','espera')", base.ahora(), id_)


def reanudar_espera():
    """Tras pegar una respuesta manual, las tareas que la esperaban siguen donde quedaron."""
    base.hacer("UPDATE render_jobs SET estado='pendiente', mensaje='' WHERE estado='espera'")
    _despierta.set()


def ejecutar(j):
    """Ejecuta una fila de la cola y guarda el resultado."""
    t, visto = time.perf_counter(), [0.0]

    def avisa(x, texto):
        if time.perf_counter() - visto[0] > .4:
            visto[0] = time.perf_counter()
            with base.abrir() as c:
                if not c.execute("UPDATE render_jobs SET progreso=?, mensaje=? WHERE id=? AND estado='en_curso'", (round(x, 1), texto, j['id'])).rowcount:
                    raise Cancelado()

    def fin(estado, mensaje, **k):
        base.hacer(f"UPDATE render_jobs SET estado=?, mensaje=?, fin=?, segundos=?{''.join(f', {c}=?' for c in k)} WHERE id=? AND estado='en_curso'", estado, mensaje[:600], base.ahora(), round(time.perf_counter() - t, 1), *k.values(), j['id'])
    try:
        r = TAREAS[j['tipo']][1](avisa, json.loads(j['datos']))
        fin('hecho', json.dumps(r, ensure_ascii=False) if r is not None else 'Terminada', progreso=100)
    except Cancelado:
        pass
    except ia.NecesitaManual as e:
        fin('espera', str(e), intentos=j['intentos'])
    except Exception as e:
        # Un rechazo editorial o un ajuste que falta no se arregla repitiendo; una caída de red o de la IA, quizá sí.
        pasajero = not isinstance(e, (ia.SinIA, recolector.SinPermiso)) and any(w in str(e).lower() for w in ('conect', 'tardó', 'no respondió', 'locked', 'tarjeta gráfica', 'el sitio no responde'))
        texto = str(e) if isinstance(e, (ValueError, RuntimeError)) else f'{type(e).__name__}: {e}'
        if pasajero and j['intentos'] + 1 < j['max_intentos']:
            fin('pendiente', 'Se reintentará: ' + texto, no_antes=time.time() + 60 * 2 ** j['intentos'])
        else:
            fin('error', texto)


def siguiente():
    """Toma la próxima tarea de forma atómica."""
    with base.abrir() as c:
        j = c.execute("SELECT * FROM render_jobs WHERE estado='pendiente' AND no_antes<=? ORDER BY id LIMIT 1", (time.time(),)).fetchone()
        if j and c.execute("UPDATE render_jobs SET estado='en_curso', intentos=intentos+1, inicio=?, progreso=0, mensaje='' WHERE id=? AND estado='pendiente'", (base.ahora(), j['id'])).rowcount:
            return dict(j)


def recuperar():
    """Al arrancar: lo que quedó a medias por un cierre vuelve a la cola, salvo que ya agotara sus intentos."""
    base.hacer("UPDATE render_jobs SET estado=CASE WHEN intentos<max_intentos THEN 'pendiente' ELSE 'error' END, mensaje='El programa se cerró mientras se ejecutaba' WHERE estado='en_curso'")


def _bucle():
    from . import programador
    while True:
        try:
            programador.revisar()
            j = siguiente()
            if j:
                ejecutar(j)
                continue
        except Exception as e:
            print('Noticiero:', type(e).__name__, e, file=sys.stderr)
        _despierta.wait(15)
        _despierta.clear()


def arrancar():
    global _hilo
    if not _hilo:
        recuperar()
        _hilo = threading.Thread(target=_bucle, daemon=True, name='noticias')
        _hilo.start()
