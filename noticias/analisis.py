"""Clasifica, agrupa por acontecimiento, detecta copias y puntúa. Todo con reglas: funciona sin IA."""
import json, math, re, unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from functools import lru_cache
from . import base

CATEGORIAS = {
    'Política': 'partido prm pld fp fuerza del pueblo elecciones candidato candidatura senador diputado congreso senado camara ley proyecto de ley oposicion jce primarias politica reforma constitucional gabinete presidente abinader leonel danilo',
    'Economía': 'economia economico inflacion pib crecimiento exportaciones importaciones aranceles combustible combustibles gasolina precios canasta comercio zonas francas industria produccion presupuesto deuda recaudacion mipymes',
    'Finanzas': 'banco bancos banca central tasa de interes dolar divisas bolsa credito prestamos ahorro fideicomiso bonos remesas tarjetas afp pensiones financiero',
    'Seguridad ciudadana': 'policia policial arrestan apresan detenido muerto muertos asesinato homicidio robo asalto atraco disparos tiroteo herido dncd droga cocaina fiscalia ministerio publico tribunal prision coercion fraude corrupcion accidente choque victima feminicidio carcel juicio condena estafa pn',
    'Infraestructura': 'carretera autopista puente metro teleferico obra obras construccion mopc viviendas acueducto presa paso a desnivel avenida puerto aeropuerto tapones transito intrant monorriel infraestructura',
    'Educación': 'educacion escuela escuelas estudiantes maestros profesores adp minerd universidad uasd inicial aulas docencia becas infotep alumnos',
    'Salud': 'salud hospital hospitales medicos medico enfermedad dengue vacuna vacunas paciente pacientes sns senasa ars cancer clinica epidemia virus covid influenza leptospirosis medicamentos',
    'Tecnología': 'tecnologia digital inteligencia artificial internet ciberseguridad ciberdelincuencia software app aplicacion datos redes 5g indotel telefonia innovacion startup semiconductores robot',
    'Energía': 'energia electrica electricidad edes apagones apagon edeeste edesur edenorte generacion termoelectrica solar punta catalina megavatios mw kilovatios minas mineria barrick renovables petroleo',
    'Medioambiente': 'medio ambiente ambiental clima lluvias lluvia vaguada huracan tormenta onda tropical frente frio indomet onamet coe inundaciones sargazo forestal contaminacion reciclaje parque nacional temperaturas alerta verde amarilla sismo temblor oleaje',
    'Empleo': 'empleo empleos vacantes trabajadores salario salarios sueldo laboral desempleo feria de empleo ministerio de trabajo contratacion regalia',
    'Inversiones': 'inversion inversiones inversionistas prodominicana capital extranjera proyecto turistico millones inversion extranjera concesion alianza publico privada',
    'Turismo': 'turismo turistas turistica hotel hoteles cruceros punta cana mitur visitantes playa vuelos aerolinea',
    'Deportes': 'beisbol lidom licey aguilas escogido tigres estrellas gigantes toros baloncesto futbol mlb grandes ligas jonron pelotero juegos torneo campeon boxeo atleta atletas judo voleibol nba mundial copa',
    'Entretenimiento': 'musica cantante concierto pelicula cine artista artistas merengue bachata urbano dembow farandula premios soberano actriz actor show navidad festival miss',
}
SECCIONES = {'deporte': 'Deportes', 'beisbol': 'Deportes', 'polideportivo': 'Deportes', 'econom': 'Economía', 'dinero': 'Economía', 'negocio': 'Economía', 'finanza': 'Finanzas', 'politic': 'Política', 'salud': 'Salud', 'educaci': 'Educación', 'tecnolog': 'Tecnología',
             'turismo': 'Turismo', 'entretenimiento': 'Entretenimiento', 'espectaculo': 'Entretenimiento', 'farandula': 'Entretenimiento', 'policial': 'Seguridad ciudadana', 'justicia': 'Seguridad ciudadana', 'sucesos': 'Seguridad ciudadana', 'medio ambiente': 'Medioambiente', 'medioambiente': 'Medioambiente'}
