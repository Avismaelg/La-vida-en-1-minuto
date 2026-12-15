"""Proveedores de IA intercambiables. Todos reciben (rol, instrucciones, datos, esquema) y devuelven JSON validado.

claude      Claude Code ya instalado en el equipo; usa la suscripción del usuario. Se ejecuta sin herramientas ni archivos.
compatible  Servidor local o remoto con la API de chat de OpenAI (Ollama, LM Studio...): ajustes ia.url, ia.modelo y ia.variable_clave.
manual      No llama a nadie: deja el pedido en espera para copiarlo en cualquier chat y pegar la respuesta.
reglas      Sin IA: los agentes que la necesitan avisan y el usuario escribe el guion a mano.
"""
import hashlib, json, os, re, shutil, subprocess, sys, tempfile, time, urllib.error, urllib.request
from . import base


class NecesitaManual(Exception):
    """El pedido quedó en espera de que el usuario pegue la respuesta."""

    def __init__(self, id_):
        super().__init__('Falta pegar la respuesta de la IA en Configuración → Pedidos manuales.')
        self.id = id_


class SinIA(ValueError):
    pass


def validar(x, e, ruta='respuesta'):
    """Comprueba x contra la parte de JSON Schema que usan los agentes."""
    tipos = {'object': dict, 'array': list, 'string': str, 'integer': int, 'number': (int, float), 'boolean': bool}
    t = e.get('type')
    if t and (not isinstance(x, tipos[t]) or isinstance(x, bool) and t in ('integer', 'number')):
        raise ValueError(f'{ruta}: se esperaba {t}')
    if 'enum' in e and x not in e['enum']:
        raise ValueError(f"{ruta}: «{x}» no está entre {', '.join(map(str, e['enum']))}")
    if t == 'object':
        for k in e.get('required', []):
            if k not in x:
                raise ValueError(f'{ruta}: falta «{k}»')
        for k, v in x.items():
            if k in e.get('properties', {}):
                validar(v, e['properties'][k], f'{ruta}.{k}')
            elif e.get('additionalProperties') is False:
                raise ValueError(f'{ruta}: sobra «{k}»')
    elif t == 'array':
        if not e.get('minItems', 0) <= len(x) <= e.get('maxItems', 10 ** 6):
            raise ValueError(f'{ruta}: cantidad de elementos fuera de rango ({len(x)})')
        for j, v in enumerate(x):
            validar(v, e.get('items', {}), f'{ruta}[{j}]')
    elif t == 'string' and len(x) > e.get('maxLength', 10 ** 6):
        raise ValueError(f'{ruta}: texto demasiado largo')
    elif t in ('integer', 'number') and not e.get('minimum', -1e18) <= x <= e.get('maximum', 1e18):
        raise ValueError(f'{ruta}: número fuera de rango')
    return x


def _extraer(t):
    """JSON de una respuesta de chat, con o sin bloque de código."""
    m = re.search(r'```(?:json)?\s*(.*?)```', t, re.S)
    t = m[1] if m else t
    a, b = t.find('{'), t.rfind('}')
    if a < 0 or b < a:
        raise ValueError('La respuesta no contiene JSON.')
    try:
        return json.loads(t[a:b + 1])
    except json.JSONDecodeError as e:
        raise ValueError(f'El JSON de la respuesta está mal formado: {e}')


