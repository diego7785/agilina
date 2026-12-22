# Protocolo de la sala: controles y estado de la ceremonia

Cómo le pide la web a Agilina que haga algo durante la ceremonia (iniciar, terminar turno, terminar
la ceremonia, contestar un modal) y cómo le cuenta Agilina a la sala en qué va la ceremonia
(AGI-65). Por qué es así y no por la API está en
[AD-34](adr/0034-controles-de-la-sala-por-rpc-y-estado-por-el-canal-de-datos.md); cómo llega
Agilina a la sala, en el [ciclo de vida del agente](ciclo-de-vida-del-agente.md).

```
navegador ──RPC agilina.control──► agente     (control → resultado)
navegador ◄──tema agilina.ceremony── agente   (estado de la ceremonia, modales)
          └──────── todo por la conexión que ambos ya tienen con LiveKit ────────┘
```

**Ningún control de la ceremonia pasa por la API** y el worker no escucha en ningún puerto: el RPC y
los mensajes viajan por la conexión **saliente** que el worker ya abre a LiveKit. La prueba
`test_the_worker_listens_on_no_port_it_only_dials_out_to_livekit` falla si el servicio `agent` del
compose publica o expone un puerto, o usa la red del host.

## Versión y nombres

| Qué | Valor | Dónde vive |
| --- | --- | --- |
| Versión (`v` de cada mensaje) | `1` | `ROOM_PROTOCOL_VERSION` en `shared/src/agilina_shared/room_protocol/version.py` y en `web/src/app/features/ceremonies/domain/room-protocol.ts` |
| Método RPC de los controles | `agilina.control` | `CONTROL_METHOD` (Python) y `livekit-room.adapter.ts` |
| Tema de datos del agente | `agilina.ceremony` | `CEREMONY_TOPIC` (Python) y `livekit-room.adapter.ts` |

La versión es **independiente** de `CONTRACT_VERSION`, que es la del contrato worker ↔ API.

**Los tipos.** La fuente de verdad son los modelos pydantic de `agilina_shared.room_protocol`. La web
los refleja a mano en TypeScript (`ceremony-state.ts`, `room-control.ts`), porque no hay un catálogo
compartido entre Python y TypeScript. Un cambio en un lado se hace en el otro **en el mismo commit**,
y las pruebas de los dos lados usan los mismos ejemplos JSON.

**Cuándo subir `v`.** Cuando una página o un agente de la versión anterior entendería mal un mensaje:
renombrar o quitar un campo, cambiar su significado o volver obligatorio uno nuevo. Agregar un
control, una fase, un tipo de modal o un motivo nuevo **no** la sube: el lado viejo lo trata como
desconocido (ver cada sección). Subirla es `BREAKING CHANGE` en el pie del commit.

## Controles: navegador → agente

La web llama al método RPC `agilina.control` del participante agente (`performRpc`, con
`destinationIdentity` = la identidad del agente y un tiempo límite de 8 s, el mínimo que acepta el
SDK). La carga es JSON en UTF-8:

| `type` | Campos además de `v` y `type` | Quién puede, por rol | Qué hace (historia) |
| --- | --- | --- | --- |
| `start_daily` | — | Administrador y Miembro | Inicia la reunión diaria (AGI-71) |
| `end_turn` | — | Administrador y Miembro | Termina el turno en curso (AGI-73) |
| `end_ceremony` | — | Solo Administrador | Cierra la ceremonia (AGI-78) |
| `modal_response` | `modal_id` (1–64 caracteres), `answer` (1–64) | Administrador y Miembro | Contesta el modal `modal_id` |

```json
{"v": 1, "type": "end_ceremony"}
{"v": 1, "type": "modal_response", "modal_id": "b3e1…", "answer": "still_talking"}
```

- **No hay campo de emisor.** El emisor es siempre el `caller_identity` del RPC, que pone el
  servidor de LiveKit a partir del token firmado; es el `room_identity` (`str(user_id)`) del
  roster. Los campos desconocidos se **ignoran**: un `"sender"` o un `"name"` de otra persona no
  cambia nada.
