"""Monta un video dibujado a medida a partir de videos/<tema>/guion.json y videos/<tema>/escenas.py.

  python pelicula.py <tema> --voz          genera la voz y muestra cuándo se dice cada palabra
  python pelicula.py <tema> --hoja         hoja de contacto (3 cuadros por escena) para revisar el dibujo
  python pelicula.py <tema> --escena 3     video rápido de una sola escena
  python pelicula.py <tema> --final        video 1080x1920, portada, SRT (con --ancho 540 o 720 exporta más rápido)

Salidas en videos/<tema>/salida/. El formato del guion está en CLAUDE.md.
"""
import argparse, array, hashlib, importlib.util, json, math, os, re, shutil, subprocess, sys, tempfile, wave
from functools import lru_cache
from pathlib import Path
import numpy as np
import skia
import motor
from lienzo import H, W, Escena, _col, ancho_texto, fuente, frena, rebote, suave

VIDEOS = motor.ROOT / 'videos'
MARCAS = motor.ROOT / 'marcas'
HZ = motor.HZ
ENTRADA, COLA = .12, .9  # silencio al inicio y al final
TRANSICIONES = ('corte', 'zoom', 'barrido', 'fundido')
SONIDOS = ('pop', 'ding', 'golpe', 'barrido', 'tic', 'chispa', 'baja', 'latido', 'tension')


# ---------------------------------------------------------------- guion y voz

def leer(tema):
    if not re.fullmatch(r'[a-z0-9-]{1,60}', tema):
        raise ValueError('El nombre del video solo lleva minúsculas, números y guiones.')
    dir_ = VIDEOS / tema
    g = json.loads((dir_ / 'guion.json').read_text(encoding='utf-8'))
    for n, s in enumerate(g['escenas'], 1):
        if not s.get('narracion', '').strip():
            raise ValueError(f'La escena {n} no tiene narración.')
        if s.get('clip') and (n != len(g['escenas']) or not (MARCAS / s['clip']).is_file()):
            raise ValueError(f"Escena {n}: «clip» solo va en la última escena y debe ser un video de la carpeta marcas.")
        if s.get('entra', 'zoom') not in TRANSICIONES:
            raise ValueError(f"Escena {n}: transición desconocida «{s['entra']}». Usa: {', '.join(TRANSICIONES)}.")
        for x in s.get('efectos', []):
            if x['sonido'] not in SONIDOS:
                raise ValueError(f"Escena {n}: sonido desconocido «{x['sonido']}». Usa: {', '.join(SONIDOS)}.")
    return dir_, g


def obtener_voz(dir_, g):
    """Voz de todo el guion de una vez (suena más natural). Se guarda para no pedirla de nuevo."""
    texto = ' '.join(' '.join(s['narracion'].split()) for s in g['escenas'])
    voz = g.get('voz', {})
    suena = g.get('pronuncia', {})  # {'Cheles': 'Chéles'}: cómo se le escribe a la voz; el subtítulo no cambia
    escrito = texto.split()
    texto = ' '.join(re.sub(r'\w+', lambda m: suena.get(m.group(), m.group()), w) for w in escrito)
    if len(texto.split()) != len(escrito):
        raise ValueError('En «pronuncia», cada palabra se cambia por una sola palabra, sin espacios.')
    modo = voz.get('modo', 'edge')
    propia = dir_ / voz['archivo'] if modo == 'archivo' else None
    clave = hashlib.sha256(json.dumps([texto, voz, [(len(s['narracion'].split()), s.get('voz'), s.get('pausa')) for s in g['escenas'] if s.get('voz') or s.get('pausa')], propia.stat().st_mtime if propia else 0], sort_keys=True).encode()).hexdigest()
    cache, pcm_f = dir_ / 'voz.json', dir_ / 'voz.wav'
    if cache.exists() and pcm_f.exists():
        d = json.loads(cache.read_text(encoding='utf-8'))
        if d['clave'] == clave:
            with wave.open(str(pcm_f)) as f:
                return array.array('h', f.readframes(f.getnframes())), d['palabras'], d['env']
    # Tramos: escenas seguidas con la misma voz se piden juntas; una `pausa` añade silencio tras la escena.
    tramos, i = [], 0
    for s in g['escenas']:
        n = len(s['narracion'].split())
        suya = {**voz, **(s.get('voz') or {})}
        if propia or not (tramos and tramos[-1][1] == suya and not tramos[-1][2]):
            if not (propia and tramos):
                tramos.append([[], suya, 0])
        tramos[-1][0].extend(texto.split()[i:i + n])
        tramos[-1][2] = 0 if propia else float(s.get('pausa', 0))
        i += n
    pcm, palabras = array.array('h'), []
    with tempfile.TemporaryDirectory() as td:
        for j, (ps, v, pausa) in enumerate(tramos):
            parte, marcas, env = motor.sintetizar(' '.join(ps), modo, v.get('nombre', 'es-DO-EmilioNeural'), v.get('ritmo', '+0%'), Path(td), j, propia, v.get('tono', '+0Hz'))
            if modo == 'edge':
                parte, marcas, env = acortar_pausas(parte, marcas)
            if len(tramos) > 1:  # quita el silencio sobrante al final del tramo
                parte = parte[:int((marcas[-1][1] + .22) * HZ)]
            t0 = len(pcm) / HZ
            palabras += [(a + t0, b + t0, w) for a, b, w in marcas]
            pcm.extend(parte)
            pcm.extend(array.array('h', bytes(2 * int(pausa * HZ))))
    if len(tramos) > 1:
        env = motor.envolvente(pcm)[0]
    palabras = [(a, b, w) for (a, b, _), w in zip(palabras, escrito)]
    with wave.open(str(pcm_f), 'wb') as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(HZ)
        f.writeframes(pcm.tobytes())
    cache.write_text(json.dumps({'clave': clave, 'palabras': palabras, 'env': env}, ensure_ascii=False), encoding='utf-8')
    return pcm, palabras, env


