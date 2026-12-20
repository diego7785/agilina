import { type TeamMode } from './team';
import { type RoleLabel } from './team-member';

/** Who made a change of mode; the name is null when that account no longer exists. */
export interface ModeChanger {
  readonly id: string;
  readonly fullName: string | null;
}

/** One entry of the history of a team's mode. `changedAt` is an instant in UTC (ISO 8601). */
export interface ModeChange {
  readonly previousMode: TeamMode;
  readonly mode: TeamMode;
  readonly changedAt: string;
  /** Null when the account of who made it was deleted. */
  readonly changedBy: ModeChanger | null;
}

/** What the API answers once the mode is changed: the mode the team has now and how the user is called in it. */
export interface TeamModeState {
  readonly mode: TeamMode;
  readonly label: RoleLabel;
}
