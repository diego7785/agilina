import { type Observable } from 'rxjs';

import { type ModeChange, type TeamModeState } from '../domain/mode-change';
import { type TeamMode } from '../domain/team';

/**
 * Port towards the mode of a team in the API. An abstract class so that it doubles as the
 * injection token; the HTTP adapter is bound in app.config.ts. Only the admins of the team
 * change the mode and read its history: the API refuses everybody else.
 */
export abstract class TeamModePort {
  /** Moves the team to `mode`; the API refuses it while the team has a sprint in progress. */
  abstract change(teamId: string, mode: TeamMode): Observable<TeamModeState>;

  /** The changes of the team's mode, the most recent first. */
  abstract history(teamId: string): Observable<readonly ModeChange[]>;
}