FUERA = ('internacional', 'mundo', 'globales', 'el mundo', 'america latina', 'estados unidos', 'usa', 'europa', 'haiti', 'bbc')
OPINION = ('opinion', 'puntos de vista', 'editorial', 'columna', 'firmas', 'blog', 'lecturas', 'en directo', 'caricatura', 'impreso')
RUTINA = r'(opinion|editorial|columna|edicion impresa|agenda pais|guia deportiva|horoscopo|loteria|efemerides)\b|listin diario \d'  # no son noticias
NACIONAL = 'Actualidad nacional'
INTERNACIONAL = 'Noticias internacionales'
TODAS = [NACIONAL, *CATEGORIAS, INTERNACIONAL]

# provincia: (capital, latitud, longitud)
PROVINCIAS = {
    'Distrito Nacional': ('Santo Domingo de Guzmán', 18.47, -69.90), 'Santo Domingo': ('Santo Domingo Este', 18.50, -69.80), 'Santiago': ('Santiago de los Caballeros', 19.45, -70.70), 'La Vega': ('La Vega', 19.22, -70.53),
    'San Cristóbal': ('San Cristóbal', 18.42, -70.11), 'Puerto Plata': ('Puerto Plata', 19.78, -70.69), 'Duarte': ('San Francisco de Macorís', 19.30, -70.25), 'La Altagracia': ('Higüey', 18.62, -68.71),
    'La Romana': ('La Romana', 18.43, -68.97), 'San Pedro de Macorís': ('San Pedro de Macorís', 18.46, -69.31), 'Espaillat': ('Moca', 19.39, -70.52), 'San Juan': ('San Juan de la Maguana', 18.81, -71.23),
    'Azua': ('Azua de Compostela', 18.45, -70.73), 'Barahona': ('Santa Cruz de Barahona', 18.21, -71.10), 'Monseñor Nouel': ('Bonao', 18.94, -70.41), 'Monte Plata': ('Monte Plata', 18.81, -69.78),
    'Peravia': ('Baní', 18.28, -70.33), 'Valverde': ('Mao', 19.55, -71.08), 'Sánchez Ramírez': ('Cotuí', 19.05, -70.15), 'María Trinidad Sánchez': ('Nagua', 19.38, -69.85), 'Monte Cristi': ('San Fernando de Monte Cristi', 19.85, -71.64),
    'Samaná': ('Santa Bárbara de Samaná', 19.21, -69.34), 'Hato Mayor': ('Hato Mayor del Rey', 18.76, -69.26), 'El Seibo': ('Santa Cruz de El Seibo', 18.77, -69.04), 'Hermanas Mirabal': ('Salcedo', 19.38, -70.42),
    'Bahoruco': ('Neiba', 18.48, -71.42), 'Dajabón': ('Dajabón', 19.55, -71.70), 'Elías Piña': ('Comendador', 18.88, -71.70), 'Independencia': ('Jimaní', 18.49, -71.85), 'San José de Ocoa': ('San José de Ocoa', 18.55, -70.51),
    'Santiago Rodríguez': ('San Ignacio de Sabaneta', 19.48, -71.34), 'Pedernales': ('Pedernales', 18.04, -71.74)}
MUNICIPIOS = {'Santo Domingo Este': 'Santo Domingo', 'Santo Domingo Norte': 'Santo Domingo', 'Santo Domingo Oeste': 'Santo Domingo', 'Boca Chica': 'Santo Domingo', 'Los Alcarrizos': 'Santo Domingo', 'Villa Mella': 'Santo Domingo', 'Pedro Brand': 'Santo Domingo',
              'Bonao': 'Monseñor Nouel', 'Higüey': 'La Altagracia', 'Punta Cana': 'La Altagracia', 'Bávaro': 'La Altagracia', 'Verón': 'La Altagracia', 'Moca': 'Espaillat', 'Baní': 'Peravia', 'Nagua': 'María Trinidad Sánchez', 'Cotuí': 'Sánchez Ramírez', 'Mao': 'Valverde',
              'San Francisco de Macorís': 'Duarte', 'Jarabacoa': 'La Vega', 'Constanza': 'La Vega', 'Sosúa': 'Puerto Plata', 'Cabarete': 'Puerto Plata', 'Las Terrenas': 'Samaná', 'Haina': 'San Cristóbal', 'Villa Altagracia': 'San Cristóbal', 'Neiba': 'Bahoruco',
              'Jimaní': 'Independencia', 'Salcedo': 'Hermanas Mirabal', 'Tamboril': 'Santiago', 'Licey al Medio': 'Santiago', 'Cabo Rojo': 'Pedernales', 'Comendador': 'Elías Piña', 'San Juan de la Maguana': 'San Juan'}
