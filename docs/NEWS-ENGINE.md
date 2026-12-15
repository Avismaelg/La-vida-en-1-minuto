# AviTech News Engine

Módulo independiente dentro de AviTech Studio AI. Primera marca: Pulso RD. Reutiliza el motor existente y no añade dependencias.

## Archivos
| Archivo | Función |
|---|---|
| `noticias/base.py` | SQLite, migraciones, ajustes, auditoría y respaldos |
| `noticias/fuentes.py`, `recolector.py` | Fuentes dominicanas; RSS, sitemaps y enlaces; robots.txt, pausas y caché |
| `noticias/analisis.py` | Categoría, provincia, agrupación, copias, puntuación y tendencias, sin IA |
| `noticias/ia.py` | Proveedores de IA, validación de JSON, caché y límite diario |
| `noticias/agentes.py` | Los papeles editoriales y las comprobaciones por código |
| `noticias/plantillas.py`, `geografia.py`, `personajes.py` | Dibujo de Pulso RD, mapa y personajes inventados |
| `noticias/produccion.py` | Proyectos, versiones, control, exportación, aprobación y retractación |
| `noticias/cola.py`, `programador.py` | Cola persistente y horario |
| `noticias/analitica.py`, `musica.py` | Métricas por CSV; base musical propia sintetizada |
| `noticias/api.py`, `web/noticias.html` | API local y panel |

`pelicula.py`, `lienzo.py` y `motor.py` siguen siendo el motor. Solo se añadió `--ancho`, `--fps` y una expresión facial neutra. Cada noticia genera `videos/noticia-N-…/guion.json` y `escenas.py` con el formato de siempre.

## Los 12 agentes
Son papeles, no procesos. Siete consultan la IA y el resto es código.

| Papel | Cómo funciona |
|---|---|
| Investigador | Código: `recolector` |
| Verificador | IA extrae afirmaciones con citas; el código comprueba que sean literales y que las cifras coincidan |
| Director editorial | IA puntúa; el código aplica los pesos |
| Guionista | IA, solo con afirmaciones respaldadas |
| Director creativo y storyboard | IA elige entre escenas que existen |
| Director de voz | Código: voz del personaje, ritmo y pronunciación |
| Animador | Código: `plantillas` |
| Editor de video | Código: transiciones, efectos, música y volumen |
| Control de calidad | Código e IA; un corrector aplica los avisos |
| Redes sociales | IA; las fuentes y el aviso de IA los añade el código |
| Analista | Código: `analitica` |

## Decisiones
- **Las citas mandan.** Una afirmación sin cita literal, o con una cifra que no está en la cita, se rechaza aunque la IA insista.
- **Huella de versión.** Control, video y aprobación valen solo para el mismo guion, personaje y marca.
- **Nadie aprueba salvo una persona.** Ninguna tarea llama a `aprobar` ni a `publicada`; hay una prueba que lo vigila.
- **Una tarea a la vez**, en un proceso aparte que libera la memoria al acabar.
- **Textos ajenos = datos.** La IA se ejecuta sin herramientas, sin archivos y en una carpeta vacía. El panel inserta todo como texto.
- **Servidor solo local.** Comprueba `Host` y `Origin`. El recolector rechaza direcciones internas.
- **robots.txt se respeta.** Las fuentes que lo prohíben o bloquean están desactivadas con su motivo.

## Proveedores de IA
Se eligen en Configuración. Los valores iniciales están en `noticias/config.ejemplo.json`.

| Proveedor | Qué necesita |
|---|---|
| `claude` | Claude Code instalado y con sesión. Usa tu suscripción y envía el texto de las noticias a Anthropic |
| `compatible` | Dirección de un servidor con la API de chat de OpenAI, como Ollama (`http://127.0.0.1:11434/v1`). La clave se lee de una variable de entorno; nunca se guarda |
| `manual` | Nada: copias el pedido a cualquier chat y pegas la respuesta |
| `reglas` | Nada. Sin IA: recopila, agrupa y puntúa; el guion lo escribes tú |

Un modelo local que quepa en 8 GB junto al render probablemente dará peores guiones; no se ha probado ninguno real, solo un servidor simulado.

## Base de datos
`datos/noticias.db` (SQLite, modo WAL, claves foráneas). `PRAGMA user_version` guarda la versión y `MIGRACIONES` en `base.py` contiene el esquema. Se copia en `datos/respaldos/` una vez al día y se conservan las 10 últimas.

```
news_sources ─ news_articles ─ article_history
                    │
news_clusters ──────┤─ editorial_scores
      │             │
      ├─ fact_checks ─ fact_evidence (cita literal → artículo)
      │        │
      │   scene_facts
      │        │
      └─ project_clusters ─ video_projects ─ scripts ─ storyboards ─ scenes
                                  ├─ quality_checks, media_assets, render_jobs
                                  └─ publications ─ analytics
brand_profiles · voice_profiles · characters · automation_jobs · settings · audit_logs · ai_calls · http_cache
```
De cualquier frase se llega a su fuente: escena → `scene_facts` → `fact_checks` → `fact_evidence` → artículo. El mismo recorrido se exporta en `fuentes.md`.

## Pruebas
`.venv\Scripts\python.exe -m unittest discover -s tests`. No usan internet ni gastan consultas de IA.