def acortar_pausas(pcm, palabras, dejar=.34):
    """Recorta los silencios largos entre frases para que el video no pierda ritmo."""
    partes, nuevas, desde, quitado = [], [], 0, 0.0
    for j, (a, b, w) in enumerate(palabras):
        nuevas.append((a - quitado, b - quitado, w))
        if j + 1 < len(palabras):
            sobra = palabras[j + 1][0] - b - dejar
            if sobra > .08:
                corte = b + dejar * .6
                partes.append(pcm[int(desde * HZ):int(corte * HZ)])
                desde = corte + sobra
                quitado += sobra
    partes.append(pcm[int(desde * HZ):])
    pcm = sum(partes, array.array('h'))
    return pcm, nuevas, motor.envolvente(pcm)[0]


def cuadros_clip(nombre):
    """Cuadros (a 30 por segundo) de un video de cierre de la carpeta marcas; se extraen una sola vez."""
    f = MARCAS / nombre
    d = MARCAS / '.cuadros' / f'{f.stem}-{int(f.stat().st_mtime)}'
    if not d.is_dir():
        tmp = d.with_name(d.name + '-tmp')
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        motor.run([motor.ffmpeg(), '-y', '-i', str(f), '-vf', f'fps=30,scale={W}:{H}:in_color_matrix=bt709:out_color_matrix=bt601:out_range=full,format=yuvj444p', '-q:v', '1', str(tmp / '%04d.jpg')])
        tmp.rename(d)
    return sorted(d.glob('*.jpg'))


def planificar(g, palabras, dur_voz):
    """Reparte las palabras por escena. Cada escena empieza justo antes de su primera palabra."""
    plan, i = [], 0
    for s in g['escenas']:
        n = len(s['narracion'].split())
        plan.append({'guion': s, 'palabras': [(a + ENTRADA, b + ENTRADA, w) for a, b, w in palabras[i:i + n]]})
        i += n
    for j, e in enumerate(plan):
        e['ini'] = 0 if j == 0 else max(0, e['palabras'][0][0] - .1)
    for j, e in enumerate(plan):
        e['fin'] = plan[j + 1]['ini'] if j + 1 < len(plan) else e['palabras'][-1][1] + COLA
        if e['guion'].get('clip'):  # el clip se ve completo
            e['cuadros'] = cuadros_clip(e['guion']['clip'])
            e['fin'] = max(e['fin'], e['ini'] + len(e['cuadros']) / 30)
        e['dur'] = e['fin'] - e['ini']
        if e['dur'] <= 0:
            raise ValueError(f'La escena {j + 1} quedó sin duración; revisa su narración.')
        e['locales'] = tuple((a - e['ini'], b - e['ini'], w) for a, b, w in e['palabras'])
    return plan


# ---------------------------------------------------------------- efectos de sonido (sintetizados, sin licencias de terceros)

