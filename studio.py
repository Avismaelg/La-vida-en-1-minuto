"""AviTech Studio AI: servidor local del editor y línea de comandos. El motor de video está en motor.py."""
import argparse, hashlib, io, json, os, re, sys, threading, unicodedata, uuid, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from PIL import Image
import motor
from noticias import api as noticias

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'outputs'
SAMPLE = ROOT / 'projects' / 'mis-cheles.json'
PUERTO = int(os.environ.get('AVITECH_PUERTO', 8765))
MAX_MEDIA = 60 * 1024 * 1024
JOBS = {}
CERROJO = threading.Lock()
TIPOS = {'.mp4': 'video/mp4', '.srt': 'application/x-subrip', '.vtt': 'text/vtt; charset=utf-8', '.txt': 'text/plain; charset=utf-8', '.md': 'text/plain; charset=utf-8', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
         '.webp': 'image/webp', '.mp3': 'audio/mpeg', '.wav': 'audio/wav', '.m4a': 'audio/mp4', '.aac': 'audio/aac', '.ogg': 'audio/ogg',
         '.opus': 'audio/ogg', '.webm': 'audio/webm', '.flac': 'audio/flac'}


def slug(t, n=40):
    t = unicodedata.normalize('NFKD', t).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', '-', t).strip('-')[:n].strip('-') or 'video'


def guardar_media(nombre, datos):
    """Comprueba que el archivo sea una imagen o un audio legible y lo guarda en media/."""
    ext = Path(nombre).suffix.lower()
    if ext not in motor.IMAGENES + motor.AUDIOS:
        raise ValueError('Formato no admitido. Imágenes: PNG, JPG o WebP. Audio: MP3, WAV, M4A, AAC, OGG, OPUS, WebM o FLAC.')
    destino = motor.MEDIA / f'{slug(Path(nombre).stem)}-{hashlib.sha256(datos).hexdigest()[:8]}{ext}'
    if not destino.exists():
        if ext in motor.IMAGENES:
            try:
                with Image.open(io.BytesIO(datos)) as im:
                    im.load()
            except Exception:
                raise ValueError('La imagen está dañada o no se puede leer.')
            destino.write_bytes(datos)
        else:
            destino.write_bytes(datos)
            try:
                motor.run([motor.ffmpeg(), '-v', 'error', '-i', str(destino), '-map', '0:a:0', '-t', '1', '-f', 'null', '-'])
            except RuntimeError:
                destino.unlink()
                raise ValueError('El archivo no contiene un audio que se pueda leer.')
    return {'file': destino.name}


def template(brand, idea):
    p = json.loads(SAMPLE.read_text(encoding='utf-8'))
    p.update(brand=brand[:35], title=idea[:65], voice='none', phone={})
    textos = [(idea[:105], '', idea[:200]),
              ('¿Qué problema quieres resolver?', 'Describe el dolor de tu audiencia', 'Identifica el problema principal de tu cliente.'),
              (f'Conoce {brand}'[:105], 'Presenta tu solución', 'Explica aquí cómo tu producto resuelve ese problema.'),
              ('Beneficios que importan', 'Incluye una ventaja comprobable', 'Describe el beneficio principal de tu producto.'),
              ('Da el siguiente paso', 'Escríbenos hoy', 'Agrega tu llamada a la acción.')]
    for s, (titular, detalle, narracion) in zip(p['scenes'], textos):
        s.update(headline=titular, detail=detalle, narration=narracion)
    return p


def iniciar_render(data):
    p = motor.validate(data['project'])
    solo = data.get('only')
    solo = None if solo is None else int(solo)
    jid = uuid.uuid4().hex[:8]
    with CERROJO:
        if any(j['status'] == 'rendering' for j in JOBS.values()):
            raise ValueError('Hay una exportación en curso.')
        job = JOBS[jid] = {'status': 'rendering', 'progress': 0, 'cancel': False}
    if solo is not None:  # las pruebas de escena no se acumulan
        for f in OUT.glob('prueba-escena-*'):
            try:
                f.unlink()
            except OSError:
                pass
    nombre = f"{'prueba-escena' if solo is not None else slug(p['title'])}-{jid}"

    def progreso(x):
        if job['cancel']:
            raise motor.Cancelado()
        job['progress'] = round(x, 1)

    def trabajo():
        try:
            motor.render(p, OUT / f'{nombre}.mp4', data.get('width', 720), data.get('fps', 24), progreso, solo)
            job.update(status='done', url=f'/outputs/{nombre}.mp4', srt=f'/outputs/{nombre}.srt')
        except motor.Cancelado:
            job.update(status='cancelled')
        except Exception as e:
            job.update(status='error', error=str(e) or type(e).__name__)
    threading.Thread(target=trabajo, daemon=True).start()
    return {'id': jid}


