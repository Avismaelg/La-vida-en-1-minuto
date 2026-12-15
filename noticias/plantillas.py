"""Escenas informativas dirigidas por datos, dibujadas con lienzo.py. Cada tipo de visual es una función (e, v, x).

e: Escena de lienzo · v: visual del storyboard · x: contexto del video {marca, presentador, elenco, categoria, fuentes}.
La zona útil va de y=270 a y=1190: arriba está la marca, abajo la fuente y luego los subtítulos.
"""
import json, math, random, re
from functools import lru_cache
from pathlib import Path
import skia
from lienzo import H, W, _col, ancho_texto, arco, cae, camino, claro, curva, entre, frena, limita, mezcla, oscuro, rebote, suave
from .geografia import HAITI, RD, provincia_xy

NOCHE, AZUL, CIELO, ROJO, BLANCO, NIEBLA, TINTA = '#050f26', '#12408f', '#5fb0ff', '#e2202f', '#ffffff', '#a9c1e8', '#0a1a3a'
MARCA = {'nombre': 'Pulso RD', 'lema': 'La noticia, clara.', 'oscuro': NOCHE, 'principal': AZUL, 'acento': ROJO, 'marca_agua': True}


# ---------------------------------------------------------------- texto

def partir(t, tam, ancho):
    lineas, act = [], ''
    for w in t.split():
        if act and ancho_texto(act + ' ' + w, tam) > ancho:
            lineas.append(act)
            act = w
        else:
            act = (act + ' ' + w).strip()
    return lineas + [act] if act else lineas


def ajustar(t, tam, ancho, lineas):
    """(tamaño, líneas): reduce la letra hasta que el texto quepa."""
    while tam > 26:
        r = partir(t, tam, ancho)
        if len(r) <= lineas and all(ancho_texto(w, tam) <= ancho for w in r):
            return tam, r
        tam *= .94
    return tam, partir(t, tam, ancho)


def titular(e, t, x, y, ancho, tam, lineas=3, color=BLANCO, ancla='m', t0=0.0, paso=.07, sombra=True, resalta=None):
    """Texto por palabras que entran una tras otra desde abajo. (x, y): centro del bloque, o borde izquierdo si ancla='l'."""
    tam, ls = ajustar(t, tam, ancho, lineas)
    alto = tam * 1.12
    y -= alto * (len(ls) - 1) / 2
    n = 0
    for l in ls:
        xi = x - (ancho_texto(l, tam) / 2 if ancla == 'm' else 0)
        for w in l.split():
            k = e.desde(t0 + n * paso, .34)
            a = ancho_texto(w, tam)
            if k > 0:
                with e.grupo(xi + a / 2, y + 46 * (1 - frena(k)), .86 + .14 * rebote(k), alfa=limita(k * 2)):
                    e.texto(w, 0, 0, tam, resalta if resalta and re.search(r'\d', w) else color, sombra=sombra)
            xi += a + ancho_texto(' ', tam)
            n += 1
        y += alto
    return len(ls) * alto


# ---------------------------------------------------------------- iconos (caja de 100 x 100, centrados)

def icono(e, nombre, x, y, r=60, color=BLANCO, fondo=None):
    if fondo:
        e.circulo(x, y, r * 1.5, fondo, sombra=True)
    with e.grupo(x, y, r / 50):
        g = lambda pts, a=8, **k: e.trazo(pts, color, a, **k)
        rec = lambda a, b, c, d, rr=4, col=color, **k: e.rect(a, b, c, d, col, rr, luz=False, **k)
        hueco = fondo or NOCHE
        if nombre == 'dinero':
            e.circulo(0, 0, 44, color, luz=False)
            e.texto('$', 0, 0, 66, hueco)
        elif nombre == 'energia':
            e.poli([(12, -50), (-30, 8), (-4, 8), (-12, 50), (30, -10), (4, -10)], color, luz=False)
        elif nombre == 'salud':
            rec(-14, -44, 28, 88, 6)
            rec(-44, -14, 88, 28, 6)
        elif nombre == 'educacion':
            e.poli([(0, -34), (52, -10), (0, 14), (-52, -10)], color, luz=False)
            e.mancha([(-28, 8), (0, 20), (28, 8), (26, 32), (0, 42), (-26, 32)], color, luz=False)
            g([(46, -8), (46, 26)], 6)
        elif nombre == 'justicia':
            g([(0, -44), (0, 40)])
            g([(-26, 42), (26, 42)])
            g([(-40, -28), (40, -28)], 6)
            for s in (-1, 1):
                g([(s * 40, -28), (s * 56, 4), (s * 24, 4), (s * 40, -28)], 4)
                e.forma(arco(s * 40, 4, 17, 15, 0, 180), color, luz=False)
        elif nombre == 'gobierno':
            e.poli([(-48, -14), (0, -46), (48, -14)], color, luz=False)
            for j in range(4):
                rec(-40 + j * 23, -8, 12, 38, 2)
            rec(-50, 34, 100, 11, 3)
        elif nombre in ('lluvia', 'huracan'):
            if nombre == 'lluvia':
                for cx, cy, cr in ((-22, -8, 22), (6, -20, 28), (30, -4, 19)):
                    e.circulo(cx, cy, cr, color, luz=False)
                rec(-38, -8, 80, 24, 12)
                for j in range(3):
                    q = (e.t * 1.6 + j * .33) % 1
                    g([(-22 + j * 24, 24 + 10 * q), (-28 + j * 24, 38 + 10 * q)], 6, alfa=1 - q * .6)
            else:
                with e.grupo(giro=-e.t * 90):
                    e.circulo(0, 0, 13, color, luz=False)
                    for s in (0, 180):
                        with e.grupo(giro=s):
                            g(curva([(20, 0), (22, -26), (-4, -42), (-36, -36)]), 11)
        elif nombre == 'tecnologia':
            rec(-30, -30, 60, 60, 8)
            rec(-15, -15, 30, 30, 4, hueco)
            for j in (-18, 0, 18):
                for a, b in (((j, -46), (j, -34)), ((j, 34), (j, 46)), ((-46, j), (-34, j)), ((34, j), (46, j))):
                    g([a, b], 6)
        elif nombre == 'deporte':
            e.circulo(0, 0, 44, color, luz=False)
            for s in (-1, 1):
                e.trazo(arco(s * 52, 0, 34, 40, 90 if s > 0 else -90, 180), ROJO, 5)
        elif nombre in ('turismo', 'ambiente'):
            if nombre == 'turismo':
                g(curva([(-4, 46), (2, 6), (-6, -22)]), 9)
                for a in (-150, -110, -60, -20):
                    q = math.radians(a)
                    g(curva([(-6, -22), (-6 + 26 * math.cos(q), -32 + 20 * math.sin(q)), (-6 + 46 * math.cos(q), -14 + 26 * math.sin(q))]), 9)
            else:
                e.mancha([(-34, 34), (-38, -10), (0, -40), (44, -44), (36, 2), (4, 32)], color, luz=False)
                e.trazo(curva([(-44, 46), (-14, 12), (24, -24)]), hueco, 6)
        elif nombre == 'empleo':
            rec(-46, -22, 92, 62, 10)
            g([(-18, -24), (-18, -40), (18, -40), (18, -24)], 8)
            e.trazo([(-46, 6), (46, 6)], hueco, 6)
        elif nombre == 'policia':
            e.mancha([(0, -48), (40, -34), (38, 8), (0, 48), (-38, 8), (-40, -34)], color, luz=False)
            e.poli([(r_ * math.sin(j * math.pi / 5), -2 - r_ * math.cos(j * math.pi / 5)) for j in range(10) for r_ in [22 if j % 2 == 0 else 9]], hueco, luz=False)
        elif nombre == 'obra':
            e.forma(arco(0, 14, 42, 46, 180, 180), color, luz=False)
            rec(-54, 14, 108, 14, 7)
            e.trazo([(0, -28), (0, 4)], hueco, 7)
        elif nombre == 'transporte':
            rec(-38, -44, 76, 72, 14)
            rec(-28, -32, 56, 30, 6, hueco)
            for s in (-1, 1):
                e.circulo(s * 20, 14, 7, hueco, luz=False)
                g([(s * 22, 32), (s * 34, 48)], 7)
        elif nombre == 'alerta':
            e.mancha([(0, -50), (52, 40), (-52, 40)], color, luz=False)
            e.trazo([(0, -16), (0, 12)], hueco, 10)
            e.circulo(0, 27, 6, hueco, luz=False)
        elif nombre == 'documento':
            rec(-32, -46, 64, 92, 8)
            for j in range(4):
                e.trazo([(-18, -24 + j * 17), (18 if j < 3 else 2, -24 + j * 17)], hueco, 6)
        elif nombre == 'grafica':
            for j, h in enumerate((30, 50, 78)):
                rec(-40 + j * 30, 42 - h, 22, h, 4)
        elif nombre == 'mundo':
            e.trazo(arco(0, 0, 42, 42, 0, 359.9), color, 7)
            e.trazo(arco(0, 0, 18, 42, 0, 359.9), color, 5)
            for j in (-18, 18):
                g([(-37, j), (37, j)], 5)
        elif nombre == 'musica':
            for s in (-1, 1):
                e.elipse(s * 24 - 6, 32, 15, 11, color, luz=False)
                g([(s * 24 + 6, 30), (s * 24 + 6, -34)], 7)
            g([(-18, -36), (30, -36)], 11)
        else:  # casa
            e.poli([(-50, 0), (0, -44), (50, 0)], color, luz=False)
            rec(-34, -4, 68, 48, 4)
            rec(-10, 14, 20, 30, 2, hueco)


