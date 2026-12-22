# AD-35: planificar con APScheduler 3 y una bitácora propia de cada intento

- **Estado:** propuesta (pasa a aceptada al integrarse este PR)
- **Fecha:** 2026-12-21
- **Deciden:** Diego, Angélica
- **Historia:** AGI-55 (HU-56)

## Contexto

[AD-08](0001-0020-decisiones-del-sprint-0.md) decidió un planificador con almacén en la base de datos y sin broker de mensajería para los
trabajos con hora fija (convocatoria, recordatorio matutino, limpieza por retención), el
post-procesamiento de la daily y la respuesta diferida a Slack. El código ya creaba un
`AsyncIOScheduler` de APScheduler 3 con `SQLAlchemyJobStore` en la base del catálogo (un solo
planificador para todos los tenants, AD-29), pero AGI-55 pide más de lo que APScheduler 3 da:

- **Estado de cada ejecución** (pendiente, en ejecución, completado, fallido). El almacén de
  APScheduler solo guarda el trabajo serializado y su próxima hora, y borra un trabajo de una sola
  vez en el instante de lanzarlo: si el proceso cae a mitad, el trabajo se pierde sin rastro.
- **Reintentos con una política definida.** APScheduler 3 no reintenta: una excepción solo emite un
  evento.
- **Consulta** del estado.
- **Ejecutar tras un reinicio** lo que venció con el servicio apagado. Por defecto APScheduler
  descarta un trabajo que llega más de un segundo tarde.

## Decisión

APScheduler 3 decide **cuándo**; Agilina registra **qué pasó**.

- El almacén de APScheduler (`scheduled_jobs`, en el catálogo) guarda lo programado. Todo trabajo
  apunta a una sola función por referencia textual, `agilina_api.bootstrap.scheduled_jobs:run_scheduled_job`,
  con argumentos simples (identificador, tarea, intento, tenant y carga de valores primitivos).
- La tabla **`job_run`** del catálogo guarda una fila por intento, con su estado, su error y
  cuándo se reintenta. La escribe un ejecutor propio (`RunScheduledJob`) que envuelve cada tarea.
- La **política de reintentos** es de cada tarea; por defecto, tres intentos: el segundo al minuto y
  el tercero a los cinco minutos de cada fallo. `PermanentJobError` no se reintenta. Un reintento es
  un trabajo de una sola vez (`<job_id>#attempt-<n>`), así que nunca toca la programación del
  trabajo.
- Ante un reinicio: `misfire_grace_time=None` (lo vencido corre al volver, sin importar la demora),
  `coalesce=True` (un recurrente que se perdió varias veces corre una) y, antes de arrancar, los
  intentos que quedaron «en ejecución» se dan por fallidos y se reintentan según su política.
- Los casos de uso programan por el puerto `JobScheduler`; ninguno importa APScheduler
  (import-linter lo verifica).

## Alternativas descartadas

| Alternativa | Por qué no |
| --- | --- |
| APScheduler 4 | Trae almacén con estados y reintentos, pero sigue en alfa y su API cambia entre versiones |
| `procrastinate` (cola sobre PostgreSQL) | No necesita broker, pero es otra dependencia con su propio proceso trabajador para un puñado de trabajos al día |
| Celery o RQ | Necesitan un broker (Redis o RabbitMQ): ya descartados en AD-08 |
| Guardar el estado en los eventos de APScheduler (`add_listener`) | Los oyentes no saben de intentos ni de reintentos, y no recuperan un trabajo que el reinicio cortó |

## Consecuencias

- **Réplica única.** El planificador corre dentro de la API: con dos réplicas cada trabajo correría
  dos veces. La bitácora es la base para un bloqueo por trabajo si algún día se escala.
- **Referencias estables.** Mover o renombrar `run_scheduled_job` rompe los trabajos ya guardados, y
  los argumentos solo pueden ser valores primitivos (se guardan serializados). Las tareas deben ser
  idempotentes: tras un fallo o un reinicio pueden correr más de una vez.
- **Solo el proceso de la API programa.** El planificador no ve los trabajos que agregue otro proceso
  hasta su siguiente despertar; por eso `make jobs` solo lee la bitácora.
- **E/S síncrona en el bucle de eventos.** El almacén de APScheduler 3 usa SQLAlchemy síncrono
  dentro del bucle de la API; con pocos trabajos al día, cada consulta bloquea unos milisegundos.
- Revertirla es reemplazar `ApSchedulerJobScheduler` y la función de arranque: los casos de uso y la
  bitácora no cambian.
