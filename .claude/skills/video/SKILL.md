---
name: video
description: Crea un reel vertical animado y dibujado a medida a partir de un tema (investiga, escribe el guion, pide aprobación, pone voz, dibuja cada escena, y entrega video, portada y textos). Úsala cuando la persona escriba /video, pida "hazme un video de…" o pida corregir una escena de un video de esta carpeta.
---

# De un tema a un reel terminado

Todo se responde en español. Usa siempre `.venv\Scripts\python.exe`. Lee `lienzo.py` para conocer las herramientas de dibujo y el ejemplo del estilo que toque, entero, antes de empezar. Los ejemplos están en el repositorio Avitechstudio (en este equipo, `C:\Users\User\AviTech-Studio-AI\videos\`), no en este.

| Estilo | Para qué | Herramientas | Ejemplo |
|---|---|---|---|
| Ilustrado | ciencia, cuerpo, curiosidades, historias | `lienzo.py` | [`cafe-y-sueno`](https://github.com/Avismaelg/Avitechstudio/tree/main/videos/cafe-y-sueno) |
| Datos Neón | dinero, negocios, estadísticas, comparaciones | `lienzo.py` + `neon.py` | [`trampa-tarjeta`](https://github.com/Avismaelg/Avitechstudio/tree/main/videos/trampa-tarjeta) |
| Mini historia con marca | anuncios de Mis Cheles con humor y giro final | `reparto.py` + `marcas/` | [`me-debe-dinero`](https://github.com/Avismaelg/Avitechstudio/tree/main/videos/me-debe-dinero) |

Si la persona no dice el estilo, recomienda uno según el tema cuando le muestres el guion.

## 1. Investigar
Busca el tema en la web, en al menos dos fuentes serias. Cada dato del guion debe salir de una fuente; si un dato tiene matices (muestra pequeña, dosis alta, rango amplio), la frase lo respeta. Si no hay tema, propón cinco con gancho y deja elegir.

Si hay cálculos, hazlos con código, di los supuestos en pantalla y vuelve a calcularlos dentro de `escenas.py` en vez de copiar las cifras a mano.

## 2. Guion y aprobación
- Entre 30 y 45 segundos: 85 a 120 palabras, 8 a 11 escenas, una idea por escena.
- La primera frase es el gancho: contradice algo que la gente cree o abre una pregunta. Sin saludos.
- Frases cortas y habladas. Escribe los números con letras para que la voz los lea bien.
- La última escena cierra la idea e invita a compartir o comentar.

Muestra el guion numerado, con qué se verá en cada escena y las fuentes. **Espera la aprobación antes de seguir.** Si la voz será Edge, recuerda que el texto se envía a Microsoft.

## 3. Voz
Crea `videos/<tema>/guion.json` (formato en `CLAUDE.md`) y ejecuta `pelicula.py <tema> --voz`. Muestra el segundo en que se dice cada palabra.

## 4. Dibujar
Escribe `videos/<tema>/escenas.py` con `escena_1(e)`, `escena_2(e)`… y `portada(e)`.
- Cada escena explica su frase con una imagen concreta: una metáfora que se entienda sin sonido. Nada de texto sobre fondo vacío.
- Las acciones ocurren cuando se dice la palabra: `e.dice('palabra')`. Ese es el secreto del ritmo.
- Siempre hay movimiento: cámara que se acerca, partículas, respiración. Cada dos segundos, como mucho, pasa algo nuevo.
- Cambia de paleta y de encuadre entre escenas, pero mantén el mismo color para el mismo personaje u objeto en todo el video.
- Lo importante va entre y=180 e y=1250. Los subtítulos ocupan de 1290 a 1500; más abajo lo tapa la interfaz de las redes.
- Cada función depende solo de `e.t`; no guardes estado ni uses azar sin semilla.
- Si un objeto puede servir en otros videos, añádelo a `lienzo.py` como método de `Escena`.
- Dibujos originales. Nada de personajes, logos ni estilos de marcas ajenas.

## 5. Revisar mirando
Ejecuta `--hoja` y **abre `salida/hoja.png`**. Busca textos que chocan, objetos cortados, escenas vacías, suelos que flotan y acciones que llegan tarde. Corrige y repite hasta que cada cuadro se entienda solo. Para dudas de movimiento, `--escena N`.

## 6. Entregar
Ejecuta `--final`, abre la portada y escribe `salida/descripciones.md` con: texto para Instagram y TikTok, título para YouTube Shorts, hasta cinco etiquetas y las fuentes. Entrega las rutas completas y di con honestidad lo que no comprobaste (no puedes oír el audio).

## Correcciones
Cambia solo la escena pedida, comprueba con `--hoja` y vuelve a exportar. La voz se reutiliza si el texto no cambió. Nunca publiques ni subas nada sin autorización.
