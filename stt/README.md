# stt: la transcripción

La transcripción de Agilina es **speaches 0.8.3**, un servidor compatible con la API de OpenAI que
corre faster-whisper ([AD-33](../docs/adr/0033-servir-la-transcripcion-con-speaches-en-una-gpu-bajo-demanda.md)).
Aquí no hay un servicio propio: está cómo se despliega, cómo se precarga el modelo, cómo se
enciende y se apaga la GPU, y cómo se mide.

```
warmup.py           descarga y carga el modelo y transcribe warmup.wav (corre en la imagen de speaches)
warmup.wav          0,7 s de voz para el calentamiento
compose.gpu.yml     speaches CUDA y su calentamiento, en la instancia
gpu.sh              operar la instancia desde tu máquina (make gpu c=…)
gpu.env.example     su configuración; se copia a gpu.env, que no se versiona
instance/           lo que se instala en la instancia: arranque, servicio de systemd y vigilante
bench/              mediciones de calidad (WER) y de concurrencia
```

| Dónde | Imagen | Modelo | Para qué |
| --- | --- | --- | --- |
| Local (`make stt`) | `speaches 0.8.3-cpu`, por digest | `Systran/faster-whisper-small`, int8 | Desarrollar con transcripción real. Tarda 2–3,5 s por segmento: no sirve para medir latencia |
| GPU (`make gpu c=start`) | `speaches 0.8.3-cuda`, por digest | `deepdml/faster-whisper-large-v3-turbo-ct2`, float16 | Las ceremonias y las mediciones |

## El contrato

El worker usa `SpeachesTranscriber` (`agent/src/agilina_agent/infrastructure/speaches_transcriber.py`):

| Ruta | Para qué |
| --- | --- |
| `POST /v1/audio/transcriptions` | Campos de formulario `file`, `model`, `language` (`es`, `en`), `prompt` (el vocabulario, opcional), `response_format=json` y `stream=true` |
| `GET /health` | `OK` cuando el servidor responde, aunque el modelo no esté cargado |
| `GET /api/ps` | Los modelos cargados en memoria: el servicio está **listo** cuando aparece el del worker |

- **Vocabulario.** Va en `prompt`, que speaches le pasa a Whisper como `initial_prompt`: una frase
  con los nombres propios y términos del equipo ("Agilina, Keycloak, Playwright, LiveKit…"). En el
  spike corrigió "Kiklook" → "Keycloak" sin costo de latencia medible. Por ahora es uno por
  despliegue (`AGILINA_STT_VOCABULARY`); el de cada equipo llega con HU-24, y el puerto ya lo recibe
  por llamada.
- **Parcial y final.** Con `stream=true` speaches responde eventos SSE `data: {"text": "…"}`, uno
  por cada segmento de Whisper a medida que lo decodifica. El adaptador entrega un
  `TranscriptUpdate` parcial con el texto acumulado en cada evento y uno final al cerrar el
  stream. No hay parciales mientras la persona sigue hablando.
- **Estados.** `state()` devuelve `UNREACHABLE` (no responde), `LOADING_MODEL` (responde, el modelo
  aún no está en `/api/ps`) o `READY`.
- **Errores.** Un estado distinto de 200, una falla de red o un evento mal formado levantan
  `TranscriptionUnavailableError`.

speaches comparte un solo modelo entre peticiones; con `WHISPER__NUM_WORKERS=1` las
transcripciones simultáneas hacen fila (lo mide `bench/load.py`).

## En local

```bash
make stt
```

Levanta speaches en CPU en <http://localhost:8001> y corre `stt-warmup`, que descarga `small`
(~460 MB, solo la primera vez, al volumen `stt-models`), lo carga y transcribe `warmup.wav`.
`make agent` lo hace solo antes de arrancar el worker. El modelo sale de `AGILINA_STT_MODEL`
en `.env`; en un Mac con Apple silicon la imagen es arm64 y corre en CPU, porque Docker no ve la
GPU del Mac.

## La GPU

Una g4dn.xlarge (T4, 16 GB) en us-east-2, con 80 GB de disco, que **solo está encendida para la
ceremonia**. Se necesita la AWS CLI v2 con credenciales (`aws configure`), `ssh` y `rsync`.

### Crearla (una vez)

1. Pide en Service Quotas la cuota de instancias G y VT bajo demanda (8 vCPU) en us-east-2, si
   la cuenta no la tiene.
2. Crea un par de llaves en EC2 (`agilina-stt`) y guarda el `.pem` en `~/.ssh/agilina-stt.pem`
   con permisos `600`.
3. `cp stt/gpu.env.example stt/gpu.env` y llena `AWS_PROFILE`, `GPU_KEY_NAME`, `GPU_SSH_CIDR`
   (tu IP pública con `/32`) y `GPU_ALERT_EMAIL`.
4. Crea la instancia, instala el servicio y el presupuesto:

```bash
make gpu c=create
```

```bash
make gpu c=deploy
```

```bash
make gpu c=budget
```

`create` busca la AMI "Deep Learning Base AMI with Single CUDA (Ubuntu 24.04)" más reciente de
Amazon (o usa `GPU_AMI_ID`), abre SSH solo desde `GPU_SSH_CIDR` y lanza la instancia con IMDSv2
y **detenerse al apagarse** (`instance-initiated-shutdown-behavior stop`), que es lo que permite
al vigilante apagarla. `deploy` copia `stt/` a `/opt/agilina-stt`, escribe `stt.env` con las
variables `STT_*` de `gpu.env`, instala las unidades de systemd y espera a que esté **Listo**.
Repite `deploy` después de cambiar `stt/` o `gpu.env`.