INSTITUCIONES = {'Policía Nacional': 'policia nacional|\\bpn\\b', 'Ministerio Público': 'ministerio publico', 'Procuraduría': 'procuraduria|\\bpgr\\b|\\bpepca\\b', 'Banco Central': 'banco central|\\bbcrd\\b', 'INDOMET': 'indomet|onamet', 'COE': '\\bcoe\\b',
                 'DGII': '\\bdgii\\b', 'JCE': '\\bjce\\b|junta central electoral', 'Presidencia': 'presidencia|presidente abinader|luis abinader', 'Senado': 'senado|senadores', 'Cámara de Diputados': 'camara de diputados|diputados', 'MINERD': 'minerd|ministerio de educacion',
                 'ADP': '\\badp\\b', 'Salud Pública': 'salud publica', 'SNS': '\\bsns\\b|servicio nacional de salud', 'MOPC': '\\bmopc\\b|obras publicas', 'EDES': '\\bedes\\b|edeeste|edesur|edenorte', 'Migración': 'direccion general de migracion|\\bdgm\\b', 'DNCD': '\\bdncd\\b',
                 'Tribunal Constitucional': 'tribunal constitucional|^tc\\b', 'Suprema Corte': 'suprema corte|\\bscj\\b', 'Ministerio de Trabajo': 'ministerio de trabajo', 'Superintendencia de Bancos': 'superintendencia de bancos', 'INTRANT': '\\bintrant\\b|\\bdigesett\\b', 'LIDOM': '\\blidom\\b'}
VACIAS = set('a al ante asi aun aunque bajo cada como con contra cual cuando de del desde donde dos durante e el ella ellos en entre era es esa ese eso esta este esto estos estas fue fueron ha han hasta hay la las le les lo los mas me mi muy ni no nos o otra otro para pero por porque que quien se sea segun ser si sin sobre son su sus tambien tan tras un una uno unos unas y ya tiene tienen hace hacia dice dijo asegura afirma anuncia informa pide nuevo nueva hoy ayer rd dominicana dominicano dominicanos republica pais video fotos'.split())
DELICADAS = {'menores': r'\bmenor(es)? de edad\b|\bnin[oa]s?\b|\badolescente', 'victimas': r'\bmuert[oa]s?\b|\bvictimas?\b|\basesin|\bfeminicid|\bfallec|\bcadaver', 'acusacion': r'\bacusad|\bimputad|\bpresunt|\bsupuest|\bsospechos|\bcoercion|\bfraude|\bcorrupcion|\barrest|\bdetenid'}
SITIO = r'dominican|\brd\b|abinader|santo domingo|quisquey'


@lru_cache(maxsize=20000)
def plano(t):
    return ''.join(c for c in unicodedata.normalize('NFKD', t.lower()) if not unicodedata.combining(c))


def raices(t):
    """Palabras con significado, recortadas a su raíz aproximada; los números se conservan completos."""
    return [w if w[0].isdigit() else w[:6] for w in re.findall(r'\d[\d.,]*\d|\w+', plano(t)) if w not in VACIAS and (len(w) > 2 or w.isdigit())]


def _busca(lista, t):
    return next((x for x in lista if re.search(r'\b' + re.escape(plano(x)) + r'\b', t)), None)


def lugar(titular, resumen=''):
    """(provincia, municipio): primero el titular; el resumen solo si el titular no dice nada."""
    r = _lugar(titular)
    return r if r[0] else _lugar(re.sub(r'^\W*santo domingo[^a-z]{1,12}', ' ', plano(resumen[:400])))  # «Santo Domingo.-» es desde dónde se escribe


