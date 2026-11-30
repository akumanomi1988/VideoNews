# Motor editorial de NewSphere en Windows

## Flujo de producción

NewSphere cubre la economía y la actualidad social que afectan a la vida cotidiana en España. El agente revisa las fuentes y escribe el texto. El servidor MCP conserva el brief, guion, storyboard, recursos, evidencias y metadatos. Python y FFmpeg procesan el material y generan los archivos locales con Kokoro y GraphicsEngine.

| Formato | Duración de referencia | Cadencia editorial |
| --- | --- | --- |
| `BREAKING_EXPLAINER` | 2–4 minutos | Cuando haya una consecuencia que merezca explicación propia |
| `DAILY_BRIEF` | 5–8 minutos | Entre semana, con tres o cuatro noticias que compartan una pregunta |
| `DEEP_DIVE` | 6–10 minutos | Uno semanal si las fuentes sostienen un reportaje |

`rank_editorial_candidates` ordena evaluaciones del agente según impacto práctico, novedad, calidad de fuentes, posibilidades visuales y vigencia. `audience_fit` es opcional y se usa para desempatar. La puntuación expresa el criterio editorial. Las noticias excepcionales llevan una justificación. La comparación con los proyectos publicados combina URL y revisión del evento por el agente.

1. Define la pregunta, la respuesta y qué cambió. Guarda las fuentes específicas para cada afirmación. En la apertura habla de la consecuencia y muestra su primera prueba visual. Entrega la promesa antes de 30 segundos.
2. Guarda la narración final con `save_script`. El diccionario opcional `pronunciations` del ejecutor local aplica sustituciones aprobadas antes de guardar, para que la voz, los subtítulos y los anclajes compartan el texto pronunciado. Revisa las sustituciones como parte del guion.
3. Usa `save_editorial_review` para registrar pregunta, respuesta, cambio, importancia y matices. Cada bloque enlaza una frase audible única, una fuente registrada y un aporte editorial. El registro se vincula por hash a la versión del guion. El agente sigue revisando el significado y el respaldo de las fuentes.
4. Guarda el storyboard con `save_storyboard`. Usa ilustraciones Rubber Hose y gráficos originales con la misma paleta de tinta y papel. Los rótulos y gráficos declaran frases exactas y fuentes. Los tiempos se resuelven con los límites acústicos, y el proyecto guarda `visual_timeline` al renderizar. El registro cuenta apariciones de recursos, revelaciones y llamadas editoriales. Un movimiento de cámara permanece asociado al recurso original.
5. Guarda el título seleccionado, otras dos propuestas, dos conceptos de miniatura y una composición Rubber Hose. Los metadatos de publicación declaran `es` para el audio. Consulta `find_related_videos` para encontrar posibles continuaciones y elige una relación que añada información. `plan_end_screen` guarda el intervalo final, la posición sugerida y el destino editorial.
6. Comprueba los planos y los rótulos en la hoja de contacto y verifica la decodificación completa. La voz se comprueba técnicamente con la alineación, duración y niveles. Las muestras de audición permiten valorar el habla, nombres, preguntas, pausas y fatiga.

## Pilotos locales reproducibles

Desde PowerShell, con el entorno de `bootstrap.ps1`, FFmpeg, Kokoro y Azure MAI configurados:

```powershell
.\.venv\Scripts\python.exe -m scripts.render_editorial_pilot examples/newssphere-pilots/vivienda.json output/mission-pilots/vivienda
.\.venv\Scripts\python.exe -m scripts.render_editorial_pilot examples/newssphere-pilots/resumen.json output/mission-pilots/resumen
.\.venv\Scripts\python.exe -m scripts.render_editorial_pilot examples/newssphere-pilots/hipoteca.json output/mission-pilots/hipoteca
.\.venv\Scripts\python.exe -m pytest -q
```

El ejecutor mantiene un identificador por carpeta y recupera voz, gráficos y sus archivos válidos. El identificador referencia la carpeta `output/studio/<id>`, que contiene el guion, storyboard, metadatos, WAV, SRT, ilustraciones, miniatura, máster, hoja de contacto y plan final. `review.json` y `timeline.json` se guardan en la carpeta de ejecución. Los tres briefs son privados y el ejecutor carece de una fase de publicación.

La producción local utiliza la GPU o CPU según el FFmpeg configurado y consume disco y tiempo de codificación. Azure MAI puede facturar las escenas ilustradas. Las cartas, diagramas y gráficos se renderizan localmente. Los tres proyectos conservan información sobre la procedencia de cada recurso. Verifica los términos del proveedor y las licencias antes de reutilizar audio o documentación de terceros. La aprobación editorial y la aceptación técnica no determinan la monetización. La audiencia orgánica se evalúa tras una publicación autorizada y con muestras suficientes.

YouTube distingue el valor original de los vídeos repetitivos o producidos en masa. La revisión debe considerar el canal y cada publicación, además de los derechos aplicables a los materiales. [Políticas de monetización de YouTube](https://support.google.com/youtube/answer/1311392?hl=es)

## Pantalla final y pista de subtítulos

La Data API documenta las operaciones de vídeos, miniaturas, pistas de subtítulos y listas. La edición de la pantalla final se aplica manualmente en YouTube Studio y se revisa allí después de guardar. El archivo de plan reserva una zona en el máster y propone un vídeo o una playlist. [Referencia de YouTube Data API](https://developers.google.com/youtube/data/reference/rest) · [Pantallas finales en YouTube Studio](https://support.google.com/youtube/answer/6388789)

El comando de subtítulos comprueba la pertenencia a NewSphere, la monotonía del SRT y el estado de la pista. Con un token que ya tenga `youtube.force-ssl`, el modo predeterminado lee y prepara la operación. Para aplicar un cambio autorizado, añade `--apply-to-video ID_EXACTO`.

```powershell
.\.venv\Scripts\python.exe -m scripts.youtube_captions output/studio/ID/project.json RUTA_TOKEN_AUTORIZADO
```

Una pista se identifica con parte del hash del archivo. Ante una respuesta incierta, consulta la pista y su estado antes de intentar otra operación. [Operación oficial captions.insert](https://developers.google.com/youtube/v3/docs/captions/insert)

## Medición del canal

```powershell
.\.venv\Scripts\python.exe -m scripts.youtube_performance ID_VIDEO RUTA_TOKEN_AUTORIZADO output/analitica/ID_VIDEO.json --test-traffic
```

El comando requiere `youtube.readonly` y `yt-analytics.readonly`. Comprueba el canal, registra los días de informe desde la publicación y separa valores reportados, periodos abiertos y respuestas sin filas. El dato cercano a 30 segundos se identifica con su intervalo real. Los cortes de uno, dos y siete días son días de calendario de YouTube. Un corte horario exacto necesita otra fuente con esa granularidad. Las impresiones y su CTR pueden proceder de YouTube Reporting o de una exportación de Studio. Las métricas no consultadas se mantienen como valores ausentes. Los contadores públicos y la actividad de prueba se registran por separado del análisis orgánico. [Métricas de Analytics](https://developers.google.com/youtube/analytics/metrics) · [Métricas de Reporting](https://developers.google.com/youtube/reporting/v1/reports/metrics)