class Servidor(ThreadingHTTPServer):
    allow_reuse_address = False  # en Windows evitaría detectar que ya está abierto
    daemon_threads = True


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def local(self):
        """Solo atiende al propio editor: otra página web no puede usar este servidor."""
        puerto = self.server.server_address[1]
        hosts = (f'127.0.0.1:{puerto}', f'localhost:{puerto}')
        origen = self.headers.get('Origin')
        return self.headers.get('Host') in hosts and (origen is None or origen in [f'http://{h}' for h in hosts])

    def send(self, data, kind='application/json', status=200):
        if isinstance(data, dict):
            data = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(data)

    def archivo(self, f):
        """Envía un archivo; admite Range para poder adelantar el video en el navegador."""
        total = f.stat().st_size
        ini, fin, estado = 0, total - 1, 200
        m = re.fullmatch(r'bytes=(\d*)-(\d*)', self.headers.get('Range', ''))
        if m and (m[1] or m[2]):
            if m[1]:
                ini, fin = int(m[1]), min(fin, int(m[2])) if m[2] else fin
            else:
                ini = max(0, total - int(m[2]))
            estado = 206
            if ini > fin:
                self.send_response(416)
                self.send_header('Content-Range', f'bytes */{total}')
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
        self.send_response(estado)
        self.send_header('Content-Type', TIPOS[f.suffix])
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Content-Length', str(fin - ini + 1))
        if estado == 206:
            self.send_header('Content-Range', f'bytes {ini}-{fin}/{total}')
        self.end_headers()
        with f.open('rb') as r:
            r.seek(ini)
            resta = fin - ini + 1
            while resta > 0 and (b := r.read(min(65536, resta))):
                self.wfile.write(b)
                resta -= len(b)

    def do_GET(self):
        path = urlparse(self.path).path
        try:
            if not self.local():
                return self.send({'error': 'Origen no permitido'}, status=403)
            if path == '/':
                return self.send((ROOT / 'web' / 'index.html').read_bytes(), 'text/html; charset=utf-8')
            if path == '/api/sample':
                return self.send(SAMPLE.read_bytes())
            if path.startswith('/api/job/'):
                return self.send(JOBS.get(path.split('/')[-1], {'status': 'error', 'error': 'La exportación ya no existe.'}))
            if path == '/noticias':
                return self.send(noticias.PAGINA.read_bytes(), 'text/html; charset=utf-8')
            if path.startswith('/api/noticias/'):
                return self.noticias(path)
            m = re.fullmatch(r'/(outputs|media)/([A-Za-z0-9_-]+\.[a-z0-9]{2,5})', path)
            if m:
                f = (OUT if m[1] == 'outputs' else motor.MEDIA) / m[2]
                if f.suffix in TIPOS and f.is_file():
                    return self.archivo(f)
            self.send({'error': 'No encontrado'}, status=404)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def noticias(self, path):
        q = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
        try:
            r = noticias.get(path.split('/')[-1], q)
        except (KeyError, FileNotFoundError):
            return self.send({'error': 'No encontrado'}, status=404)
        except (ValueError, RuntimeError) as e:
            return self.send({'error': str(e)}, status=400)
        if isinstance(r, Path):
            return self.archivo(r)
        return self.send(*r) if isinstance(r, tuple) else self.send(r)

    def do_POST(self):
        try:
            if not self.local():
                return self.send({'error': 'Origen no permitido'}, status=403)
            url = urlparse(self.path)
            size = int(self.headers.get('Content-Length', '0'))
            if size > (MAX_MEDIA if url.path == '/api/media' else 3000000 if url.path.startswith('/api/noticias/') else 150000):
                self.close_connection = True
                return self.send({'error': 'El archivo supera el límite de 60 MB.' if url.path == '/api/media' else 'Solicitud demasiado grande'}, status=413)
            cuerpo = self.rfile.read(size)
            if url.path == '/api/media':
                return self.send(guardar_media(parse_qs(url.query).get('name', [''])[0], cuerpo))
            data = json.loads(cuerpo)
            if url.path.startswith('/api/noticias/') and url.path.split('/')[-1] in noticias.HACER:
                r = noticias.post(url.path.split('/')[-1], data)
                return self.send(*r) if isinstance(r, tuple) else self.send(r)
            if url.path == '/api/template':
                return self.send(template(str(data['brand']), str(data['idea'])))
            if url.path == '/api/preview':
                buf = io.BytesIO()
                motor.vista_previa(data['project'], int(data['index'])).save(buf, 'PNG', compress_level=1)
                return self.send(buf.getvalue(), 'image/png')
            if url.path == '/api/render':
                return self.send(iniciar_render(data))
            if url.path == '/api/cancel':
                if data.get('id') in JOBS:
                    JOBS[data['id']]['cancel'] = True
                return self.send({'ok': True})
            self.send({'error': 'No encontrado'}, status=404)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception as e:
            self.send({'error': str(e) or type(e).__name__}, status=400)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--render')
    parser.add_argument('--output', default='outputs/demo.mp4')
    parser.add_argument('--width', type=int, default=720)
    parser.add_argument('--fps', type=int, default=24)
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('--noticias', action='store_true', help='abre el panel del noticiero')
    a = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    motor.MEDIA.mkdir(exist_ok=True)
    if a.render:
        dest = Path(a.output).resolve()
        dest.parent.mkdir(parents=True, exist_ok=True)
        motor.render(json.loads(Path(a.render).read_text(encoding='utf-8')), dest, a.width, a.fps, lambda p: print(f'\rRender {p:.0f}%', end='', flush=True))
        print('\n' + str(dest))
    else:
        url = f'http://127.0.0.1:{PUERTO}'
        abrir = url + ('/noticias' if a.noticias else '')
        try:
            server = Servidor(('127.0.0.1', PUERTO), Handler)
        except OSError:
            print(f'AviTech Studio AI ya está abierto en {url} (o el puerto {PUERTO} está ocupado).')
            if not a.no_browser:
                webbrowser.open(abrir)
            sys.exit(1)
        noticias.iniciar()
        print(f'AviTech Studio AI: {url}\nNoticiero: {url}/noticias\nDeja esta ventana abierta mientras lo uses.')
        if not a.no_browser:
            webbrowser.open(abrir)
        server.serve_forever()
