import { Component, signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { NEVER, of, throwError, type Observable } from 'rxjs';

import { Notifier } from '@core/notifications/notifier';
import { provideTestI18n } from '@testing/i18n';
import { aTeam } from '@testing/team';
import { anActiveSprint } from '@testing/team-mode';

import { TeamModeCard } from './team-mode-card';
import { SprintsPort } from '../application/sprints.port';
import { TeamModePort } from '../application/team-mode.port';
import { TeamsPort } from '../application/teams.port';
import { type ActiveSprint } from '../domain/active-sprint';
import { type ModeChange, type TeamModeState } from '../domain/mode-change';
import { ModeFailure } from '../domain/mode-failure';
import { type Team, type TeamMode } from '../domain/team';

class FakeTeamsPort extends TeamsPort {
  mode: TeamMode = 'support';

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
    return of({ ...aTeam(teamId, 'Atlas'), mode: this.mode });
  }
}

class FakeSprintsPort extends SprintsPort {
  sprint: ActiveSprint | null = null;

  active(): Observable<ActiveSprint | null> {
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
  refusal: ModeFailure | null = null;
  readonly asked: TeamMode[] = [];

  constructor(private readonly teams: FakeTeamsPort) {
    super();
  }

  change(teamId: string, mode: TeamMode): Observable<TeamModeState> {
    this.asked.push(mode);
    if (this.refusal !== null) {
      return throwError(() => this.refusal);
    }
    this.teams.mode = mode;
    return of({ mode, label: mode === 'autonomous' ? 'admin' : 'scrum_master' });
  }

  history(): Observable<readonly ModeChange[]> {
    return of(this.changes);
  }
}

@Component({
  selector: 'agl-test-host',
  imports: [TeamModeCard],
  template: '<agl-team-mode-card teamId="atlas" (changed)="changes.set(changes() + 1)" />',
})
class Host {
  readonly changes = signal(0);
}

const CHANGE: ModeChange = {
  previousMode: 'support',
  mode: 'autonomous',
  changedAt: '2026-12-20T15:04:05Z',
  changedBy: { id: 'ana', fullName: 'Ana Gil' },
};

describe('TeamModeCard', () => {
  let teams: FakeTeamsPort;
  let sprints: FakeSprintsPort;
  let modes: FakeModePort;

  beforeEach(() => {
    teams = new FakeTeamsPort();
    sprints = new FakeSprintsPort();
    modes = new FakeModePort(teams);
    TestBed.configureTestingModule({
      providers: [
        provideTestI18n(),
        { provide: TeamsPort, useValue: teams },
        { provide: SprintsPort, useValue: sprints },
        { provide: TeamModePort, useValue: modes },
      ],
    });
  });

  async function open(): Promise<{ card: HTMLElement; host: Host; settle: () => Promise<void> }> {
    const fixture = TestBed.createComponent(Host);
    const settle = async (): Promise<void> => {
      await fixture.whenStable();
      fixture.detectChanges();
      await fixture.whenStable();
    };
    fixture.detectChanges();
    await settle();
    return { card: fixture.nativeElement as HTMLElement, host: fixture.componentInstance, settle };
  }

  function switchOf(card: HTMLElement): HTMLButtonElement {
    return card.querySelector<HTMLButtonElement>('[data-testid="mode-switch"]')!;
  }

  function notices(): { kind: string; message: string }[] {
    return TestBed.inject(Notifier)
      .notifications()
      .map(({ kind, message }) => ({ kind, message }));
  }

  it('shows the switch off in support mode', async () => {
    const { card } = await open();

    expect(switchOf(card).getAttribute('aria-checked')).toBe('false');
  });

  it('shows the switch on when the team is autonomous', async () => {
    teams.mode = 'autonomous';

    const { card } = await open();

    expect(switchOf(card).getAttribute('aria-checked')).toBe('true');
    expect(card.querySelector('[data-testid="mode-current"]')?.textContent).toContain(
      'ejecuta las acciones',
    );
  });

  it('is enabled and says nothing about a lock when there is no active sprint', async () => {
    const { card } = await open();

    expect(switchOf(card).disabled).toBeFalse();
    expect(card.querySelector('[data-testid="mode-locked"]')).toBeNull();
  });

  it('disables the switch and explains that the sprint must be closed while one is active', async () => {
    sprints.sprint = anActiveSprint();

    const { card } = await open();

    expect(switchOf(card).disabled).toBeTrue();
    expect(card.querySelector('[data-testid="mode-locked"]')?.textContent).toContain(
      'mientras haya un sprint activo',
    );
    expect(switchOf(card).getAttribute('aria-describedby')).toBe('mode-locked');
  });

  it('does not change anything when the locked switch is pressed', async () => {
    sprints.sprint = anActiveSprint();
    const { card, settle } = await open();

    switchOf(card).click();
    await settle();

    expect(modes.asked).toEqual([]);
  });

  it('changes the mode on press, confirms it, tells the page and shows the new change', async () => {
    const { card, host, settle } = await open();
    modes.changes = [CHANGE];

    switchOf(card).click();
    await settle();

    expect(modes.asked).toEqual(['autonomous']);
    expect(switchOf(card).getAttribute('aria-checked')).toBe('true');
    expect(host.changes()).toBe(1);
    expect(notices()).toEqual([
      { kind: 'success', message: 'El equipo ahora está en modo autónomo.' },
    ]);
    expect(card.querySelector('[data-testid="mode-history-change"]')?.textContent.trim()).toBe(
      'De Soporte a Autónomo',
    );
  });

  it('goes back to support when pressed in autonomous mode', async () => {
    teams.mode = 'autonomous';
    const { card, settle } = await open();

    switchOf(card).click();
    await settle();

    expect(modes.asked).toEqual(['support']);
    expect(notices()[0]?.message).toBe('El equipo ahora está en modo soporte.');
  });

  it('says why when the API refuses the change and does not tell the page', async () => {
    const { card, host, settle } = await open();
    modes.refusal = new ModeFailure('forbidden');

    switchOf(card).click();
    await settle();

    expect(host.changes()).toBe(0);
    expect(switchOf(card).getAttribute('aria-checked')).toBe('false');
    expect(notices()).toEqual([
      { kind: 'error', message: 'Solo un administrador del equipo puede cambiar el modo.' },
    ]);
  });

  it('locks the switch when the API says a sprint began meanwhile', async () => {
    const { card, settle } = await open();
    sprints.sprint = anActiveSprint();
    modes.refusal = new ModeFailure('sprint_in_progress');

    switchOf(card).click();
    await settle();

    expect(switchOf(card).disabled).toBeTrue();
    expect(notices()[0]?.kind).toBe('error');
  });

  it('lists the changes with who made them, and says when there are none', async () => {
    const { card } = await open();
    expect(card.querySelector('[data-testid="mode-history-empty"]')?.textContent).toContain(
      'Aún no hay cambios',
    );
  });

  it('lists each change with the name of who made it, or unknown when the account is gone', async () => {
    modes.changes = [
      CHANGE,
      { ...CHANGE, changedBy: null },
      { ...CHANGE, changedBy: { id: 'x', fullName: null } },
    ];

    const { card } = await open();

    const who = Array.from(card.querySelectorAll('[data-testid="mode-history-who"]')).map((e) =>
      e.textContent.trim(),
    );
    expect(who[0]).toContain('Ana Gil');
    expect(who[1]).toContain('Persona desconocida');
    expect(who[2]).toContain('Persona desconocida');
  });
});