def _claude(cfg, sistema, texto, esquema):
    exe = shutil.which('claude')
    if not exe:
        raise SinIA('No se encontró Claude Code en este equipo. Elige otro proveedor en Configuración.')
    # Los textos de las noticias son ajenos: sin herramientas, sin MCP, sin ajustes del usuario y en una carpeta vacía.
    cmd = [exe, '-p', '--model', cfg['modelo'], '--tools', '', '--strict-mcp-config', '--setting-sources', '', '--no-session-persistence',
           '--output-format', 'json', '--system-prompt', sistema, '--json-schema', json.dumps(esquema, ensure_ascii=False)]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        try:
            p = subprocess.run(cmd, input=texto.encode(), cwd=td, capture_output=True, timeout=cfg['espera_segundos'], creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except subprocess.TimeoutExpired:
            raise ValueError('La IA tardó demasiado en responder.')
    try:
        r = json.loads(p.stdout.decode('utf-8', 'replace'))
    except ValueError:
        raise ValueError('Claude Code no respondió: ' + (p.stderr or p.stdout).decode('utf-8', 'replace')[-300:])
    if r.get('is_error') or p.returncode:
        raise ValueError('Claude Code devolvió un error: ' + str(r.get('result') or r.get('subtype'))[:300])
    return r['structured_output'] if isinstance(r.get('structured_output'), dict) else _extraer(str(r.get('result', '')))


def _compatible(cfg, sistema, texto, esquema):
    if not cfg['url']:
        raise SinIA('Falta la dirección del servidor de IA en Configuración.')
    cab = {'Content-Type': 'application/json'}
    if cfg['variable_clave']:
        clave = os.environ.get(cfg['variable_clave'])
        if not clave:
            raise SinIA(f"No existe la variable de entorno {cfg['variable_clave']} con la clave.")
        cab['Authorization'] = 'Bearer ' + clave
    cuerpo = {'model': cfg['modelo'], 'temperature': .3, 'response_format': {'type': 'json_object'},
              'messages': [{'role': 'system', 'content': sistema + '\nResponde solo con un JSON que cumpla este esquema:\n' + json.dumps(esquema, ensure_ascii=False)}, {'role': 'user', 'content': texto}]}
    try:
        with urllib.request.urlopen(urllib.request.Request(cfg['url'].rstrip('/') + '/chat/completions', json.dumps(cuerpo).encode(), cab), timeout=cfg['espera_segundos']) as f:
            return _extraer(json.loads(f.read())['choices'][0]['message']['content'])
    except (OSError, KeyError, IndexError) as e:
        raise ValueError(f'El servidor de IA no respondió bien ({type(e).__name__}).')


PROVEEDORES = {'claude': _claude, 'compatible': _compatible}


def usadas_hoy():
    return base.fila("SELECT COUNT(*) n FROM ai_calls WHERE proveedor!='manual' AND creado>=?", base.ahora()[:10])['n']


def disponible():
    p = base.ajustes()['ia']['proveedor']
    return {'proveedor': p, 'listo': p in ('manual', 'compatible') or p == 'claude' and bool(shutil.which('claude')), 'usadas_hoy': usadas_hoy(), 'limite': base.ajustes()['ia']['max_llamadas_dia']}


def pedir(rol, sistema, datos, esquema, revisar=lambda r: r):
    """Pide un JSON. `revisar` aplica comprobaciones propias y puede rechazar la respuesta con ValueError; se reintenta una vez.

    Las respuestas válidas se guardan: repetir un pedido idéntico no gasta otra llamada.
    """
    cfg = base.ajustes()['ia']
    texto = datos if isinstance(datos, str) else json.dumps(datos, ensure_ascii=False, indent=1)
    clave = hashlib.sha256(json.dumps([rol, sistema, texto, esquema], ensure_ascii=False).encode()).hexdigest()
    previa = base.fila('SELECT * FROM ai_calls WHERE clave=?', clave)
    if previa and previa['estado'] == 'hecho':
        try:
            return revisar(validar(json.loads(previa['respuesta']), esquema))
        except ValueError:
            base.hacer('DELETE FROM ai_calls WHERE id=?', previa['id'])
            previa = None
    prov = cfg['proveedor']
    if prov == 'reglas':
        raise SinIA('El proveedor de IA está en «solo reglas». Cambia el proveedor o escribe el guion a mano.')
    if prov == 'manual':
        if not previa or previa['estado'] != 'espera':
            base.hacer('INSERT OR REPLACE INTO ai_calls(clave,rol,proveedor,estado,pedido,esquema,creado) VALUES(?,?,?,?,?,?,?)', clave, rol, 'manual', 'espera',
                       f'{sistema}\n\n{texto}\n\nResponde solo con un JSON que cumpla este esquema:\n{json.dumps(esquema, ensure_ascii=False)}', json.dumps(esquema), base.ahora())
            previa = base.fila('SELECT id FROM ai_calls WHERE clave=?', clave)
        raise NecesitaManual(previa['id'])
    error, extra = None, ''
    for intento in range(2):
        if usadas_hoy() >= cfg['max_llamadas_dia']:
            raise SinIA(f"Se alcanzó el límite de {cfg['max_llamadas_dia']} consultas de IA por día. Puedes cambiarlo en Configuración.")
        t, r = time.perf_counter(), None
        try:
            r = PROVEEDORES[prov](cfg, sistema, texto + extra, esquema)
            bien = revisar(validar(r, esquema))
            error = None
        except SinIA:
            raise
        except ValueError as e:
            error = str(e)
            extra = f'\n\nTu respuesta anterior fue rechazada por esto: {error}\nCorrígelo.' if r is not None else ''
        base.hacer('INSERT OR REPLACE INTO ai_calls(clave,rol,proveedor,estado,pedido,esquema,respuesta,error,segundos,creado) VALUES(?,?,?,?,?,?,?,?,?,?)',
                   clave if not error else f'{clave}-{time.time_ns()}', rol, prov, 'error' if error else 'hecho', texto[:4000], json.dumps(esquema), json.dumps(r, ensure_ascii=False) if r is not None else None, error, round(time.perf_counter() - t, 1), base.ahora())
        if not error:
            return bien
    raise ValueError(f'La IA no dio una respuesta válida para «{rol}»: {error}')


def responder(id_, texto):
    """Guarda la respuesta pegada por el usuario en modo manual."""
    x = base.fila("SELECT * FROM ai_calls WHERE id=? AND estado='espera'", id_)
    if not x:
        raise ValueError('Ese pedido ya no está en espera.')
    r = validar(_extraer(texto), json.loads(x['esquema']))
    base.hacer("UPDATE ai_calls SET estado='hecho', respuesta=? WHERE id=?", json.dumps(r, ensure_ascii=False), id_)
    return x['rol']
