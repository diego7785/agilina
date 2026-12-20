/**
 * Everything that can go wrong changing or reading the mode of a team, in the terms of the
 * product and not of HTTP. The adapter translates the API's answers into these.
 */
export type ModeFailureKind =
  'not_authenticated' | 'forbidden' | 'sprint_in_progress' | 'unavailable';

export class ModeFailure extends Error {
  override readonly name = 'ModeFailure';

  constructor(readonly kind: ModeFailureKind) {
    super(`Mode failure: ${kind}`);
  }
}

/** What went wrong, for any error that reached a screen: anything unexpected is `unavailable`. */
export function modeFailureKindOf(error: unknown): ModeFailureKind {
  return error instanceof ModeFailure ? error.kind : 'unavailable';
}
