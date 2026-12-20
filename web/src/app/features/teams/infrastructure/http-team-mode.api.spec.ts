import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { provideTestRuntimeConfig, TEST_RUNTIME_CONFIG } from '@testing/runtime-config';

import { HttpTeamModeApi } from './http-team-mode.api';
import { type ModeChange, type TeamModeState } from '../domain/mode-change';
import { ModeFailure, type ModeFailureKind } from '../domain/mode-failure';

describe('HttpTeamModeApi', () => {
  const modeUrl = `${TEST_RUNTIME_CONFIG.apiUrl}/v1/teams/atlas/mode`;
  const changesUrl = `${TEST_RUNTIME_CONFIG.apiUrl}/v1/teams/atlas/mode-changes`;
  let api: HttpTeamModeApi;
  let backend: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        HttpTeamModeApi,
        provideHttpClient(),
        provideHttpClientTesting(),
        provideTestRuntimeConfig(),
      ],
    });
    api = TestBed.inject(HttpTeamModeApi);
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    backend.verify();
  });

  it('puts the mode and keeps the mode and the label the team has now', () => {
    let received: TeamModeState | undefined;
    api.change('atlas', 'autonomous').subscribe((state) => (received = state));

    const request = backend.expectOne(modeUrl);
    expect(request.request.method).toBe('PUT');
    expect(request.request.body).toEqual({ mode: 'autonomous' });
    request.flush({
      team_id: 'atlas',
      mode: 'autonomous',
      label: 'admin',
      changed_at: '2026-12-20T15:04:05Z',
      changed_by: { id: 'ana', full_name: 'Ana Gil' },
    });

    expect(received).toEqual({ mode: 'autonomous', label: 'admin' });
  });

  it('reads a mode it does not know as support', () => {
    let received: TeamModeState | undefined;
    api.change('atlas', 'support').subscribe((state) => (received = state));

    backend.expectOne(modeUrl).flush({ mode: 'hybrid', label: 'scrum_master' });

    expect(received?.mode).toBe('support');
  });

  it('reads the history with who made each change', () => {
    let received: readonly ModeChange[] | undefined;
    api.history('atlas').subscribe((changes) => (received = changes));

    const request = backend.expectOne(changesUrl);
    expect(request.request.method).toBe('GET');
    request.flush([
      {
        previous_mode: 'autonomous',
        mode: 'support',
        changed_at: '2026-12-21T10:00:00Z',
        changed_by: { id: 'ana', full_name: 'Ana Gil' },
      },
      {
        previous_mode: 'support',
        mode: 'autonomous',
        changed_at: '2026-12-20T15:04:05Z',
        changed_by: null,
      },
    ]);

    expect(received).toEqual([
      {
        previousMode: 'autonomous',
        mode: 'support',
        changedAt: '2026-12-21T10:00:00Z',
        changedBy: { id: 'ana', fullName: 'Ana Gil' },
      },
      {
        previousMode: 'support',
        mode: 'autonomous',
        changedAt: '2026-12-20T15:04:05Z',
        changedBy: null,
      },
    ]);
  });

  it('encodes the team id in the address', () => {
    api.history('a/b').subscribe();

    backend.expectOne(`${TEST_RUNTIME_CONFIG.apiUrl}/v1/teams/a%2Fb/mode-changes`).flush([]);
  });

  const refusals: [string, number, ModeFailureKind][] = [
    ['not_authenticated', 401, 'not_authenticated'],
    ['not_a_team_member', 403, 'forbidden'],
    ['not_a_team_admin', 403, 'forbidden'],
    ['sprint_in_progress', 409, 'sprint_in_progress'],
    ['internal_error', 500, 'unavailable'],
  ];
  for (const [code, status, kind] of refusals) {
    it(`turns the API's ${code} into ${kind}`, () => {
      let failure: ModeFailure | undefined;
      api.change('atlas', 'autonomous').subscribe({ error: (e: ModeFailure) => (failure = e) });

      backend
        .expectOne(modeUrl)
        .flush(
          { error: { status, code, message: 'x', request_id: 'r' } },
          { status, statusText: 'x' },
        );

      expect(failure).toEqual(jasmine.any(ModeFailure));
      expect(failure?.kind).toBe(kind);
    });
  }

  it('says unavailable when the answer is not an API error', () => {
    let failure: ModeFailure | undefined;
    api.history('atlas').subscribe({ error: (e: ModeFailure) => (failure = e) });

    backend.expectOne(changesUrl).error(new ProgressEvent('error'));

    expect(failure?.kind).toBe('unavailable');
  });

  it('says unavailable when the API error has a code it does not know', () => {
    let failure: ModeFailure | undefined;
    api.history('atlas').subscribe({ error: (e: ModeFailure) => (failure = e) });

    backend.expectOne(changesUrl).flush({ nonsense: true }, { status: 502, statusText: 'x' });

    expect(failure?.kind).toBe('unavailable');
  });
});