def _lugar(t):
    """«Santiago» de Chile o de Cuba no cuenta."""
    t = re.sub(r'santiago de (chile|cuba|compostela)|juan santiago|duarte (?=\w+,)', ' ', plano(t))
    m = _busca(MUNICIPIOS, t)
    if m:
        return MUNICIPIOS[m], m
    candidatas = [p for p in sorted(PROVINCIAS, key=len, reverse=True) if p not in ('Independencia', 'Duarte', 'San Juan', 'Santo Domingo', 'Peravia')]
    p = _busca(candidatas, t) or next((p for p in ('Independencia', 'Duarte', 'San Juan', 'Peravia') if re.search(r'provincia (de )?' + plano(p), t)), None)
    return p or ('Santo Domingo' if 'santo domingo' in t else None), None


_CLAVES = {c: [(k, re.compile(r'\b' + k + r'\b')) for k in ks.split()] for c, ks in CATEGORIAS.items()}


def clasificar(a):
    """(categoría, es_opinión). Manda la sección del medio; si no aclara, votan las palabras."""
    titulo, resto = plano(a['titular']), plano(a['resumen'] + ' ' + a['texto'][:1200])
    secs = [plano(s) for s in json.loads(a['secciones'])]
    opinion = any(re.search(r'\b' + o, s) for s in secs for o in OPINION) or bool(re.match(RUTINA, titulo))
    local = re.search(SITIO, titulo + ' ' + resto[:600]) or lugar(a['titular'], a['resumen'])[0]
    if any(s.startswith(f) for s in secs for f in FUERA) and not local:
        return INTERNACIONAL, opinion
    for s in secs:
        for k, c in SECCIONES.items():
            if k in s:
                return c, opinion
    votos = Counter()
    for c, ks in _CLAVES.items():
        votos[c] = sum((3 if r.search(titulo) else 0) + (1 if r.search(resto) else 0) for k, r in ks if k not in VACIAS and k not in ('punta', 'parque', 'nacional', 'central', 'capital', 'proyecto', 'paso', 'alerta', 'onda', 'frente', 'medio', 'fuerza', 'publico', 'privada', 'tropical', 'feria', 'interes', 'desnivel', 'general'))
    c, v = votos.most_common(1)[0]
    return (c if v >= 3 else NACIONAL), opinion


def entidades(t):
    p = plano(t)
    ins = [n for n, r in INSTITUCIONES.items() if re.search(r, p)]
    # Nombres propios: dos o más palabras con mayúscula que no abren la frase con un artículo.
    nombres = re.findall(r'(?<![.!?]\s)(?<!^)\b([A-ZÁÉÍÓÚÑ][a-záéíóúñü]+(?:\s+(?:de\s+la\s+|de\s+los\s+|de\s+|del\s+|y\s+)?[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+){1,3})', t)
    return ins + [n for n, _ in Counter(nombres).most_common(8) if plano(n) not in map(plano, ins)]


# ---------------------------------------------------------------- grupos

def _vector(a, idf):
    v = Counter()
    for w in raices(a['titular']):
        v[w] += 2
    for w in raices(a['resumen'][:400] or a['texto'][:400]):
        v[w] += .7
    v = {w: min(n, 3) * idf.get(w, 1) for w, n in v.items()}
    n = math.sqrt(sum(x * x for x in v.values())) or 1
    return {w: x / n for w, x in v.items()}


def _coseno(a, b):
    if len(a) > len(b):
        a, b = b, a
    return sum(x * b.get(w, 0) for w, x in a.items())


def mismo_hecho(a, b, va, vb):
    """Dos notas cuentan lo mismo si comparten bastante peso y al menos tres raíces, dos de ellas en los titulares."""
    ta, tb = set(raices(a['titular'])), set(raices(b['titular']))
    comunes = ta & tb
    if len(comunes) < 2 or len(set(va) & set(vb)) < 3:
        return False
    corto = len(comunes) / max(1, min(len(ta), len(tb)))
    return _coseno(va, vb) >= (.34 if corto >= .5 else .46)


