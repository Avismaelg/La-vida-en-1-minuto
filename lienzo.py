"""Lienzo: herramientas de dibujo con luz y color para las escenas de videos/<tema>/escenas.py.

Coordenadas fijas de 1080x1920. Cada escena es una función `def escena_N(e)` que dibuja UN cuadro a partir
de `e.t` (segundos desde que empezó la escena). No debe guardar estado entre cuadros.
Zona útil para el dibujo: y de 180 a 1250. Los subtítulos ocupan de 1290 a 1500.
"""
import math, os, random
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
import skia

W, H = 1080, 1920
FUENTES = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'


# ---------------------------------------------------------------- tiempo

def limita(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def entre(a, b, x):
    return a + (b - a) * x


def suave(x):
    """Arranca y frena con suavidad (0..1)."""
    x = limita(x)
    return x * x * (3 - 2 * x)


def frena(x):
    return 1 - (1 - limita(x)) ** 3


def acelera(x):
    return limita(x) ** 3


def rebote(x):
    """Llega pasándose un poco y vuelve."""
    x = limita(x) - 1
    return 1 + 2.7 * x ** 3 + 1.7 * x ** 2


def cae(x):
    """Cae y bota contra el suelo."""
    x = limita(x)
    for a, b, c in ((1 / 2.75, 0, 0), (2 / 2.75, 1.5 / 2.75, .75), (2.5 / 2.75, 2.25 / 2.75, .9375)):
        if x < a:
            return 7.5625 * (x - b) ** 2 + c
    return 7.5625 * (x - 2.625 / 2.75) ** 2 + .984375


# ---------------------------------------------------------------- color

def rgb(c):
    if isinstance(c, str):
        c = c.lstrip('#')
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    return tuple(c[:3])


def mezcla(a, b, x):
    return tuple(round(entre(p, q, limita(x))) for p, q in zip(rgb(a), rgb(b)))


def claro(c, x=.25):
    return mezcla(c, (255, 255, 255), x)


def oscuro(c, x=.3):
    return mezcla(c, (12, 6, 30), x)


def _col(c, alfa=1.0):
    return skia.Color(*rgb(c), round(255 * limita(alfa)))


@lru_cache(maxsize=4)
def _tipografia(negra):
    for n in (('seguibl.ttf', 'arialbd.ttf') if negra else ('segoeuib.ttf', 'arialbd.ttf')):
        if (FUENTES / n).exists():
            return skia.Typeface.MakeFromFile(str(FUENTES / n))
    return skia.Typeface.MakeDefault()


@lru_cache(maxsize=200)
def fuente(tam, negra=True):
    f = skia.Font(_tipografia(negra), tam)
    f.setEdging(skia.Font.Edging.kAntiAlias)
    f.setSubpixel(True)
    return f


def ancho_texto(t, tam, negra=True):
    return fuente(tam, negra).measureText(t)


# ---------------------------------------------------------------- lienzo

@lru_cache(maxsize=40)
def _imagen(ruta):
    if not Path(ruta).is_file():
        raise ValueError(f'Falta la imagen {ruta}')
    return skia.Image.open(ruta).withDefaultMipmaps()


class Escena:
    """Lo que recibe cada función de escena.

    e.t segundos transcurridos · e.dur duración · e.p avance 0..1 · e.voz volumen de la voz 0..1
    e.dice('palabra') segundo en que se dice esa palabra · e.desde(t0, d) avance 0..1 desde t0 durante d segundos
    """

    def __init__(self, c, t, dur, palabras=(), voz=0.0):
        self.c, self.t, self.dur, self.palabras, self.voz = c, t, dur, palabras, voz
        self.p = limita(t / dur)
        self._alfa = 1.0

    # ---- tiempo
    def dice(self, palabra, vez=1):
        """Segundo de la escena en que empieza a decirse `palabra` (sin importar signos ni mayúsculas)."""
        limpio = lambda w: w.lower().strip('¿?¡!.,;:…«»"()')
        n = 0
        for a, _, w in self.palabras:
            if limpio(w) == limpio(palabra):
                n += 1
                if n == vez:
                    return a
        raise ValueError(f'La palabra «{palabra}» no está en la narración de esta escena: ' + ' '.join(w for _, _, w in self.palabras))

    def desde(self, t0, d=.5):
        return limita((self.t - t0) / d)

    def onda(self, vel=2.0, amp=1.0, fase=0.0):
        return amp * math.sin(self.t * vel + fase)

    # ---- transformaciones
    @contextmanager
    def grupo(self, x=0, y=0, escala=1.0, giro=0.0, alfa=1.0, sx=1.0, sy=1.0):
        """Dibuja con el origen movido a (x, y), escalado, girado en grados y con transparencia."""
        c = self.c
        n = c.save()
        antes = self._alfa
        c.translate(x, y)
        if giro:
            c.rotate(giro)
        c.scale(max(1e-3, escala * sx), max(1e-3, escala * sy))
        if alfa < .995:
            c.saveLayerAlpha(None, round(255 * limita(alfa)))
        try:
            yield self
        finally:
            c.restoreToCount(n)
            self._alfa = antes

    @contextmanager
    def camara(self, zoom=1.0, x=540, y=800, giro=0.0, temblor=0.0):
        """La cámara mira al punto (x, y) con ese zoom. `temblor` en píxeles."""
        c = self.c
        n = c.save()
        dx = temblor * math.sin(self.t * 71) + temblor * .6 * math.sin(self.t * 43 + 1)
        dy = temblor * math.cos(self.t * 59)
        c.translate(540 + dx, 800 + dy)
        c.rotate(giro)
        c.scale(zoom, zoom)
        c.translate(-x, -y)
        try:
            yield self
        finally:
            c.restoreToCount(n)

    @contextmanager
    def recorte(self, camino):
        n = self.c.save()
        self.c.clipPath(camino, skia.ClipOp.kIntersect, True)
        try:
            yield self
        finally:
            self.c.restoreToCount(n)

    # ---- pintura
    def _relleno(self, camino, color, alfa=1.0, luz=True, sombra=False, borde=None, grosor=0):
        """Rellena con luz desde arriba a la izquierda. `sombra` proyecta una sombra suave."""
        b = camino.getBounds()
        if sombra:
            self.c.drawPath(camino, skia.Paint(AntiAlias=True, Color=_col((5, 2, 18), .38 * alfa),
                            MaskFilter=skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 22)))
        p = skia.Paint(AntiAlias=True)
        if luz:  # True o la intensidad, de 0 a 1
            k = luz if isinstance(luz, float) else 1.0
            p.setShader(skia.GradientShader.MakeRadial(
                (b.left() + b.width() * .32, b.top() + b.height() * .22), max(1, max(b.width(), b.height()) * .95),
                [_col(claro(color, .34 * k), alfa), _col(color, alfa), _col(oscuro(color, .42 * k), alfa)], [0, .42, 1]))
        else:
            p.setColor(_col(color, alfa))
        self.c.drawPath(camino, p)
        if borde:
            self.c.drawPath(camino, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=grosor or 6,
                                              StrokeJoin=skia.Paint.kRound_Join, Color=_col(borde, alfa)))

    def forma(self, camino, color, alfa=1.0, luz=True, sombra=False, borde=None, grosor=0):
        self._relleno(camino, color, alfa, luz, sombra, borde, grosor)

    def circulo(self, x, y, r, color, **k):
        if r > 0:
            self._relleno(skia.Path().addCircle(x, y, r), color, **k)

    def elipse(self, x, y, rx, ry, color, **k):
        if rx > 0 and ry > 0:
            self._relleno(skia.Path().addOval(skia.Rect.MakeLTRB(x - rx, y - ry, x + rx, y + ry)), color, **k)

    def rect(self, x, y, w, h, color, r=0, **k):
        """Rectángulo con esquina superior izquierda en (x, y) y esquinas de radio r."""
        if w > 0 and h > 0:
            self._relleno(skia.Path().addRoundRect(skia.Rect.MakeXYWH(x, y, w, h), r, r), color, **k)

    def poli(self, puntos, color, **k):
        self._relleno(camino(puntos, True), color, **k)

    def mancha(self, puntos, color, **k):
        """Forma cerrada de contorno curvo que pasa por los puntos."""
        self._relleno(curva(puntos, True), color, **k)

    def trazo(self, cam, color, grosor=10, avance=1.0, alfa=1.0, punteado=None):
        """Dibuja un camino (o lista de puntos) como línea; `avance` 0..1 lo va trazando."""
        if avance <= 0:
            return
        if not isinstance(cam, skia.Path):
            cam = camino(cam)
        p = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=grosor, StrokeCap=skia.Paint.kRound_Cap,
                       StrokeJoin=skia.Paint.kRound_Join, Color=_col(color, alfa))
        if avance < 1:
            p.setPathEffect(skia.TrimPathEffect.Make(0, limita(avance)))
        elif punteado:
            p.setPathEffect(skia.DashPathEffect.Make(list(punteado), 0))
        self.c.drawPath(cam, p)

    def flecha(self, x0, y0, x1, y1, color, grosor=14, avance=1.0):
        x1, y1 = entre(x0, x1, avance), entre(y0, y1, avance)
        self.trazo([(x0, y0), (x1, y1)], color, grosor)
        if avance > .15:
            a = math.atan2(y1 - y0, x1 - x0)
            g = grosor * 3
            self.trazo([(x1 - g * math.cos(a - .6), y1 - g * math.sin(a - .6)), (x1, y1), (x1 - g * math.cos(a + .6), y1 - g * math.sin(a + .6))], color, grosor)

    def brillo(self, x, y, r, color, alfa=.6):
        """Resplandor que suma luz."""
        if r <= 0 or alfa <= 0:
            return
        p = skia.Paint(AntiAlias=True, BlendMode=skia.BlendMode.kScreen)
        p.setShader(skia.GradientShader.MakeRadial((x, y), r, [_col(color, alfa), _col(color, alfa * .35), _col(color, 0)], [0, .4, 1]))
        self.c.drawCircle(x, y, r, p)

    def rayo(self, x, y, color, alfa=.16, largo=1500, abre=.42, giro=0.0):
        """Haz de luz desde un punto hacia abajo."""
        with self.grupo(x, y, giro=giro):
            p = skia.Paint(AntiAlias=True, BlendMode=skia.BlendMode.kScreen, MaskFilter=skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 26))
            p.setShader(skia.GradientShader.MakeLinear([(0, 0), (0, largo)], [_col(color, alfa), _col(color, 0)]))
            self.c.drawPath(camino([(-30, 0), (30, 0), (largo * abre, largo), (-largo * abre, largo)], True), p)

    def texto(self, t, x, y, tam, color='#ffffff', ancla='m', borde=None, grosor=0, alfa=1.0, negra=True, sombra=False):
        """Texto de una línea centrado en vertical en y. ancla: l, m, r."""
        f = fuente(tam, negra)
        x -= {'l': 0, 'm': .5, 'r': 1}[ancla] * f.measureText(t)
        y += tam * .36
        if sombra:
            self.c.drawString(t, x, y + tam * .07, f, skia.Paint(AntiAlias=True, Color=_col((5, 2, 18), .55 * alfa), MaskFilter=skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, tam * .09)))
        if borde:
            self.c.drawString(t, x, y, f, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=grosor or tam * .18, StrokeJoin=skia.Paint.kRound_Join, Color=_col(borde, alfa)))
        self.c.drawString(t, x, y, f, skia.Paint(AntiAlias=True, Color=_col(color, alfa)))

    def imagen(self, ruta, x, y, ancho, alfa=1.0):
        """Imagen centrada en (x, y) con ese ancho; conserva la proporción y la transparencia."""
        im = _imagen(str(ruta))
        alto = ancho * im.height() / im.width()
        self.c.drawImageRect(im, skia.Rect.MakeXYWH(x - ancho / 2, y - alto / 2, ancho, alto),
                             skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear), skia.Paint(AntiAlias=True, Color=_col((255, 255, 255), alfa)))

    # ---- ambiente
    def fondo(self, arriba, abajo, foco=None, color_foco='#ffffff', alfa_foco=.28, radio=900):
        """Degradado vertical; `foco`=(x, y) añade una luz ambiental."""
        self.c.drawPaint(skia.Paint(Shader=skia.GradientShader.MakeLinear([(0, 0), (0, H)], [_col(arriba), _col(abajo)])))
        if foco:
            self.brillo(foco[0], foco[1], radio, color_foco, alfa_foco)

    def polvo(self, color='#ffffff', n=40, semilla=1, vel=18, alfa=.5, tam=5):
        """Partículas que flotan hacia arriba, con profundidad."""
        r = random.Random(semilla)
        for _ in range(n):
            x, y, z, f = r.uniform(0, W), r.uniform(0, H), r.uniform(.3, 1), r.uniform(0, 6.3)
            y = (y - self.t * vel * z * 2) % H
            x += 24 * math.sin(self.t * .6 * z + f)
            a = alfa * z * (.55 + .45 * math.sin(self.t * 1.7 + f))
            self.c.drawCircle(x, y, tam * z, skia.Paint(AntiAlias=True, Color=_col(color, a), MaskFilter=skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 1 + 2.5 * (1 - z))))

    def estrellas(self, n=70, semilla=3, hasta=1100):
        r = random.Random(semilla)
        for _ in range(n):
            x, y, s, f = r.uniform(0, W), r.uniform(0, hasta), r.uniform(1.5, 4.5), r.uniform(0, 6.3)
            self.c.drawCircle(x, y, s, skia.Paint(AntiAlias=True, Color=_col('#fff7e0', .35 + .4 * math.sin(self.t * 2 + f) ** 2)))

    def destello(self, t0, color='#ffffff', d=.35, alfa=.8):
        """Fogonazo de pantalla completa en el segundo t0."""
        x = (self.t - t0) / d
        if 0 <= x < 1:
            self.c.drawPaint(skia.Paint(Color=_col(color, alfa * (1 - x) ** 2)))

    def estallido(self, x, y, t0, color='#ffffff', n=12, r=220, d=.6, grosor=10):
        """Rayitas que salen disparadas desde un punto."""
        u = (self.t - t0) / d
        if 0 <= u < 1:
            for j in range(n):
                a = j / n * math.tau + .2
                r0, r1 = r * frena(u) * .75, r * frena(min(1, u * 1.5))
                self.trazo([(x + r0 * math.cos(a), y + r0 * math.sin(a)), (x + r1 * math.cos(a), y + r1 * math.sin(a))], color, grosor * (1 - u) + .5, alfa=1 - u)

    def vineta(self, alfa=.55):
        self.c.drawPaint(skia.Paint(Shader=skia.GradientShader.MakeRadial((540, 860), 1260, [_col((0, 0, 0), 0), _col((0, 0, 0), 0), _col((4, 2, 14), alfa)], [0, .52, 1])))

    # ---- piezas
    def molecula(self, x, y, r, color, giro=0.0, cara=None):
        """Molécula de tres anillos con brillo. cara: 'sueño', 'viva' o None."""
        with self.grupo(x, y, r / 100, giro):
            self.brillo(0, 0, 190, color, .3)
            for a in (40, 160, 280):
                q = math.radians(a)
                self.trazo([(0, 0), (92 * math.cos(q), 92 * math.sin(q))], oscuro(color, .2), 22)
                self.circulo(92 * math.cos(q), 92 * math.sin(q), 30, claro(color, .15))
            self.circulo(0, 0, 66, color)
            if cara:
                with self.grupo(giro=-giro):
                    for s in (-1, 1):
                        if cara == 'sueño':
                            self.trazo(arco(s * 24, -10, 13, 12, 10, 170), '#1a0f2e', 7)
                        else:
                            self.circulo(s * 24, -9, 13, '#ffffff', luz=False)
                            self.circulo(s * 24 + 3, -7, 7, '#1a0f2e', luz=False)
                    if cara == 'sueño':
                        self.elipse(0, 24, 8, 10, '#1a0f2e', luz=False)
                    else:
                        self.trazo(arco(0, 10, 20, 18, 20, 160), '#1a0f2e', 7)

    def cerebro(self, x, y, escala=1.0, color='#ff8fa8', alfa=1.0):
        """Cerebro de perfil, de unos 420 x 330 a escala 1."""
        with self.grupo(x, y, escala, alfa=alfa):
            self.mancha([(60, 120), (110, 190), (140, 175), (120, 105)], oscuro(color, .28))
            self.elipse(112, 108, 78, 48, oscuro(color, .16))
            self.mancha([(-205, 20), (-185, -80), (-105, -150), (10, -168), (120, -140), (195, -65), (205, 25), (150, 92), (40, 98), (-40, 122), (-130, 108), (-190, 72)], color, sombra=True)
            surco = oscuro(color, .33)
            for pts in ([(-150, -70), (-100, -30), (-120, 20), (-70, 50)], [(-70, -135), (-50, -80), (-90, -50)], [(10, -150), (20, -90), (-25, -60), (0, -10), (-40, 20)],
                        [(95, -130), (75, -75), (120, -45), (95, 0), (140, 30)], [(-190, 40), (-120, 62), (-60, 92), (30, 60), (90, 72)], [(40, -30), (60, 15), (30, 40)], [(170, -60), (150, -15)]):
                self.trazo(curva(pts), surco, 11)
            self.trazo(curva([(-175, -50), (-130, -115), (-60, -142)]), claro(color, .55), 12, alfa=.7)

    def taza(self, x, y, escala=1.0, nivel=.85, color='#f4efe6', cafe='#5a2d16', humo=1.0):
        """Taza de unos 380 x 330; (x, y) es el centro de la base."""
        with self.grupo(x, y, escala):
            self.elipse(0, 6, 230, 30, '#05020f', alfa=.4, luz=False)
            self.trazo(arco(178, -170, 74, 78, -100, 200), oscuro(color, .22), 40)
            self.trazo(arco(178, -170, 74, 78, -100, 200), color, 26)
            cuerpo = curva_taza()
            if humo > 0:
                for j in (-1, 0, 1):
                    pts = [(j * 70 + 26 * math.sin(self.t * 1.8 + q * .9 + j), -330 - q * 42) for q in range(7)]
                    self.c.drawPath(curva(pts), skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=26, StrokeCap=skia.Paint.kRound_Cap,
                                    Color=_col('#ffffff', .2 * humo), MaskFilter=skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 13)))
            self._relleno(cuerpo, color, sombra=True)
            self.elipse(0, -300, 190, 44, oscuro(color, .12))
            self.elipse(0, -297, 172, 35, oscuro(color, .5), luz=False)
            with self.recorte(skia.Path().addOval(skia.Rect.MakeLTRB(-172, -332, 172, -262))):
                self.elipse(0, -297 + (1 - nivel) * 80, 172, 35, cafe)
                self.elipse(-50, -305 + (1 - nivel) * 80, 60, 9, claro(cafe, .5), alfa=.5, luz=False)

    def luna(self, x, y, r=110, color='#ffeeb0'):
        self.brillo(x, y, r * 3.2, color, .4)
        c = skia.Op(skia.Path().addCircle(x, y, r), skia.Path().addCircle(x + r * .5, y - r * .28, r * .86), skia.PathOp.kDifference_PathOp)
        self._relleno(c, color)

    def reloj(self, x, y, r, hora, color='#fff6e0', marco='#ff9d4d'):
        """Reloj de pared; `hora` admite decimales."""
        self.circulo(x, y, r * 1.12, marco, sombra=True)
        self.circulo(x, y, r, color)
        for j in range(12):
            a = j / 12 * math.tau
            r0 = r * (.76 if j % 3 == 0 else .83)
            self.trazo([(x + r0 * math.sin(a), y - r0 * math.cos(a)), (x + r * .9 * math.sin(a), y - r * .9 * math.cos(a))], '#3b2b4a', r * (.05 if j % 3 == 0 else .025))
        for a, largo, g in ((hora / 12, .5, .075), (hora % 1, .72, .05)):
            a *= math.tau
            self.trazo([(x, y), (x + r * largo * math.sin(a), y - r * largo * math.cos(a))], '#2a1b3a', r * g)
        self.circulo(x, y, r * .07, marco)

    def persona(self, x, y, escala=1.0, pose='normal', animo='feliz', ropa='#4fb3ff', piel='#c98a62', pelo='#2a1c2c', habla=0.0, camina=0.0, pantalon='#34305c', mira=0.0, peinado='rizos'):
        """Personaje de cuerpo entero; (x, y) es el suelo entre los pies. Mide unos 620 a escala 1.

        pose: normal, animo (brazos arriba), cansado, señala, piensa. animo: feliz, triste, dormido, sorpresa, serio.
        camina: fase de la caminata (por ejemplo e.t*8). mira: -1 izquierda .. 1 derecha.
        """
        respira = 4 * math.sin(self.t * 2.4)
        cansa = pose == 'cansado'
        cad, hom = (0, -230), (0, -400 + respira + (26 if cansa else 0))
        if cansa:
            hom = (16, hom[1])
        paso = 46 * math.sin(camina) if camina else 0
        brazos = {'normal': (((-100, -310), (-92, -215)), ((100, -310), (92, -215))),
                  'animo': (((-140, -440), (-112, -560)), ((140, -440), (112, -560))),
                  'cansado': (((-70, -275), (-50, -165)), ((100, -275), (96, -165))),
                  'señala': (((-100, -310), (-92, -215)), ((130, -420), (236, -470))),
                  'piensa': (((-100, -310), (10, -290)), ((100, -305), (48, -408)))}[pose]
        if camina:
            b = 34 * math.sin(camina)
            brazos = (((-84, -305), (-70 + b, -215)), ((84, -305), (70 - b, -215)))
        if pose == 'animo':
            v = 12 * math.sin(self.t * 9)
            brazos = tuple((c, (m[0] + v, m[1])) for c, m in brazos)
        with self.grupo(x, y, escala):
            self.elipse(0, 4, 130, 20, '#05020f', alfa=.38, luz=False)
            for s, d in ((-1, paso), (1, -paso)):
                alza = max(0, (math.cos(camina) if s < 0 else -math.cos(camina)) * 22) if camina else 0
                pie = (s * 44 + d, -22 - alza)
                self.trazo(curva([(s * 34, cad[1]), (s * 40 + d * .6, -120 - alza * .5), pie]), pantalon if s > 0 else oscuro(pantalon, .25), 54)
                self.elipse(pie[0] + 14, pie[1] + 10, 42, 20, '#f2f0ff' if s > 0 else '#c9c5e6')

            def brazo(i):
                codo, mano = brazos[i]
                s = -1 if i == 0 else 1
                hombro = (hom[0] + s * 66, hom[1] + 34)
                self.trazo(curva([hombro, (codo[0], codo[1] + respira), (mano[0], mano[1] + respira)]), oscuro(ropa, .22 if i == 0 else .12), 42)
                self.circulo(mano[0], mano[1] + respira, 25, piel)
            brazo(0)
            self.mancha([(-62, cad[1] + 22), (hom[0] - 88, hom[1] + 90), (hom[0] - 62, hom[1] + 4), (hom[0], hom[1] - 12), (hom[0] + 62, hom[1] + 4), (hom[0] + 88, hom[1] + 90), (62, cad[1] + 22)], ropa)
            with self.grupo(hom[0] + (14 if cansa else 0), hom[1] - 8, giro=(13 if cansa else 2.5 * math.sin(self.t * 1.6))):
                self.trazo([(0, 12), (0, -24)], oscuro(piel, .2), 44)
                self.cara(0, -112, 1.0, animo, piel, pelo, habla, mira, peinado)
            brazo(1)

    def cara(self, x, y, escala=1.0, animo='feliz', piel='#c98a62', pelo='#2a1c2c', habla=0.0, mira=0.0, peinado='rizos'):
        """Cabeza de unos 220 de alto, centrada en (x, y). peinado: rizos o rastas (con perilla)."""
        tinta = '#23152b'
        with self.grupo(x, y, escala):
            rastas = peinado == 'rastas'
            if rastas:
                for j in range(9):
                    x0 = -88 + j * 22
                    self.trazo(curva([(x0 * .8, -80), (x0 * 1.28, -20), (x0 * 1.36 + 5 * math.sin(self.t * 2 + j), 78 + 14 * (j % 3))]), mezcla(pelo, '#6a4a3a', .18 * (j % 2)), 25)
            self.circulo(0, -26, 108, pelo)
            for j in range(0 if rastas else 7):
                a = math.pi * (1.04 + j / 6 * .92)
                self.circulo(94 * math.cos(a), -34 + 88 * math.sin(a), 32, pelo, luz=.5)
            for s in (-1, 1):
                self.circulo(s * 97, 8, 22, oscuro(piel, .15))
            self.mancha([(-96, -24), (-92, 44), (-56, 92), (0, 106), (56, 92), (92, 44), (96, -24), (50, -58), (-50, -58)], piel)
            if rastas:
                for j in range(9):  # mechones sobre la frente
                    x0 = -88 + j * 22
                    self.trazo(curva([(x0 * .5, -118), (x0 * .95, -84), (x0 * 1.12, -44 + 9 * (j % 2) + abs(x0) * .28)]), mezcla(pelo, '#6a4a3a', .3 * (j % 2)), 23)
                self.mancha([(-20, 84), (20, 84), (15, 108), (-15, 108)], pelo)
            parpadeo = self.t % 3.1 > 2.97
            m = mira * 9
            for s in (-1, 1):
                ex = s * 38 + m
                if animo == 'dormido' or parpadeo:
                    self.trazo(arco(ex, 2, 18, 12, 15, 150), tinta, 8)
                else:
                    g = 1.25 if animo == 'sorpresa' else 1
                    self.elipse(ex, 2, 20 * g, 24 * g, '#ffffff', luz=False)
                    self.circulo(ex + mira * 7, 5, 11, tinta, luz=False)
                    self.circulo(ex + mira * 7 + 4, 0, 4, '#ffffff', luz=False)
                    if animo in ('triste', 'cansado'):
                        with self.recorte(skia.Path().addOval(skia.Rect.MakeLTRB(ex - 22, -24, ex + 22, 28))):
                            self.rect(ex - 24, -30, 48, 30, oscuro(piel, .12), luz=False)
                ceja = {'feliz': (-40, -38), 'sorpresa': (-58, -56), 'serio': (-26, -38), 'neutro': (-36, -35), 'dormido': (-30, -26)}.get(animo, (-42, -28))
                self.trazo(curva([(ex - s * 18, ceja[0]), (ex, min(ceja) - 5), (ex + s * 20, ceja[1])]), pelo, 10)
                self.circulo(s * 62, 40, 17, '#ff6f7d', alfa=.28, luz=False)
            if habla > .15:
                self.elipse(m, 58, 20, 7 + 17 * habla, '#5a1526', luz=False)
            elif animo == 'feliz':
                self.trazo(arco(m, 40, 32, 26, 20, 140), tinta, 8)
            elif animo == 'sorpresa':
                self.elipse(m, 62, 15, 20, '#5a1526', luz=False)
            elif animo == 'dormido':
                self.elipse(m, 60, 11, 8 + 3 * math.sin(self.t * 2), '#5a1526', luz=False)
            elif animo in ('serio', 'neutro'):
                self.trazo([(m - 22, 58), (m + 22, 58)], tinta, 8)
            else:
                self.trazo(arco(m, 74, 28, 20, 200, 140), tinta, 8)

    def zetas(self, x, y, tam=70, color='#cdbcff'):
        for j in range(3):
            u = (self.t * .45 + j / 3) % 1
            with self.grupo(x + 90 * u + 14 * math.sin(u * 9), y - 230 * u, .5 + .7 * u, 10 * math.sin(u * 7), alfa=math.sin(u * math.pi)):
                self.texto('Z', 0, 0, tam, color)


