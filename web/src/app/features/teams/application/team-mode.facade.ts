import { computed, inject, Injectable, signal, type Signal } from '@angular/core';
import { rxResource } from '@angular/core/rxjs-interop';
import { firstValueFrom } from 'rxjs';

import { SprintsPort } from './sprints.port';
import { TeamModePort } from './team-mode.port';
import { TeamsPort } from './teams.port';
import { type ModeChange } from '../domain/mode-change';
import { modeFailureKindOf, type ModeFailureKind } from '../domain/mode-failure';
import { type TeamMode } from '../domain/team';

/**
 * State of the mode card in Settings → Team: the team's mode, whether a sprint blocks changing
 * it, and the history of its changes. Provided by the card, so it lives and dies with it.
 *
 * The screen decides nothing: the switch is disabled while the API says the team has an active
 * sprint, and the API refuses the change too, so a sprint started in another tab shows up as a
 * problem and the state is read again. A failed request becomes a problem the screen translates;
 * the HTTP interceptor has already logged it, so it is not logged again.
 */
@Injectable()
export class TeamModeFacade {
  private readonly teams = inject(TeamsPort);
  private readonly sprints = inject(SprintsPort);
  private readonly modes = inject(TeamModePort);
  private readonly teamId = signal<Signal<string> | null>(null);
  private readonly team = rxResource({
    params: () => this.teamId()?.(),
    stream: ({ params }) => this.teams.get(params),
  });
  private readonly activeSprint = rxResource({
    params: () => this.teamId()?.(),
    stream: ({ params }) => this.sprints.active(params),
  });
  private readonly changes = rxResource({
    params: () => this.teamId()?.(),
    stream: ({ params }) => this.modes.history(params),
  });
  private readonly isSaving = signal(false);
  private readonly lastProblem = signal<ModeFailureKind | null>(null);

  /** The mode of the team; null until the API answers. */
  readonly mode = computed<TeamMode | null>(() =>
    this.team.hasValue() ? this.team.value().mode : null,
  );
  /** Whether a sprint is in progress, so the mode cannot change; null until the API answers. */
  readonly locked = computed<boolean | null>(() =>
    this.activeSprint.hasValue() ? this.activeSprint.value() !== null : null,
  );
  /** The changes of the mode, the most recent first; null until the API answers. */
  readonly history = computed<readonly ModeChange[] | null>(() =>
    this.changes.hasValue() ? this.changes.value() : null,
  );
  readonly loading = computed(
    () => this.team.isLoading() || this.activeSprint.isLoading() || this.changes.isLoading(),
  );
  /** What went wrong loading the card, if anything did. */
  readonly problem = computed<ModeFailureKind | null>(() => {
    for (const resource of [this.team, this.activeSprint, this.changes]) {
      if (resource.status() === 'error') {
        return modeFailureKindOf(resource.error());
      }
    }
    return null;
  });
  readonly saving = this.isSaving.asReadonly();
  /** What went wrong in the last change, if it failed. */
  readonly saveProblem = this.lastProblem.asReadonly();

  /** Loads the mode of the team of this id, and again whenever the id changes. */
  follow(teamId: Signal<string>): void {
    this.teamId.set(teamId);
  }

  /** Moves the team to `mode`; resolves to whether the API accepted it. */
  async change(mode: TeamMode): Promise<boolean> {
    const teamId = this.teamId()?.();
    if (teamId === undefined || this.isSaving()) {
      return false;
    }
    this.isSaving.set(true);
    this.lastProblem.set(null);
    try {
      await firstValueFrom(this.modes.change(teamId, mode));
      this.team.reload();
      this.changes.reload();
      return true;
    } catch (error: unknown) {
      const problem = modeFailureKindOf(error);
      this.lastProblem.set(problem);
      if (problem === 'sprint_in_progress') {
        // A sprint began meanwhile: the switch must show it is locked now.
        this.activeSprint.reload();
      }
      return false;
    } finally {
      this.isSaving.set(false);
    }
  }
}