### Usarla

```bash
make gpu c=start
```

Enciende la instancia y muestra los estados con los segundos transcurridos hasta **Listo**. Al
arrancar, `agilina-stt.service` levanta speaches y corre el calentamiento (dos intentos).

```bash
make gpu c=tunnel
```

Deja speaches en <http://localhost:8001> por un túnel SSH (la instancia solo lo publica en su
`127.0.0.1`; no hay puerto abierto a internet). Si tienes `make stt` corriendo, detenlo o usa
`STT_LOCAL_PORT=8002 make gpu c=tunnel`.

| Comando | Qué hace |
| --- | --- |
| `make gpu c=status` | Apagada, Encendiendo, Cargando modelo, Listo, Error o Apagando |
| `make gpu c=stop` | La apaga ya |
| `make gpu c=sessions` | Cada encendido: inicio, fin, minutos, costo, tarifa, por qué terminó y cuántas transcripciones hubo |
| `make gpu c=ssh` | Una terminal en la instancia (`journalctl -u agilina-stt`, `docker logs agilina-stt`) |

### Apagado automático

`agilina-stt-idle.timer` corre `instance/watchdog.py check` cada minuto. Cuenta las
transcripciones en el registro de accesos de speaches (`POST /v1/audio/transcriptions`) y apaga
el sistema, lo que detiene la instancia, por la primera regla que se cumpla:

| Motivo | Cuándo | Variable (minutos) |
| --- | --- | --- |
| `max_uptime` | Lleva encendida más que el máximo, se use o no | `STT_MAX_MINUTES=120` |
| `boot_failed` | No llegó a Listo en ese tiempo | `STT_BOOT_TIMEOUT_MINUTES=20` |
| `never_used` | Está lista y nadie transcribió | `STT_STANDBY_MINUTES=30` |
| `idle` | Pasó ese tiempo desde la última transcripción | `STT_IDLE_MINUTES=5` |

Al apagarse por cualquier motivo, incluido `gpu.sh stop` (`external`), `agilina-stt.service`
anota la sesión en `/var/lib/agilina-stt/sessions.csv`, con el costo calculado a
`STT_HOURLY_USD` y un mínimo de 60 s facturados.

### Costo

- **Cómputo:** USD 0,526/h bajo demanda, ~USD 0,18 por una daily de 15 minutos más el arranque
  (`make gpu c=sessions` da el de cada encendido).
- **Disco:** los 80 GB gp3 se cobran aunque la instancia esté detenida, ~USD 6,4 al mes.
- **Alertas:** `make gpu c=budget` crea un presupuesto mensual de `GPU_BUDGET_USD` sobre la cuenta
  con alertas por correo al 50, 80 y 100 % del gasto **real**. No uses el límite de gasto de la
  experiencia simplificada de AWS: pausa el proyecto según el gasto proyectado del mes, y una GPU
  encendida un rato proyecta cientos de dólares (HU-01).

## Mediciones

Las grabaciones no se versionan: van en `stt/bench/recordings/` (ignorada) con un `manifest.csv`
como `bench/manifest.example.csv`. Cada fila es un audio (WAV mono de 16 kHz), su idioma, la
transcripción de referencia escrita a mano (`.txt`) y una nota de quién habla y con qué equipo.
Las rutas son relativas al manifiesto. Hacen falta **al menos 3 por idioma**, de 5 a 15 s, del
estilo de una daily. Los informes quedan en `stt/bench/results/` con la fecha, el commit y el
SHA-256 de cada audio; se versionan los que se usan para decidir.

**Calidad (AGI-166).** Con la GPU lista y el túnel abierto:

```bash
uv run python stt/bench/wer.py --manifest stt/bench/recordings/manifest.csv --vocabulary "Agilina, Keycloak, Playwright, LiveKit"
```

Normaliza (minúsculas, sin puntuación, conserva las tildes) y calcula el WER por grabación, por
idioma y total. Córrelo con y sin `--vocabulary` para ver qué aporta el prompt.

**Concurrencia (AGI-167).** Una vez por cada `STT_NUM_WORKERS` (1, 2 y 4; cámbialo en `gpu.env`
y repite `make gpu c=deploy`):

```bash
uv run python stt/bench/load.py --manifest stt/bench/recordings/manifest.csv --label num_workers=1
```

Cada pista simula una ceremonia en la que alguien habla y manda su segmento al terminarlo. El
informe da p50, p95 y máximo para 1, 2, 4, 6 y 8 pistas, y el límite: la mayor cantidad cuyo p95
queda bajo `--threshold` (2 s, la parte del servicio en los 3 s de AGI-120) sin fallas.

### Resultados

Se llenan con los informes de `stt/bench/results/`.

| Idioma | Grabaciones | WER sin vocabulario | WER con vocabulario |
| --- | --- | --- | --- |
| es | | | |
| en | | | |

| `NUM_WORKERS` | Límite de pistas | p95 con el límite | VRAM usada |
| --- | --- | --- | --- |
| 1 | | | |
| 2 | | | |
| 4 | | | |

| Ceremonia | Minutos encendida | Costo (sesiones) | Referencia |
| --- | --- | --- | --- |
| Daily | | | USD 0,18 |
