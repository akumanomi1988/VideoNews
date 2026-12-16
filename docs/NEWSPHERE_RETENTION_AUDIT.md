# Auditoría de montaje de NewSphere · 20 de noviembre de 2026

Ocho MP4 locales, sus proyectos y los límites acústicos originales. Los primeros
30 segundos se reconstruyeron con las palabras cuyo inicio es anterior a 30 s.
El fichero de evidencia local `output/retention-audit/baseline.json` contiene
las aperturas completas, los tiempos por escena, la narración por escena y el
empaquetado guardado. La hoja de contacto toma fotogramas a 3, 11, 22 y 70 s,
y a ocho segundos del final. Las pausas se midieron entre palabras alineadas.
Los WAV de audición permiten valorar pronunciación y prosodia por separado.
Los datos del canal no se usaron para atribuir causalidad.

| Episodio | Máster | Recursos únicos | Planos medianos | Gráficos animados | Mayor pausa entre palabras |
| --- | ---: | ---: | ---: | ---: | ---: |
| GTA VI | 203,1 s | 8 | 25,4 s | 2 | 0,60 s |
| Compraventas INE | 216,3 s | 9 | 24,2 s | 2 | 0,62 s |
| Salario mínimo | 231,3 s | 12 | 19,4 s | 0 | 0,68 s |
| Programa de Vox | 217,8 s | 9 | 24,4 s | 2 | 0,72 s |
| Debate económico | 226,6 s | 10 | 22,7 s | 1 | 0,65 s |
| Rebaja de carburantes | 210,1 s | 10 | 20,7 s | 2 | 0,60 s |
| Vivienda y empleo | 226,2 s | 12 | 19,1 s | 1 | 0,64 s |
| Ayudas DANA Adam | 203,9 s | 9 | 22,9 s | 2 | 0,86 s |

## Observaciones por episodio

- **GTA VI.** «La edición básica de PlayStation cuesta casi ochenta euros en
  España» y «treinta imágenes por segundo» concretan el título. A 3, 11 y 22 s
  se mantiene la caja registradora de la miniatura. Podría exhibir precio
  y fluidez como dos momentos separados. El gráfico de fechas sí progresa.
  El cierre formula un criterio de compra y termina con una invitación genérica.
  Es una excepción temática frente a la especialización del canal.
- **Compraventas.** «El dato cuenta llaves que cambian de manos» hace accesible
  la diferencia entre operaciones y precios. La misma llave ocupa los tres
  primeros fotogramas de muestra. El 13,4 % del título sigue pendiente al
  llegar a 30 s. Adelantarlo y mostrar operaciones frente a precio evitaría
  que la llamada a la acción interrumpa el arranque.
- **Salario mínimo.** «El titular anuncia 65 euros más por paga» entrega una
  cifra, pero a continuación se enumeran tres preguntas y se pide suscripción.
  A 22 s aparece un nuevo recurso, aunque ninguno de los 12 tiene animación
  semántica registrada. Convertir bruto, complementos y retenciones en capas
  de una nómina permitiría seguir la explicación. El cierre contiene una lista
  práctica, pero no ofrece un siguiente vídeo sobre empleo.
- **Vox.** Llaves y solicitud distinguen compra y acceso a vivienda pública.
  Aparecen el saludo y una CTA antes de entrar en los detalles, y la misma
  imagen se mantiene en los tres puntos iniciales. Anticipar una propuesta
  concreta y rotular su condición de propuesta haría más preciso el contrato
  del título. La descripción conserva las fuentes electorales.
- **Debate económico.** «Cincuenta mil euros de salario medio y un millón de
  viviendas» abre sin saludo. La metáfora de las instrucciones de montaje
  sostiene el cierre. A 22 s ya aparece un gráfico, pero muestra participantes
  antes de contrastar los supuestos de sus promesas. El título omite las cifras
  que hacen concreta la apertura.
- **Carburantes.** «Los veinte céntimos siguen en diciembre» entrega la noticia
  de inmediato. El surtidor y después un documento acompañan el cambio de
  explicación. El título reserva espacio a «ojo con esto» que podría anticipar
  la distinción entre impuesto y precio final. El cierre da instrucciones
  prácticas y tiene relación editorial con futuros episodios de consumo.