- **Roles.** Siempre el rol interno (`TeamRole`), nunca la etiqueta del modo. La tabla vive en
  `ALLOWED_ROLES` (`agent/src/agilina_agent/domain/control_authorization.py`). Las reglas que
  dependen del estado (solo tu propio turno, quien tuvo el último turno puede cerrar, solo el
  destinatario contesta un modal) las agrega la historia de cada control, con su propio motivo de
  rechazo.

### Resultado: la respuesta del RPC

```json
{"v": 1, "outcome": "accepted"}
{"v": 1, "outcome": "rejected", "reason": "role_not_allowed"}
```

El agente valida en este orden y responde con el primer motivo que encuentra:

| Orden | `reason` | Cuándo | Toast en la sala (ES) |
| --- | --- | --- | --- |
| 1 | `invalid_message` | No es JSON, no es un objeto, `v` no es un entero, `type` desconocido o faltan campos de ese `type` | «Agilina no entendió la acción. Actualiza la página.» |
| 1 | `unsupported_version` | `v` es un entero distinto de `1` | Igual que el anterior |
| 2 | `no_facilitation` | El agente no tiene el contexto de la ceremonia (`agilina.state = no_facilitation`): no hay roster | «Agilina no está facilitando esta reunión.» |
| 3 | `not_in_roster` | El `caller_identity` no está entre los participantes del contexto (una persona no convocada, otro agente) | «No estás en la lista de participantes de esta reunión.» |
| 4 | `role_not_allowed` | El rol del emisor no puede ejecutar ese `type` | «Tu rol no permite esta acción.» |
| 5 | `not_available` | Control válido, pero ninguna historia lo implementa todavía | «Esta acción todavía no está disponible.» |
| — | *aceptado* | Pasó todo y el manejador del control lo ejecutó | Ninguno |

Un rechazo es una **respuesta**, no un error del RPC. Los errores del RPC quedan para el transporte,
y la web los trata a todos como `agent_unavailable` («Agilina no respondió. Inténtalo de nuevo.»):
no hay agente en la sala, el agente no contestó en 8 s (`RESPONSE_TIMEOUT`, 1502), se desconectó o
cualquier otro fallo. Una respuesta que la web no entiende (otra versión, un motivo que no conoce)
se lee como `invalid_message`.

El agente registra cada rechazo en `INFO` con el tipo, el emisor y el motivo, **nunca** la carga:
es lo que mandó un navegador.

## Estado de la ceremonia: agente → navegadores

En el tema `agilina.ceremony`, con `publish_data(reliable=True)`:

```json
{"v": 1, "type": "ceremony_state", "phase": "waiting", "turn": null}
{"v": 1, "type": "ceremony_state", "phase": "in_progress", "turn": "6f1c2a9e-8b4d-4c3a-9e7f-2d5b8a1c0e93"}
```

| Campo | Valores |
| --- | --- |
| `phase` | `waiting` (antes de iniciar), `in_progress` (saludo y turnos), `closed`, `degraded` (sin transcripción) |
| `turn` | `room_identity` de quien tiene el turno, o `null` (siempre presente) |

- Es una **foto completa**, no un cambio: quien la recibe reemplaza lo que tenía.
- **Cuándo se manda:** a todos cuando el agente entra con el contexto (para quienes ya estaban), a
  cada persona que entra después (solo a ella, con `destination_identities`) y a todos en cada
  cambio de estado (desde AGI-71). Sin contexto no se manda nada.
- **La web** (`LiveKitRoomAdapter`) solo acepta mensajes del tema que vengan de un participante
  **agente** (`participant.isAgent`, que LiveKit marca desde el token; la API nunca emite tokens de
  agente). Los de una persona se descartan y se registran como `Ceremony message ignored`. Un
  mensaje de otra versión, de otro tipo o mal formado se ignora sin registrarlo. La foto se olvida
  al perder la conexión o reintentar: al volver a entrar, el agente la manda de nuevo.
