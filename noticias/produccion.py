"""Proyectos de video: guion → storyboard → control → render → textos → revisión humana → publicación."""
import hashlib, json, os, re, shutil, subprocess, sys, threading, time
from pathlib import Path
import motor
from . import agentes, analisis, base, musica

VIDEOS = base.RAIZ / 'videos'
CALIDADES = {'borrador': (540, 24), 'estandar': (720, 30), 'alta': (1080, 30)}
ARCHIVOS = {'video.mp4', 'portada.jpg', 'video.srt', 'video.vtt', 'fuentes.md', 'hoja.png', *(f'texto-{p}.txt' for p in agentes.PLATAFORMAS)}
CONFIRMA = {'fuentes': 'Leí las fuentes y el guion coincide con ellas', 'video': 'Vi el video completo con sonido', 'personas': 'No expone a menores ni a víctimas y respeta la presunción de inocencia'}


def proyecto(pid):
    p = base.fila('SELECT * FROM video_projects WHERE id=?', pid)
    if not p:
        raise ValueError('Ese proyecto ya no existe.')
    p['clusters'] = [x['cluster_id'] for x in base.filas('SELECT cluster_id FROM project_clusters WHERE project_id=? ORDER BY orden', pid)]
    return p


def _estado(pid, **k):
    base.hacer(f"UPDATE video_projects SET {', '.join(c + '=?' for c in k)}, actualizado=? WHERE id=?", *k.values(), base.ahora(), pid)


def crear(ks, formato=None, calidad=None, personaje=None, quien='usuario'):
    cfg = base.ajustes()
    formato, calidad = formato or cfg['produccion']['formato'], calidad or cfg['produccion']['calidad']
    personaje = personaje or cfg['produccion']['presentador']
    if formato not in agentes.FORMATOS or calidad not in CALIDADES:
        raise ValueError('Formato o calidad desconocidos.')
    if not ks or len(ks) > 1 and formato != 'resumen':
        raise ValueError('Elige una noticia. Solo el resumen diario admite varias.')
    if not base.fila('SELECT 1 FROM characters WHERE id=?', personaje):
        raise ValueError('Ese presentador no existe.')
    gs = [analisis.grupo(k) for k in ks]
    titulo = f'Resumen del {base.ahora()[:10]}' if formato == 'resumen' else gs[0]['titulo']
    with base.abrir() as c:
        pid = c.execute('INSERT INTO video_projects(cluster_id,titulo,formato,calidad,brand_id,character_id,creado,actualizado) VALUES(?,?,?,?,?,?,?,?)', (ks[0], titulo, formato, calidad, cfg['marca'], personaje, base.ahora(), base.ahora())).lastrowid
        c.executemany('INSERT INTO project_clusters VALUES(?,?,?)', [(pid, k, j) for j, k in enumerate(dict.fromkeys(ks))])
        palabras = re.findall(r'[a-z0-9]+', analisis.plano(titulo))
        c.execute('UPDATE video_projects SET carpeta=? WHERE id=?', (f"noticia-{pid}-{'-'.join(palabras)[:34].strip('-')}", pid))
    base.auditar(quien, 'crear proyecto', pid, titulo)
    return pid


# ---------------------------------------------------------------- guion y escenas

def guion(pid):
    """Última versión del guion con sus escenas, o None."""
    s = base.fila('SELECT * FROM scripts WHERE project_id=? ORDER BY version DESC LIMIT 1', pid)
    if not s:
        return None
    b = base.fila('SELECT * FROM storyboards WHERE script_id=?', s['id'])
    es = base.filas('SELECT * FROM scenes WHERE storyboard_id=? ORDER BY n', b['id'])
    for e in es:
        e['visual'] = json.loads(e['visual'])
        e['hechos'] = [x['fact_id'] for x in base.filas('SELECT fact_id FROM scene_facts WHERE scene_id=? ORDER BY fact_id', e['id'])]
    return {**s, 'escenas': es}