- **Vivienda y empleo.** «Puedes conseguir trabajo y seguir sin poder mudarte»
  da una consecuencia relatable. A 22 s ya hay un segundo recurso; la CTA
  precede a la explicación del mecanismo. Conectar alquiler, mudanza y empleo
  a medida que se nombran daría un motivo a cada cambio visual. Tiene continuidad
  potencial con compraventas y el salario mínimo.
- **DANA Adam.** La persiana intacta con acceso cerrado es una hipótesis
  explícita que vuelve al final. No cambia de ilustración en las tres muestras
  iniciales y los importes aparecen más tarde. La descripción y los gráficos
  atribuyen la medida a la norma. El A/B local reutiliza este máster como
  control y superpone avisos sincronizados, sin reescribir la voz original.

## Qué estaba aplicado

- Studio versiona guion y storyboard. FFmpeg sincroniza escenas con límites
  acústicos y GraphicsEngine resuelve animaciones contra esos límites.
- Studio verifica códecs, duración, resolución, decodificación y correspondencia
  de recursos. La transición visual suele ser un fundido y cada escena tiene
  un recurso principal. Estos controles no comprueban la relación editorial
  de cada frase con la imagen.
- La plantilla de saludo y CTA estaba en las instrucciones y se observa en
  seis de las ocho aperturas. El montaje y la voz no validaban ese ritmo
  editorial. Las miniaturas y descripciones del corpus se conservan en los
  proyectos. Dentro de este corpus no consta una pantalla final interactiva
  verificada.

Las medidas de volumen, pausas y alineación no permiten juzgar expresividad,
acento o fatiga. Las cifras de actividad de prueba no permiten inferir
retención orgánica. El A/B local compara el montaje, no el rendimiento del canal.

## Revalidación de los másteres en Windows

La muestra se eligió por los temas solicitados y por disponibilidad de proyecto, MP4 y marcas de palabra. Se ejecutó ffprobe sobre cada fichero. Los límites de plano se reconstruyeron con el mismo cálculo de Studio y se contrastaron visualmente con la hoja de contacto. Las aperturas incluyen las palabras cuya marca inicial es anterior a 00:30; conservan el texto guardado.

Seis de ocho aperturas repiten la bienvenida. Los primeros planos duran entre 14,1 y 23,9 segundos. Los grafismos con archivo de animación se contabilizan por separado del movimiento de cámara. La duración y las pausas proceden de marcas de audio. La pronunciación, prosodia y fatiga quedan para la audición. Los datos disponibles no permiten atribuir estos patrones a una caída de audiencia.

### 1. GTA VI cuesta 79,99 € y sale a 30 FPS: por qué su lanzamiento decepciona

Proyecto `5053cca9d4ab43f8b0bfc7715131e665`. Máster de 203.08 s.

> Bienvenidos a NewSphere. Hoy vamos a hablar de por qué el estreno de Gran Theft Auto seis decepciona en puntos que importan. La edición básica de PlayStation cuesta casi ochenta euros en España. Y el gran escaparate de la generación llega con un objetivo de treinta imágenes por segundo. Vaya manera de pedirle al jugador que pague como en primera fila y acepte el menú cerrado. Dale a me gusta, suscríbete, activa la campana y dime qué cambiarías tú: el precio, la fluidez o las misiones.

- Gancho y desarrollo. Precio y fluidez se anuncian pronto. La valoración «decepciona» se adelanta a la comparación.
- Correspondencia visual. La caja registradora se mantiene durante la primera escena. El calendario posterior aporta datos; una comparación de framerate y precio ayudaría antes.
- Planos en segundos. 23.5, 21.1, 26.5, 27.8, 24.3, 26.7, 31.3, 21.9. 8 recursos por hash y 2 con animación registrada.
- Voz. Mayor pausa entre palabras 0.60 s. La alineación y las pausas no evalúan la calidad de la interpretación.
- Cierre y continuidad. Enlazar un análisis de rendimiento si existe; el cierre actual invita a suscribirse.
- Empaquetado. Miniatura «GTA VI a 30 FPS». Descripción de 1697 caracteres. Su texto completo y el título guardado constan en el registro local de auditoría.

### 2. El INE registra un 13,4 % menos de compraventas de vivienda en septiembre