DE_CATEGORIA = {'Política': 'gobierno', 'Economía': 'grafica', 'Finanzas': 'dinero', 'Seguridad ciudadana': 'policia', 'Infraestructura': 'obra', 'Educación': 'educacion', 'Salud': 'salud', 'Tecnología': 'tecnologia', 'Energía': 'energia', 'Medioambiente': 'ambiente',
                'Empleo': 'empleo', 'Inversiones': 'dinero', 'Turismo': 'turismo', 'Deportes': 'deporte', 'Entretenimiento': 'musica', 'Noticias internacionales': 'mundo'}


def _icono(v, x):
    return v.get('icono') or DE_CATEGORIA.get(x['categoria'], 'documento')


# ---------------------------------------------------------------- marca

def pulso(e, x, y, ancho, avance=1.0, color=ROJO, grosor=9):
    """Línea de pulso, el símbolo de la marca. Sube poco para no tapar el nombre."""
    u, v = ancho / 10, ancho / 22
    e.trazo([(x, y), (x + 3.4 * u, y), (x + 3.9 * u, y - .5 * v), (x + 4.5 * u, y + 1.1 * v), (x + 5.2 * u, y - v), (x + 5.8 * u, y + .7 * v), (x + 6.2 * u, y), (x + ancho, y)], color, grosor, avance)


def logo(e, x, y, escala=1.0, m=MARCA, avance=1.0):
    """Nombre de la marca con el pulso debajo; (x, y) es el centro."""
    t = m['nombre'].upper()
    a = ancho_texto(t, 64)
    with e.grupo(x, y, escala, alfa=limita(avance * 2)):
        e.texto(t, 0, -10, 64)
        pulso(e, -a / 2, 50, a, limita(avance * 1.6 - .4), m['acento'], 7)


def cabecera(e, x, plano_=False):
    """Marca, categoría y fuente: siempre en el mismo sitio."""
    m = x['marca']
    k = frena(e.desde(0, .4)) if x.get('primera') else 1
    if m.get('marca_agua', True):
        with e.grupo(0, -90 * (1 - k)):
            logo(e, 196, 206, .62, m)
    cat = x['categoria'].upper()
    tam = min(27, 27 * 400 / max(1, ancho_texto(cat, 27)))
    a = ancho_texto(cat, tam) + 44
    with e.grupo(1080 - 46 - a / 2, 204 - 90 * (1 - k)):
        e.rect(-a / 2, -25, a, 50, m['acento'], 25, luz=.4)
        e.texto(cat, 0, 0, tam)
    if x.get('fuentes') and not plano_:
        t = 'Fuente: ' + x['fuentes']
        tam = min(27, 27 * 900 / max(1, ancho_texto(t, 27, False)))
        a = ancho_texto(t, tam, False) + 44
        e.rect(540 - a / 2, 1204, a, 46, NOCHE, 23, luz=False, alfa=.62)
        e.texto(t, 540, 1227, tam, '#dbe8ff', negra=False)


# ---------------------------------------------------------------- fondos

def fondo_datos(e, m, foco=(540, 620)):
    """Profundidad con haces de luz, rejilla que respira y partículas."""
    e.fondo(mezcla(m['principal'], m['oscuro'], .45), m['oscuro'], foco, m['principal'], .75, 1000)
    for j in range(3):
        e.rayo(180 + j * 380 + 90 * math.sin(e.t * .35 + j * 2), -160, CIELO, .10, 1700, .2, 16 - j * 14)
    for j in range(9):
        y = 1270 + 22 * j ** 1.75
        e.trazo([(-40, y), (1120, y)], CIELO, 2, alfa=.05 + .016 * j)
    for j in range(-9, 10):
        e.trazo([(540 + j * 64, 1270), (540 + j * 330, 1980)], CIELO, 2, alfa=.09)
    e.polvo('#bcd8ff', 34, 8, 16, .4, 4)


@lru_cache(maxsize=8)
def _torres(semilla, n, bajo, alto):
    r = random.Random(semilla)
    x, t = -260, []
    for _ in range(n):
        w = r.randint(90, 190)
        t.append((x, w, r.randint(bajo, alto), r.randint(0, 2), [r.random() for _ in range(60)]))
        x += w + r.randint(-6, 26)
    return tuple(t)


