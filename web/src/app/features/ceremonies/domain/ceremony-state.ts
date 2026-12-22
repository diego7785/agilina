import { ROOM_PROTOCOL_VERSION } from './room-protocol';

/** Where the ceremony is, as the agent publishes it. */
export type CeremonyPhase = 'waiting' | 'in_progress' | 'closed' | 'degraded';

const PHASES: readonly string[] = ['waiting', 'in_progress', 'closed', 'degraded'];

/**
 * The whole state of the ceremony, a snapshot the agent sends on the `agilina.ceremony` topic
 * (AGI-65): the page replaces what it had. `turn` is the room identity of whoever has the turn,
 * `null` outside a turn. It mirrors `CeremonyState` of `agilina_shared.room_protocol`.
 */
export interface CeremonyState {
  readonly phase: CeremonyPhase;
  readonly turn: string | null;
}

/**
 * The state in a message of the topic, or `null` for anything else: another version, another
 * type (a modal) or a malformed message. The page never applies what it does not understand.
 */
export function ceremonyStateOf(payload: string): CeremonyState | null {
  let message: unknown;
  try {
    message = JSON.parse(payload);
  } catch {
    return null;
  }
  if (typeof message !== 'object' || message === null) {
    return null;
  }
  const { v, type, phase, turn } = message as Record<string, unknown>;
  const turnIsValid = turn === null || (typeof turn === 'string' && turn !== '');
  if (
    v !== ROOM_PROTOCOL_VERSION ||
    type !== 'ceremony_state' ||
    typeof phase !== 'string' ||
    !PHASES.includes(phase) ||
    !turnIsValid
  ) {
    return null;
  }
  return { phase: phase as CeremonyPhase, turn };
}