def es_copia(a, b):
    """Texto casi idéntico (nota de agencia o de prensa reproducida): no vale como fuente independiente."""
    if plano(a['titular']) == plano(b['titular']) and a['source_id'] != b['source_id'] and len(raices(a['titular'])) > 4:
        return True  # titular calcado: casi siempre el mismo cable
    f = lambda t: {tuple(w[i:i + 5]) for w in [re.findall(r'\w+', plano(t))[:400]] for i in range(len(w) - 4)}
    x, y = (f(z['texto'] if len(z['texto']) > 300 else z['resumen']) for z in (a, b))
    return min(len(x), len(y)) >= 15 and len(x & y) / min(len(x), len(y)) > .6


def procesar(avisa=lambda x, t: None):
    """Clasifica lo nuevo y lo une a un acontecimiento existente de los últimos 4 días, o crea uno."""
    desde = (datetime.now(base.RD) - timedelta(days=4)).isoformat()
    nuevas = base.filas('SELECT * FROM news_articles WHERE categoria IS NULL ORDER BY COALESCE(publicado,recopilado), id')
    viejas = base.filas("SELECT a.* FROM news_articles a WHERE categoria IS NOT NULL AND cluster_id IS NOT NULL AND COALESCE(publicado,recopilado)>?", desde)
    todas = viejas + nuevas
    df = Counter(w for a in todas for w in set(raices(a['titular'] + ' ' + a['resumen'][:400])))
    idf = {w: math.log((len(todas) + 1) / (n + .5)) for w, n in df.items()}
    indice, vec, porid = defaultdict(set), {}, {a['id']: a for a in todas}
    for a in viejas:
        vec[a['id']] = _vector(a, idf)
        for w in set(raices(a['titular'])):
            indice[w].add(a['id'])
    tocados = set()
    with base.abrir() as c:
        for j, a in enumerate(nuevas):
            if j % 40 == 0:
                avisa(100 * j / len(nuevas), f'Agrupando {j} de {len(nuevas)}')
            cat, op = clasificar(a)
            t = f"{a['titular']}. {a['resumen']} {a['texto'][:1500]}"
            prov, mun = (None, None) if cat == INTERNACIONAL else lugar(a['titular'], a['resumen'])
            a.update(opinion=op, cluster_id=None, copia_de=None)
            va = vec[a['id']] = _vector(a, idf)
            if not op:
                votos = Counter(b for w in set(raices(a['titular'])) for b in indice[w] if len(indice[w]) < 60)
                mejor = max(((_coseno(va, vec[b]), b) for b, n in votos.items() if n >= 2 and mismo_hecho(a, porid[b], va, vec[b])), default=None)
                if mejor:
                    a['cluster_id'] = porid[mejor[1]]['cluster_id']
                    hermanas = [b for b in porid.values() if b.get('cluster_id') == a['cluster_id'] and b['id'] != a['id']]
                    a['copia_de'] = next((b['id'] for b in hermanas if es_copia(a, b)), None)
                else:
                    a['cluster_id'] = c.execute('INSERT INTO news_clusters(titulo,categoria,provincia,municipio,creado,actualizado) VALUES(?,?,?,?,?,?)', (a['titular'], cat, prov, mun, base.ahora(), base.ahora())).lastrowid
                tocados.add(a['cluster_id'])
                for w in set(raices(a['titular'])):
                    indice[w].add(a['id'])
            c.execute('UPDATE news_articles SET categoria=?,opinion=?,provincia=?,municipio=?,entidades=?,cluster_id=?,copia_de=? WHERE id=?',
                      (cat, int(op), prov, mun, json.dumps(entidades(t), ensure_ascii=False), a['cluster_id'], a['copia_de'], a['id']))
        for k in tocados:
            _resumir(c, k)
    return {'articulos': len(nuevas), 'acontecimientos': len(tocados)}