def ciudad(e, base=1180, noche=True, mov=1.0):
    """Horizonte urbano en tres planos que se desplazan a distinta velocidad."""
    cielo = ('#16336f', '#4a5fa8') if noche else ('#4aa8f0', '#d9f1ff')
    e.fondo(*cielo, (800, 420), '#ffd9a0' if noche else '#fff6d0', .3 if noche else .6, 760)
    if noche:
        e.estrellas(50, 5, 760)
        e.luna(850, 430, 62)
    else:
        e.circulo(850, 400, 80, '#ffe58a', luz=False)
        for j in range(4):
            nube(e, (j * 380 + e.t * 14) % 1500 - 200, 380 + 90 * (j % 3), .7 + .2 * (j % 2))
    planos = ((31, 14, 300, 620, .25, '#2c4a92' if noche else '#9cc3e8'), (32, 13, 220, 470, .55, '#1b3272' if noche else '#6f9fd0'), (33, 12, 130, 320, 1.0, '#0f2050' if noche else '#4679b4'))
    for sem, n, a, b, prof, col in planos:
        dx = -26 * mov * prof * e.t
        for x, w, h, techo, luces in _torres(sem, n, a, b):
            X = x + dx
            e.rect(X, base - h, w, h + 40, col, 4, luz=.25)
            if techo == 1:
                e.trazo([(X + w / 2, base - h), (X + w / 2, base - h - 60)], col, 7)
                if noche and prof > .5:
                    e.circulo(X + w / 2, base - h - 62, 6, ROJO, luz=False, alfa=.5 + .5 * math.sin(e.t * 4 + x))
            elif techo == 2:
                e.rect(X + w * .2, base - h - 26, w * .6, 30, col, 4, luz=False)
            if prof > .5:
                i = 0
                for fy in range(int(base - h + 24), base - 30, 44):
                    for fx in range(int(w // 34)):
                        if luces[i % 60] > (.45 if noche else .25):
                            e.rect(X + 16 + fx * 32, fy, 15, 22, '#ffdf8f' if noche else '#dff1ff', 2, luz=False, alfa=.85 if luces[(i * 7) % 60] > .3 else .4)
                        i += 1


def nube(e, x, y, s=1.0, alfa=.9):
    with e.grupo(x, y, s, alfa=alfa):
        for cx, cy, r in ((-70, 6, 40), (-20, -18, 56), (46, -4, 46), (92, 14, 30)):
            e.circulo(cx, cy, r, '#ffffff', luz=False)
        e.rect(-100, 4, 216, 42, '#ffffff', 21, luz=False)


def palmera(e, x, y, s=1.0):
    with e.grupo(x, y, s, 1.6 * math.sin(e.t * 1.2 + x)):
        e.trazo(curva([(0, 0), (14, -150), (44, -300)]), '#8a5f38', 24)
        for g in (-115, -70, -25, 20, 65, 110):
            with e.grupo(44, -300, giro=g + 3 * math.sin(e.t * 1.9 + g)):
                e.mancha([(0, 0), (-24, -80), (0, -170), (24, -80)], '#2c9a58', luz=.5)


def carro(e, x, y, color, s=1.0, sentido=1):
    with e.grupo(x, y, s, sx=1):
        e.elipse(0, 6, 118, 12, '#020812', alfa=.35, luz=False)
        k = sentido
        e.mancha([(-62 * k, -44), (-36 * k, -92), (38 * k, -92), (70 * k, -46)], oscuro(color, .1), luz=.4)
        e.mancha([(-48 * k, -48), (-30 * k, -82), (-2 * k, -82), (-2 * k, -48)], '#cfe8ff', luz=False)
        e.mancha([(6 * k, -48), (6 * k, -82), (32 * k, -82), (54 * k, -48)], '#cfe8ff', luz=False)
        e.rect(-108, -54, 216, 42, color, 18, luz=.6)
        for q in (-62, 62):
            e.circulo(q, -10, 22, '#161a24', luz=False)
            e.circulo(q, -10, 9, '#c8d0de', luz=False)
        e.circulo(102 * k, -36, 7, '#fff3c0', luz=False)


# ---------------------------------------------------------------- personajes

def _quien(p):
    return {k: p[k] for k in ('piel', 'pelo', 'ropa', 'pantalon')}


def busto(e, x, y, escala, p, animo='feliz', gesto=0.0, habla=None, mira=0.0):
    """Presentador de medio cuerpo; (x, y) es el borde de la mesa. gesto: 0 manos juntas .. 1 explica con la mano derecha."""
    habla = e.voz if habla is None else habla
    piel, ropa, pelo = p['piel'], p['ropa'], p['pelo']
    resp = 4 * math.sin(e.t * 2.1)
    g = suave(gesto)
    with e.grupo(x, y, escala):
        cabeza = (3 * math.sin(e.t * 1.3), -452 + resp + 5 * habla)
        giro = 2.2 * math.sin(e.t * 1.1) + 1.6 * habla
        largo = p.get('peinado') == 'melena'
        if largo:
            with e.grupo(*cabeza, giro=giro):
                e.mancha([(-116, -30), (-98, -120), (0, -158), (98, -120), (116, -30), (132, 120), (104, 178), (-104, 178), (-132, 120)], pelo, sombra=True)
        e.trazo([(0, -300 + resp), (cabeza[0], -380 + resp)], oscuro(piel, .2), 62)
        e.mancha([(-176, 30), (-186, -150 + resp), (-160, -262 + resp), (-84, -306 + resp), (84, -306 + resp), (160, -262 + resp), (186, -150 + resp), (176, 30)], ropa, sombra=True)
        e.poli([(-52, -312 + resp), (0, -150), (52, -312 + resp)], '#f4f7ff', luz=False)  # camisa
        if p.get('corbata'):
            e.poli([(-15, -294 + resp), (15, -294 + resp), (9, -266 + resp), (20, -176), (0, -152), (-20, -176), (-9, -266 + resp)], p['corbata'], luz=.5)
        else:
            e.poli([(-40, -316 + resp), (0, -226), (40, -316 + resp)], piel, luz=False)
            e.trazo(curva([(-34, -300 + resp), (0, -250 + resp), (34, -300 + resp)]), '#ffd76a', 5)
        for s in (-1, 1):  # solapas
            e.poli([(s * 50, -316 + resp), (s * 104, -286 + resp), (s * 78, -220), (s * 4, -138), (s * 22, -216)], claro(ropa, .1), luz=.5)
        e.circulo(-96, -196 + resp, 11, ROJO, luz=.5)  # insignia
        for s in (-1, 1):
            q = g if s > 0 else 0
            v = 10 * math.sin(e.t * 3.1) * q
            hombro, codo = (s * 152, -226 + resp), (entre(s * 214, s * 232, q), entre(-76, -40, q))
            mano = (entre(s * 48, s * 206, q), entre(-22, -158, q) + v)
            e.trazo(curva([hombro, codo, mano]), oscuro(ropa, .13), 62)
            e.trazo([(entre(mano[0], codo[0], .1), entre(mano[1], codo[1], .1)), mano], '#f4f7ff', 46)
            e.circulo(*mano, 31, piel)
            if q > .4:
                for d in (-34, -10, 14):
                    a = math.radians(d - 78)
                    e.trazo([mano, (mano[0] + 44 * math.cos(a), mano[1] + 44 * math.sin(a))], piel, 15)
        with e.grupo(*cabeza, giro=giro):
            e.cara(0, 0, 1.0, 'neutro' if animo == 'serio' else animo, piel, pelo, habla, mira, 'rastas' if p.get('peinado') == 'rastas' else 'rizos')
            if largo:
                e.mancha([(-104, 20), (-112, -60), (-62, -128), (20, -132), (0, -96), (-70, -62), (-92, 0)], claro(pelo, .06), luz=.5)
                e.mancha([(104, 20), (112, -60), (62, -128), (0, -134), (10, -100), (74, -62), (94, 0)], claro(pelo, .03), luz=.5)
            if p.get('lentes'):
                for s in (-1, 1):
                    e.trazo(arco(s * 40 + mira * 9, 4, 31, 29, 0, 359.9), '#1b2030', 6)
                e.trazo([(-10, 0), (10, 0)], '#1b2030', 6)


def gente(e, x, y, p, animo='serio', escala=.62, camina=0.0, pose='normal', mira=0.0):
    if p.get('peinado') == 'melena':
        with e.grupo(x, y - 520 * escala, escala):
            e.mancha([(-114, -30), (-96, -118), (0, -150), (96, -118), (114, -30), (126, 100), (96, 150), (-96, 150), (-126, 100)], p['pelo'])
    e.persona(x, y, escala, pose, 'neutro' if animo == 'serio' else animo, camina=camina, mira=mira, peinado='rastas' if p.get('peinado') == 'rastas' else 'rizos', **_quien(p))


# ---------------------------------------------------------------- estudio

def estudio(e, x):
    m = x['marca']
    e.fondo(mezcla(m['principal'], '#000010', .35), m['oscuro'], (540, 560), m['principal'], .8, 900)
    for j in (0, 1, 3, 4):  # columnas de luz; la central cruzaría el logo
        X = -60 + j * 300 - 9 * e.t
        e.rect(X, 250, 70, 1000, m['principal'], 10, luz=.8, alfa=.55)
        e.rect(X + 28, 270, 14, 960, CIELO if j % 2 else m['acento'], 7, luz=False, alfa=.5 + .2 * math.sin(e.t * 1.5 + j))
    e.rect(-40, 1120, 1200, 900, '#081734', luz=False)
    for j in range(4):
        e.trazo(arco(540, 1330, 330 + j * 190, 60 + j * 46, 0, 359.9), CIELO, 4, alfa=.22 - j * .04)
    for s in (-1, 1):
        e.rayo(540 + s * 470, 120, '#cfe4ff', .16, 1500, .18, s * 17)


def mesa(e, m, y=1060):
    e.mancha([(-80, y), (260, y - 26), (820, y - 26), (1160, y), (1160, y + 46), (820, y + 30), (260, y + 30), (-80, y + 46)], '#dfeaff', luz=.6, sombra=True)
    e.poli([(-80, y + 40), (260, y + 26), (820, y + 26), (1160, y + 40), (1160, 1990), (-80, 1990)], '#0b2250', luz=.2)
    e.trazo(curva([(-60, y + 74), (260, y + 58), (820, y + 58), (1140, y + 74)]), m['acento'], 9)
    logo(e, 540, max(1640, y + 170), 1.1, m)  # debajo de los subtítulos


def v_presentador(e, v, x):
    m = x['marca']
    with e.camara(1.02 + .07 * suave(e.p), 540, 800):
        estudio(e, x)
        k = rebote(e.desde(.12, .5))
        with e.grupo(738, 560, max(.01, k), 2.5 * (1 - k)):  # pantalla
            e.rect(-282, -250, 564, 500, '#03102b', 34, sombra=True, borde=CIELO, grosor=6, luz=False)
            with e.recorte(skia.Path().addRoundRect(skia.Rect.MakeXYWH(-276, -244, 552, 488), 30, 30)):
                e.brillo(0, -90, 330, m['principal'], .9)
                with e.grupo(0, -84, 1 + .03 * math.sin(e.t * 2.2)):
                    icono(e, _icono(v, x), 0, 0, 84, BLANCO, m['acento'])
                q = (e.t * .4) % 1.6
                e.rect(-420 + 900 * q, -260, 60, 540, BLANCO, 0, luz=False, alfa=.06)
            titular(e, v['titulo'], 0, 136, 490, 62, 3, t0=.35)
        g = math.sin(e.t * 1.25 - .6)
        busto(e, 290, 1070, 1.1, x['presentador'], v.get('animo', 'feliz') if v.get('animo') != 'triste' else 'serio', limita(g * 2.2), mira=.55 if g > 0 else 0)
        mesa(e, m)
    e.vineta(.4)
    cabecera(e, x)


# ---------------------------------------------------------------- escenas

def v_titular(e, v, x):
    m = x['marca']
    with e.camara(1.14 - .1 * frena(e.p * 1.4), 540, 800, temblor=5 * (1 - e.desde(0, .35))):
        ciudad(e, 1240)
        e.rect(-100, 1230, 1300, 900, '#0a1738', luz=False)
        for j, c in enumerate(('#e2202f', '#f2b632', '#dfe8f7')):
            s = 1 if j % 2 else -1
            carro(e, (s * (e.t * 260 + j * 520)) % 1500 - 200, 1300 + 44 * j, c, .9 + .15 * j, s)
    e.c.drawPaint(skia.Paint(Shader=skia.GradientShader.MakeLinear([(0, 200), (0, 1250)], [_col(NOCHE, .25), _col(NOCHE, .8)])))
    with e.grupo(540, 470, max(.01, rebote(e.desde(.1, .45)))):
        e.brillo(0, 0, 300, m['acento'], .5)
        for j in range(2):
            u = (e.t * .7 + j * .5) % 1
            e.trazo(arco(0, 0, 110 + 130 * u, 110 + 130 * u, 0, 359.9), BLANCO, 5, alfa=.5 * (1 - u))
        icono(e, _icono(v, x), 0, 0, 80, BLANCO, m['acento'])
    k = frena(e.desde(.2, .4))
    e.rect(60, 680, 16, 440 * k, m['acento'], 8, luz=False)
    titular(e, v['titulo'], 106, 900, 890, 128, 4, ancla='l', t0=.25, resalta='#ffd76a')
    e.destello(0, BLANCO, .3, .7)
    cabecera(e, x, plano_=True)


def cifra(valor):
    """(antes, número, después, decimales, usa coma) para animar el valor sin cambiar cómo está escrito."""
    g = re.search(r'\d[\d,]*(?:\.\d+)?', valor)
    n = g.group()
    if n.endswith(','):
        n = n[:-1]
    return valor[:g.start()], float(n.replace(',', '')), valor[g.start() + len(n):], len(n.split('.')[1]) if '.' in n else 0, ',' in n


def corre(valor, k):
    """El valor a medio camino; con k=1 es exactamente el texto original."""
    if k >= 1 or re.fullmatch(r'\D*(19|20)\d\d\D*', valor) and not re.search(r'[$%]', valor):
        return valor  # un año no se cuenta desde cero
    a, n, d, dec, coma = cifra(valor)
    return a + (f'{n * k:,.{dec}f}' if coma else f'{n * k:.{dec}f}') + d


def v_dato(e, v, x):
    m = x['marca']
    with e.camara(1 + .06 * suave(e.p), 540, 740, .8 * math.sin(e.t * .8)):
        fondo_datos(e, m)
        k = frena(e.desde(.25, min(1.3, e.dur * .45)))
        _, n, resto, _, _ = cifra(v['valor'])
        porcentaje = '%' in resto and 0 <= n <= 100
        with e.grupo(540, 500, max(.01, rebote(e.desde(.05, .45)))):
            e.brillo(0, 0, 360, m['principal'], .9)
            if porcentaje:  # el aro representa el porcentaje real
                e.trazo(arco(0, 0, 178, 178, 0, 359.9), '#27447f', 30)
                e.trazo(arco(0, 0, 178, 178, -90, max(.1, 359.9 * n / 100 * k)), m['acento'], 30)
            else:
                for j in range(3):
                    with e.grupo(giro=e.t * (14 + 9 * j) * (-1) ** j):
                        e.trazo(arco(0, 0, 150 + j * 26, 150 + j * 26, 0, 110 + 40 * j), CIELO if j % 2 else m['acento'], 7, alfa=.75)
            icono(e, _icono(v, x), 0, 0, 88)
        tam, _ = ajustar(v['valor'].replace(' ', ' '), 220, 960, 1)
        with e.grupo(540, 805, 1 + .05 * math.sin(math.pi * e.desde(.25 + min(1.3, e.dur * .45), .3))):
            e.brillo(0, 0, 420, m['principal'], .5)
            e.texto(corre(v['valor'], k), 0, 0, tam, sombra=True, alfa=limita(k * 4))
        a = frena(e.desde(.5, .4))
        e.rect(540 - 190 * a, 924, 380 * a, 10, m['acento'], 5, luz=False)
        titular(e, v['etiqueta'], 540, 1030, 900, 60, 2, '#dce9ff', t0=.6)
    e.estallido(540, 805, .25 + min(1.3, e.dur * .45), '#ffd76a', 16, 520)
    e.vineta(.4)
    cabecera(e, x)


def v_comparacion(e, v, x):
    m = x['marca']
    fondo_datos(e, m)
    a, b = cifra(v['valor'])[1], cifra(v['valor2'])[1]
    tope = max(a, b) or 1
    with e.camara(1 + .05 * suave(e.p), 540, 800):
        if v.get('titulo'):
            titular(e, v['titulo'], 540, 350, 920, 74, 2, t0=.1)
        e.trazo([(110, 1060), (970, 1060)], NIEBLA, 6, frena(e.desde(0, .4)))
        for j, (n, val, et, col) in enumerate(((a, v['valor'], v['etiqueta'], CIELO), (b, v['valor2'], v['etiqueta2'], m['acento']))):
            X, k = 320 + j * 440, frena(e.desde(.35 + j * .55, .9))
            h = max(8, 480 * n / tope) * k  # desde cero: la altura es proporcional a la cifra
            if k > 0:
                e.poli([(X + 120, 1060 - h), (X + 164, 1060 - h - 32), (X + 164, 1028), (X + 120, 1060)], oscuro(col, .45), luz=False)
                e.poli([(X - 120, 1060 - h), (X - 76, 1060 - h - 32), (X + 164, 1060 - h - 32), (X + 120, 1060 - h)], claro(col, .3), luz=False)
                e.rect(X - 120, 1060 - h, 240, h, col, 0, luz=.5)
                tam, _ = ajustar(val.replace(' ', ' '), 84, 400, 1)
                e.texto(corre(val, k), X + 16, 1060 - h - 92, tam, sombra=True)
            titular(e, et, X, 1124, 400, 42, 2, '#dce9ff', t0=.45 + j * .55)
    e.vineta(.4)
    cabecera(e, x)


def v_linea_tiempo(e, v, x):
    m, ps = x['marca'], v['puntos']
    with e.camara(1.03, 540, 780 + 24 * e.p):
        fondo_datos(e, m, (200, 700))
        titular(e, v['titulo'], 540, 350, 920, 80, 2, t0=.05)
        alto = min(220, 660 / len(ps))
        y0 = 810 - alto * (len(ps) - 1) / 2
        paso = min(1.3, e.dur * .72 / len(ps))
        e.trazo([(150, y0), (150, y0 + alto * (len(ps) - 1))], '#2c4f94', 12)
        e.trazo([(150, y0), (150, y0 + alto * (len(ps) - 1) + .1)], m['acento'], 12, suave(limita((e.t - .3) / (paso * max(1, len(ps) - 1)))))
        for j, p in enumerate(ps):
            t0 = .3 + j * paso
            k, y = rebote(e.desde(t0, .4)), y0 + j * alto
            if e.t < t0:
                e.circulo(150, y, 15, '#2c4f94', luz=False)
                continue
            u = (e.t - t0) % 1.8
            e.trazo(arco(150, y, 34 + 34 * u, 34 + 34 * u, 0, 359.9), BLANCO, 4, alfa=max(0, .5 - u * .4))
            e.circulo(150, y, max(.1, 33 * k), m['acento'])
            e.circulo(150, y, max(.1, 14 * k), BLANCO, luz=False)
            with e.grupo(230 + 80 * (1 - frena(e.desde(t0, .4))), y, alfa=limita(e.desde(t0, .25))):
                e.rect(0, -alto * .42, 780, alto * .84, '#0f2c63', 26, luz=.6, alfa=.92, sombra=True)
                tam, _ = ajustar(p['texto'], 56, 720, 1)
                d = p.get('detalle', '')
                e.texto(p['texto'], 32, -24 if d else 0, tam, '#ffd76a', 'l')
                if d:
                    tam, _ = ajustar(d, 42, 716, 1)
                    e.texto(d, 32, 36, tam, BLANCO, 'l', negra=False)
    e.vineta(.4)
    cabecera(e, x)


@lru_cache(maxsize=2)
def _silueta(nombre):
    return camino({'rd': RD, 'haiti': HAITI}[nombre], True)


def v_mapa(e, v, x):
    m = x['marca']
    px, py = provincia_xy(v['provincia'])
    z = suave(e.desde(.5, 1.3))
    e.fondo('#0d4a86', '#062145', (540, 640), CIELO, .35, 900)
    for j in range(12):
        y = 260 + j * 92
        e.trazo(curva([(-60 + q * 150, y + 8 * math.sin(q * 1.3 + e.t * 1.4 + j)) for q in range(9)]), '#8fc9ff', 3, alfa=.13)
    with e.camara(1 + .55 * z, entre(540, px, .72 * z), 800 + entre(0, py - 700, .72 * z), 1.2 * math.sin(e.t * .5)):
        e.forma(_silueta('haiti'), '#3a5b86', luz=.3, alfa=.75)
        for j in range(9, 0, -1):  # grosor del relieve
            with e.grupo(0, j * 3):
                e.forma(_silueta('rd'), '#0a2c60', luz=False)
        e.forma(_silueta('rd'), '#2f7d58', luz=.7, borde='#d7f3e2', grosor=4)
        with e.recorte(_silueta('rd')):
            for a, b, r in ((330, 590, 120), (470, 660, 130), (250, 700, 90), (640, 560, 60)):
                e.brillo(a, b, r, '#bfe8a0', .22)
            e.brillo(px, py, 150, '#ffd76a', .75 * z)
        for j in range(3):
            u = (e.t * .6 + j / 3) % 1
            e.trazo(arco(px, py, 14 + 90 * u, 9 + 56 * u, 0, 359.9), BLANCO, 4, alfa=(1 - u) * z)
        k = e.desde(.9, .6)
        if k > 0:
            with e.grupo(px, py - 420 * (1 - cae(k)), .8):
                e.mancha([(0, 0), (-46, -74), (-40, -128), (0, -152), (40, -128), (46, -74)], m['acento'], sombra=True)
                e.circulo(0, -96, 20, BLANCO, luz=False)
    a = rebote(e.desde(1.2, .45))
    if e.t > 1.2:
        tam, ls = ajustar(v['provincia'], 76, 800, 1)
        w = ancho_texto(v['provincia'], tam) + 90
        with e.grupo(540, 350, max(.01, a)):
            e.rect(-w / 2, -58, w, 116, m['acento'], 30, sombra=True)
            e.texto(v['provincia'], 0, 0, tam)
    e.c.drawRect(skia.Rect.MakeLTRB(0, 960, W, H), skia.Paint(Shader=skia.GradientShader.MakeLinear([(0, 960), (0, 1160)], [_col('#062145', 0), _col('#062145', .92)])))
    titular(e, v['titulo'], 540, 1090, 940, 66, 2, t0=.5)
    e.vineta(.35)
    cabecera(e, x)


def v_cita(e, v, x):
    m = x['marca']
    with e.camara(1 + .05 * suave(e.p), 540, 740):
        fondo_datos(e, m, (540, 700))
        k = frena(e.desde(0, .45))
        with e.grupo(540, 700 + 120 * (1 - k), giro=-1.6 + .6 * math.sin(e.t * .7), alfa=limita(k * 2)):
            e.rect(-450, -350, 900, 640, '#f5f8ff', 44, sombra=True, luz=.25)
            e.rect(-450, -350, 22, 640, m['acento'], 11, luz=False)
            e.texto('“', -330, -196, 320, m['acento'])
            tam, ls = ajustar(v['cita'].strip('"“”«» '), 70, 770, 6)
            n, total, y = 0, len(v['cita'].split()), -30 - tam * 1.16 * (len(ls) - 1) / 2
            avance = limita((e.t - .4) / max(.8, e.dur * .7)) * total
            for l in ls:
                X = -390
                for w in l.split():
                    e.texto(w, X, y, tam, TINTA if n <= avance else '#b9c6de', 'l')
                    X += ancho_texto(w + ' ', tam)
                    n += 1
                y += tam * 1.16
        a = frena(e.desde(.5, .4))
        tam, _ = ajustar(v['autor'], 46, 760, 1)
        w = ancho_texto(v['autor'], tam) + 80
        with e.grupo(540, 1070 + 60 * (1 - a), alfa=a):
            e.rect(-w / 2, -46, w, 92, m['acento'], 30, sombra=True)
            e.texto(v['autor'], 0, 0, tam)
    e.vineta(.4)
    cabecera(e, x)


def v_lista(e, v, x):
    m, ps = x['marca'], v['puntos']
    with e.camara(1.02 + .04 * suave(e.p), 540, 760):
        fondo_datos(e, m, (860, 500))
        titular(e, v['titulo'], 540, 350, 920, 86, 2, t0=.05)
        alto = min(226, 690 / len(ps))
        y0 = 815 - alto * (len(ps) - 1) / 2  # centrado en la zona útil
        paso = min(1.1, e.dur * .68 / len(ps))
        for j, p in enumerate(ps):
            t0 = .35 + j * paso
            k = frena(e.desde(t0, .45))
            if k <= 0:
                continue
            y = y0 + j * alto
            with e.grupo(540 + 700 * (1 - k) * (-1) ** j, y + 5 * math.sin(e.t * 1.6 + j), giro=(1 - k) * 8):
                d = p.get('detalle', '')
                e.rect(-450, -alto * .43, 900, alto * .86, '#123673', 30, sombra=True, luz=.7)
                e.circulo(-372, 0, 50, m['acento'])
                e.texto(str(j + 1), -372, 0, 58)
                tam, _ = ajustar(p['texto'], 58, 700, 1)
                e.texto(p['texto'], -294, -24 if d else 0, tam, BLANCO, 'l')
                if d:
                    tam, _ = ajustar(d, 42, 700, 1)
                    e.texto(d, -294, 36, tam, '#cfe0ff', 'l', negra=False)
    e.vineta(.4)
    cabecera(e, x)


def v_cierre(e, v, x):
    m = x['marca']
    with e.camara(1.02 + .05 * suave(e.p), 540, 760):
        estudio(e, x)
        e.brillo(540, 420, 560, m['principal'], .7)
        t = m['nombre'].upper()
        tam = min(150, 150 * 900 / ancho_texto(t, 150))
        with e.grupo(540, 372, max(.01, rebote(e.desde(.05, .5)))):
            e.texto(t, 0, 0, tam, sombra=True)
        pulso(e, 170, 506, 740, frena(e.desde(.3, .8)), m['acento'], 14)
        busto(e, 270, 1076, .84, x['presentador'], 'feliz' if not x.get('sensible') else 'serio', limita(math.sin(e.t * 1.4) * 2), mira=.4)
        with e.grupo(728, 790, max(.01, rebote(e.desde(.55, .45)))):
            e.mancha([(-252, 90), (-330, 130), (-244, 20)], BLANCO, luz=False)
            e.rect(-272, -180, 544, 360, BLANCO, 46, sombra=True, luz=.2)
            titular(e, v['titulo'], 0, 0, 480, 62, 5, TINTA, t0=.7, sombra=False)
        mesa(e, m, 1066)
    e.vineta(.35)
    e.texto('Fuentes en la descripción · Voz y animación generadas por computadora', 540, 1238, 29, '#dbe8ff', negra=False)


# ---------------------------------------------------------------- escenarios ilustrados

def _ventanas(e, x, y, w, h, filas, cols, color='#bfe3ff'):
    for f in range(filas):
        for c in range(cols):
            e.rect(x + w * (c + .2) / cols, y + h * (f + .2) / filas, w * .6 / cols, h * .6 / filas, color, 6, luz=.4)


def _columnas(e, x, y, w, h, n, color):
    for j in range(n):
        X = x + w * (j + .5) / n
        e.rect(X - 17, y, 34, h, color, 6)
        e.rect(X - 26, y - 8, 52, 16, claro(color, .2), 5, luz=False)
        e.rect(X - 26, y + h - 10, 52, 16, claro(color, .2), 5, luz=False)


def _bandera(e, x, y, s=1.0):
    with e.grupo(x, y, s):
        e.trazo([(0, 0), (0, -230)], '#c9d2e2', 9)
        o = 5 * math.sin(e.t * 4)
        for a, b, c in ((0, 0, '#1b3f95'), (74, 0, '#d21f32'), (0, 48, '#d21f32'), (74, 48, '#1b3f95')):
            e.rect(6 + a, -228 + b + o * (a > 0), 66, 42, c, 2, luz=.3)
        e.trazo([(4, -183), (146, -183 + o)], BLANCO, 9)
        e.trazo([(72, -228), (72, -138)], BLANCO, 9)


def _lugar(e, l, s=1180):
    """Edificio o decorado principal sobre el suelo `s`."""
    if l == 'hospital':
        e.rect(190, s - 560, 700, 560, '#eef5ff', 18, sombra=True, luz=.4)
        _ventanas(e, 220, s - 400, 640, 270, 3, 6)
        e.rect(430, s - 640, 220, 210, '#ffffff', 22, sombra=True, luz=.3)
        e.rect(518, s - 616, 44, 160, ROJO, 8, luz=False)
        e.rect(460, s - 558, 160, 44, ROJO, 8, luz=False)
        e.rect(440, s - 130, 200, 130, '#7fb4e0', 10)
    elif l == 'escuela':
        e.rect(130, s - 380, 820, 380, '#ffd98a', 10, sombra=True, luz=.4)
        e.poli([(90, s - 370), (540, s - 540), (990, s - 370)], '#c9503c')
        _ventanas(e, 160, s - 320, 300, 210, 2, 3)
        _ventanas(e, 620, s - 320, 300, 210, 2, 3)
        e.rect(474, s - 210, 132, 210, '#8a5a34', 8)
        e.circulo(540, s - 440, 40, BLANCO, luz=False)
        e.trazo([(540, s - 440), (540, s - 466)], TINTA, 6)
        e.trazo([(540, s - 440), (558, s - 432)], TINTA, 6)
        _bandera(e, 1010, s, 1.5)
    elif l in ('tribunal', 'banco', 'congreso'):
        c = {'tribunal': '#e9e2d2', 'banco': '#d6e2ef', 'congreso': '#f4efe4'}[l]
        if l == 'congreso':
            e.forma(arco(540, s - 560, 170, 170, 180, 180), '#d9b96a', sombra=True)
            e.rect(400, s - 580, 280, 60, c, 6)
            e.trazo([(540, s - 730), (540, s - 780)], '#d9b96a', 10)
        e.rect(150, s - 420, 780, 420, oscuro(c, .25), 6, sombra=True, luz=.3)
        e.poli([(110, s - 400), (540, s - 560 if l != 'congreso' else s - 530), (970, s - 400)], c, sombra=True)
        e.rect(120, s - 412, 840, 44, claro(c, .2), 4, luz=False)
        _columnas(e, 160, s - 360, 760, 310, 6, c)
        for j in range(3):
            e.rect(110 - j * 22, s - 46 + j * 18, 860 + j * 44, 20, mezcla(c, '#8d8d99', .15 * j), 3, luz=False)
        icono(e, {'tribunal': 'justicia', 'banco': 'dinero', 'congreso': 'gobierno'}[l], 540, s - 455, 40, TINTA)
        _bandera(e, 60, s, 1.3)
    elif l == 'mercado':
        for j, (a, b) in enumerate((('#e2202f', '#ffb13d'), ('#12408f', '#6cc04a'), ('#e58a1c', '#e2405a'))):
            X = 40 + j * 345
            e.rect(X + 14, s - 330, 14, 330, '#8a6a48', 4)
            e.rect(X + 296, s - 330, 14, 330, '#8a6a48', 4)
            for q in range(6):
                e.mancha([(X + q * 54, s - 400), (X + q * 54 + 54, s - 400), (X + q * 54 + 54, s - 318), (X + q * 54 + 27, s - 296), (X + q * 54, s - 318)], a if q % 2 else BLANCO, luz=.3)
            e.rect(X + 4, s - 150, 316, 150, '#b98550', 8, sombra=True)
            for q in range(12):
                e.circulo(X + 34 + (q % 6) * 50, s - 160 - (q // 6) * 34, 25, b)
    elif l == 'carretera':
        e.mancha([(-200, s - 220), (200, s - 380), (560, s - 250), (900, s - 420), (1300, s - 240), (1300, s + 20), (-200, s + 20)], '#4f9a5f', luz=.4)
        e.rect(-100, s - 130, 1300, 210, '#39404f', 0, luz=.2)
        for j in range(9):
            e.rect((j * 180 - e.t * 240) % 1620 - 200, s - 32, 96, 12, '#ffd76a', 4, luz=False)
        for j, c in enumerate((ROJO, '#e8edf7', '#2f7dd1')):
            carro(e, (j * 470 - e.t * (150 + 40 * j)) % 1500 - 180, s - 62, c, 1.05, -1)
        carro(e, (e.t * 230) % 1500 - 180, s + 56, '#f2a52e', 1.35, 1)
    elif l == 'playa':
        e.rect(-100, s - 330, 1300, 260, '#1aa0c9', 0, luz=.3)
        for j in range(4):
            e.trazo(curva([(-80 + q * 140, s - 290 + j * 52 + 8 * math.sin(q + e.t * 2 + j)) for q in range(10)]), '#c8f3ff', 6, alfa=.7)
        e.mancha([(-200, s - 90), (300, s - 130), (760, s - 84), (1300, s - 120), (1300, s + 900), (-200, s + 900)], '#f4d79b', luz=.2)
        palmera(e, 130, s - 20, 1.6)
        palmera(e, 900, s - 60, 1.3)
        e.trazo([(660, s + 10), (690, s - 190)], '#e8eef8', 10)
        e.forma(arco(692, s - 180, 150, 96, 180, 180), ROJO)
    elif l == 'obra':
        for j in range(4):
            e.rect(300, s - 130 * (j + 1), 430, 18, '#b9bfca', 2)
            for q in range(4):
                e.rect(312 + q * 130, s - 130 * (j + 1), 22, 130, '#8f97a6', 2)
        e.rect(850, s - 780, 34, 780, '#f2b02e', 4)
        for j in range(11):
            e.trazo([(852, s - 70 * j), (882, s - 70 * j - 70)], '#b87d12', 5)
        with e.grupo(867, s - 770, sx=1):
            largo = 560 + 30 * math.sin(e.t * .7)
            e.trazo([(150, 0), (-660, 0)], '#f2b02e', 24)
            e.trazo([(0, -90), (-620, -6)], '#b87d12', 6)
            e.trazo([(-largo, 6), (-largo, 190 + 20 * math.sin(e.t))], '#39404f', 6)
            e.rect(-largo - 60, 190 + 20 * math.sin(e.t), 120, 40, '#d1694a', 4)
        for j in range(3):
            X = 110 + j * 70
            e.mancha([(X, s - 86), (X + 27, s), (X - 27, s)], '#f26a1b')
            e.rect(X - 14, s - 46, 28, 13, BLANCO, 3, luz=False)
    elif l == 'planta_electrica':
        for j, X in enumerate((210, 560, 910)):
            e.trazo([(X - 90, s), (X, s - 600), (X + 90, s)], '#8a98b4', 15)
            for q in range(5):
                a, b = 90 * (1 - q / 5.4), 90 * (1 - (q + 1) / 5.4)
                e.trazo([(X - a, s - q * 110), (X + b, s - (q + 1) * 110), (X - b, s - (q + 1) * 110), (X + a, s - q * 110)], '#8a98b4', 6)
            for yb in (s - 560, s - 470):
                e.trazo([(X - 120, yb), (X + 120, yb)], '#8a98b4', 12)
        for yb in (s - 552, s - 462):
            pts = [(-200 + q * 35, yb + 46 * math.sin(math.pi * (((-200 + q * 35) - 210) % 350) / 350)) for q in range(42)]
            e.trazo(curva(pts), '#2b3550', 5)
            u = (e.t * .5 + (yb % 7) / 7) % 1
            i = int(u * 41)
            e.brillo(*pts[i], 60, '#ffe36a', .95)
            e.circulo(*pts[i], 9, '#fff6c8', luz=False)
    elif l == 'estadio':
        e.mancha([(-100, s - 300), (200, s - 420), (880, s - 420), (1180, s - 300), (1180, s - 60), (-100, s - 60)], '#4a5f8f', luz=.4)
        r = random.Random(4)
        for _ in range(150):
            X, Y = r.uniform(-40, 1120), r.uniform(s - 370, s - 120)
            e.circulo(X, Y - 7 * abs(math.sin(e.t * 4 + X)), 11, r.choice((ROJO, BLANCO, '#ffd76a', '#5fb0ff', '#f0a070')), luz=False)
        e.rect(-100, s - 80, 1300, 900, '#3f9a4f', 0, luz=.2)
        e.poli([(540, s - 40), (860, s + 40), (540, s + 130), (220, s + 40)], '#c98a55', luz=False)
        for X in (70, 1010):
            e.trazo([(X, s - 60), (X, s - 700)], '#c9d2e2', 18)
            e.rect(X - 84, s - 790, 168, 100, '#2b3550', 10)
            for q in range(6):
                e.circulo(X - 54 + (q % 3) * 54, s - 764 + (q // 3) * 46, 17, '#fffbe0', luz=False)
            e.brillo(X, s - 740, 240, '#fffbe0', .5)
    elif l == 'barrio':
        for j, c in enumerate(('#f27d6b', '#5cc2b2', '#f6c453', '#7f9be8')):
            X, h = -20 + j * 280, 280 + 60 * (j % 2)
            e.rect(X, s - h, 258, h, c, 6, sombra=True, luz=.5)
            e.poli([(X - 18, s - h), (X + 30, s - h - 74), (X + 228, s - h - 74), (X + 276, s - h)], '#a9b4c6')
            e.rect(X + 30, s - h + 52, 84, 84, '#fff3cf', 6, borde=BLANCO, grosor=8, luz=False)
            e.rect(X + 154, s - 168, 78, 168, oscuro(c, .4), 5)
        e.trazo(curva([(-40, s - 480), (300, s - 440), (620, s - 470), (1120, s - 430)]), '#2b3550', 4)
    elif l == 'oficina':
        e.rect(-100, 250, 1300, s - 250, '#dfe8f5', 0, luz=.2)
        e.rect(120, 420, 400, 320, '#8fd0ff', 12, borde=BLANCO, grosor=18, luz=.5)
        nube(e, 260 + 10 * e.t, 530, .8)
        e.rect(660, 430, 290, 220, BLANCO, 10, sombra=True, luz=False)
        for j, h in enumerate((60, 110, 84, 140)):
            e.rect(694 + j * 60, 620 - h * frena(e.desde(.3 + j * .15, .5)), 40, h * frena(e.desde(.3 + j * .15, .5)), (AZUL, ROJO)[j % 2], 5)
        e.rect(90, s - 230, 900, 34, '#a87446', 10, sombra=True)
        for X in (130, 910):
            e.rect(X, s - 200, 34, 200, '#8a5c34', 4)
        e.rect(390, s - 440, 300, 190, '#232b3d', 14, sombra=True)
        e.rect(404, s - 426, 272, 162, '#3f7fd6', 8, luz=.6)
        e.trazo([(540, s - 250), (540, s - 226)], '#232b3d', 26)


def v_escenario(e, v, x):
    """Recreación ilustrativa: siempre lleva el aviso."""
    l, animo, m = v['lugar'], v.get('animo', 'serio'), x['marca']
    s, r = 1030, random.Random(v['lugar'] + v['titulo'])
    el = x['elenco'][:]
    r.shuffle(el)
    with e.camara(1.04 + .1 * suave(e.p), 540 + 40 * math.sin(e.p * 2 - 1), 800):
        ciudad(e, s - 40, noche=False, mov=.5)
        if l not in ('playa', 'estadio', 'oficina'):
            e.rect(-200, s - 70, 1500, 1200, '#8fbf7a' if l in ('escuela', 'barrio', 'carretera', 'planta_electrica') else '#b9c2d3', 0, luz=.2)
        elif l == 'oficina':
            e.rect(-200, s - 70, 1500, 1200, '#b98d63', 0, luz=.2)
        _lugar(e, l, s)
        if l == 'ciudad':
            e.rect(-200, s - 30, 1500, 1200, '#39404f', 0, luz=.2)
            carro(e, (e.t * 210) % 1500 - 200, s + 30, ROJO, 1.2, 1)
            carro(e, 1300 - (e.t * 170) % 1500, s + 150, '#e8edf7', 1.4, -1)
        if l != 'carretera':
            tam = .72
            gente(e, 250 + 30 * e.t if l != 'oficina' else 260, s + 70, el[0], animo, tam, e.t * 6 if l != 'oficina' else 0)
            gente(e, 850, s + 96, el[1], animo, tam * 1.06, pose='animo' if animo == 'feliz' else 'piensa' if animo in ('serio', 'triste') else 'normal', mira=-.8)
            if l in ('mercado', 'estadio', 'barrio', 'playa', 'escuela'):
                gente(e, 560, s + 60, el[2], animo, tam * .94, pose='señala', mira=.6)
    e.c.drawRect(skia.Rect.MakeLTRB(0, 0, W, 560), skia.Paint(Shader=skia.GradientShader.MakeLinear([(0, 120), (0, 560)], [_col(NOCHE, .82), _col(NOCHE, 0)])))
    titular(e, v['titulo'], 540, 350, 940, 84, 2, t0=.15)
    e.vineta(.35)
    cabecera(e, x)
    e.rect(384, 1258, 312, 42, NOCHE, 21, luz=False, alfa=.62)
    e.texto('Recreación ilustrativa', 540, 1279, 26, '#dbe8ff', negra=False)


DIBUJO = {'titular': v_titular, 'presentador': v_presentador, 'dato': v_dato, 'comparacion': v_comparacion, 'linea_tiempo': v_linea_tiempo, 'mapa': v_mapa, 'cita': v_cita, 'escenario': v_escenario, 'lista': v_lista, 'cierre': v_cierre}


def v_portada(e, titulo, x):
    m = x['marca']
    estudio(e, x)
    e.brillo(540, 1200, 700, m['principal'], .8)
    busto(e, 540, 1660, 1.35, x['presentador'], 'feliz' if not x.get('sensible') else 'serio', .9, habla=0)
    mesa(e, m, 1640)
    logo(e, 540, 290, 1.3, m)
    tam, ls = ajustar(titulo, 112, 960, 4)
    for j, l in enumerate(ls):
        w, y = ancho_texto(l, tam) + 50, 650 + (j - (len(ls) - 1) / 2) * tam * 1.22
        e.rect(540 - w / 2, y - tam * .6, w, tam * 1.2, m['acento'] if j % 2 == 0 else BLANCO, 14, sombra=True, luz=False)
        e.texto(l, 540, y, tam, BLANCO if j % 2 == 0 else TINTA)


def dibujar(e, escena, x):
    DIBUJO[escena['visual']['tipo']](e, escena['visual'], {**x, 'fuentes': escena.get('fuentes', ''), 'categoria': escena.get('categoria') or x['categoria'], 'primera': escena.get('n') == 1})


def montar(g):
    """Lo llama videos/noticia-*/escenas.py: crea escena_1, escena_2... a partir de guion.json."""
    d = json.loads((Path(g['__file__']).parent / 'guion.json').read_text(encoding='utf-8'))
    for n, s in enumerate(d['escenas'], 1):
        g[f'escena_{n}'] = lambda e, s=s: dibujar(e, s, d['contexto'])
    g['portada'] = lambda e: v_portada(e, d['titulo'], d['contexto'])
