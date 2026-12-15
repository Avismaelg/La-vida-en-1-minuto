# AviTech Studio AI · v0.5
Estudio local para crear videos verticales 2D con marca propia, pensado para equipos modestos. El código es modificable: `motor.py` dibuja y exporta, `studio.py` es el servidor y `web/index.html` el editor.

## Tres formas de crear
**0. Noticiero (nuevo).** Ejecuta `noticiero.bat`: recopila noticias dominicanas reales, las verifica con citas, escribe el guion y produce un video vertical de Pulso RD que queda pendiente de tu aprobación. No publica por su cuenta. Empieza por el [manual](docs/MANUAL-NOTICIERO.md); la arquitectura está en [NEWS-ENGINE](docs/NEWS-ENGINE.md) y lo hecho y lo pendiente en [ESTADO](docs/ESTADO.md).

**1. Escribir un tema y recibir un reel dibujado.** Abre esta carpeta en Claude Code y escribe, por ejemplo, `/video por qué bostezamos`. Claude investiga, te muestra el guion y, cuando lo apruebas, pone la voz, dibuja cada escena, añade subtítulos palabra por palabra y efectos, y deja en `videos/<tema>/salida/` el video 1080x1920, la portada y los textos para publicar. Para corregir: «en la escena 4 haz más grande la llave». 

Hay dos estilos: **ilustrado** (ejemplo: [`cafe-y-sueno`](https://github.com/Avismaelg/Avitechstudio/tree/main/videos/cafe-y-sueno)) y **datos neón** (ejemplo: [`trampa-tarjeta`](https://github.com/Avismaelg/Avitechstudio/tree/main/videos/trampa-tarjeta)). Pídelo en la misma frase: `/video en neón, cuánto cuesta pagar a cuotas`.

También sirve para **mini historias que terminan promocionando una marca**: [`el-ladron`](https://github.com/Avismaelg/Avitechstudio/tree/main/videos/el-ladron), [`me-debe-dinero`](https://github.com/Avismaelg/Avitechstudio/tree/main/videos/me-debe-dinero), [`yo-del-futuro`](https://github.com/Avismaelg/Avitechstudio/tree/main/videos/yo-del-futuro) y [`el-gimnasio`](https://github.com/Avismaelg/Avitechstudio/tree/main/videos/el-gimnasio). Los personajes están en `reparto.py` y la marca en `marcas/`.

Este repositorio guarda los guiones y los dibujos, no los videos terminados. Todavía no hay ninguno: cada video nuevo irá en `videos/<tema>/`. Para exportarlo: `.venv\Scripts\python.exe pelicula.py <tema> --final` (tarda un par de minutos y necesita internet para la voz).

**2. Editor de anuncios con plantillas.** Para promocionar una marca con su logo, capturas, tu voz y música. Es lo que explica el resto de este documento.

## Windows
1. Instala Python 3.11 o 3.12 de https://www.python.org/downloads/.
2. Ejecuta `instalar.bat` una vez (necesita internet).
3. Ejecuta `iniciar.bat` y deja la ventana abierta. El editor está en http://127.0.0.1:8765.

El proyecto se guarda solo en el navegador. Usa «Descargar proyecto» para tener una copia en JSON. Los videos quedan en `outputs/` y los archivos que subes en `media/`; el JSON solo guarda sus nombres, así que para mover un proyecto a otro equipo copia también `media/`.

## Qué se puede poner en cada video
- **Marca:** logo (si es oscuro recibe una placa clara), paleta y color propio.
- **Cada escena:** personaje, teléfono, imagen en tarjeta, imagen a pantalla completa, logo grande o solo texto. Una captura de pantalla subida aparece dentro del teléfono y se recorre de arriba abajo.
- **Teléfono sin captura:** los textos se editan en «Textos del teléfono dibujado». Son ilustrativos, no datos reales.
- **Transiciones:** fundido, deslizar, zoom, cortina o corte.
- **Música:** se repite hasta el final y baja sola cuando alguien habla.

## Narración
- **Tu voz:** grábala en el editor o sube un audio, escena por escena. Tiene prioridad sobre la voz automática. Máximo 90 segundos por escena.
- **Edge TTS:** servicio externo no oficial; el texto se envía a Microsoft y puede cambiar o fallar. Revisa sus términos antes del uso comercial.
- **Voz de Windows:** sin conexión; necesita una voz en español instalada.
- Los subtítulos resaltan la palabra que se dice. Con Edge el tiempo es exacto; con tu voz o la de Windows es una estimación según los silencios y el largo de las palabras, no reconocimiento de voz.
- Si la voz dura más que la escena, la escena se alarga.

## Guion con IA
Copia `PROMPT-IA.md` en ChatGPT o Claude e importa el JSON que devuelva. «Crear borrador» es una plantilla, no un modelo de IA.

## Línea de comandos
`.venv\Scripts\python.exe studio.py --render projects/mis-cheles.json --output outputs/demo.mp4 --width 1080 --fps 30`

## Límites
No genera imágenes ni video con IA, no clona personas y no incluye clips de video dentro de las escenas. La boca del personaje sigue el volumen de la voz, no los fonemas. No expongas el servidor a internet. Comprueba la licencia de la música y de las imágenes antes de publicar.