def _resumir(c, k):
    """Actualiza título, categoría, lugar y avisos del grupo. Si llega una nota nueva a algo ya verificado, pide revisarlo."""
    arts = c.execute('SELECT a.*, s.confianza, s.tipo FROM news_articles a JOIN news_sources s ON s.id=a.source_id WHERE cluster_id=? ORDER BY s.confianza DESC, a.id', (k,)).fetchall()
    if not arts:
        return
    voto = lambda campo: next((x for x, _ in Counter(a[campo] for a in arts if a[campo] and a[campo] != NACIONAL).most_common(1)), None)
    t = plano(' '.join(a['titular'] + ' ' + a['resumen'] for a in arts))
    previo = c.execute('SELECT banderas, estado FROM news_clusters WHERE id=?', (k,)).fetchone()
    b = {**json.loads(previo['banderas']), **{n: True for n, r in DELICADAS.items() if re.search(r, t)}}
    if previo['estado'] in ('verificada', 'parcial', 'no_verificada'):
        b['novedades'] = True
    c.execute('UPDATE news_clusters SET titulo=?, categoria=?, provincia=?, municipio=?, banderas=?, actualizado=? WHERE id=?',
              (arts[0]['titular'], voto('categoria') or NACIONAL, voto('provincia'), voto('municipio'), json.dumps(b), base.ahora(), k))


def revisar_copias(k):
    """Repite la detección con los textos completos. Entre copias queda como original la fuente oficial o la más antigua."""
    arts = base.filas("SELECT a.*, s.tipo FROM news_articles a JOIN news_sources s ON s.id=a.source_id WHERE cluster_id=? ORDER BY s.tipo='oficial' DESC, COALESCE(publicado,recopilado), a.id", k)
    with base.abrir() as c:
        for j, a in enumerate(arts):
            orig = next((b['id'] for b in arts[:j] if not b['copia_de'] and es_copia(a, b)), None)
            a['copia_de'] = orig
            c.execute('UPDATE news_articles SET copia_de=? WHERE id=?', (orig, a['id']))


def independientes(k):
    """Medios distintos que no copian a otro del grupo, y fuentes oficiales."""
    r = base.filas("SELECT DISTINCT a.source_id, s.tipo, s.confianza FROM news_articles a JOIN news_sources s ON s.id=a.source_id WHERE cluster_id=? AND opinion=0 AND copia_de IS NULL", k)
    return [x for x in r if x['tipo'] != 'oficial'], [x for x in r if x['tipo'] == 'oficial']


# ---------------------------------------------------------------- puntuación

BASE_IMPACTO = {'Seguridad ciudadana': 52, 'Salud': 66, 'Educación': 62, 'Energía': 66, 'Economía': 64, 'Finanzas': 56, 'Infraestructura': 58, 'Medioambiente': 60, 'Empleo': 66, 'Política': 54, 'Inversiones': 52, 'Tecnología': 46, 'Turismo': 46, 'Deportes': 30, 'Entretenimiento': 20, NACIONAL: 42, INTERNACIONAL: 30}
MASIVO = r'\b(todo el pais|nacional|millones|miles|poblacion|usuarios|familias|aumento|aumenta|sube|baja|alerta|ley|apagon|huelga|paro|emergencia|salario|precio|precios|gratis|suspend\w+|regalia)\b'
ATRAE = r'\b(record|historic\w+|primer[ao]?|polemica|rechaza\w*|denuncia\w*|critica\w*|sorprend\w+|millones|por que|como|quien|rompe|viral|reclama\w*|exige\w*|protesta\w*|gana|muere|cancela\w*)\b'
POSITIVA = r'\b(inaugura\w*|gana|premio|record|logra\w*|reconoc\w+|beca\w*|entrega\w*|crece|crecimiento|mejora\w*|rescata\w*|campeon\w*|dona\w*|avance\w*|oportunidad\w*|reduce)\b'
NEGATIVA = r'\b(muert\w+|muere|asesin\w+|crisis|fraude|accidente|herid\w+|denuncia\w*|robo|condena\w*|violencia|fallec\w+|acusa\w*|arrest\w*|rechaza\w*|apagon\w*)\b'
OPORTUNIDAD = r'\b(vacante\w*|feria de empleo\w*|empleos?|becas?|inversion(es)?|convocatoria\w*|financiamiento|mipymes|licitacion\w*|emprende\w*|zonas francas)\b'


def _horas(a):
    f = a['publicado'] or a['recopilado']
    return max(0, (datetime.now(base.RD) - datetime.fromisoformat(f)).total_seconds() / 3600)


