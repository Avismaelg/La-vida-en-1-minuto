# Manual del noticiero

## Empezar
1. Si es un equipo nuevo, ejecuta `instalar.bat` una vez.
2. Ejecuta `noticiero.bat` y deja la ventana abierta. El panel está en http://127.0.0.1:8765/noticias.
3. Pulsa **Actualizar noticias** (cerca de un minuto) y luego **Valorar con IA**.

Cierra antes cualquier otra copia de AviTech Studio AI: las dos usan el mismo puerto.

## De la noticia al video
1. En **Noticias**, abre una y lee sus artículos. Cada afirmación verificada muestra la cita y el enlace de donde salió.
2. Pulsa **Video** para hacerlo todo, o **Guion** para parar antes de exportar y corregir.
3. En el proyecto puedes cambiar textos, escenas, orden, transiciones y afirmaciones que respaldan cada escena. **Guardar cambios** crea una versión nueva.
4. Después de un cambio: **Pasar el control** y **Exportar video**. «Borrador rápido» sirve para mirar, no para publicar.
5. Mira el video completo con sonido, marca las tres comprobaciones, escribe tu nombre y pulsa **Aprobar para publicar**.
6. Copia el texto de cada red, sube el video a mano y registra el enlace.

Para un resumen, marca varias noticias y pulsa **Resumen con las elegidas**.

## Qué significan los estados
| Estado | Significado |
|---|---|
| Sin verificar | Solo se ha recopilado |
| Verificada | Al menos dos afirmaciones, y un tercio del total útil, constan en dos medios independientes o en una fuente oficial |
| Respaldo parcial | Casi todo viene de una sola fuente: el guion debe nombrarla |
| No verificada | No hay citas suficientes; no se puede producir |
| Bloqueado | El control encontró un problema grave: cifra sin respaldo, acusación contada como condena, etc. |
| Desactualizado | Una fuente cambió. Hay que verificar de nuevo antes de publicar |

«Verificada» quiere decir que las fuentes lo dicen, no que el programa sepa que es cierto. Dos medios pueden repetir el mismo error oficial: por eso la última revisión es tuya.

## Si te equivocaste en algo publicado
Abre el proyecto y pulsa **Retractar**. Se guarda el motivo, se copia una nota de corrección y se listan los enlaces que debes retirar o corregir.

## Automatización
Está apagada al instalar. Encendida, sigue el horario dominicano de la sección Automatización y deja los videos en espera de revisión. Solo trabaja con el programa abierto y el equipo despierto; recupera lo que se perdió en las últimas 6 horas. Cada video gasta entre 5 y 8 consultas de tu suscripción de Claude.

## Analíticas
Exporta las métricas de tu red social en CSV e impórtalas. Sin datos no hay recomendaciones.

## Problemas frecuentes
- **«El puerto está ocupado»:** hay otra copia abierta. Ciérrala, o define `AVITECH_PUERTO=8770` antes de iniciar.
- **«No se encontró Claude Code»:** instálalo e inicia sesión, o elige otro proveedor en Configuración.
- **«Se alcanzó el límite de consultas»:** súbelo en Configuración o espera a mañana.
- **Una fuente falla:** mira su estado en Verificación. Algunas prohíben la lectura automática; usa **Añadir enlace** si la página lo permite.
- **La voz falla:** Edge necesita internet. La voz de Windows no.
