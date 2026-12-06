# Motor editorial de NewSphere en Windows

## Flujo de producción

NewSphere opina desde una perspectiva liberal-conservadora, de centroderecha y sin afiliación a ningún partido. Defiende menos impuestos y un gasto público que rinda cuentas, el Estado de derecho y la independencia judicial, la seguridad, una inmigración ordenada y legal, la propiedad y la libertad de expresión. Fiscaliza primero al Gobierno central y también critica al PP o a Vox cuando los hechos lo justifican. El enfoque es de derechas, pero los datos se cuentan como son, aunque no gusten a esta audiencia. Cubre la actualidad de España: conflicto político y personajes públicos, tribunales, sucesos con consecuencias, y tecnología, videojuegos y espacio con ángulo español. La economía entra cuando hay polémica, no como explicación de estadísticas. El agente revisa las fuentes y escribe el texto. El servidor MCP conserva el brief, guion, storyboard, recursos, evidencias y metadatos. Python y FFmpeg procesan el material y generan los archivos locales con Kokoro y GraphicsEngine.

| Formato | Duración de referencia | Cadencia editorial |
| --- | --- | --- |
| `BREAKING_EXPLAINER` | 2–4 minutos | Cuando haya una consecuencia que merezca explicación propia |
| `DAILY_BRIEF` | 5–8 minutos (objetivo 330 s) | Formato diario por defecto: tres noticias, la más polémica primero |
| Short (`format: short`) | 40–58 segundos | Dos al día, de las dos noticias más disputadas del resumen |
| `DEEP_DIVE` | 6–10 minutos | Uno semanal si las fuentes sostienen un reportaje |

`rank_editorial_candidates` ordena primero por `audience_fit` (conflicto, nombres propios y temas de los que la gente ya discute, valorado a partir de la cobertura) y después por impacto práctico, novedad, calidad de fuentes, posibilidades visuales y vigencia. La puntuación expresa el criterio editorial. Las noticias excepcionales llevan una justificación. La comparación con los proyectos publicados combina URL y revisión del evento por el agente.