def criterios(k, arts):
    """Seis valores de 0 a 100. Son estimaciones por reglas, explicables, no mediciones de audiencia."""
    t = plano(' '.join(a['titular'] + ' ' + a['resumen'][:500] for a in arts))
    medios = {a['source_id'] for a in arts if not a['copia_de']}
    oficial = any(a['tipo'] == 'oficial' for a in arts)
    tope = lambda x: round(max(0, min(100, x)))
    numeros = len(set(re.findall(r'\d[\d.,]*', ' '.join(a['titular'] for a in arts))))
    conf = max(a['confianza'] for a in arts)
    return {'impacto': tope(BASE_IMPACTO.get(k['categoria'], 42) + 7 * min(4, len(set(re.findall(MASIVO, t)))) + (8 if not k['provincia'] else 0)),
            'relevancia': tope((15 if k['categoria'] == INTERNACIONAL and not re.search(SITIO, t) else 48) + 13 * (len(medios) - 1) + (12 if oficial else 0) + (6 if re.search(SITIO, t) else 0)),
            'actualidad': tope(100 * .5 ** (min(_horas(a) for a in arts) / 24)),
            'interes': tope(34 + 11 * min(4, len(set(m if isinstance(m, str) else m[0] for m in re.findall(ATRAE, t)))) + 6 * (len(medios) - 1)),
            'confiabilidad': tope(conf * .62 + 12 * min(3, len(medios) - 1) + (14 if oficial else 0)),
            'audiovisual': tope(38 + 12 * min(2, numeros) + (14 if k['provincia'] else 0) + (14 if k['categoria'] in ('Economía', 'Finanzas', 'Infraestructura', 'Medioambiente', 'Energía', 'Deportes') else 0))}


def puntuar(ids=None, pesos=None):
    """Recalcula la puntuación. Conserva los criterios que haya ajustado la IA editorial, salvo los que dependen del tiempo y las fuentes."""
    pesos = pesos or base.ajustes()['pesos']
    ks = base.filas("SELECT * FROM news_clusters WHERE estado!='descartada'" + (f" AND id IN({','.join('?' * len(ids))})" if ids else ' AND actualizado>?'), *(ids or [(datetime.now(base.RD) - timedelta(days=5)).isoformat()]))
    arts = defaultdict(list)
    for a in base.filas('SELECT a.*, s.tipo, s.confianza FROM news_articles a JOIN news_sources s ON s.id=a.source_id WHERE cluster_id IS NOT NULL'):
        arts[a['cluster_id']].append(a)
    previos = {x['cluster_id']: x for x in base.filas('SELECT * FROM editorial_scores')}
    with base.abrir() as c:
        for k in ks:
            if not arts[k['id']]:
                continue
            cr, metodo, motivo = criterios(k, arts[k['id']]), 'reglas', ''
            p = previos.get(k['id'])
            if p and p['metodo'] == 'ia':
                viejo = json.loads(p['criterios'])
                cr.update({x: viejo[x] for x in ('impacto', 'relevancia', 'interes', 'audiovisual')})
                metodo, motivo = 'ia', p['motivo']
            guardar_puntos(c, k['id'], cr, pesos, metodo, motivo)
            t = plano(' '.join(a['titular'] + ' ' + a['resumen'][:300] for a in arts[k['id']]))
            b = json.loads(k['banderas'])
            if metodo == 'reglas':
                b['positiva'] = bool(re.search(POSITIVA, t)) and not re.search(NEGATIVA, t)
                b['oportunidad'] = bool(re.search(OPORTUNIDAD, t)) and k['categoria'] != INTERNACIONAL and not re.search(NEGATIVA, t)
                c.execute('UPDATE news_clusters SET banderas=? WHERE id=?', (json.dumps(b), k['id']))
    return len(ks)


def guardar_puntos(c, kid, cr, pesos, metodo, motivo):
    total = sum(cr[x] * pesos[x] for x in pesos) / sum(pesos.values())
    difusion = .5 * cr['interes'] + .25 * cr['audiovisual'] + .25 * cr['actualidad']
    c.execute('INSERT OR REPLACE INTO editorial_scores VALUES(?,?,?,?,?,?,?)', (kid, round(total, 1), json.dumps(cr), round(difusion, 1), metodo, motivo, base.ahora()))