- **En pantalla:** la tarjeta «Turno de» muestra el nombre de quien tiene el turno (o «Participante»
  si la sala no lo conoce) y «Sin turno activo» si `turn` es `null`, en una región `aria-live`.

`agilina.state` (atributo de participante) sigue siendo el **estado de Agilina** (`standby`,
`no_facilitation`); esto es el estado **de la ceremonia**.

## Modales: agente → una persona

En el mismo tema, solo al destinatario (`destination_identities = [room_identity]`):

```json
{"v": 1, "type": "modal", "modal_id": "b3e1…", "kind": "still_talking"}
```

| `kind` | Para qué | Historia |
| --- | --- | --- |
| `still_talking` | Tras el silencio: «Ya terminé» o «Sigo hablando» | Silencio en el turno |
| `start_daily_prompt` | A los 5 minutos de la hora sin inicio, al Administrador o Scrum Master | AGI-71 |
| `close_confirmation` | Cerrar con turnos pendientes | AGI-78 |

La respuesta vuelve como el control `modal_response` con el mismo `modal_id`. Hoy ningún modal se
abre ni se dibuja: la web ignora los mensajes `modal` hasta que llega la historia de cada uno.

## Permisos de LiveKit que lo hacen posible

- **Personas:** el token que emite `POST /v1/teams/{team_id}/dailies/current/token` lleva
  `canPublishData: true`; sin él no pueden invocar el RPC. Con ese permiso una persona también
  podría publicar en cualquier tema, por eso la web solo acepta el tema de un agente y el agente
  solo atiende el método RPC.
- **Agente:** `can_publish_data=True` en `worker_options` (responder el RPC y publicar en el tema).

## Cómo se agrega un control

1. El modelo en su propio archivo de `shared/src/agilina_shared/room_protocol/` (hereda de
   `ControlMessage`), su lugar en la unión `Control` (`control.py`), su valor en `ControlType` y su
   fila en `ALLOWED_ROLES`.
2. Su tipo espejo en `web/…/domain/room-control.ts` y su serialización en `controlPayloadOf`.
3. Un `ControlHandler` en el agente, registrado en el mapa de manejadores de `RoomJob` en
   `main.py`. Un motivo nuevo de rechazo por regla de estado va en `RejectionReason`, en
   `ControlRejection` de la web y en `ceremonies.room.control_rejected` de `es.json` y `en.json`.
4. Esta página, con el ejemplo y la historia.

## Cómo se verifica

- **Automático:** `tests/shared/unit/room_protocol/` (los mensajes), `tests/agent/unit/domain/
  test_control_authorization.py` (roster y roles), `tests/agent/unit/application/
  test_control_dispatcher.py` (el orden de validación y la identidad firmada),
  `tests/agent/unit/presentation/test_room_job.py` (el RPC y la foto a quien entra) y, en la web,
  `ceremony-state.spec.ts`, `room-control.spec.ts`, `livekit-room.adapter.spec.ts`,
  `room.facade.spec.ts` y `room-page.spec.ts`.
- **Manual, con `make agent`** (la e2e no levanta el worker): en la sala, desde la consola de
  DevTools, con el `Room` de LiveKit a mano (por ejemplo, un punto de interrupción en
  `LiveKitRoomAdapter.sendControl`):
  - un Miembro manda `{"v":1,"type":"end_ceremony"}` → `role_not_allowed`;
  - el Administrador manda `{"v":1,"type":"start_daily","sender":"otra"}` → `not_available`
    (todavía no hay manejador);
  - `make logs s=agent` muestra los dos rechazos con su motivo y sin la carga;
  - al entrar una segunda persona, su tarjeta «Turno de» dice «Sin turno activo»: recibió la foto
    `waiting` (con un punto de interrupción en el manejador de `RoomEvent.DataReceived` del
    adaptador se ve llegar el mensaje del tema).
