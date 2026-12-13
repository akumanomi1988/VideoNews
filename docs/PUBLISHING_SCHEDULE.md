# Calendario de publicación de NewSphere

Convención del propietario del canal, aplicada por el operador de VideoNews AI Studio.

## Franjas

- **Laborables (lunes a viernes no festivos):** publicar en la franja habitual de tarde, en cuanto el vídeo pase `review_video` y la verificación de FFmpeg. No se fuerza una hora exacta.
- **Sábados, domingos y festivos nacionales o autonómicos de España:** publicar al **mediodía** (12:00, hora de Madrid). Si la producción termina antes, el vídeo se mantiene verificado y sin publicar hasta esa hora.

## Festivos que afectan a la semana del puente de diciembre de 2026

- Domingo 6 de diciembre: Día de la Constitución (festivo).
- Martes 8 de diciembre: Inmaculada Concepción (festivo).
- Lunes 7 de diciembre: laborable; publicación en la franja de tarde.

## Cómo se aplica

1. La fecha y la hora se calculan siempre en `Europe/Madrid` con la fecha real del sistema, no con la del brief.
2. Un vídeo que cruce la medianoche hacia un festivo se retiene hasta las 12:00 de ese festivo, aunque ya esté verificado.
3. La retención no cambia el brief, la privacidad (`public`) ni la autorización de publicación; solo el momento de llamar a `publish_youtube`.
4. Nunca se publica dos veces para "corregir" una hora: una publicación verificada es definitiva.

Última actualización: 7 de diciembre de 2026.
