import { ROOM_PROTOCOL_VERSION } from './room-protocol';

/**
 * What a person asks Agilina to do from the room (AGI-65). It travels as the payload of the
 * `agilina.control` RPC to the agent, with no sender: the agent takes it from the identity
 * LiveKit signed. It mirrors the controls of `agilina_shared.room_protocol`.
 */
export type RoomControl =
  | { readonly type: 'start_daily' }
  | { readonly type: 'end_turn' }
  | { readonly type: 'end_ceremony' }
  | { readonly type: 'modal_response'; readonly modalId: string; readonly answer: string };

/**
 * Why a control was not carried out: the reasons of the agent, plus `agent_unavailable` when no
 * agent answered (none in the room, the time ran out or it left), which only the page tells.
 */
export type ControlRejection =
  | 'not_in_roster'
  | 'role_not_allowed'
  | 'unsupported_version'
  | 'invalid_message'
  | 'not_available'
  | 'no_facilitation'
  | 'agent_unavailable';

export type ControlOutcome =
  | { readonly outcome: 'accepted' }
  | { readonly outcome: 'rejected'; readonly reason: ControlRejection };

const AGENT_REASONS: readonly string[] = [
  'not_in_roster',
  'role_not_allowed',
  'unsupported_version',
  'invalid_message',
  'not_available',
  'no_facilitation',
];

/** No agent answered the control. */
export const AGENT_UNAVAILABLE: ControlOutcome = {
  outcome: 'rejected',
  reason: 'agent_unavailable',
};

/** The control as it travels: JSON with the version and the type. */
export function controlPayloadOf(control: RoomControl): string {
  if (control.type === 'modal_response') {
    return JSON.stringify({
      v: ROOM_PROTOCOL_VERSION,
      type: control.type,
      modal_id: control.modalId,
      answer: control.answer,
    });
  }
  return JSON.stringify({ v: ROOM_PROTOCOL_VERSION, type: control.type });
}

/**
 * What the agent answered. An answer this page does not understand (a newer agent with a reason
 * it does not know, say) reads as `invalid_message`, which asks to refresh the page.
 */
export function controlOutcomeOf(answer: string): ControlOutcome {
  let message: unknown;
  try {
    message = JSON.parse(answer);
  } catch {
    return { outcome: 'rejected', reason: 'invalid_message' };
  }
  const { v, outcome, reason } = (message ?? {}) as Record<string, unknown>;
  if (v === ROOM_PROTOCOL_VERSION && outcome === 'accepted') {
    return { outcome: 'accepted' };
  }
  if (
    v === ROOM_PROTOCOL_VERSION &&
    outcome === 'rejected' &&
    typeof reason === 'string' &&
    AGENT_REASONS.includes(reason)
  ) {
    return { outcome: 'rejected', reason: reason as ControlRejection };
  }
  return { outcome: 'rejected', reason: 'invalid_message' };
}
