## Para agentes que trabajan en stt/

La transcripción es **speaches**, sin servicio propio delante
([AD-33](../docs/adr/0033-servir-la-transcripcion-con-speaches-en-una-gpu-bajo-demanda.md)). Aquí
solo hay despliegue, calentamiento, operación de la GPU y mediciones; el procedimiento completo
está en [README.md](README.md) y las reglas comunes, en [CLAUDE.md](../CLAUDE.md).

- **No agregues una fachada ni un modo simulado:** AD-33 los descartó. El adaptador está en
  `agent/` (`SpeachesTranscriber`).
- **`make gpu` gasta dinero real en AWS.** No ejecutes `create`, `deploy`, `start` ni `budget` sin
  autorización explícita, cada vez.
- **La GPU solo se enciende para la daily y se apaga sola.** No debilites el vigilante
  (`instance/watchdog.py`) ni sus límites, y no le des credenciales de AWS al worker.
- El costo se controla con alertas sobre el gasto real. El límite de gasto de AWS no sirve: actúa
  sobre el gasto proyectado y apaga la GPU.
- **speaches nunca se expone a internet:** en la instancia solo escucha en `127.0.0.1` y se llega
  por túnel.
- El modelo se precarga antes de la primera frase y no se descarga por inactividad
  (`WHISPER__TTL=-1`).
- Las imágenes van fijadas por digest. Cambiar de versión o de modelo exige repetir las mediciones
  de `bench/`.
- **Los criterios se fijan antes de medir**, y un resultado dice cuántas mediciones lo respaldan.
- Las grabaciones son voces de personas: no se versionan. `gpu.env` tampoco.
- La transcripción no identifica hablantes: la identidad llega con la pista de audio (AD-15).
- Las pruebas viven en `tests/stt/`.
