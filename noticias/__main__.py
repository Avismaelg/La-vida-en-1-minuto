"""El noticiero sin el panel:

  python -m noticias actualizar            recopila y agrupa
  python -m noticias priorizar             valora con la IA editorial
  python -m noticias lista                 las mejores noticias, con su número
  python -m noticias producir 50           video completo de la noticia 50 (queda pendiente de revisión)
  python -m noticias producir 50 rapida    igual, con otro formato
"""
import json, sys
from . import analisis, api, base, cola, produccion


def correr(tipo, datos=None, pid=None):
    j = base.fila('SELECT * FROM render_jobs WHERE id=?', cola.poner(tipo, datos, pid))
    base.hacer("UPDATE render_jobs SET estado='en_curso', intentos=1, inicio=? WHERE id=?", base.ahora(), j['id'])
    cola.ejecutar(j)
    r = base.fila('SELECT * FROM render_jobs WHERE id=?', j['id'])
    print(f"{cola.TAREAS[tipo][0]}: {r['estado']} en {r['segundos']} s\n{r['mensaje']}")
    return r['estado'] == 'hecho'


def main(a):
    sys.stdout.reconfigure(encoding='utf-8')
    api.preparar()
    if a and a[0] in ('actualizar', 'priorizar'):
        return correr(a[0])
    if a and a[0] == 'lista':
        for x in analisis.grupos(limite=20):
            print(f"{x['id']:>5}  {x['total'] or 0:>5}  {x['estado']:<13} {x['categoria']:<20} {x['titulo'][:90]}  ({x['fuentes']})")
        return True
    if len(a) in (2, 3) and a[0] == 'producir' and a[1].isdigit():
        pid = produccion.crear([int(a[1])], *a[2:])
        ok = correr('producir', {'proyecto': pid}, pid)
        print(json.dumps({'proyecto': pid, 'carpeta': str(produccion.VIDEOS / produccion.proyecto(pid)['carpeta'] / 'salida')}, ensure_ascii=False))
        return ok
    print(__doc__)
    return False


sys.exit(0 if main(sys.argv[1:]) else 1)
