"""Horario diario en hora dominicana. Ninguna tarea aprueba ni publica: todo termina en la bandeja de revisión."""
import re
from datetime import datetime, timedelta
from . import base

INICIAL = [('recopilar', 'Recopilar noticias', '06:00', 'actualizar'), ('clasificar', 'Clasificar y valorar', '06:10', 'priorizar'), ('verificar', 'Verificar las prioritarias', '06:20', 'verificar_top'),
           ('guiones', 'Generar guiones', '06:30', 'guiones'), ('videos', 'Preparar videos matutinos para revisión', '07:00', 'videos'), ('mediodia', 'Buscar novedades relevantes', '12:00', 'actualizar'),
           ('tarde', 'Actualizar acontecimientos', '17:00', 'seguimiento'), ('resumen', 'Preparar resumen diario', '20:00', 'resumen')]


def sembrar():
    with base.abrir() as c:
        c.executemany('INSERT OR IGNORE INTO automation_jobs(id,nombre,hora,tarea) VALUES(?,?,?,?)', INICIAL)


def activar(si):
    """Al encenderlo, las horas que ya pasaron hoy no se disparan de golpe."""
    if si:
        base.hacer('UPDATE automation_jobs SET ultima=?', base.ahora())
    base.guardar_ajustes({'automatizacion': {'activa': bool(si)}})


def cambiar(id_, hora, activa):
    if not re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d', hora):
        raise ValueError('La hora debe tener el formato HH:MM.')
    ahora = datetime.now(base.RD)
    pasada = ahora.strftime('%H:%M') >= hora
    base.hacer('UPDATE automation_jobs SET hora=?, activa=?, ultima=CASE WHEN ? THEN ? ELSE ultima END WHERE id=?', hora, int(activa), pasada, base.ahora(), id_)


def revisar(ahora=None):
    """Encola lo que toca. Si el equipo estaba apagado, recupera lo omitido dentro del margen configurado."""
    from . import cola
    cfg = base.ajustes()['automatizacion']
    if not cfg['activa']:
        return []
    ahora, r = ahora or datetime.now(base.RD), []
    for j in base.filas('SELECT * FROM automation_jobs WHERE activa=1 ORDER BY hora'):
        h, m = map(int, j['hora'].split(':'))
        toca = ahora.replace(hour=h, minute=m, second=0, microsecond=0)
        if ahora < toca or j['ultima'] and datetime.fromisoformat(j['ultima']) >= toca:
            continue
        base.hacer('UPDATE automation_jobs SET ultima=? WHERE id=?', ahora.isoformat(timespec='seconds'), j['id'])
        if ahora - toca <= timedelta(hours=cfg['recuperar_horas']):
            cola.poner(j['tarea'])
            r.append(j['id'])
        else:
            base.auditar('automatización', 'tarea omitida', j['id'], 'El equipo no estaba disponible a su hora.')
    return r
