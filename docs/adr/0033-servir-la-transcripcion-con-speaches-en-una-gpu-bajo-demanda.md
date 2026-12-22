# AD-33: servir la transcripción con speaches en una GPU que solo se enciende para la daily

- **Estado:** propuesta (pasa a aceptada al integrarse este PR)
- **Fecha:** 2026-12-21
- **Deciden:** Diego, Angélica
- **Historia:** AGI-66 (subtareas AGI-162 a AGI-167)

## Contexto

El spike de voz (HU-01, AGI-58) midió la transcripción con **speaches 0.8.3**, un servidor
compatible con la API de OpenAI que corre faster-whisper, y con el modelo
`deepdml/faster-whisper-large-v3-turbo-ct2` en una GPU T4 de AWS (g4dn.xlarge, us-east-2,
USD 0,526/h). En la GPU, el fin de la voz → texto tardó 1,12–1,21 s con large-v3-turbo (de los
que ~0,65–0,75 s son la espera del VAD); en CPU con small, 3,0–3,5 s, por encima del umbral de
3 s (U1). Además encontró:

- speaches no descarga ni carga modelos por su cuenta (no tiene opción de precarga) y los
  descarga de memoria tras 300 s sin uso: sin `WHISPER__TTL=-1` y un paso de calentamiento, la
  primera frase paga la carga en frío (~1,1 s en CPU);
- el prompt de vocabulario de Whisper corrige nombres propios ("Kiklook" → "Keycloak") sin costo
  de latencia medible;
- el límite de gasto de AWS actúa sobre el gasto **proyectado** del mes: con USD 0,48 gastados
  pausó la GPU porque encenderla proyectaba USD 344;
- el disco por defecto de la AMI (35 GB) se llenó con la imagen CUDA y los modelos.

Mientras tanto, `main` tenía un servicio propio en `stt/` (FastAPI con faster-whisper y un modo
simulado), escrito antes del spike, que nunca corrió sobre GPU ni sirvió el modelo medido.

## Decisión

La transcripción **es speaches**, sin código propio delante: la imagen `0.8.3-cuda` fijada por
digest en la GPU y la `0.8.3-cpu` en local, con `large-v3-turbo` en la GPU y `small` en local.
El worker habla con speaches directamente (`/v1/audio/transcriptions` con `stream=true`,
`prompt` y `language`; `/health` y `/api/ps` para el estado). Un paso de calentamiento
(`stt/warmup.py`) descarga y carga el modelo antes de cada ceremonia.

La GPU es una instancia EC2 que **se enciende para la daily y se apaga sola**: se detiene al
apagarse el sistema, y un vigilante en la instancia la apaga tras 5 minutos sin transcribir,
30 minutos sin usarse, un arranque fallido o 2 horas encendida. El costo se controla con un
presupuesto de AWS con alertas por correo sobre el gasto **real**, no con el límite de gasto. Todo
el procedimiento está en `stt/` y se opera con `stt/gpu.sh`.

## Alternativas descartadas

| Alternativa | Por qué no |
| --- | --- |
| Mantener el servicio propio de `stt/` con faster-whisper | Reimplementa lo que speaches ya resuelve (formatos de audio, carga de modelos, streaming, API estándar) y no es lo que se midió en el spike: las mediciones de HU-01 no le aplicarían |
| Un servicio propio como fachada delante de speaches | Agrega un salto y código que mantener para dar el mismo contrato; los estados y el prompt ya los da speaches, y el puerto `Transcriber` del worker ya aísla al proveedor |
| Conservar el modo simulado en local | Es otro código que imita a speaches y puede dejar de parecerse sin que nadie lo note. En local corre speaches de verdad en CPU, con el mismo contrato que en la GPU |
| La GPU encendida todo el día | ~USD 12,6 al día frente a ~USD 0,2 por daily |
| El límite de gasto de AWS como control de costo | Pausa la GPU por gasto proyectado, que con uso intermitente siempre sale alto |
| Apagado por una orden del worker al cerrar la ceremonia | Le daría al worker credenciales de AWS y dejaría la GPU encendida si el worker cae; el vigilante lee la actividad del propio speaches y no depende de nadie |
| La API realtime de speaches para tener parciales mientras se habla | En 0.8.3 solo emite la transcripción completa (`completed`), sin deltas |

## Consecuencias

- **Parcial y final.** Con `stream=true`, speaches devuelve un evento por cada segmento de Whisper
  a medida que lo decodifica: esos son los resultados parciales, y el fin del stream es el final.
  No hay parciales mientras la persona sigue hablando: para segmentos del VAD de 5 a 15 s suele
  haber uno o dos. El identificador del segmento lo pone el worker.
- **Concurrencia.** speaches comparte un solo modelo y, con `WHISPER__NUM_WORKERS=1` (el valor
  por defecto), las transcripciones simultáneas hacen fila. AGI-167 mide 1, 2 y 4.
- **Desarrollo local.** `make stt` descarga `small` (~460 MB) la primera vez y transcribe en CPU,
  a 2–3,5 s por segmento: transcribe de verdad, pero no sirve para medir latencia. En un Mac con
  Apple silicon no hay GPU para Docker.
- **Contrato.** El worker pasa de `POST /v1/transcribe` a la API de speaches: es un cambio de
  ruptura del contrato entre el worker y la transcripción.
- **Costo fijo.** El disco de 80 GB (gp3) se cobra aunque la instancia esté detenida
  (~USD 6,4 al mes); el presupuesto de la historia (USD 0,526/h) cubre solo el cómputo.
- **Revertir.** Cambiar de servidor es cambiar el adaptador `SpeachesTranscriber` y
  `stt/compose.gpu.yml`; el puerto `Transcriber` no cambia.
- **Por verificar en la instancia:** la AMI que elige `gpu.sh create` por nombre, que el registro
  de accesos de speaches siga incluyendo `POST /v1/audio/transcriptions` (el vigilante lo lee) y
  las mediciones de calidad, costo y concurrencia, que quedan en `stt/bench/results/`.
