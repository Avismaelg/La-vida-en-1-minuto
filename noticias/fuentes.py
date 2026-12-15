"""Catálogo inicial de fuentes, comprobado el 15-dic-2026. Después manda la tabla news_sources.

metodo: rss, sitemap (sitemap de Google News) o ninguno. Las inactivas explican en la nota por qué no se consultan.
«confianza» es un punto de partida editorial configurable, no una calificación oficial de ningún medio.
"""
from . import base

_F = [
    ('diario-libre', 'Diario Libre', 'medio', 'rss', 'https://www.diariolibre.com/rss/portada.xml', 82, ''),
    ('listin', 'Listín Diario', 'medio', 'sitemap', 'https://listindiario.com/sitemap-google-news.xml', 82, 'Sin RSS; se usa su sitemap de noticias.'),
    ('sin', 'Noticias SIN', 'medio', 'rss', 'https://noticiassin.com/feed/', 80, ''),
    ('cdn', 'CDN', 'medio', 'rss', 'https://cdn.com.do/feed/', 78, ''),
    ('acento', 'Acento', 'medio', 'sitemap', 'https://acento.com.do/sitemaps/sitemaps-googlenews.xml', 78, 'Sin RSS; su sitemap trae pocas noticias a la vez.'),
    ('hoy', 'Hoy', 'medio', 'sitemap', 'https://hoy.com.do/sitemap-google-news.xml', 80, 'El RSS antiguo redirige en bucle; se usa su sitemap de noticias.'),
    ('el-caribe', 'El Caribe', 'medio', 'sitemap', 'https://www.elcaribe.com.do/news-sitemap.xml', 78, ''),
    ('n-digital', 'N Digital', 'medio', 'rss', 'https://n.com.do/feed/', 75, ''),
    ('nuevo-diario', 'El Nuevo Diario', 'medio', 'rss', 'https://elnuevodiario.com.do/feed/', 72, ''),
    ('diario-digital', 'Diario Digital RD', 'medio', 'rss', 'https://diariodigital.com.do/feed/', 68, ''),
    ('el-nacional', 'El Nacional', 'medio', 'ninguno', 'https://elnacional.com.do/feed/', 76, 'Su robots.txt no permite consultar el feed.'),
    ('telemicro', 'Noticias Telemicro', 'medio', 'ninguno', 'https://telemicro.com.do/', 70, 'No ofrece un feed de noticias legible.'),
    ('presidencia', 'Presidencia de la República', 'oficial', 'rss', 'https://presidencia.gob.do/rss.xml', 90, ''),
    ('mem', 'Ministerio de Energía y Minas', 'oficial', 'rss', 'https://mem.gob.do/feed/', 90, ''),
    ('sb', 'Superintendencia de Bancos', 'oficial', 'rss', 'https://sb.gob.do/rss', 92, ''),
    ('pgr', 'Procuraduría General de la República', 'oficial', 'rss', 'https://pgr.gob.do/feed/', 90, ''),
    ('senado', 'Senado de la República', 'oficial', 'rss', 'https://www.senadord.gob.do/feed/', 90, ''),
    ('diputados', 'Cámara de Diputados', 'oficial', 'rss', 'https://www.camaradediputados.gob.do/feed/', 90, ''),
    ('indomet', 'INDOMET', 'oficial', 'rss', 'https://indomet.gob.do/feed/', 93, ''),
    ('coe', 'Centro de Operaciones de Emergencias', 'oficial', 'rss', 'https://coe.gob.do/index.php?format=feed&type=rss', 92, ''),
    ('dgcp', 'Dirección General de Contrataciones Públicas', 'oficial', 'rss', 'https://www.dgcp.gob.do/feed/', 90, ''),
    ('bcrd', 'Banco Central', 'oficial', 'ninguno', 'https://www.bancentral.gov.do/', 93, 'No ofrece RSS ni sitemap. Usa la importación manual de enlaces.'),
    ('one', 'Oficina Nacional de Estadística', 'oficial', 'ninguno', 'https://www.one.gob.do/', 93, 'Responde 403 a lectores automáticos; no se intenta evadir.'),
    ('dgii', 'Dirección General de Impuestos Internos', 'oficial', 'ninguno', 'https://dgii.gov.do/', 92, 'No ofrece un feed de noticias legible.'),
    ('hacienda', 'Ministerio de Hacienda', 'oficial', 'ninguno', 'https://www.hacienda.gob.do/feed/', 90, 'Su robots.txt no permite consultar el feed.'),
    ('sie', 'Superintendencia de Electricidad', 'oficial', 'ninguno', 'https://sie.gob.do/', 92, 'Responde 403 a lectores automáticos; no se intenta evadir.'),
    ('jce', 'Junta Central Electoral', 'oficial', 'ninguno', 'https://jce.gob.do/', 92, 'No ofrece un feed de noticias legible.'),
    ('prodominicana', 'ProDominicana', 'oficial', 'ninguno', 'https://prodominicana.gob.do/', 88, 'No ofrece RSS ni sitemap.'),
    ('manual', 'Enlace añadido a mano', 'manual', 'ninguno', '', 55, 'Para sitios que no están en el catálogo.'),
]


def sembrar():
    with base.abrir() as c:
        for i, n, t, m, u, conf, nota in _F:
            c.execute('INSERT OR IGNORE INTO news_sources(id,nombre,tipo,metodo,url,confianza,activa,nota) VALUES(?,?,?,?,?,?,?,?)', (i, n, t, m, u, conf, int(m != 'ninguno'), nota))