def sonido(nombre):
    def base(d):
        return np.arange(int(d * HZ)) / HZ
    azar = np.random.default_rng(7)
    if nombre == 'pop':
        t = base(.13)
        y = np.sin(2 * np.pi * (420 * t + 260 * t ** 2 / .13)) * np.exp(-t * 34)
    elif nombre == 'ding':
        t = base(1.1)
        y = sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * k) for f, a, k in ((1320, .6, 4.5), (2640, .25, 7), (3960, .12, 10)))
    elif nombre == 'golpe':
        t = base(.6)
        y = np.sin(2 * np.pi * (48 * t + 5 * (1 - np.exp(-t * 22)))) * np.exp(-t * 7) * 1.2
        y += azar.normal(0, .25, len(t)) * np.exp(-t * 60)
    elif nombre == 'tic':
        t = base(.05)
        y = np.sin(2 * np.pi * 2100 * t) * np.exp(-t * 130) * .7
    elif nombre == 'chispa':
        t = base(.7)
        y = np.zeros(len(t))
        for j, f in enumerate((1568, 1976, 2349, 3136)):
            q = int(j * .075 * HZ)
            u = t[:len(t) - q]
            y[q:] += .35 * np.sin(2 * np.pi * f * u) * np.exp(-u * 9)
    elif nombre == 'latido':  # dos golpes sordos de corazón
        t = base(.55)
        y = np.zeros(len(t))
        for q, a in ((0, 1), (int(.2 * HZ), .7)):
            u = t[:len(t) - q]
            y[q:] += a * 1.5 * np.sin(2 * np.pi * (62 * u - 22 * u ** 2)) * np.exp(-u * 17)
    elif nombre == 'tension':  # nota grave que crece y se apaga
        t = base(3.4)
        y = sum(a * np.sin(2 * np.pi * f * t + .6 * np.sin(2 * np.pi * 4.6 * t)) for f, a in ((110, .3), (116.5, .28), (220, .14), (233, .12), (330, .05)))
        y = y * np.sin(np.pi * np.minimum(1, t / 3.4) ** .8) ** 1.5 * .8
    elif nombre == 'baja':
        t = base(.9)
        y = np.sin(2 * np.pi * (330 * t - 130 * t ** 2)) * np.minimum(1, t * 20) * np.clip(1 - t / .9, 0, 1) * .55
    else:  # barrido: ruido filtrado que sube y baja
        t = base(.42)
        esp = np.fft.rfft(azar.normal(0, 1, len(t)))
        fr = np.fft.rfftfreq(len(t), 1 / HZ)
        y = np.fft.irfft(esp * np.exp(-((np.log(fr + 1) - np.log(1400)) / .75) ** 2), len(t))
        y = y / np.abs(y).max() * np.sin(np.pi * t / .42) ** 2 * .6
    n = min(len(y), int(.004 * HZ))
    y[:n] *= np.linspace(0, 1, n)
    return y


def eventos(plan):
    """Lista (segundo, sonido, volumen) del video completo."""
    ev = []
    for j, e in enumerate(plan):
        if j and e['guion'].get('entra', 'zoom') in ('zoom', 'barrido'):
            ev.append((e['ini'] - .16, 'barrido', .5))
        for x in e['guion'].get('efectos', []):
            en = x['en']
            t = Escena(None, 0, e['dur'], e['locales']).dice(en) if isinstance(en, str) else float(en)
            ev.append((e['ini'] + t, x['sonido'], float(x.get('volumen', 1))))
    return ev


def pista(dir_, g, pcm, plan, destino):
    total = plan[-1]['fin']
    n = int(total * HZ)
    voz = np.zeros(n, np.float32)
    v = np.frombuffer(pcm.tobytes(), np.int16).astype(np.float32) / 32768
    q = int(ENTRADA * HZ)
    v = v[:n - q]
    voz[q:q + len(v)] = v
    for t, nombre, vol in eventos(plan):
        y = sonido(nombre) * .3 * vol
        a = max(0, int(t * HZ))
        y = y[:n - a]
        voz[a:a + len(y)] += y
    wav = destino.with_suffix('.wav')
    with wave.open(str(wav), 'wb') as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(HZ)
        f.writeframes((np.clip(voz, -.98, .98) * 32767).astype(np.int16).tobytes())
    musica = g.get('musica', '')
    if musica and not (motor.MEDIA / musica).is_file():
        raise ValueError(f'Falta la música «{musica}» en la carpeta media.')
    motor.mezclar({'music': musica, 'music_volume': float(g.get('volumen_musica', .22))}, wav, total, destino)