1. Define la pregunta, la respuesta y qué cambió. Guarda las fuentes específicas para cada afirmación. La primera frase lee el título; el primer dato llega antes de 40 segundos. La petición de like y suscripción solo va en el cierre: `early_cta` lo comprueba y `review_video` bloquea la publicación si aparece en los dos primeros minutos (o antes del último cuarto en un Short).
2. Guarda la narración final con `save_script`. El diccionario opcional `pronunciations` del ejecutor local aplica sustituciones aprobadas antes de guardar, para que la voz, los subtítulos y los anclajes compartan el texto pronunciado. Revisa las sustituciones como parte del guion.
3. Usa `save_editorial_review` para registrar pregunta, respuesta, cambio, importancia y matices. Cada bloque enlaza una frase audible única, una fuente registrada y un aporte editorial. El registro se vincula por hash a la versión del guion. El agente sigue revisando el significado y el respaldo de las fuentes.
4. Guarda el storyboard con `save_storyboard`. Usa ilustraciones Rubber Hose y gráficos originales con la misma paleta de tinta y papel. Los rótulos y gráficos declaran frases exactas y fuentes. Los tiempos se resuelven con los límites acústicos, y el proyecto guarda `visual_timeline` al renderizar. El registro cuenta apariciones de recursos, revelaciones y llamadas editoriales. Un movimiento de cámara permanece asociado al recurso original.
5. Guarda el título seleccionado, otras dos propuestas, dos conceptos de miniatura y una composición Rubber Hose. El título se fija antes del guion como `working_title`: el narrador lo lee como primera frase (tras «Bienvenidos a NewSphere» solo en un episodio de una única noticia) y el render lo muestra como rótulo de titular. `packaging_diagnostics` comprueba que la apertura lo lee, que la miniatura no es una lista de etiquetas ni usa glifos sin soporte, y los hashtags y tags. Studio declara `es` con `defaultLanguage` al insertar el vídeo. Comprueba `defaultAudioLanguage` mediante lectura posterior y corrige en YouTube Studio cuando el servicio informe un idioma erróneo. Consulta `find_related_videos` para encontrar posibles continuaciones y elige una relación que añada información. `plan_end_screen` guarda el intervalo final, la posición sugerida y el destino editorial. [Campos admitidos en videos.insert](https://developers.google.com/youtube/data/reference/rest/v3/videos/insert)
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

`publish_youtube` sube automáticamente, después de verificar el vídeo, una pista de subtítulos en español creada a partir de los límites de palabra verificados (`captions_youtube.srt`, entradas de hasta 12 palabras). Los subtítulos nunca bloquean ni deshacen una publicación verificada: el resultado informa `captions_status` (`set`, `not_authorized` o `failed`). La herramienta MCP `upload_youtube_captions` reintenta la subida o la añade a vídeos ya publicados sin volver a subir el vídeo.

`captions.insert` requiere el permiso `youtube.force-ssl`, que el token de subida no tiene. El propietario lo concede una sola vez desde la consola de Windows; el comando abre el navegador y guarda un token aparte en `.secrets/token_captions.json` (configurable con `youtube.captions_token_file`), con el permiso de subtítulos y el de YouTube Analytics:

```powershell
.\.venv\Scripts\python.exe -m scripts.youtube_captions --authorize
```

Para revisar o aplicar manualmente una pista concreta, el modo predeterminado solo lee y prepara la operación; `--apply-to-video ID_EXACTO` la aplica:

```powershell
.\.venv\Scripts\python.exe -m scripts.youtube_captions output/studio/ID/project.json .secrets/token_captions.json
```

Una pista se identifica con parte del hash del archivo. Ante una respuesta incierta, consulta la pista y su estado antes de intentar otra operación. [Operación oficial captions.insert](https://developers.google.com/youtube/v3/docs/captions/insert)

## Medición del canal

```powershell
.\.venv\Scripts\python.exe -m scripts.youtube_performance ID_VIDEO RUTA_TOKEN_AUTORIZADO output/analitica/ID_VIDEO.json --test-traffic
```

El comando requiere `youtube.readonly` y `yt-analytics.readonly`. Comprueba el canal, registra los días de informe desde la publicación y separa valores reportados, periodos abiertos y respuestas sin filas. El dato cercano a 30 segundos se identifica con su intervalo real. Los cortes de uno, dos y siete días son días de calendario de YouTube. Un corte horario exacto necesita otra fuente con esa granularidad. Las impresiones y su CTR pueden proceder de YouTube Reporting o de una exportación de Studio. Las métricas no consultadas se mantienen como valores ausentes. Los contadores públicos y la actividad de prueba se registran por separado del análisis orgánico. [Métricas de Analytics](https://developers.google.com/youtube/analytics/metrics) · [Métricas de Reporting](https://developers.google.com/youtube/reporting/v1/reports/metrics)

Guarda `--format` y `--topic` para comparar episodios equivalentes. `compare_windows` acepta los informes JSON cargados, los días que se van a comparar y un umbral de reproducciones elegido para el estudio. Devuelve las exclusiones por datos incompletos, muestras pequeñas o tráfico de prueba reportado o desconocido. `--no-test-traffic-reported` registra explícitamente la revisión de esa condición.

## Evidencia de la ejecución local

| Piloto | Proyecto de Studio | Duración | Ilustraciones Rubber Hose | Planos | Eventos visuales | Entradas SRT |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Compraventas y precios | `73311700fdd548c7ba6acff72a09142e` | 2:15 | 3 | 7 | 26 | 66 |
| Ventas, hipotecas y precios | `ee8d6d4ee32d44f2a70fe8e1b77f22ab` | 5:08 | 3 | 11 | 44 | 153 |
| Cuota y coste de una hipoteca | `9e7963e47cee4c5ea886659b76e5bb96` | 6:09 | 4 | 14 | 55 | 185 |

Los tres másteres locales son H.264/AAC, 1920 × 1080 y 24 fps. Pasaron la decodificación completa y la comparación entre SRT, límites de palabra y guion. La prueba `silencedetect` a −45 dB no detectó intervalos de un segundo. El resumen y el reportaje incluyen capítulos calculados a partir de sus escenas. Los tres planes de pantalla final tienen un destino editorial y esperan aplicación manual.

La comparación de vivienda extrajo fotogramas de los dos montajes a 1,0, 7,3, 14,9 y 27,2 s. El PCM decodificado de ambos coincide por SHA-256. El montaje final introduce la cifra al empezar su frase, a 6,807 s, encima de la ilustración. El vídeo histórico de compraventas la introducía a 51,98 s. Las muestras están en `output/mission-pilots/vivienda/comparacion-apertura.jpg`.

En una ejecución local del mismo gráfico de tres barras de 2,3 s, la máscara por tira completó el render en 13,451 s. La anterior tardó 77,706 s. Ambos MP4 produjeron el mismo SHA-256. El tiempo depende de la carga del equipo. Las diez ilustraciones finales se atribuyen a Azure MAI y los 22 gráficos a GraphicsEngine. El importe facturado no se consultó.

Las tres audiciones con el mismo texto están en `output/mission-voice/`, con archivos equiparados en volumen. Los resultados técnicos no evalúan pronunciación, expresividad ni fatiga. La lectura del canal confirmó contadores públicos y playlists mediante la Data API. El token existente carece del permiso de YouTube Analytics, y el tráfico de prueba reportado impide tomar los contadores como muestra orgánica.

La suite local pasó con 500 pruebas aprobadas y 3 omitidas. Después de añadir los capítulos se repitieron 17 pruebas de regresión centradas en los pilotos, el contrato MCP, los controles editoriales y el payload de publicación.