# ---------------------------------------------------------------- caminos

def camino(puntos, cerrado=False):
    c = skia.Path()
    c.moveTo(*puntos[0])
    for q in puntos[1:]:
        c.lineTo(*q)
    if cerrado:
        c.close()
    return c


def curva(puntos, cerrado=False):
    """Curva suave que pasa por todos los puntos."""
    n = len(puntos)
    if n < 3:
        return camino(puntos, cerrado)
    c = skia.Path()
    c.moveTo(*puntos[0])
    en = (lambda i: puntos[i % n]) if cerrado else (lambda i: puntos[limita_i(i, n)])
    for i in range(n if cerrado else n - 1):
        a, b, d, f = en(i - 1), en(i), en(i + 1), en(i + 2)
        c.cubicTo(b[0] + (d[0] - a[0]) / 6, b[1] + (d[1] - a[1]) / 6, d[0] - (f[0] - b[0]) / 6, d[1] - (f[1] - b[1]) / 6, *d)
    if cerrado:
        c.close()
    return c


def limita_i(i, n):
    return max(0, min(n - 1, i))


def arco(x, y, rx, ry, inicio, barrido):
    """Arco de elipse en grados (0 = derecha, en sentido horario)."""
    return skia.Path().addArc(skia.Rect.MakeLTRB(x - rx, y - ry, x + rx, y + ry), inicio, barrido)


def curva_taza():
    c = skia.Path()
    c.moveTo(-190, -300)
    c.cubicTo(-186, -120, -165, 0, -90, 0)
    c.lineTo(90, 0)
    c.cubicTo(165, 0, 186, -120, 190, -300)
    c.cubicTo(150, -245, -150, -245, -190, -300)
    c.close()
    return c
