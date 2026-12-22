# AD-01 a AD-20: decisiones del Sprint 0

- **Estado:** aceptadas; la columna «Hoy» dice cuáles se precisaron después
- **Fecha:** septiembre de 2026 (Sprint 0)
- **Deciden:** Diego, Angélica

Se tomaron en el documento de arquitectura del Sprint 0 (sección 3), que vive fuera del
repositorio. Se transcriben resumidas porque el código y la documentación las citan por su número.
Como cualquier ADR, no se editan para cambiar una decisión: se supersede con una nueva y se anota
en «Hoy».

| # | Decisión | Alternativas descartadas | Por qué | Hoy |
| --- | --- | --- | --- | --- |
| AD-01 | Aplicación web propia con la sala de voz embebida | Plugin de Teams, bot de Meet o de Zoom | Facilitar exige que el agente hable y ceda turnos; las plataformas cerradas no lo permiten sin fricción | Vigente |
| AD-02 | LiveKit como transporte de audio y LiveKit Agents (Python) como marco del agente | WebRTC a mano, Jitsi, Daily | Da la sala, el SDK del navegador y el despacho de agentes | Vigente. Sus detectores en la nube están apagados ([AD-32](0032-no-enviar-audio-a-los-detectores-de-livekit-en-la-nube.md)) |
| AD-03 | Backend en Python con FastAPI | C#/.NET | El agente es Python; otro lenguaje duplicaría herramientas y modelos de dominio. El Excel se genera con openpyxl | Vigente |
| AD-04 | Angular en la web | React, por los componentes de LiveKit | La sala es de audio y mínima: basta `livekit-client` | Vigente ([AD-26](0026-organizar-y-equipar-la-aplicacion-web.md)) |
| AD-05 | Un repositorio, tres desplegables: API, worker y transcripción | Monolito, repositorios separados | Reiniciar la API no puede matar una ceremonia en curso; el repositorio único conserva el contrato como código | Vigente. La transcripción ya no tiene código propio ([AD-33](0033-servir-la-transcripcion-con-speaches-en-una-gpu-bajo-demanda.md)) |
| AD-06 | LiveKit despacha al agente cuando se crea la sala | Que la API lance el proceso | Reimplementar ese arranque es plomería duplicada y frágil | Vigente ([ciclo de vida del agente](../ciclo-de-vida-del-agente.md)) |
| AD-07 | El agente no accede a la base de datos: dos operaciones contra la API | Acceso directo del agente a los datos | Reduce la superficie de ataque y desacopla al worker del esquema | Vigente ([contrato](../contrato-worker-api.md)); lo verifica `import-linter` |
| AD-08 | Planificador persistido en la base de datos, sin broker | Celery con Redis, RabbitMQ | Un broker es infraestructura de más para dos personas y una ceremonia diaria | Vigente. Supone una sola réplica de la API |
| AD-09 | Whisper autohospedado sobre GPU | Deepgram, STT gestionado | Evita el costo por minuto y mantiene el audio bajo control del equipo | Precisada por [AD-33](0033-servir-la-transcripcion-con-speaches-en-una-gpu-bajo-demanda.md): speaches en una GPU bajo demanda |
| AD-10 | ElevenLabs para la voz | Piper autohospedado, Cartesia | La calidad de la voz decide si la intervención se siente conversación o notificación | Vigente |
| AD-11 | Gemini Flash como LLM | GPT-4o mini, Claude Haiku, modelo local | Nivel gratuito, latencia baja y buen desempeño en los dos idiomas | Vigente, sin implementar. El spike pidió reintentos y un modelo de respaldo |
| AD-12 | Keycloak autohospedado para la identidad | Identidad propia, Auth0, Entra ID | OIDC, usuarios y cuentas de servicio, sin costo | Vigente: un realm por organización ([AD-29](0029-un-tenant-es-una-organizacion-con-su-base-y-su-realm.md)) |
| AD-13 | Jira como gestor de issues | Azure DevOps | Decisión del equipo | Vigente, sin implementar |
| AD-14 | Microsoft Graph para calendario y almacenamiento | Google Calendar, conector de calendario de Slack | Graph ya hace falta para OneDrive: el calendario es un permiso más | Vigente, sin implementar |
| AD-15 | Atribuir por la pista de audio de cada participante | Diarización del audio mezclado | La identidad viene en el token de LiveKit: la atribución es exacta y gratis | Vigente |
| AD-16 | Puertos y adaptadores para integraciones y modelos | Llamar a los SDK desde la lógica de negocio | La lógica no debe conocer Slack, Jira ni ElevenLabs | Vigente ([AD-21](0021-organizar-el-codigo-en-contextos-y-capas.md)) |
| AD-17 | PostgreSQL con SQLAlchemy y Alembic | — | El dominio es relacional | Vigente. Las migraciones se escriben a mano, en SQL |
| AD-18 | AWS como nube | — | Decisión del equipo | Vigente |
| AD-19 | El LLM no interviene durante la ronda: razona una vez, al cerrar, sobre la transcripción completa | Analizar turno a turno | Pagaría el mismo texto dos veces y sumaría latencia a la ceremonia sin aportar nada | Vigente; el spike la confirmó |
| AD-20 | Todo se guarda y opera en UTC y se muestra en la zona del navegador, sin zona por equipo. La hora de la daily la fija el Administrador y la del recordatorio, cada integrante; ambas guardan su zona de captura | Una zona horaria por equipo | Los integrantes pueden vivir en países distintos, y guardar solo UTC correría la hora con el horario de verano | Precisada por [AD-31](0031-guardar-la-hora-de-la-daily-en-utc-con-su-zona-de-captura.md) |