# ---------------------------------------------------------------- dibujo

def cargar_escenas(dir_, n):
    f = dir_ / 'escenas.py'
    spec = importlib.util.spec_from_file_location('escenas_' + dir_.name.replace('-', '_'), f)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    faltan = [f'escena_{i}' for i in range(1, n + 1) if not hasattr(mod, f'escena_{i}')]
    if faltan:
        raise ValueError(f'En {f} faltan: ' + ', '.join(faltan))
    return mod


@lru_cache(maxsize=1)
def grafica():
    """Contexto de la tarjeta gráfica (unas 30 veces más rápido) o None si el equipo no lo permite."""
    if os.environ.get('AVITECH_SIN_GPU'):
        return None
    try:
        import glfw
        if not glfw.init():
            return None
        glfw.window_hint(glfw.VISIBLE, glfw.FALSE)
        ventana = glfw.create_window(64, 64, 'AviTech', None, None)
        if not ventana:
            return None
        glfw.make_context_current(ventana)
        return skia.GrDirectContext.MakeGL()
    except Exception:
        return None


class Cuadro:
    """Superficie de dibujo; tras `leer()`, `px` tiene los píxeles RGBA que se entregan a ffmpeg."""

    def __init__(self, ancho=W):
        self.w, self.h = ancho, ancho * 16 // 9
        self.px = np.zeros((self.h, self.w, 4), np.uint8)
        self.info = skia.ImageInfo.Make(self.w, self.h, skia.kRGBA_8888_ColorType, skia.kPremul_AlphaType)
        self.gpu = grafica()
        self.s = skia.Surface.MakeRenderTarget(self.gpu, skia.Budgeted.kNo, self.info, 1) if self.gpu else None
        if self.s is None:
            self.gpu = None
            self.s = skia.Surface.MakeRasterDirect(self.info, self.px)
            print('Sin tarjeta gráfica disponible: el dibujo será mucho más lento.', file=sys.stderr)
        self.c = self.s.getCanvas()
        self.c.scale(self.w / W, self.h / H)

    def leer(self):
        if self.gpu:
            self.s.flushAndSubmit()
            if not self.s.readPixels(self.info, self.px, self.w * 4, 0, 0):
                raise RuntimeError('La tarjeta gráfica dejó de responder. Vuelve a intentarlo.')

    def foto(self):
        return skia.Image.fromarray(self.px.copy(), skia.kRGBA_8888_ColorType)


def grupos_subtitulo(palabras, letras=17):
    """Grupos cortos, de hasta 3 palabras o 17 letras, que no cruzan la puntuación."""
    out, g = [], []
    for x in palabras:
        if g and (len(g) >= 3 or len(' '.join(w for _, _, w in g)) + len(x[2]) > letras):
            out.append(g)
            g = []
        g.append(x)
        if x[2][-1] in '.?!,;:…':
            out.append(g)
            g = []
    if g:
        out.append(g)
    juntos = []  # una palabra final muy corta no se queda sola en pantalla
    for g in out:
        if juntos and len(g) == 1 and len(g[0][2].strip('.,;:…?!')) <= 4 and juntos[-1][-1][2][-1] not in '.?!,;:…':
            juntos[-1] = juntos[-1] + g
        else:
            juntos.append(g)
    return juntos


def subtitulos(c, t, palabras, color, y=1395, letras=17, espera=.7):
    """Subtítulo grande; la palabra que se dice salta y cambia de color."""
    g = next((g for g in reversed(grupos_subtitulo(palabras, letras)) if g[0][0] <= t + .04), None)
    if not g or t > g[-1][1] + espera:
        return
    e = Escena(c, t, 1)
    textos = [w.strip('.,;:…').upper() for _, _, w in g]
    tam = 98
    esp = tam * .34
    total = sum(ancho_texto(w, tam) for w in textos) + esp * (len(textos) - 1)
    if total > 960:
        tam = tam * 960 / total
        esp = tam * .34
        total = 960
    actual = max((j for j, x in enumerate(g) if x[0] <= t + .04), default=0)
    entrada = rebote((t - g[0][0] + .04) / .16)
    with e.grupo(540, y, .82 + .18 * entrada):
        x = -total / 2
        for j, w in enumerate(textos):
            a = ancho_texto(w, tam)
            z = 1 + .06 * (1 - frena((t - g[j][0]) / .22)) if j == actual else 1
            with e.grupo(x + a / 2, 0, z):
                e.texto(w, 0, 0, tam, color if j == actual else '#ffffff', borde='#0b0618', grosor=tam * .2, sombra=True)
            x += a + esp


