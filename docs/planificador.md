# Planificador de trabajos

Cómo la API corre trabajos en segundo plano: a una hora fija, de forma recurrente o diferidos, sin
broker de mensajería ([AD-08](adr/0001-0020-decisiones-del-sprint-0.md) y
[AD-35](adr/0035-planificar-con-apscheduler-3-y-una-bitacora-propia.md)).
Lo entrega AGI-55 (HU-56); los trabajos reales (convocatoria, recordatorio matutino, limpieza por
retención, post-procesamiento, respuesta diferida a Slack) los agregan sus propias historias.

## Conceptos

| Término | Qué es |
| --- | --- |
| **Tarea** (`task`) | Algo que la API sabe hacer, con un nombre estable (`scheduler.heartbeat`) y su política de reintentos. Vive en el catálogo de tareas (`bootstrap/scheduling.py`, `task_catalog`) |
| **Trabajo** (`job`) | Una tarea programada con su expresión de tiempo, su identificador (`job_id`), el tenant al que pertenece (o ninguno) y sus argumentos. Lo guarda APScheduler en `scheduled_jobs` |
| **Intento** (`job run`) | Cada vez que un trabajo corre o va a correr: una fila de `job_run` |

Las dos tablas viven en la base del catálogo: un solo planificador atiende a todos los tenants y cada
trabajo lleva el *slug* de su tenant en los argumentos.

## Estados de un intento

```
pending ──► running ──► completed
                  └───► failed ──(si la política da otro)──► nuevo intento pending
```

| Estado | Significa |
| --- | --- |
| `pending` | Programado; todavía no le llega la hora |
| `running` | En ejecución |
| `completed` | Terminó bien |
| `failed` | Falló; queda su `error` (tipo y mensaje, cortado a 500 caracteres, nunca los argumentos) y, si se reintenta, `retry_at` |

Un fallo es **final** cuando no tiene `retry_at`: no queda ningún intento por delante.

## Política de reintentos

- **Por defecto, tres intentos.** El primero a su hora; si falla, el segundo **un minuto** después;
  si vuelve a fallar, el tercero **cinco minutos** después. Si el tercero falla, el trabajo queda
  `failed` y el error se registra en el log de la API.
- **Cada tarea puede declarar la suya** al registrarse: `RegisteredTask(task, RetryPolicy(delays=(...)))`.
  `delays` son las esperas antes de cada intento extra; `RetryPolicy(delays=())` es un solo intento.
- **Un error que no se arregla reintentando** se lanza como `PermanentJobError` (por ejemplo, una
  credencial revocada): se registra y no se reintenta.
- **Una tarea que el catálogo no conoce** (se borró del código) falla sin reintentos.
- Cada intento extra es un trabajo de una sola vez, `<job_id>#attempt-<n>`: reintentar no cambia la
  programación del trabajo original.

## Qué pasa al reiniciar

- Lo programado está en la base, no en memoria: sobrevive al reinicio.
- Un trabajo cuya hora pasó con la API apagada **corre al volver**, sin importar cuánto tarde
  (`misfire_grace_time=None`). Un recurrente que se perdió varias veces corre **una sola vez**
  (`coalesce=True`).
- Un intento que quedó `running` porque el proceso cayó a mitad se marca `failed` con el error
  «Interrupted by a restart of the service» y se reintenta según su política. Esto ocurre al arrancar,
  antes de que el planificador empiece a disparar.
- El planificador corre **dentro del proceso de la API, con una sola réplica**. Con dos réplicas,
  cada trabajo correría dos veces.
- Si la base no está disponible al arrancar, la API arranca **sin planificador** y lo registra.

## Cómo agregar una tarea

1. Escribe la tarea como un callable asíncrono `(tenant: str | None, payload) -> None` en la capa
   `application` del contexto al que pertenece. **Debe ser idempotente:** tras un fallo o un
   reinicio puede correr más de una vez para el mismo trabajo.
2. Regístrala en `task_catalog` (`bootstrap/scheduling.py`) con un nombre estable
   (`<contexto>.<accion>`) y, si hace falta, su política.
3. Prográmala con el caso de uso `ScheduleJob`:

   ```python
   await schedule_job.handle(
       ScheduleJob(JobSpec(
           job_id=f"ceremonies.call:{ceremony_id}",
           task="ceremonies.call",
           schedule=AtInstant(starts_at),          # o Cron("0 8 * * 1-5", "America/Bogota")
           tenant="acme",
           payload={"ceremony_id": str(ceremony_id)},
       ))
   )
   ```

   - El `job_id` lo elige quien programa: volver a programar el mismo id **reemplaza** el trabajo y
     su intento pendiente.
   - Los argumentos solo pueden ser valores simples (`str`, `int`, `float`, `bool`, `None`): se
     guardan serializados y un objeto de dominio se rompería en cuanto cambie su clase.
   - El crontab tiene cinco campos y se lee en UTC salvo que se indique la zona (AD-31).
   - Nada fuera del proceso de la API debe programar: el planificador no ve lo que agregue otro
     proceso hasta su siguiente despertar.
4. No muevas ni renombres `agilina_api.bootstrap.scheduled_jobs:run_scheduled_job`: esa referencia
   está escrita en cada trabajo guardado.

## Cómo consultar el estado

La consulta es la función `ListJobRuns` (no hay ruta HTTP). Para el operador:

```bash
make jobs                                  # los últimos 50 intentos
make jobs status=failed                    # pending | running | completed | failed
make jobs job=scheduler.heartbeat limit=10
```

## El trabajo de prueba

`scheduler.heartbeat` corre a una hora fija (por defecto `0 6 * * *`, a las 6:00 UTC; variable
`AGILINA_SCHEDULER_HEARTBEAT_CRON`) y solo escribe «Scheduler heartbeat» en el log. La API lo
programa al arrancar. Para una demo, `AGILINA_SCHEDULER_HEARTBEAT_CRON="*/2 * * * *"` lo hace correr
cada dos minutos: se ve en `make jobs`, también después de `make restart`.
