import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { catchError, map, type Observable, throwError } from 'rxjs';

import { RUNTIME_CONFIG } from '@core/config/runtime-config';
import { readApiError } from '@core/http/api-error';

import { toRoleLabel } from './role-label';
import { type TeamModePort } from '../application/team-mode.port';
import { type ModeChange, type TeamModeState } from '../domain/mode-change';
import { ModeFailure, type ModeFailureKind } from '../domain/mode-failure';
import { type TeamMode } from '../domain/team';

/** Body of PUT /v1/teams/{team_id}/mode. */
interface ChangeModeRequest {
  mode: TeamMode;
}

/** Body of the 200 answer of PUT /v1/teams/{team_id}/mode. */
interface TeamModeResponse {
  mode: string;
  label: string;
}

/** Item of GET /v1/teams/{team_id}/mode-changes. */
interface ModeChangeResponse {
  previous_mode: string;
  mode: string;
  changed_at: string;
  changed_by: { id: string; full_name: string | null } | null;
}

const FAILURES: Readonly<Record<string, ModeFailureKind>> = {
  not_authenticated: 'not_authenticated',
  not_a_team_member: 'forbidden',
  not_a_team_admin: 'forbidden',
  sprint_in_progress: 'sprint_in_progress',
};

/** HTTP adapter of the team mode port: the only exit of the mode screens towards the API. */
@Injectable()
export class HttpTeamModeApi implements TeamModePort {
  private readonly http = inject(HttpClient);
  private readonly teamsUrl = `${inject(RUNTIME_CONFIG).apiUrl}/v1/teams`;

  change(teamId: string, mode: TeamMode): Observable<TeamModeState> {
    const body: ChangeModeRequest = { mode };
    return this.http.put<TeamModeResponse>(`${this.urlOf(teamId)}/mode`, body).pipe(
      map((response) => ({ mode: toTeamMode(response.mode), label: toRoleLabel(response.label) })),
      catchError(failWithDomainError),
    );
  }

  history(teamId: string): Observable<readonly ModeChange[]> {
    return this.http.get<ModeChangeResponse[]>(`${this.urlOf(teamId)}/mode-changes`).pipe(
      map((changes) => changes.map(toModeChange)),
      catchError(failWithDomainError),
    );
  }

  private urlOf(teamId: string): string {
    return `${this.teamsUrl}/${encodeURIComponent(teamId)}`;
  }
}

/** The API contract stays in this file; the rest of the app sees the domain model. */
function toModeChange(response: ModeChangeResponse): ModeChange {
  return {
    previousMode: toTeamMode(response.previous_mode),
    mode: toTeamMode(response.mode),
    changedAt: response.changed_at,
    changedBy:
      response.changed_by === null
        ? null
        : { id: response.changed_by.id, fullName: response.changed_by.full_name },
  };
}

/** A mode this app does not know reads as the one where a human is still in charge. */
function toTeamMode(mode: string): TeamMode {
  return mode === 'autonomous' ? 'autonomous' : 'support';
}

function failWithDomainError(error: unknown): Observable<never> {
  return throwError(() => toFailure(error));
}

function toFailure(error: unknown): ModeFailure {
  if (!(error instanceof HttpErrorResponse)) {
    return new ModeFailure('unavailable');
  }
  const body = readApiError(error.error);
  return new ModeFailure((body !== undefined ? FAILURES[body.code] : undefined) ?? 'unavailable');
}