Proyecto `8d154b25b3e1444a90ac21c1124d7213`. Máster de 216.33 s.

> Bienvenidos a NewSphere. Hoy vamos a hablar de la caída de las compraventas de vivienda en España. Imagina que llevas semanas mirando pisos. Lees que se han vendido menos y, por un segundo, te ves negociando una rebaja. Pero el dato cuenta llaves que cambian de manos. Para saber qué pasa con la etiqueta del precio, hace falta mirar la otra mitad de la foto. Antes de seguir, dale a me gusta, suscríbete, activa la campana y dime: si buscaras piso, ¿qué cambiarías tú, el barrio o el tamaño?

- Gancho y desarrollo. Promesa útil: distinguir transacciones de precios. La hipótesis llega antes que la cifra del titular.
- Correspondencia visual. La llave mantiene el encuadre durante la apertura. Mostrar desde el principio dos series separadas con sus periodos y unidades.
- Planos en segundos. 22.4, 17.9, 25.9, 25.0, 20.5, 24.2, 31.4, 25.6, 23.3. 9 recursos por hash y 2 con animación registrada.
- Voz. Mayor pausa entre palabras 0.62 s. La alineación y las pausas no evalúan la calidad de la interpretación.
- Cierre y continuidad. El cierre da una pista práctica sobre precios comparables y luego vuelve a la suscripción.
- Empaquetado. Miniatura «Menos ventas de pisos». Descripción de 1143 caracteres. Su texto completo y el título guardado constan en el registro local de auditoría.

### 3. El SMI sube a 1.286 € en 2027: qué notarás en tu nómina

Proyecto `7ce4fd67ba2f4c0a8b1c7e133a9277f1`. Máster de 231.33 s.

> Bienvenidos a NewSphere. Hoy vamos a hablar de la subida del salario mínimo en 2027. El titular anuncia 65 euros más por paga. Pero cuando abras la nómina, hay tres preguntas distintas: cuánto sube el mínimo bruto, qué ocurre con los impuestos y cómo cuentan los complementos que ya cobras. Si esta noticia te afecta, o simplemente quieres entenderla sin traducir un real decreto, dale a like, suscríbete y activa la campana. Y cuéntame: ¿qué cambiarías tú para que una subida

- Gancho y desarrollo. «65 euros más por paga» concreta la promesa. Se juntan bruto, impuestos y complementos antes de explicar cada caso.
- Correspondencia visual. Doce recursos y cero animaciones registradas. Una nómina simulada por capas aclararía bruto, complementos y retención.
- Planos en segundos. 19.8, 19.0, 23.4, 16.1, 14.9, 16.3, 14.7, 20.2, 21.6, 19.7, 17.7, 28.0. 12 recursos por hash y 0 con animación registrada.
- Voz. Mayor pausa entre palabras 0.68 s. La alineación y las pausas no evalúan la calidad de la interpretación.
- Cierre y continuidad. El cierre pide suscripción y temas siguientes. Es más útil enlazar una explicación de nómina.
- Empaquetado. Miniatura «65 € MÁS, ¿AL BOLSILLO?». Descripción de 1707 caracteres. Su texto completo y el título guardado constan en el registro local de auditoría.

### 4. VOX propone bajar impuestos y dar prioridad a españoles en vivienda pública

Proyecto `58af2ba9a6d54c7ebf75f807cc53daab`. Máster de 217.75 s.

> Bienvenidos a NewSphere. Hoy vamos a hablar del programa electoral de Vox para el veintinueve de noviembre. Imagina que en una mano tienes la llave de tu primera casa y en la otra, la solicitud de vivienda pública. Vox propone quitar impuestos en un lado y cambiar quién tiene prioridad en el otro. Son dos puertas distintas, y conviene mirar qué llave abre cada una. Dale a me gusta, suscríbete, activa la campana y cuéntame: ¿qué cambiarías tú? Hoy vamos a ver cuánto promete quitar Vox de la factura,