def dibujar(cua, mod, plan, j, t, g, env, previa=None, con_subtitulos=True):
    """Dibuja el cuadro del segundo `t` (local) de la escena `j`. `previa`: última imagen de la escena anterior."""
    e = plan[j]
    c = cua.c
    tipo = e['guion'].get('entra', 'zoom')
    d = {'zoom': .26, 'barrido': .3, 'fundido': .4}.get(tipo, 0)
    k = int((e['ini'] + t - ENTRADA) * 30)
    voz = env[k] if 0 <= k < len(env) else 0.0
    x = t / d if d else 1
    n = c.save()
    c.clear(skia.ColorBLACK)
    todo = skia.Rect.MakeWH(W, H)
    op = skia.SamplingOptions(skia.FilterMode.kLinear)
    if previa is not None and x < 1:
        if tipo == 'zoom':  # la escena nueva llega desde cerca
            z = 1 + .3 * (1 - frena(x))
            c.translate(540, 800)
            c.scale(z, z)
            c.translate(-540, -800)
        elif tipo == 'barrido':
            c.translate(W * (1 - frena(x)), 0)
    if e.get('cuadros'):
        c.drawImageRect(skia.Image.open(str(e['cuadros'][min(int(t * 30 + .01), len(e['cuadros']) - 1)])), todo, op)
    else:
        getattr(mod, f'escena_{j + 1}')(Escena(c, t, e['dur'], e['locales'], voz))
    c.restoreToCount(n)
    if previa is not None and x < 1:
        if tipo == 'barrido':
            c.drawImageRect(previa, skia.Rect.MakeXYWH(-W * frena(x), 0, W, H), op)
        elif tipo == 'zoom':
            c.drawImageRect(previa, todo, op, skia.Paint(Color=_col((255, 255, 255), (1 - x) ** 2)))
        else:
            c.drawImageRect(previa, todo, op, skia.Paint(Color=_col((255, 255, 255), 1 - suave(x))))
    if con_subtitulos:
        cierre = {'y': 1500, 'letras': 22, 'espera': 9} if e.get('cuadros') else {}  # más abajo, para no tapar el clip
        subtitulos(c, t, e['locales'], g.get('color_subtitulo', '#ffd23f'), **cierre)
    cua.leer()


def hoja(dir_, g, mod, plan, env):
    """Tres momentos de cada escena en una sola imagen, para revisar encuadre, solapes y sincronía."""
    from PIL import Image, ImageDraw
    cua, a = Cuadro(540), 216
    alto = a * 16 // 9
    por_fila = 3
    filas = math.ceil(len(plan) / por_fila)
    im = Image.new('RGB', (por_fila * (3 * a + 14), filas * (alto + 26)), '#222')
    d = ImageDraw.Draw(im)
    for j, e in enumerate(plan):
        x0, y0 = j % por_fila * (3 * a + 14), j // por_fila * (alto + 26)
        for q, f in enumerate((.12, .5, .93)):
            t = e['dur'] * f
            dibujar(cua, mod, plan, j, t, g, env)
            im.paste(Image.fromarray(cua.px[:, :, :3]).resize((a, alto)), (x0 + q * a, y0 + 24))
        d.text((x0 + 6, y0 + 3), f'Escena {j + 1} · {e["dur"]:.1f} s', fill='white', font=motor.fuente(15, True))
    f = dir_ / 'salida' / 'hoja.png'
    im.save(f)
    return f