def huella(pid):
    """Identifica exactamente lo que se ve y se oye. Si cambia algo, la revisión y el video anteriores dejan de valer."""
    p, g = proyecto(pid), guion(pid)
    if not g:
        return ''
    ch = base.fila('SELECT c.datos, v.voz, v.ritmo, v.tono FROM characters c LEFT JOIN voice_profiles v ON v.id=c.voice_id WHERE c.id=?', p['character_id'])
    marca = base.fila('SELECT datos FROM brand_profiles WHERE id=?', p['brand_id'])
    return hashlib.sha256(json.dumps([g['titulo'], [(e['narracion'], e['visual'], e['hechos'], e['entra']) for e in g['escenas']], ch, marca], ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:20]


def guardar_guion(pid, titulo, escenas, autor):
    """Cada cambio crea una versión nueva y obliga a revisar y exportar otra vez."""
    p = proyecto(pid)
    if p['estado'] in ('publicado', 'retractado'):
        raise ValueError('Ese video ya se publicó. Crea un proyecto nuevo para corregirlo.')
    validos = {h['id'] for h in agentes.hechos(p['clusters'], False)}
    if not titulo.strip() or not escenas or any(not e['narracion'].strip() for e in escenas):
        raise ValueError('El título y la narración de cada escena son obligatorios.')
    if len(escenas) > 40 or any(len(e['narracion']) > 600 for e in escenas):
        raise ValueError('El guion es demasiado largo.')
    if any(set(e['hechos']) - validos for e in escenas):
        raise ValueError('Una escena usa una afirmación que no es de esta noticia.')
    with base.abrir() as c:
        v = c.execute('SELECT COALESCE(MAX(version),0)+1 FROM scripts WHERE project_id=?', (pid,)).fetchone()[0]
        s = c.execute('INSERT INTO scripts(project_id,version,titulo,autor,creado) VALUES(?,?,?,?,?)', (pid, v, titulo.strip()[:90], autor, base.ahora())).lastrowid
        b = c.execute('INSERT INTO storyboards(script_id,creado) VALUES(?,?)', (s, base.ahora())).lastrowid
        for n, e in enumerate(escenas, 1):
            entra = e.get('entra') or ('corte' if n == 1 else ('zoom', 'barrido', 'zoom', 'fundido')[n % 4])
            if entra not in ('corte', 'zoom', 'barrido', 'fundido'):
                raise ValueError('Transición desconocida.')
            i = c.execute('INSERT INTO scenes(storyboard_id,n,narracion,visual,entra) VALUES(?,?,?,?,?)', (b, n, ' '.join(e['narracion'].split()), json.dumps(e.get('visual') or {}, ensure_ascii=False), entra)).lastrowid
            c.executemany('INSERT INTO scene_facts VALUES(?,?)', [(i, h) for h in dict.fromkeys(e['hechos'])])
        c.execute('UPDATE video_projects SET titulo=?, estado=?, actualizado=? WHERE id=?', (titulo.strip()[:90], 'storyboard' if all(e.get('visual') for e in escenas) else 'guion', base.ahora(), pid))
    base.auditar(autor, 'guion', pid, f'versión {v}')


def generar_guion(pid):
    p = proyecto(pid)
    r = agentes.guionizar(p['clusters'], p['formato'])
    guardar_guion(pid, r['titulo'], r['escenas'], 'guionista IA')


def generar_storyboard(pid):
    p, g = proyecto(pid), guion(pid)
    if not g:
        raise ValueError('Primero hace falta el guion.')
    vs = agentes.storyboard({'titulo': g['titulo'], 'escenas': [{'narracion': e['narracion'], 'hechos': e['hechos']} for e in g['escenas']]}, p['clusters'])
    guardar_guion(pid, g['titulo'], [{**e, 'visual': v, 'entra': None} for e, v in zip(g['escenas'], vs)], 'storyboard IA')


def controlar(pid, con_ia=True):
    p, g, h = proyecto(pid), guion(pid), huella(pid)
    if not g or any(not e['visual'] for e in g['escenas']):
        raise ValueError('Faltan escenas por diseñar.')
    ok, hallazgos, metodo = agentes.calidad(g['escenas'], p['clusters'], con_ia)
    base.hacer('INSERT INTO quality_checks(project_id,huella,aprueba,hallazgos,metodo,creado) VALUES(?,?,?,?,?,?)', pid, h, int(ok), json.dumps(hallazgos, ensure_ascii=False), metodo, base.ahora())
    if p['estado'] not in ('publicado', 'retractado'):
        _estado(pid, estado='bloqueado' if not ok else 'storyboard')
    return ok


def corregir(pid):
    """Aplica los avisos del último control y vuelve a controlar."""
    p, g, q = proyecto(pid), guion(pid), ultimo_control(pid)
    if not q or not q['vigente'] or not q['hallazgos']:
        return False
    r = agentes.corregir(g['titulo'], g['escenas'], p['clusters'], q['hallazgos'])
    guardar_guion(pid, r['titulo'], [{**e, 'entra': v['entra']} for e, v in zip(r['escenas'], g['escenas'])], 'corrector IA')
    return controlar(pid)


def ultimo_control(pid):
    q = base.fila('SELECT * FROM quality_checks WHERE project_id=? ORDER BY id DESC LIMIT 1', pid)
    return q and {**q, 'hallazgos': json.loads(q['hallazgos']), 'vigente': q['huella'] == huella(pid)}


# ---------------------------------------------------------------- render

EFECTOS = {'titular': [('golpe', .12, .8)], 'dato': [('tic', .3, .7), ('pop', .95, .9)], 'comparacion': [('pop', .4, .7), ('pop', .95, .8)], 'mapa': [('pop', 1.22, .9)], 'linea_tiempo': [('tic', .35, .8)], 'lista': [('tic', .4, .8)], 'cierre': [('chispa', .35, .8)], 'presentador': [('pop', .15, .5)]}


def _contexto(p):
    """Todo lo que el dibujo necesita, dentro de guion.json: el video se puede rehacer sin la base de datos."""
    ks = [analisis.grupo(k) for k in p['clusters']]
    datos = {c['id']: json.loads(c['datos']) for c in base.filas('SELECT id, datos FROM characters')}
    if p['character_id'] not in datos:
        raise ValueError('El presentador del proyecto ya no existe. Elige otro.')
    resto = [datos[k] for k in ('ciudadano', 'reportero', 'economia') if k in datos] + [d for k, d in datos.items() if k != p['character_id']]
    while len(resto) < 3:
        resto.append(datos[p['character_id']])
    sensible = any(k['banderas'].get('victimas') or k['banderas'].get('menores') for k in ks)
    cats = {k['categoria'] for k in ks}
    return {'marca': json.loads(base.fila('SELECT datos FROM brand_profiles WHERE id=?', p['brand_id'])['datos']), 'presentador': datos[p['character_id']], 'elenco': resto[:3],
            'categoria': cats.pop() if len(cats) == 1 else 'Resumen del día', 'sensible': sensible}


def escribir(pid):
    """Crea videos/noticia-.../guion.json y escenas.py con el formato de pelicula.py."""
    p, g, cfg = proyecto(pid), guion(pid), base.ajustes()
    x = _contexto(p)
    hs = {h['id']: h for h in agentes.hechos(p['clusters'], False)}
    cat = {k: analisis.grupo(k)['categoria'] for k in p['clusters']}
    voz = base.fila('SELECT v.* FROM characters c JOIN voice_profiles v ON v.id=c.voice_id WHERE c.id=?', p['character_id']) or {'proveedor': 'edge', 'voz': 'es-DO-RamonaNeural', 'ritmo': '+6%', 'tono': '+0Hz'}
    es = []
    for e in g['escenas']:
        mios = [hs[i] for i in e['hechos'] if i in hs]
        medios = list(dict.fromkeys(v['medio'] for h in mios for v in h['evidencia']))
        es.append({'n': e['n'], 'narracion': e['narracion'], 'entra': e['entra'], 'visual': e['visual'], 'fuentes': ', '.join(medios[:2]), 'categoria': cat[mios[0]['cluster_id']] if mios else '',
                   'efectos': [{'sonido': s, 'en': t, 'volumen': v * (.5 if x['sensible'] else 1)} for s, t, v in EFECTOS.get(e['visual']['tipo'], [])]})
    pista = cfg['produccion']['musica']
    if not pista and not x['sensible']:
        pista = musica.asegurar()
    d = VIDEOS / p['carpeta']
    (d / 'salida').mkdir(parents=True, exist_ok=True)
    doc = {'titulo': g['titulo'], 'estilo': 'noticiero', 'voz': {'modo': voz['proveedor'], 'nombre': voz['voz'], 'ritmo': voz['ritmo'], 'tono': voz['tono']}, 'musica': pista, 'volumen_musica': .16, 'color_subtitulo': '#ffd76a',
           'pronuncia': cfg['pronuncia'], 'fuentes': list(dict.fromkeys(v['url'] for h in hs.values() for v in h['evidencia'])), 'contexto': x, 'escenas': es}
    (d / 'guion.json').write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding='utf-8')
    (d / 'escenas.py').write_text('"""Generado por AviTech News Engine: el dibujo sale de guion.json."""\nfrom noticias.plantillas import montar\n\nmontar(globals())\n', encoding='utf-8')
    return d


