import { Component, computed, inject, input, type OnInit, output } from '@angular/core';
import { TranslocoDirective } from '@jsverse/transloco';

import { Notifier } from '@core/notifications/notifier';
import { formatLocalDateTime } from '@shared/utils/local-date-time';

import { TeamModeFacade } from '../application/team-mode.facade';
import { type TeamMode } from '../domain/team';

/**
 * The mode of the team in Settings → Team: a switch between support and autonomous, disabled
 * with its reason while a sprint is in progress, and the history of the changes with who made
 * each one. It only shows what the API answers; the API is the one that refuses. Once the mode
 * changes it says so, so the page can read again how the person is called in the team.
 */
@Component({
  selector: 'agl-team-mode-card',
  imports: [TranslocoDirective],
  providers: [TeamModeFacade],
  templateUrl: './team-mode-card.html',
})
export class TeamModeCard implements OnInit {
  readonly teamId = input.required<string>();
  /** The mode changed: the label of the person in the team may have changed with it. */
  readonly changed = output();

  private readonly facade = inject(TeamModeFacade);
  private readonly notifier = inject(Notifier);

  protected readonly mode = this.facade.mode;
  protected readonly locked = this.facade.locked;
  protected readonly history = this.facade.history;
  protected readonly saving = this.facade.saving;
  protected readonly loading = this.facade.loading;
  protected readonly ready = computed(() => this.mode() !== null && this.locked() !== null);
  protected readonly disabled = computed(() => this.locked() !== false || this.saving());
  protected readonly failed = computed(() => this.facade.problem() !== null);

  ngOnInit(): void {
    this.facade.follow(this.teamId);
  }

  protected async toggle(): Promise<void> {
    const current = this.mode();
    if (current === null || this.disabled()) {
      return;
    }
    const next: TeamMode = current === 'autonomous' ? 'support' : 'autonomous';
    if (await this.facade.change(next)) {
      this.notifier.success(`teams.settings.mode.saved.${next}`);
      this.changed.emit();
    } else {
      const problem = this.facade.saveProblem();
      this.notifier.error(`teams.settings.mode.problems.${problem ?? 'unavailable'}`);
    }
  }

  protected formatWhen(iso: string, language: string): string {
    return formatLocalDateTime(iso, language);
  }
}
