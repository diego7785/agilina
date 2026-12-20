import { ApplicationRef, signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { NEVER, of, throwError, type Observable } from 'rxjs';

import { aTeam } from '@testing/team';
import { anActiveSprint } from '@testing/team-mode';

import { SprintsPort } from './sprints.port';
import { TeamModeFacade } from './team-mode.facade';
import { TeamModePort } from './team-mode.port';
import { TeamsPort } from './teams.port';
import { type ActiveSprint } from '../domain/active-sprint';
import { type ModeChange, type TeamModeState } from '../domain/mode-change';
import { ModeFailure, type ModeFailureKind } from '../domain/mode-failure';
import { type Team, type TeamMode } from '../domain/team';

class FakeTeamsPort extends TeamsPort {
  mode: TeamMode = 'support';
  failing = false;
  gets = 0;

  listMine(): Observable<readonly Team[]> {
    return NEVER;
  }

  create(): Observable<string> {
    return NEVER;
  }

  dashboard(): Observable<never> {
    return NEVER;
  }

  get(teamId: string): Observable<Team> {
    this.gets += 1;
    return this.failing
      ? throwError(() => new Error('x'))
      : of({ ...aTeam(teamId, 'Atlas'), mode: this.mode });
  }
}

class FakeSprintsPort extends SprintsPort {
  sprint: ActiveSprint | null = null;
  reads = 0;

  active(): Observable<ActiveSprint | null> {
    this.reads += 1;
    return of(this.sprint);
  }

  start(): Observable<never> {
    return NEVER;
  }

  reconfigure(): Observable<never> {
    return NEVER;
  }
}

class FakeModePort extends TeamModePort {
  changes: ModeChange[] = [];
  refusal: ModeFailureKind | null = null;
  readonly asked: TeamMode[] = [];

  change(teamId: string, mode: TeamMode): Observable<TeamModeState> {
    this.asked.push(mode);
    if (this.refusal !== null) {
      return throwError(() => new ModeFailure(this.refusal!));
    }
    teams.mode = mode;
    return of({ mode, label: mode === 'autonomous' ? 'admin' : 'scrum_master' });
  }

  history(): Observable<readonly ModeChange[]> {
    return of(this.changes);
  }
}

let teams: FakeTeamsPort;

describe('TeamModeFacade', () => {
  let sprints: FakeSprintsPort;
  let modes: FakeModePort;
  let facade: TeamModeFacade;

  beforeEach(() => {
    teams = new FakeTeamsPort();
    sprints = new FakeSprintsPort();
    modes = new FakeModePort();
    TestBed.configureTestingModule({
      providers: [
        TeamModeFacade,
        { provide: TeamsPort, useValue: teams },
        { provide: SprintsPort, useValue: sprints },
        { provide: TeamModePort, useValue: modes },
      ],
    });
    facade = TestBed.inject(TeamModeFacade);
  });

  async function stable(): Promise<void> {
    await TestBed.inject(ApplicationRef).whenStable();
  }

  async function follow(): Promise<void> {
    facade.follow(signal('atlas'));
    await stable();
  }

  it('knows nothing until it follows a team', async () => {
    await stable();

    expect(facade.mode()).toBeNull();
    expect(facade.locked()).toBeNull();
    expect(facade.history()).toBeNull();
    expect(teams.gets).toBe(0);
  });

  it('reads the mode, whether a sprint locks it and the history', async () => {
    modes.changes = [
      {
        previousMode: 'support',
        mode: 'autonomous',
        changedAt: '2026-12-20T15:04:05Z',
        changedBy: { id: 'ana', fullName: 'Ana Gil' },
      },
    ];
    teams.mode = 'autonomous';
    await follow();

    expect(facade.mode()).toBe('autonomous');
    expect(facade.locked()).toBeFalse();
    expect(facade.history()).toEqual(modes.changes);
    expect(facade.problem()).toBeNull();
  });

  it('is locked while the team has an active sprint', async () => {
    sprints.sprint = anActiveSprint();
    await follow();

    expect(facade.locked()).toBeTrue();
  });

  it('changes the mode and reads the mode and the history again', async () => {
    await follow();

    const changed = await facade.change('autonomous');
    await stable();

    expect(changed).toBeTrue();
    expect(modes.asked).toEqual(['autonomous']);
    expect(facade.mode()).toBe('autonomous');
    expect(facade.saveProblem()).toBeNull();
    expect(facade.saving()).toBeFalse();
  });

  it('keeps the mode and says why when the API refuses', async () => {
    await follow();
    modes.refusal = 'forbidden';

    const changed = await facade.change('autonomous');
    await stable();

    expect(changed).toBeFalse();
    expect(facade.mode()).toBe('support');
    expect(facade.saveProblem()).toBe('forbidden');
  });

  it('reads the sprint again when a sprint began meanwhile, so the switch locks', async () => {
    await follow();
    expect(facade.locked()).toBeFalse();
    sprints.sprint = anActiveSprint();
    modes.refusal = 'sprint_in_progress';

    await facade.change('autonomous');
    await stable();

    expect(facade.saveProblem()).toBe('sprint_in_progress');
    expect(facade.locked()).toBeTrue();
  });

  it('does not try to change anything before it follows a team', async () => {
    expect(await facade.change('autonomous')).toBeFalse();
    expect(modes.asked).toEqual([]);
  });

  it('reports what failed loading', async () => {
    teams.failing = true;
    await follow();

    expect(facade.problem()).toBe('unavailable');
  });
});