- Gancho y desarrollo. Las dos llaves representan dos propuestas distintas. El saludo y la petición de interacción aplazan sus condiciones.
- Correspondencia visual. La metáfora inicial dura más de veinte segundos. Dos tarjetas con fuente y condición distinguirían impuesto y prioridad.
- Planos en segundos. 22.3, 19.1, 24.4, 22.9, 26.8, 28.4, 25.5, 23.4, 25.0. 9 recursos por hash y 2 con animación registrada.
- Voz. Mayor pausa entre palabras 0.72 s. La alineación y las pausas no evalúan la calidad de la interpretación.
- Cierre y continuidad. Cita programa y convocatoria. El CTA de cierre vuelve a abrir una elección de temas.
- Empaquetado. Miniatura «Propuestas de VOX». Descripción de 1212 caracteres. Su texto completo y el título guardado constan en el registro local de auditoría.

### 5. Debate económico: las cifras grandes y las preguntas pendientes

Proyecto `9df0f7e5e2bb4bc2a13c56a9ffa87b48`. Máster de 226.58 s.

> Cincuenta mil euros de salario medio y un millón de viviendas. Las cifras del debate suenan grandes, pero todavía faltan las instrucciones de montaje. El encuentro económico de anoche en laSexta dejó propuestas muy distintas. Para entenderlas, la pregunta útil no es quién habló más alto, sino qué promete cada uno y cómo pretende conseguirlo. Por el PSOE participó Carlos Cuerpo y por el PP, Juan Bravo. Frente Amplio estuvo representado por Pablo Bustinduy y Vox por José María Figaredo.

- Gancho y desarrollo. Abre con cincuenta mil euros y un millón de viviendas. Promete examinar cómo se lograrían, aunque la lista de participantes interrumpe el avance.
- Correspondencia visual. Las maquetas contextualizan la vivienda, pero los datos requieren un cuadro de compromisos y medidas.
- Planos en segundos. 21.0, 26.0, 22.0, 23.3, 22.6, 24.5, 23.1, 22.7, 19.7, 21.5. 10 recursos por hash y 1 con animación registrada.
- Voz. Mayor pausa entre palabras 0.65 s. La alineación y las pausas no evalúan la calidad de la interpretación.
- Cierre y continuidad. Retoma la metáfora de las instrucciones. Una continuación debe desarrollar una medida concreta.
- Empaquetado. Miniatura «FALTA EL CÓMO». Descripción de 1726 caracteres. Su texto completo y el título guardado constan en el registro local de auditoría.

### 6. Gasolina y diésel: siguen los 20 céntimos, pero ojo con esto

Proyecto `1c25d529e9954b9cbc3bf37418f436d4`. Máster de 210.06 s.

> Los veinte céntimos siguen en diciembre. Pero no son un cupón que puedas exigir en la caja de la gasolinera. La noticia tiene dos partes: continúa la rebaja fiscal de gasolina y diésel, y eso no significa que el surtidor vaya a marcar veinte céntimos menos mañana. Vamos a separar el alivio del espejismo. La novedad se conoció este trece de noviembre, tras publicarse los datos de precios de octubre. El Independiente y elDiario.es coinciden: esos datos mantienen la rebaja

- Gancho y desarrollo. Abre con una cifra y aclara que el efecto en surtidor es distinto. «Vamos a separar el alivio del espejismo» añade énfasis sin un dato nuevo.
- Correspondencia visual. La gasolinera aparece repetida en las muestras iniciales. Una fórmula visual separaría impuesto y precio final de inmediato.
- Planos en segundos. 19.6, 20.5, 22.6, 22.0, 22.0, 20.4, 21.7, 20.9, 20.3, 20.2. 10 recursos por hash y 2 con animación registrada.
- Voz. Mayor pausa entre palabras 0.60 s. La alineación y las pausas no evalúan la calidad de la interpretación.
- Cierre y continuidad. Distingue precio y vigencia normativa. Puede continuar hacia el coste de otros suministros.
- Empaquetado. Miniatura «SIGUEN LOS 20 CÉNTIMOS». Descripción de 1563 caracteres. Su texto completo y el título guardado constan en el registro local de auditoría.

### 7. Bruselas avisa: la falta de vivienda puede frenar el empleo en España

Proyecto `6c98dcff57f04888a7a8f32d28dfcae4`. Máster de 226.21 s.

