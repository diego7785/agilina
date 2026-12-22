# AD-34: controles de la sala por RPC de LiveKit y estado por el canal de datos

- **Estado:** propuesta (pasa a aceptada al integrarse este PR)
- **Fecha:** 2026-12-19
- **Deciden:** Diego, Angélica
- **Historia:** AGI-65 (HU-57)

## Contexto

Durante la ceremonia, las personas le piden cosas a Agilina desde la sala (iniciar la reunión
diaria, terminar el turno, terminar la ceremonia, contestar un modal) y la sala tiene que mostrar en
qué va la ceremonia sin recargar. La arquitectura ya fijó que esos controles **no pasan por la API**:
viajan por el canal de datos de LiveKit directo al worker, que valida el permiso contra el roster
recibido en el contexto (AGI-64), con la identidad que aporta LiveKit desde el token firmado y nunca
desde el contenido del mensaje. Así hay una sola pieza validando permisos durante la ceremonia y un
salto menos de latencia, y el worker no queda expuesto a internet.

Faltaba decidir **cómo** sobre LiveKit. El SDK de las dos puntas (`livekit` 1.1 en Python,
`livekit-client` 2.22 en la web) ofrece dos mecanismos sobre el mismo canal de datos:

- **`publish_data`** con un tema: mensajes sin respuesta; quien recibe ve la identidad del emisor.
- **RPC** (`performRpc` / `register_rpc_method`): una llamada a un participante concreto, con
  respuesta, tiempo límite y errores de transporte propios; el servidor pone `caller_identity`.

Los controles necesitan respuesta («rechazado: rol insuficiente» a quien lo pidió). El estado y los
modales los manda el agente a todos o a una persona, sin respuesta.

## Decisión

- **Controles:** RPC al agente, método `agilina.control`. La carga es JSON con `v` y `type`; el
  emisor es siempre `caller_identity`; la respuesta es el resultado (`accepted` o `rejected` con su
  `reason`). Un rechazo es una respuesta, no un error del RPC.
- **Estado de la ceremonia y modales:** mensajes `reliable` en el tema `agilina.ceremony`. El estado
  es una foto completa que el agente manda a todos en cada cambio y a cada persona que entra; los
  modales van solo a su destinatario.
- **Tipos:** modelos pydantic en `agilina_shared.room_protocol` como fuente de verdad, reflejados a
  mano en TypeScript en la web, con su propia versión (`ROOM_PROTOCOL_VERSION`), independiente de la
  del contrato worker ↔ API.
- **Permisos:** las personas y el agente reciben `canPublishData`. La web solo acepta el tema de un
  participante agente; el agente solo atiende el método RPC.

El detalle de cada mensaje está en [protocolo-sala.md](../protocolo-sala.md).

## Alternativas descartadas

| Alternativa | Por qué no |
| --- | --- |
| Controles por la API (un endpoint por control que avisa al worker) | Dos piezas validando permisos, un salto más de latencia y la API tendría que alcanzar al worker, que hoy no expone nada. Lo descarta la arquitectura |
| Controles con `publish_data` en un tema `agilina.control` | Hay que inventar un identificador de correlación y un mensaje de respuesta dirigido, y la web no sabe si el agente no está o no contestó. El RPC trae las dos cosas y usa el mismo canal y el mismo permiso |
| Estado de la ceremonia como atributo del agente (como `agilina.state`) | Quien entra tarde lo leería de la presencia sin que el agente haga nada, pero contradice la arquitectura y el DoD de AGI-73 («al recibir el evento por el canal de datos»), y los modales igual necesitan el tema. La foto a quien entra cubre lo mismo |
| Generar los tipos TypeScript desde un JSON Schema de pydantic | Agrega una herramienta de generación al flujo para cuatro controles y dos mensajes; la regla de cambiar los dos lados en el mismo commit, con los mismos ejemplos en las pruebas, alcanza por ahora |

## Consecuencias

- **Una persona puede publicar datos.** LiveKit no permite habilitar solo el RPC: con
  `canPublishData` una persona puede mandar mensajes en cualquier tema. Queda acotado porque la web
  solo acepta el tema `agilina.ceremony` de un participante agente (LiveKit marca el tipo desde el
  token y la API nunca emite tokens de agente) y el agente solo atiende su método RPC. Si se agrega
  otro consumidor de datos en la web, tiene que filtrar igual.
- **Quien entra tarde** depende de que el agente le mande la foto al conectarse. Una reanudación de
  la conexión que LiveKit no cuenta como entrada recupera los mensajes `reliable` pendientes; si
  algo se pierde, el siguiente cambio de estado lo corrige.
- **Dos copias de los tipos** (Python y TypeScript) pueden divergir si alguien olvida un lado; lo
  mitigan los ejemplos compartidos en las pruebas y la revisión. Si el protocolo crece, conviene
  revisar la generación de tipos.
- **Inundación de controles:** fuera de alcance. Cada control inválido cuesta poco (se rechaza antes
  de hacer trabajo) y queda registrado.
- **Revertir** a otro mecanismo cambia `RoomJob`, el adaptador de la web y esta página; el dominio
  (`authorize`, `ControlDispatcher`) no depende del transporte.
