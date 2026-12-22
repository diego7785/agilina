import { controlOutcomeOf, controlPayloadOf } from './room-control';

// The same messages the agent's tests read (tests/shared/unit/room_protocol).
describe('room controls', () => {
  describe('controlPayloadOf', () => {
    it('sends each control with the version and its type, and no sender', () => {
      expect(JSON.parse(controlPayloadOf({ type: 'start_daily' }))).toEqual({
        v: 1,
        type: 'start_daily',
      });
      expect(JSON.parse(controlPayloadOf({ type: 'end_turn' }))).toEqual({
        v: 1,
        type: 'end_turn',
      });
      expect(JSON.parse(controlPayloadOf({ type: 'end_ceremony' }))).toEqual({
        v: 1,
        type: 'end_ceremony',
      });
    });

    it('sends the answer to a modal with its id', () => {
      expect(
        JSON.parse(
          controlPayloadOf({ type: 'modal_response', modalId: 'm-1', answer: 'still_talking' }),
        ),
      ).toEqual({ v: 1, type: 'modal_response', modal_id: 'm-1', answer: 'still_talking' });
    });
  });

  describe('controlOutcomeOf', () => {
    it('reads an accepted control', () => {
      expect(controlOutcomeOf('{"v":1,"outcome":"accepted"}')).toEqual({ outcome: 'accepted' });
    });

    it('reads each reason of the agent', () => {
      for (const reason of [
        'not_in_roster',
        'role_not_allowed',
        'unsupported_version',
        'invalid_message',
        'not_available',
        'no_facilitation',
      ]) {
        expect(controlOutcomeOf(JSON.stringify({ v: 1, outcome: 'rejected', reason }))).toEqual({
          outcome: 'rejected',
          reason,
        } as never);
      }
    });

    it('reads what it does not understand as a message to refresh the page', () => {
      const invalid = { outcome: 'rejected', reason: 'invalid_message' };
      for (const answer of [
        'not json',
        'null',
        '{"v":2,"outcome":"accepted"}',
        '{"v":1,"outcome":"rejected","reason":"a_new_reason"}',
        '{"v":1,"outcome":"rejected"}',
        '{"v":1,"outcome":"maybe"}',
      ]) {
        expect(controlOutcomeOf(answer))
          .withContext(answer)
          .toEqual(invalid as never);
      }
    });
  });
});
