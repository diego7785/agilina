# Agilina: guía para agentes

Agilina es un Scrum Master virtual que facilita la reunión diaria por voz. Aquí está lo que vale
para todo el repositorio. Cada carpeta tiene además su guía: [api](api/CLAUDE.md),
[agent](agent/CLAUDE.md), [stt](stt/CLAUDE.md), [web](web/CLAUDE.md) y [tests](tests/CLAUDE.md).

Una regla de producto de esta página puede no estar construida todavía: comprueba en el código qué
existe antes de darlo por hecho.

## Antes de cambiar algo

- Lee el documento que manda sobre el tema:

  | Tema | Documento |
  | --- | --- |
  | Ramas, commits, PR, code review y Definition of Done | [CONTRIBUTING.md](CONTRIBUTING.md) |
  | Capas, contextos y qué va en cada carpeta | [docs/estructura-del-proyecto.md](docs/estructura-del-proyecto.md) |
  | Cómo se escribe el código | [docs/code-conventions.md](docs/code-conventions.md) |
  | El nombre de cada concepto | [docs/glossary.md](docs/glossary.md) |
  | Quién puede hacer qué | [docs/permisos.md](docs/permisos.md) |
  | Por qué el sistema es así | [docs/adr/](docs/adr/README.md) |

- **Si algo no está decidido, pregunta.** No inventes librerías, convenciones ni reglas de
  producto. Una decisión cerrada no se reabre de paso: se supersede con un ADR nuevo.
- Nada de commits ni push sin autorización explícita, cada vez. Los commits llevan un solo autor,
  sin `Co-Authored-By` ni líneas de atribución, y terminan con `Refs: AGI-nnn`.
- Los documentos antiguos nombran las historias `HU-nn`; en ramas y commits se usa la clave de
  Jira, `AGI-nnn`.
- Todo cambio tiene su ticket antes de empezar. Lo que aparezca por el camino se propone como
  ticket aparte; no se cuela en la historia en curso.
- Pull requests pequeños, con la evidencia de cada verificación manual antes de integrarse.
- `make verify` en verde antes de dar algo por terminado.

## Qué es y qué no es Agilina

- **La única ceremonia es la daily.** Planning, Review y Retrospective están fuera del alcance.
- También están fuera: entrenar o ajustar modelos, mostrar la transcripción en vivo, detectar el
  idioma en la sala, editar un action item antes de aprobarlo y las plataformas Google Chat,
  Microsoft Teams y Jira Server.
- **Dos modos, una sola diferencia:** en soporte Agilina pide aprobación antes de ejecutar una
  acción; en autónomo la ejecuta e informa. El modo no cambia permisos, y ni el modo ni los roles
  se cambian con un sprint activo.
- **Se entra solo por invitación.** No hay registro público, y un equipo nunca queda sin
  Administrador.
- **El idioma es del equipo** (`es` o `en`) y decide la transcripción, las plantillas, la voz, el
  resumen y el Excel. Todo texto o voz para el usuario existe en los dos idiomas.

## Reglas que cruzan los desplegables

- **El LLM solo vive en la API** y razona una vez, al cerrar la ceremonia, sobre la transcripción
  completa (AD-19). El worker no tiene puerto de LLM.
- **El worker no toca la base de datos**: pide el contexto y entrega el resultado por la API
  (AD-07, [contrato](docs/contrato-worker-api.md)).
- **Los controles de la ceremonia no pasan por la API.** Van por el canal de datos de LiveKit al
  worker, que valida el permiso contra el roster con la identidad del token firmado, nunca con lo
  que diga el mensaje.
- **Un fallo de la IA, de la voz o de la transcripción nunca bloquea la reunión.** Agilina lo
  anuncia y el equipo sigue sin ella.
- **Todo proveedor externo queda detrás de un puerto** (AD-16). Solo su adaptador conoce el SDK.
- **El audio de la sala no sale a terceros** más allá del transporte de LiveKit: se transcribe en
  infraestructura propia (AD-32, AD-33). Las transcripciones son datos personales: no van a los
  registros ni entrenan modelos.
- **El costo variable es un requisito.** GPU, créditos de voz y tokens se miden, y se prefiere una
  pieza de infraestructura menos: el equipo son dos personas.

## Lo que viene después de la ceremonia

Reglas ya decididas para los Releases 2 y 3:

- **Todo action item se guarda antes de ejecutarse**, en los dos modos, con su origen, su estado
  (propuesto, aprobado, rechazado, ejecutado o fallido) y su resultado. Rechazar cambia el estado;
  no borra.
- **La aprobación es por acción:** un mensaje de Slack con una casilla por action item, todas
  marcadas. Se ejecutan las que queden marcadas; las demás se registran como rechazadas.
- **Una mención de issue ambigua queda sin resolver**; nunca se asocia al que más se parezca.
- **Slack exige un 200 en menos de 3 segundos:** se verifica la firma, se registra un trabajo en
  el planificador y se responde. El trabajo real actualiza después el mensaje.
- **Las credenciales de integración se cifran** y llegan al adaptador como parámetro, nunca de
  configuración global. Si la autorización caduca, se avisa al Administrador.
- **Retención del Excel en OneDrive:** el sprint activo más uno. Después se borra el archivo y su
  entrada del historial queda como caducada.
- **El resumen no inventa.** La llamada al LLM lleva reintentos y un modelo de respaldo.

## Por decidir: pregunta, no asumas

- **Quién inicia y quién cierra la daily.** El código solo deja al Administrador. Los documentos
  dicen que la inicia un participante, y que el botón de cierre también lo tiene quien tiene o tuvo
  el último turno.
- **Si las credenciales de integración son por equipo o por organización.** La arquitectura dice
  por equipo; AGI-44 se reformuló por organización.
- **El retraso máximo de la transcripción** (AGI-120): aparece como 3 y como 4 segundos.
- **El vocabulario por equipo:** hoy hay uno por despliegue (`AGILINA_STT_VOCABULARY`).
- **Cuánto se conservan las transcripciones** en la base de datos.
- **Cómo se integran los pull requests:** la regla escrita es squash, pero `main` tiene *merge
  commits*.
