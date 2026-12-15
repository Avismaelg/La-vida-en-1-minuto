"""Elenco, voces y marca iniciales. Son personajes inventados: ninguno imita a una persona real."""
import json
from . import base
from .plantillas import MARCA

VOCES = [('ramona', 'Ramona · dominicana', 'edge', 'es-DO-RamonaNeural', '+6%', '+0Hz'), ('emilio', 'Emilio · dominicano', 'edge', 'es-DO-EmilioNeural', '+6%', '+0Hz'),
         ('ramona-joven', 'Ramona · tono más agudo', 'edge', 'es-DO-RamonaNeural', '+10%', '+12Hz'), ('emilio-grave', 'Emilio · tono grave', 'edge', 'es-DO-EmilioNeural', '+2%', '-10Hz'), ('windows', 'Voz de Windows (sin internet)', 'system', '', '+0%', '+0Hz')]


def _p(id_, nombre, rol, voz, personalidad, **d):
    return {'id': id_, 'nombre': nombre, 'rol': rol, 'voz': voz, 'datos': {'personalidad': personalidad, 'peinado': 'corto', 'pantalon': '#1f2a44', 'corbata': '', 'lentes': False, **d}}


ELENCO = [
    _p('yari', 'Yari', 'Presentadora principal', 'ramona', 'Cercana, clara y serena.', piel='#b9784f', pelo='#2a1714', ropa='#15397f', peinado='melena'),
    _p('rafa', 'Rafa', 'Presentador principal', 'emilio', 'Seguro y directo.', piel='#8f5a3c', pelo='#1a1216', ropa='#1c2c52', corbata='#e2202f'),
    _p('reportero', 'Nino', 'Reportero', 'emilio', 'Curioso, siempre en la calle.', piel='#a86a45', pelo='#2b1a16', ropa='#2f7d6b', pantalon='#3b4660'),
    _p('economia', 'Doña Cuqui', 'Analista económica', 'ramona', 'Explica las cuentas como en la cocina.', piel='#c98a62', pelo='#4a2a1c', ropa='#8a2346', peinado='melena', lentes=True),
    _p('tecnologia', 'Wander', 'Periodista tecnológico', 'emilio', 'Entusiasta y preciso.', piel='#7a4a30', pelo='#15100f', ropa='#4a3fa0', peinado='rastas', lentes=True),
    _p('deportes', 'Chago', 'Presentador deportivo', 'emilio-grave', 'Con energía de narrador.', piel='#9a6240', pelo='#1d1512', ropa='#b3261e', corbata='#ffd76a'),
    _p('ciudadano', 'Altagracia', 'Ciudadana dominicana', 'ramona-joven', 'La voz de la gente.', piel='#d09a70', pelo='#3a2018', ropa='#f2a52e', pantalon='#34507f'),
]


def sembrar():
    with base.abrir() as c:
        c.execute('INSERT OR IGNORE INTO brand_profiles VALUES(?,?,?)', ('pulso-rd', MARCA['nombre'], json.dumps(MARCA, ensure_ascii=False)))
        c.executemany('INSERT OR IGNORE INTO voice_profiles VALUES(?,?,?,?,?,?)', VOCES)
        c.executemany('INSERT OR IGNORE INTO characters VALUES(?,?,?,?,?)', [(p['id'], p['nombre'], p['rol'], p['voz'], json.dumps(p['datos'], ensure_ascii=False)) for p in ELENCO])
