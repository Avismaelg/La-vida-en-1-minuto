# AviTech Studio AI

Estudio local de videos verticales. Responder en español. Tres formas de trabajar:

1. **Videos dibujados a medida (por chat):** skill `video`. Motor: `lienzo.py` (dibujo con Skia), `neon.py` (estilo de datos) y `pelicula.py` (voz, tiempos, efectos, subtítulos y exportación). Cada video vive en `videos/<tema>/`.
2. **Editor de anuncios con plantillas:** `iniciar.bat` → http://127.0.0.1:8765. Archivos: `studio.py` (servidor), `motor.py` (dibujo con Pillow, voz, mezcla) y `web/index.html`. `pelicula.py` reutiliza la voz y la mezcla de `motor.py`: si cambias una, prueba las dos.
3. **Noticiero (Pulso RD):** `noticiero.bat` → http://127.0.0.1:8765/noticias. Código en `noticias/`, panel en `web/noticias.html`, arquitectura en `docs/NEWS-ENGINE.md`. Por consola: `python -m noticias lista | actualizar | producir N`.

Python: `.venv\Scripts\python.exe` (no el del sistema).

## Marcas
`marcas/mis_cheles.py` tiene colores, logo, mascota y cierre de Mis Cheles; sirve para cerrar cualquier video con `mc.cierre(e)`. Cada marca nueva va en su propio archivo. No afirmes nada de un producto que no esté en su web o tienda.

## guion.json
```json
{
  "titulo": "…",
  "voz": {"modo": "edge", "nombre": "es-DO-EmilioNeural", "ritmo": "+8%"},
  "musica": "", "volumen_musica": 0.22,
  "color_subtitulo": "#ffd23f",
  "fuentes": ["https://…"],
  "escenas": [
    {"narracion": "…", "entra": "zoom", "efectos": [{"sonido": "pop", "en": "palabra", "volumen": 1}]}
  ]
}
```
- `estilo`: solo informativo (`ilustrado` o `neon`); el aspecto lo definen las escenas.
- `voz.modo`: `edge` (tiempos exactos; envía el texto a Microsoft), `system` (voz de Windows) o `archivo` con `"archivo": "mi-voz.m4a"` dentro de la carpeta del video: una sola grabación leyendo todo el guion; los tiempos son estimados.
- `pronuncia` (opcional): `{"Cheles": "Chéles"}`. Cambia cómo lo dice la voz, no el subtítulo. Una palabra por una palabra.
- Por escena (opcional, con `edge`): `"voz": {"nombre": "…", "ritmo": "…", "tono": "-4Hz"}` para otro personaje, y `"pausa": 0.5` para un silencio dramático al terminarla.
- `clip` (solo en la última escena): video de `marcas/` usado como cierre. Para Mis Cheles es `mis-cheles-cierre.mp4`, el que entregó el usuario: úsalo siempre en sus videos. Sustituye al dibujo de esa escena; la narración y los subtítulos van encima.
- `entra`: `zoom`, `barrido`, `fundido` o `corte`.
- `sonido`: `pop`, `ding`, `golpe`, `barrido`, `tic`, `chispa`, `baja`, `latido`, `tension`. `en` es una palabra de esa escena o un segundo.
- `musica`: nombre de un archivo de `media/`. Solo música con licencia.

## Reglas del noticiero
- Toda afirmación del guion sale de una cita literal guardada. No relajes esas comprobaciones para que pase un guion.
- Nunca apruebes ni marques como publicado un video: lo hace el usuario en el panel.
- Respeta robots.txt; no actives fuentes desactivadas sin leer su nota.
- `datos/` y `videos/noticia-*/` no van a git. Si cambias el esquema, añade una migración; no edites la existente.
- Pruebas: `.venv\Scripts\python.exe -m unittest discover -s tests` (sin internet ni consultas de IA).

## Detalles que conviene saber
- El dibujo usa la tarjeta gráfica (OpenGL). Sin ella funciona, pero unas 30 veces más lento. `AVITECH_SIN_GPU=1` la desactiva.
- Un video de 42 s tarda alrededor de minuto y medio en exportarse en este equipo.
- No ejecutes dos exportaciones a la vez: la memoria es justa.
- No publicar ni subir videos sin autorización.