def exportar(dir_, g, mod, plan, pcm, env, ancho=W, fps=30, solo=None):
    salida = dir_ / 'salida' / ('video.mp4' if solo is None else f'escena-{solo + 1}.mp4')
    cua = Cuadro(ancho)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        pista(dir_, g, pcm, plan, tmp / 'audio.m4a')
        ini, fin = (0, plan[-1]['fin']) if solo is None else (plan[solo]['ini'], plan[solo]['fin'])
        total = round((fin - ini) * fps)
        log = open(tmp / 'ffmpeg.log', 'wb')
        proc = subprocess.Popen([motor.ffmpeg(), '-y', '-f', 'rawvideo', '-pix_fmt', 'rgba', '-s', f'{cua.w}x{cua.h}', '-r', str(fps), '-i', '-',
                                 '-ss', f'{ini:.3f}', '-i', str(tmp / 'audio.m4a'), '-map', '0:v', '-map', '1:a', '-t', f'{total / fps:.3f}',
                                 '-vf', 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
                                 '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '19', '-threads', '4',
                                 '-c:a', 'aac', '-b:a', '160k', '-movflags', '+faststart', str(tmp / 'v.mp4')],
                                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=log)
        previa, actual = None, None
        try:
            for q in range(total):
                T = ini + q / fps
                j = max(i for i, e in enumerate(plan) if e['ini'] <= T + 1e-6)
                if actual is not None and j != actual:  # última imagen sin subtítulos, para la transición
                    dibujar(cua, mod, plan, actual, plan[actual]['dur'], g, env, con_subtitulos=False)
                    previa = cua.foto()
                actual = j
                dibujar(cua, mod, plan, j, T - plan[j]['ini'], g, env, previa)
                proc.stdin.write(cua.px.tobytes())
                if q % 15 == 0:
                    print(f'\rDibujando {100 * q // total}%', end='', flush=True)
            proc.stdin.close()
            fallo = proc.wait() != 0
        except OSError:
            fallo = True
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            log.close()
        if fallo:
            raise RuntimeError((tmp / 'ffmpeg.log').read_text(errors='replace')[-1500:])
        shutil.move(str(tmp / 'v.mp4'), str(salida))
    print('\r' + ' ' * 20, end='\r')
    return salida


def portada(dir_, mod, plan):
    if not hasattr(mod, 'portada'):
        return None
    cua = Cuadro()
    mod.portada(Escena(cua.c, 1.0, 2.0))
    cua.leer()
    f = dir_ / 'salida' / 'portada.jpg'
    from PIL import Image
    Image.fromarray(cua.px[:, :, :3]).save(f, quality=93)
    return f


def srt(plan, f):
    marca = lambda s: (lambda ms: f'{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}')(round(s * 1000))
    grupos = [gr for e in plan for gr in motor.agrupar(tuple(e['palabras']))]
    lineas = []
    for n, gr in enumerate(grupos):
        fin = gr[-1][1] + .2
        if n + 1 < len(grupos):
            fin = min(fin, grupos[n + 1][0][0])
        lineas.append(f'{n + 1}\n{marca(gr[0][0])} --> {marca(fin)}\n' + ' '.join(w for _, _, w in gr) + '\n')
    f.write_text('\n'.join(lineas), encoding='utf-8')


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(description='Monta un video dibujado a medida.')
    ap.add_argument('tema')
    m = ap.add_mutually_exclusive_group(required=True)
    m.add_argument('--voz', action='store_true')
    m.add_argument('--hoja', action='store_true')
    m.add_argument('--escena', type=int)
    m.add_argument('--final', action='store_true')
    ap.add_argument('--ancho', type=int, choices=(540, 720, 1080), default=W, help='solo con --final')
    ap.add_argument('--fps', type=int, choices=(24, 30), default=30, help='solo con --final')
    a = ap.parse_args()
    dir_, g = leer(a.tema)
    (dir_ / 'salida').mkdir(exist_ok=True)
    pcm, palabras, env = obtener_voz(dir_, g)
    plan = planificar(g, palabras, len(pcm) / HZ)
    eventos(plan)  # avisa pronto si un efecto apunta a una palabra que no existe
    if a.voz:
        for j, e in enumerate(plan, 1):
            print(f"\nEscena {j} · {e['ini']:.1f}-{e['fin']:.1f} s ({e['dur']:.1f} s)")
            print('  ' + '  '.join(f'{w}@{x:.2f}' for x, _, w in e['locales']))
        print(f"\nTotal: {plan[-1]['fin']:.1f} s")
        return
    mod = cargar_escenas(dir_, sum(not e.get('cuadros') for e in plan))
    if a.hoja:
        print(hoja(dir_, g, mod, plan, env))
    elif a.escena:
        if not 1 <= a.escena <= len(plan):
            raise ValueError('Esa escena no existe.')
        print(exportar(dir_, g, mod, plan, pcm, env, 540, 24, a.escena - 1))
    else:
        print(exportar(dir_, g, mod, plan, pcm, env, a.ancho, a.fps))
        srt(plan, dir_ / 'salida' / 'video.srt')
        print(portada(dir_, mod, plan) or 'Sin portada: falta la función portada(e) en escenas.py')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, RuntimeError, FileNotFoundError) as e:
        sys.exit(f'Error: {e}')