# ---------------------------------------------------------------- listas para el panel

_VISTA = """SELECT k.*, e.total, e.difusion, e.criterios, e.metodo, e.motivo,
  (SELECT COUNT(DISTINCT source_id) FROM news_articles a WHERE a.cluster_id=k.id AND copia_de IS NULL) medios,
  (SELECT COUNT(*) FROM news_articles a WHERE a.cluster_id=k.id) notas,
  (SELECT MAX(COALESCE(publicado,recopilado)) FROM news_articles a WHERE a.cluster_id=k.id) fecha,
  (SELECT GROUP_CONCAT(DISTINCT s.nombre) FROM news_articles a JOIN news_sources s ON s.id=a.source_id WHERE a.cluster_id=k.id) fuentes,
  (SELECT resumen FROM news_articles a WHERE a.cluster_id=k.id ORDER BY LENGTH(resumen)>60 DESC, id LIMIT 1) resumen,
  (SELECT id FROM video_projects p WHERE p.cluster_id=k.id ORDER BY id DESC LIMIT 1) proyecto
  FROM news_clusters k LEFT JOIN editorial_scores e ON e.cluster_id=k.id"""


def _abrir_fila(x):
    return {**x, 'banderas': json.loads(x['banderas']), 'criterios': json.loads(x['criterios'] or '{}'), 'resumen': (x['resumen'] or '')[:420]}


def grupos(categoria='', provincia='', estado='', texto='', limite=60, dias=4):
    cond, p = ['fecha>?'], [(datetime.now(base.RD) - timedelta(days=dias)).isoformat()]
    for campo, v in (('categoria', categoria), ('provincia', provincia), ('estado', estado)):
        if v:
            cond.append(f'{campo}=?')
            p.append(v)
    if not estado:
        cond.append("estado!='descartada'")
    r = [_abrir_fila(x) for x in base.filas(f"SELECT * FROM ({_VISTA}) WHERE {' AND '.join(cond)} ORDER BY total DESC", *p)]
    if texto:
        r = [x for x in r if plano(texto) in plano(x['titulo'] + ' ' + x['resumen'])]
    return r[:limite]


def grupo(k):
    x = base.fila(_VISTA + ' WHERE k.id=?', k)
    if not x:
        raise ValueError('Esa noticia ya no existe.')
    return _abrir_fila(x)


def selecciones():
    """Las listas diarias del panel. Las alertas exigen verificación y las de difusión nunca sustituyen a la verificación."""
    g = grupos(limite=2000, dias=2)
    propias = [x for x in g if x['categoria'] != INTERNACIONAL]
    return {'importantes': g[:5], 'difusion': sorted(g, key=lambda x: -(x['difusion'] or 0))[:5],
            'economia': [x for x in g if x['categoria'] in ('Economía', 'Finanzas', 'Energía')][:5], 'positivas': [x for x in propias if x['banderas'].get('positiva')][:5],
            'oportunidades': [x for x in propias if x['banderas'].get('oportunidad') or x['categoria'] in ('Empleo', 'Inversiones')][:5],
            'alertas': [x for x in g if x['estado'] == 'verificada' and x['criterios'].get('actualidad', 0) >= 70 and x['criterios'].get('impacto', 0) >= 70][:5]}


def tendencias():
    """Temas que más medios distintos repiten en 48 horas frente a las 48 anteriores."""
    ahora = datetime.now(base.RD)
    cortes = [(ahora - timedelta(hours=h)).isoformat() for h in (48, 96)]
    ult, ant = defaultdict(set), defaultdict(set)
    for a in base.filas('SELECT source_id, entidades, COALESCE(publicado,recopilado) f FROM news_articles WHERE COALESCE(publicado,recopilado)>? AND opinion=0', cortes[1]):
        for e in json.loads(a['entidades']):
            (ult if a['f'] > cortes[0] else ant)[e].add(a['source_id'])
    return [{'tema': e, 'medios': len(s), 'antes': len(ant[e])} for e, s in sorted(ult.items(), key=lambda x: (-len(x[1]), x[0])) if len(s) > 1][:25]
