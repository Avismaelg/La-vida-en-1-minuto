# Estado del News Engine · 15 de diciembre de 2026

## Comprobado con noticias reales
- 329 artículos de 18 de las 19 fuentes activas en 55 s, agrupados en 231 acontecimientos.
- Verificación con citas, guion, escenas, control, corrección, voz, subtítulos, video, textos y lista de fuentes.
- Dos videos: monorriel de Santiago (720p, 40 s) y fundas plásticas (1080p, 38 s). Audio de −15 LUFS, sin tramos negros.
- Panel: todas las secciones abren en modo oscuro; algunas vistas revisadas en modo claro y en ancho de móvil. Edición, prueba de voz, importar enlace y cancelar un render.
- 34 pruebas automáticas, 10 de ellas sobre las funciones anteriores.

## Rendimiento medido
Intel i5-1035G1, gráficos integrados, 8 GB de RAM con unos 1,7 GB libres.

| Tarea | Tiempo |
|---|---|
| Recopilar y agrupar | 55 s |
| Valorar 24 noticias con IA | 16 s |
| De noticia a video 1080p de 50 s | 190 s |
| Exportar 50 s en 1080p, 30 fps | 91 s |
| Exportar 50 s en 540p, 24 fps | 39 s |
| Exportar 40 s en 720p (proceso completo) | 54 s |
| Exportar 40 s en 540p sin GPU | unos 4 min (estimado: 27 % en 60 s) |

## Hecho, pero sin probar de extremo a extremo
- Un día completo de automatización. El horario y la recuperación se probaron con un reloj simulado.
- Exportar los formatos que no son «Noticia · 30 s», incluido el resumen con varias noticias.
- Un servidor de IA local real. Se probó con uno simulado.
- `instalar.bat` en un equipo limpio. No cambió y no hay dependencias nuevas.
- El sonido: se midieron volumen y duración, pero nadie ha escuchado la música propia ni la pronunciación.

## Pendiente
- Publicación por las API oficiales de TikTok, Instagram, YouTube y Facebook: requiere cuentas de desarrollador y permisos.
- Personajes y escenarios 3D.
- Editor con varias pistas arrastrables. Hoy hay una línea de escenas con edición por formulario y las capas son fijas.
- Corregir subtítulos o rehacer el audio de un fragmento desde el panel. Los subtítulos salen de la narración: se corrigen allí.
- Renderizar una sola escena en video desde el panel. Hay vista previa en imagen, y por consola `pelicula.py <tema> --escena N`.
- Importar tu propia grabación para una noticia desde el panel.
- Voces Piper y ElevenLabs.
- Varios usuarios, permisos y versión en la nube.
- Un instalador `.exe`; hoy son archivos `.bat`.

## Límites que conviene recordar
- Dos medios pueden repetir la misma fuente oficial y contar como independientes.
- La provincia y la categoría se deducen del texto y pueden fallar.
- Las fuentes que bloquean la lectura automática no se consultan: El Nacional, Hacienda, ONE y SIE, entre otras.
- Edge TTS es un servicio no oficial. Revisa sus términos antes del uso comercial.
