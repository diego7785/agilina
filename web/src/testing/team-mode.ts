import { type Provider } from '@angular/core';
import { NEVER, type Observable, of } from 'rxjs';

import { SprintsPort } from '@features/teams/application/sprints.port';
import { TeamModePort } from '@features/teams/application/team-mode.port';
import { type ActiveSprint } from '@features/teams/domain/active-sprint';
import { type ModeChange } from '@features/teams/domain/mode-change';

/** A sprint in progress, enough for the screens that only ask whether the team has one. */
export function anActiveSprint(): ActiveSprint {
  return {
    id: 's1',
    number: 1,
    startDate: '2026-10-08',
    endDate: '2026-10-29',
    dailyTime: '2026-10-08T14:00:00Z',
    timeZone: 'America/Bogota',
    nextDailyAt: null,
    participants: ['ana'],
    day: { number: 3, total: 22, phase: 'in_progress' },
  };
}

/** A mode port for the specs of screens that only draw the mode card: no changes, no history. */
export class StubTeamModePort extends TeamModePort {
  change(): Observable<never> {
    return NEVER;
  }

  history(): Observable<readonly ModeChange[]> {
    return of([]);
  }
}

/** A sprints port for the same specs: the team has no active sprint. */
export class StubSprintsPort extends SprintsPort {
  active(): Observable<ActiveSprint | null> {
    return of(null);
  }

  start(): Observable<never> {
    return NEVER;
  }

  reconfigure(): Observable<never> {
    return NEVER;
  }
}

export function provideStubTeamMode(): Provider[] {
  return [
    { provide: TeamModePort, useClass: StubTeamModePort },
    { provide: SprintsPort, useClass: StubSprintsPort },
  ];
}