> Bienvenidos a NewSphere. Hoy vamos a hablar de la advertencia de Bruselas sobre la vivienda y el empleo en España. Puedes conseguir trabajo y seguir sin poder mudarte. Esa puerta cerrada también puede frenar la economía. Si te interesa entender cómo te afecta, dale a me gusta, suscríbete y activa la campana. Y nos interesa saber qué cambiarías tú para mejorar el acceso a la vivienda. Hoy vamos a ver qué ha dicho la Comisión, cómo conecta el alquiler con el empleo y por qué construir más no

- Gancho y desarrollo. La conexión «puedes conseguir trabajo y seguir sin poder mudarte» traduce el informe a una situación comprensible. Las llamadas a interactuar ocupan parte de la apertura.
- Correspondencia visual. La puerta representa una barrera. Un diagrama alquiler, distancia y movilidad aportaría relaciones visibles.
- Planos en segundos. 14.1, 18.1, 19.6, 18.4, 19.3, 18.8, 19.0, 19.1, 18.4, 19.7, 21.4, 20.3. 12 recursos por hash y 1 con animación registrada.
- Voz. Mayor pausa entre palabras 0.64 s. La alineación y las pausas no evalúan la calidad de la interpretación.
- Cierre y continuidad. Termina con otra invitación de interacción. Puede continuar en el episodio sobre compraventas, si se explica la relación.
- Empaquetado. Miniatura «TRABAJO SÍ, CASA NO». Descripción de 1705 caracteres. Su texto completo y el título guardado constan en el registro local de auditoría.

### 8. El Congreso avala las ayudas por la DANA Adam: quién puede pedirlas

Proyecto `e16b1b1aeedd4fd688f1635eb572b17a`. Máster de 203.88 s.

> Bienvenidos a NewSphere. Hoy vamos a hablar de las ayudas tras la dana Adam. Imagina que tienes un bar y que, después de la riada, encuentras la persiana intacta. Pero la calle está cortada, los clientes no pueden llegar y el negocio pierde varios días de actividad. El decreto contempla algo que a primera vista parece raro: también puedes acreditar el impacto aunque el agua no haya entrado. Dale a me gusta, suscríbete, activa la campana y dime qué cambiarías tú para que estas ayudas lleguen antes.

- Gancho y desarrollo. El ejemplo del bar con persiana intacta hace comprensible una condición poco intuitiva. El CTA llega en medio de la explicación.
- Correspondencia visual. El primer plano dura cerca de 24 segundos. Separar acceso cortado, efecto económico y prueba documental mediante revelaciones.
- Planos en segundos. 23.9, 18.2, 23.7, 21.5, 22.8, 22.9, 21.1, 24.8, 24.9. 9 recursos por hash y 2 con animación registrada.
- Voz. Mayor pausa entre palabras 0.86 s. La alineación y las pausas no evalúan la calidad de la interpretación.
- Cierre y continuidad. Resuelve con comprobaciones prácticas. El cierre promete seguimiento sin seleccionar un vídeo relacionado.
- Empaquetado. Miniatura «Ayudas tras la DANA». Descripción de 1488 caracteres. Su texto completo y el título guardado constan en el registro local de auditoría.

### Correcciones prioritarias

1. Entregar la consecuencia y su evidencia visual desde la primera frase.
2. Tratar un cambio de cifra, documento o relación como evento visual con un tiempo de audio verificable.
3. Comparar voces con el mismo texto y volumen equiparado.
4. Usar un cierre relacionado cuando el catálogo contenga una continuación editorial útil.

### Marcas acústicas comprobadas

En Compraventas, «trece coma cuatro por ciento» empieza a los 51,98 s. El piloto de vivienda lleva la cifra a los 6,807 s y la acompaña con un rótulo sobre la ilustración Rubber Hose. En GTA VI, «casi ochenta euros» se oye desde 9,77 s.

La primera petición de suscripción empieza a los 17,49 s en Vivienda y empleo, 23,18 s en Programa de Vox, 24,23 s en Compraventas, 24,36 s en GTA VI, 24,87 s en Ayudas DANA Adam y 25,73 s en Salario mínimo. Son seis interrupciones observadas antes de 30 s. La muestra sirve para decidir qué probar en un nuevo montaje. Los contadores públicos incluyen actividad de prueba reportada por el propietario y carecemos de una serie orgánica que mida el efecto de esas interrupciones.
