import { ceremonyStateOf } from './ceremony-state';

// The same messages the agent's tests publish (tests/shared/unit/room_protocol).
describe('ceremonyStateOf', () => {
  it('reads the state outside a turn', () => {
    expect(
      ceremonyStateOf('{"v":1,"type":"ceremony_state","phase":"waiting","turn":null}'),
    ).toEqual({ phase: 'waiting', turn: null });
  });

  it('reads whose turn it is', () => {
    expect(
      ceremonyStateOf('{"v":1,"type":"ceremony_state","phase":"in_progress","turn":"6f1c2a9e"}'),
    ).toEqual({ phase: 'in_progress', turn: '6f1c2a9e' });
  });

  it('reads every phase of the protocol', () => {
    for (const phase of ['waiting', 'in_progress', 'closed', 'degraded']) {
      expect(
        ceremonyStateOf(JSON.stringify({ v: 1, type: 'ceremony_state', phase, turn: null })),
      ).toEqual({ phase, turn: null } as never);
    }
  });

  it('leaves aside what it does not understand', () => {
    const notStates = [
      'not json',
      'null',
      '42',
      '{"v":2,"type":"ceremony_state","phase":"waiting","turn":null}',
      '{"type":"ceremony_state","phase":"waiting","turn":null}',
      '{"v":1,"type":"modal","modal_id":"m-1","kind":"still_talking"}',
      '{"v":1,"type":"ceremony_state","phase":"dancing","turn":null}',
      '{"v":1,"type":"ceremony_state","phase":1,"turn":null}',
      '{"v":1,"type":"ceremony_state","phase":"waiting","turn":7}',
      '{"v":1,"type":"ceremony_state","phase":"waiting","turn":""}',
      '{"v":1,"type":"ceremony_state","phase":"waiting"}',
    ];

    for (const payload of notStates) {
      expect(ceremonyStateOf(payload)).withContext(payload).toBeNull();
    }
  });
});