def exportar(pid, calidad=None, avisa=lambda x, t: None):
    """Exporta en un proceso aparte (libera la memoria al terminar y se puede cancelar)."""
    p = proyecto(pid)
    calidad = calidad or p['calidad']
    ancho, fps = CALIDADES[calidad]
    q = ultimo_control(pid)
    if calidad != 'borrador' and not (q and q['vigente'] and q['aprueba']):
        raise ValueError('El guion no ha superado el control editorial. Corrígelo o exporta solo un borrador.')
    h, d = huella(pid), escribir(pid)
    _estado(pid, huella_video='')
    t = time.perf_counter()
    avisa(2, 'Generando la voz')
    amb = {**os.environ, 'PYTHONIOENCODING': 'utf-8', 'PYTHONUNBUFFERED': '1'}
    proc = subprocess.Popen([sys.executable, 'pelicula.py', p['carpeta'], '--final', '--ancho', str(ancho), '--fps', str(fps)], cwd=base.RAIZ, env=amb, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    fallo = []
    lector = threading.Thread(target=lambda: fallo.append(proc.stderr.read().decode('utf-8', 'replace')), daemon=True)
    lector.start()
    estado = {'p': 2}

    def leer():
        buf = b''
        while (b := proc.stdout.read(1)):
            buf = (buf + b)[-40:]
            if b == b'%' and (m := re.search(rb'(\d+)%$', buf)):
                estado['p'] = 5 + .9 * int(m[1])
    salida = threading.Thread(target=leer, daemon=True)
    salida.start()
    try:
        while proc.poll() is None:
            avisa(estado['p'], 'Dibujando' if estado['p'] > 2 else 'Generando la voz')  # lanza Cancelado si el usuario lo pidió
            time.sleep(.5)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
    lector.join(5)
    if proc.returncode:
        raise ValueError('No se pudo exportar: ' + (''.join(fallo).strip().splitlines() or ['motivo desconocido'])[-1][:400])
    avisa(96, 'Ajustando el volumen y comprobando el archivo')
    igualar_volumen(d / 'salida' / 'video.mp4')
    info = revisar_video(d / 'salida' / 'video.mp4', ancho)
    srt = (d / 'salida' / 'video.srt').read_text(encoding='utf-8')
    (d / 'salida' / 'video.vtt').write_text('WEBVTT\n\n' + re.sub(r'(\d\d:\d\d:\d\d),(\d{3})', r'\1.\2', srt), encoding='utf-8')
    with base.abrir() as c:
        c.execute('DELETE FROM media_assets WHERE project_id=?', (pid,))
        for f, tipo in (('video.mp4', 'video'), ('portada.jpg', 'portada'), ('video.srt', 'subtítulos'), ('video.vtt', 'subtítulos')):
            c.execute('INSERT INTO media_assets(project_id,tipo,ruta,bytes,creado) VALUES(?,?,?,?,?)', (pid, tipo, f"videos/{p['carpeta']}/salida/{f}", (d / 'salida' / f).stat().st_size, base.ahora()))
    _estado(pid, huella_video=f'{calidad}:{h}', **({'estado': 'revision'} if calidad != 'borrador' else {}))
    return {**info, 'segundos': round(time.perf_counter() - t, 1), 'calidad': calidad}


def igualar_volumen(f, lufs=-15):
    """Lleva el audio al volumen habitual de las redes sin volver a codificar la imagen."""
    r = subprocess.run([motor.ffmpeg(), '-hide_banner', '-i', str(f), '-vn', '-af', f'loudnorm=I={lufs}:TP=-1.5:LRA=11:print_format=json', '-f', 'null', '-'], capture_output=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).stderr.decode('utf-8', 'replace')
    m = re.search(r'\{[^{}]*"input_i"[^{}]*\}', r)
    if not m or 'inf' in json.loads(m[0])['input_i']:
        return
    j = json.loads(m[0])
    tmp = f.with_name('tmp-volumen.mp4')
    filtro = f"loudnorm=I={lufs}:TP=-1.5:LRA=11:measured_I={j['input_i']}:measured_TP={j['input_tp']}:measured_LRA={j['input_lra']}:measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true"
    motor.run([motor.ffmpeg(), '-y', '-i', str(f), '-c:v', 'copy', '-af', filtro, '-ar', '48000', '-c:a', 'aac', '-b:a', '160k', '-movflags', '+faststart', str(tmp)])
    tmp.replace(f)


def revisar_video(f, ancho):
    """Control técnico del MP4 final: se puede leer entero, medidas, duración, sonido y cuadros negros."""
    r = subprocess.run([motor.ffmpeg(), '-hide_banner', '-i', str(f), '-vf', 'blackdetect=d=0.7:pix_th=0.05', '-af', 'volumedetect', '-f', 'null', '-'], capture_output=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    t = r.stderr.decode('utf-8', 'replace')
    dur = re.search(r'Duration: (\d+):(\d+):([\d.]+)', t)
    vol = re.search(r'mean_volume: (-?[\d.]+)', t)
    if r.returncode or not dur:
        raise ValueError('El video exportado no se puede leer.')
    if f'{ancho}x{ancho * 16 // 9}' not in t:
        raise ValueError('El video no tiene las medidas pedidas.')
    if not vol or float(vol[1]) < -45:
        raise ValueError('El video quedó sin sonido.')
    if 'black_start' in t:
        raise ValueError('El video tiene un tramo en negro.')
    return {'duracion': round(int(dur[1]) * 3600 + int(dur[2]) * 60 + float(dur[3]), 1), 'volumen_db': float(vol[1]), 'bytes': Path(f).stat().st_size}


_dibujo = threading.Lock()


def vista(pid, n, parte=.6, ancho=360):
    """PNG de una escena, dibujado por CPU para no competir con la exportación."""
    import io
    import numpy as np
    import skia
    from PIL import Image
    from lienzo import Escena
    from . import plantillas
    p, g = proyecto(pid), guion(pid)
    e = next((e for e in g['escenas'] if e['n'] == n), None) if g else None
    if not e or not e['visual']:
        raise ValueError('Esa escena todavía no tiene diseño.')
    agentes.revisar_visual(e['visual'], n)
    x = _contexto(p)
    with _dibujo:
        px = np.zeros((ancho * 16 // 9, ancho, 4), np.uint8)
        s = skia.Surface.MakeRasterDirect(skia.ImageInfo.Make(ancho, ancho * 16 // 9, skia.kRGBA_8888_ColorType, skia.kPremul_AlphaType), px)
        c = s.getCanvas()
        c.scale(ancho / 1080, ancho / 1080)
        dur = max(2.5, len(e['narracion'].split()) / 2.6)
        plantillas.dibujar(Escena(c, dur * max(0, min(1, parte)), dur, (), .4), {'visual': e['visual'], 'n': n, 'fuentes': 'vista previa'}, x)
        s.flushAndSubmit()
        b = io.BytesIO()
        Image.fromarray(px[:, :, :3]).save(b, 'PNG', compress_level=1)
    return b.getvalue()


# ---------------------------------------------------------------- textos, revisión y publicación

def _fuentes(pid):
    """Trazabilidad: cada escena → afirmación → cita → artículo."""
    p, g = proyecto(pid), guion(pid)
    hs = {h['id']: h for h in agentes.hechos(p['clusters'], False)}
    usadas = [hs[i] for e in g['escenas'] for i in e['hechos'] if i in hs]
    arts = {v['articulo']: v for h in usadas for v in h['evidencia']}
    l = [f"# Fuentes · {g['titulo']}", '', f"Guion versión {g['version']} · {base.ahora()[:16].replace('T', ' ')}", '', '## Artículos consultados', '']
    l += [f"- {v['medio']}: [{v['titular']}]({v['url']}){' · ' + v['publicado'][:10] if v['publicado'] else ''}" for v in arts.values()]
    l += ['', '## De cada frase a su fuente', '']
    for e in g['escenas']:
        l.append(f"**Escena {e['n']}.** {e['narracion']}")
        for i in e['hechos']:
            h = hs[i]
            l.append(f"- {h['afirmacion']} _({h['tipo']}, {h['estado'].replace('_', ' ')}{', ' + h['atribuido_a'] if h['atribuido_a'] else ''})_")
            l += [f"  - {v['medio']}: «{v['cita']}»" for v in h['evidencia']]
        l.append('')
    return '\n'.join(l), list(arts.values())


def generar_textos(pid):
    p, g = proyecto(pid), guion(pid)
    r = agentes.redes(g['titulo'], g['escenas'], p['clusters'])
    doc, arts = _fuentes(pid)
    fuentes = '\n'.join(f"• {v['medio']}: {v['url']}" for v in arts)
    d = VIDEOS / p['carpeta'] / 'salida'
    d.mkdir(parents=True, exist_ok=True)
    (d / 'fuentes.md').write_text(doc, encoding='utf-8')
    with base.abrir() as c:
        for k, v in r.items():
            texto = f"{v['descripcion'].strip()}\n\nFuentes:\n{fuentes}\n\nVideo ilustrado: animación y voz generadas por computadora, con ayuda de IA y revisión humana."
            c.execute("INSERT INTO publications(project_id,plataforma,titulo,descripcion,etiquetas) VALUES(?,?,?,?,?) ON CONFLICT(project_id,plataforma) DO UPDATE SET titulo=excluded.titulo, descripcion=excluded.descripcion, etiquetas=excluded.etiquetas WHERE estado IN('preparada','programada')",
                      (pid, k, v['titulo'], texto, json.dumps(v['etiquetas'], ensure_ascii=False)))
            (d / f'texto-{k}.txt').write_text(f"{v['titulo']}\n\n{texto}\n\n{' '.join(v['etiquetas'])}\n", encoding='utf-8')


def impedimentos(pid):
    """Motivos por los que todavía no se puede aprobar."""
    p, q, r = proyecto(pid), ultimo_control(pid), []
    if p['estado'] == 'retractado':
        r.append('El proyecto fue retractado.')
    if not q or not q['vigente']:
        r.append('Falta el control editorial de esta versión.')
    elif not q['aprueba']:
        r.append('El control editorial encontró problemas graves.')
    if (g := guion(pid)):  # las afirmaciones pueden haber cambiado después del control
        r += [f"Escena {x['escena']}: {x['texto']}." for x in agentes.problemas_escenas(g['escenas'], {h['id']: h for h in agentes.hechos(p['clusters'])}) if x['grave']]
    if p['desactualizado']:
        r.append('Una fuente cambió después del guion: ' + p['desactualizado'])
    for k in p['clusters']:
        x = analisis.grupo(k)
        if x['estado'] not in ('verificada', 'parcial'):
            r.append(f"«{x['titulo'][:70]}» no está verificada.")
    cal, _, h = p['huella_video'].partition(':')
    if not h or h != huella(pid):
        r.append('Falta exportar esta versión del video.')
    elif cal == 'borrador':
        r.append('Solo hay un borrador; exporta en calidad estándar o alta.')
    elif not (VIDEOS / p['carpeta'] / 'salida' / 'video.mp4').is_file():
        r.append('El archivo del video ya no está en su carpeta.')
    if not base.fila('SELECT 1 FROM publications WHERE project_id=?', pid):
        r.append('Faltan los textos de publicación.')
    return r


def aprobar(pid, quien, confirma):
    """Solo una persona aprueba: ninguna automatización llama a esta función."""
    if not quien.strip():
        raise ValueError('Escribe el nombre de quien revisa.')
    if set(confirma) < set(CONFIRMA):
        raise ValueError('Marca las tres comprobaciones antes de aprobar.')
    if (r := impedimentos(pid)):
        raise ValueError('No se puede aprobar todavía: ' + ' '.join(r))
    _estado(pid, estado='aprobado')
    base.auditar(quien.strip(), 'aprobar', pid, huella(pid))


def publicada(pid, plataforma, url, quien='usuario'):
    """Registra una publicación hecha a mano por el usuario."""
    p = proyecto(pid)
    if p['estado'] not in ('aprobado', 'publicado'):
        raise ValueError('Primero una persona debe aprobar el video.')
    if impedimentos(pid):
        raise ValueError('Solo se puede publicar un video aprobado y al día. ' + ' '.join(impedimentos(pid)))
    if url and not re.match(r'https?://', url):
        raise ValueError('El enlace debe empezar por https://')
    if not base.fila('SELECT 1 FROM publications WHERE project_id=? AND plataforma=?', pid, plataforma):
        raise ValueError('No hay textos para esa plataforma.')
    base.hacer("UPDATE publications SET estado='publicada', publicada=?, url=? WHERE project_id=? AND plataforma=?", base.ahora(), url, pid, plataforma)
    _estado(pid, estado='publicado')
    base.auditar(quien, 'publicar', pid, f'{plataforma} {url}')


def programar(pid, plataforma, cuando):
    if not re.fullmatch(r'(\d{4}-\d\d-\d\dT\d\d:\d\d)?', cuando):
        raise ValueError('Fecha no válida.')
    base.hacer("UPDATE publications SET programada=?, estado=? WHERE project_id=? AND plataforma=? AND estado IN('preparada','programada')", cuando or None, 'programada' if cuando else 'preparada', pid, plataforma)


def retractar(pid, quien, motivo):
    if not motivo.strip() or not quien.strip():
        raise ValueError('Escribe quién retracta y el motivo.')
    p = proyecto(pid)
    urls = [x['url'] for x in base.filas("SELECT url FROM publications WHERE project_id=? AND estado='publicada' AND url!=''", pid)]
    base.hacer("UPDATE publications SET estado='retirada' WHERE project_id=?", pid)
    _estado(pid, estado='retractado')
    base.auditar(quien.strip(), 'retractar', pid, motivo.strip())
    return {'nota': f"Corrección: en nuestro video «{p['titulo']}» publicamos información que debemos corregir. {motivo.strip()} Lamentamos el error.", 'retirar': urls}


def borrar(pid, quien='usuario'):
    p = proyecto(pid)
    if p['estado'] == 'publicado':
        raise ValueError('Un video publicado no se borra: usa «Retractar» para conservar el registro.')
    if base.fila("SELECT 1 FROM render_jobs WHERE project_id=? AND estado='en_curso'", pid):
        raise ValueError('Hay una tarea en curso con este proyecto. Cancélala primero.')
    d = VIDEOS / p['carpeta']
    if re.fullmatch(r'noticia-\d+-?[a-z0-9-]*', p['carpeta']) and d.is_dir():
        shutil.rmtree(d, ignore_errors=True)
    base.hacer('DELETE FROM video_projects WHERE id=?', pid)
    base.auditar(quien, 'borrar proyecto', pid, p['titulo'])


# ---------------------------------------------------------------- una sola acción

def producir(pid, avisa=lambda x, t: None, calidad=None, hasta='video'):
    """Todo el recorrido hasta dejar el video listo para revisión. Salta lo que ya está hecho, así que se puede reanudar."""
    tramo = lambda a, b: (lambda x, t: avisa(a + (b - a) * x / 100, t))
    p = proyecto(pid)
    for k in p['clusters']:
        if analisis.grupo(k)['estado'] == 'pendiente' or p['desactualizado']:
            agentes.verificar(k, tramo(0, 12))
        if analisis.grupo(k)['estado'] not in ('verificada', 'parcial'):
            raise ValueError('La noticia no tiene respaldo suficiente para hacer un video.')
    vigentes = {h['id'] for h in agentes.hechos(p['clusters'])}
    g = guion(pid)
    if not g or {i for e in g['escenas'] for i in e['hechos']} - vigentes:
        avisa(13, 'Escribiendo el guion')
        generar_guion(pid)
    if any(not e['visual'] for e in guion(pid)['escenas']):
        avisa(20, 'Diseñando las escenas')
        generar_storyboard(pid)
    q = ultimo_control(pid)
    if not q or not q['vigente']:
        avisa(26, 'Control editorial')
        controlar(pid)
        if ultimo_control(pid)['hallazgos']:
            avisa(30, 'Corrigiendo los avisos del control')
            corregir(pid)
    if not ultimo_control(pid)['aprueba']:
        raise ValueError('El control editorial bloqueó el guion. Abre el proyecto para ver los motivos.')
    if hasta == 'guion':
        return {'proyecto': pid}
    if not base.fila('SELECT 1 FROM publications WHERE project_id=?', pid):
        avisa(32, 'Escribiendo los textos para redes')
        generar_textos(pid)
    r = exportar(pid, calidad, tramo(34, 100))
    return {'proyecto': pid, **r}

