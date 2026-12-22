import { expect, test, type BrowserContext, type Page } from '@playwright/test';

import { MAILPIT } from '../playwright.config';

/**
 * HU-11 as an admin lives it, in Settings → Team of the tenant acme: a team in support mode,
 * where she is the Scrum Master, goes autonomous and she becomes the Administrator in the top
 * bar and the dashboard says so; the change is in the history with her name; going back to
 * support gives her the Scrum Master label again; and once the team has a sprint in progress the
 * switch is disabled and says the sprint must be closed. (`make test-e2e` invited her to a team
 * of her own before this runs.)
 *
 * The permission side (a member cannot change the mode) and each refusal of the API are covered
 * by the integration tests of the API; the sprint in progress is set up here the way a person
 * does it, in Settings → Sprint, since closing it (HU-10) does not exist yet.
 *
 * Elements are found by their `data-testid`; what the person reads is still checked, on the
 * element found that way.
 */
const RUN = process.env['E2E_RUN'] ?? '';
const TENANT = 'acme';
const EMAIL = `e2e-modo-${RUN}@example.test`;
const NAME = 'Moda Prueba';
const TEAM = `E2E Modo ${RUN}`;
const PASSWORD = 'una-clave-bien-larga-1';
const ZONE = 'America/Bogota';
const KEYCLOAK_LOGIN = new RegExp(
  `localhost:8080/realms/agilina-${TENANT}/protocol/openid-connect/auth`,
);
const ACTIVATION_LINK = new RegExp(`https?://\\S+/${TENANT}/activate#t=[\\w-]+`);

test.describe.configure({ mode: 'serial' });

test.beforeAll(() => {
  expect(RUN, 'E2E_RUN: run these tests with `make test-e2e`').not.toBe('');
});

/** The activation link of the invitation, from the email Mailpit holds for the address. */
async function activationLink(email: string): Promise<string> {
  for (let attempt = 0; attempt < 20; attempt++) {
    const found = await fetch(
      `${MAILPIT}/api/v1/search?query=${encodeURIComponent(`to:${email}`)}`,
    );
    const { messages } = (await found.json()) as { messages: { ID: string }[] };
    for (const { ID } of messages) {
      const message = await fetch(`${MAILPIT}/api/v1/message/${ID}`);
      const link = ACTIVATION_LINK.exec(((await message.json()) as { Text: string }).Text);
      if (link !== null) {
        return link[0];
      }
    }
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  throw new Error(`No activation email for ${email} arrived in Mailpit`);
}

/** A wall-clock time in Bogota, `HH:MM`, some minutes from now. */
function bogotaTimeIn(minutes: number): string {
  return new Intl.DateTimeFormat('en-GB', {
    timeZone: ZONE,
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).format(new Date(Date.now() + minutes * 60_000));
}

/** A calendar date in Bogota, `YYYY-MM-DD`, some days from today. */
function bogotaDateIn(days: number): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: ZONE }).format(
    new Date(Date.now() + days * 24 * 60 * 60_000),
  );
}

let context: BrowserContext;
let page: Page;

test.beforeAll(async ({ browser }) => {
  context = await browser.newContext({ locale: 'es-CO', timezoneId: ZONE });
  page = await context.newPage();
});

test.afterAll(async () => {
  await context.close();
});

/** Picks a day in the calendar of a date box, moving to its month first if needed. */
async function pickDate(box: string, date: string): Promise<void> {
  await page.getByTestId(box).click();
  const calendar = page.locator(`[id="${box}-calendar"]`);
  await calendar.waitFor();
  const day = calendar.locator(`[data-date="${date}"]`);
  const firstDay = calendar.locator('[data-date]').first();
  for (let month = 0; month < 2 && (await day.count()) === 0; month++) {
    const shown = (await firstDay.getAttribute('data-date')) ?? '';
    await page.getByRole('button', { name: 'Mes siguiente' }).click();
    await expect(firstDay).not.toHaveAttribute('data-date', shown);
  }
  await day.click();
}

/** Types a time (`HH:MM`, 24 hours) in the hour, minutes and a. m. or p. m. boxes. */
async function fillDailyTime(time: string): Promise<void> {
  const [hours, minutes] = time.split(':').map(Number) as [number, number];
  await page.getByTestId('sprint-daily-time').fill(String(hours % 12 === 0 ? 12 : hours % 12));
  await page.getByTestId('sprint-daily-time-minute').fill(String(minutes).padStart(2, '0'));
  await page.getByTestId('sprint-daily-time-period').fill(hours < 12 ? 'a' : 'p');
}

test('she activates her account and opens Settings → Team, where the team is in support mode', async () => {
  await page.goto(await activationLink(EMAIL));
  await page.getByTestId('activate-password').fill(PASSWORD);
  await page.getByTestId('activate-confirmation').fill(PASSWORD);
  await page.getByTestId('activate-submit').click();
  await expect(page).toHaveURL(KEYCLOAK_LOGIN);
  await page.getByTestId('login-password').fill(PASSWORD);
  await page.getByTestId('login-submit').click();
  await expect(page).toHaveURL(new RegExp(`/${TENANT}/teams/[0-9a-f-]{36}$`));

  await expect(page.getByTestId('header-team')).toHaveText(TEAM);
  await expect(page.getByTestId('header-role-label')).toHaveText('Scrum Master');
  await expect(page.getByTestId('team-mode')).toHaveText('Soporte');

  await page.getByTestId('nav-settings').click();
  await expect(page.getByTestId('mode-switch')).toHaveAttribute('aria-checked', 'false');
  await expect(page.getByTestId('mode-switch')).toBeEnabled();
  await expect(page.getByTestId('mode-locked')).toHaveCount(0);
  await expect(page.getByTestId('mode-history-empty')).toHaveText('Aún no hay cambios de modo.');
});

test('going autonomous makes her the Administrator everywhere and the change is recorded', async () => {
  await page.getByTestId('mode-switch').click();

  await expect(page.getByTestId('mode-switch')).toHaveAttribute('aria-checked', 'true');
  await expect(page.getByTestId('header-role-label')).toHaveText('Administrador');
  await expect(page.getByTestId('mode-history-change')).toHaveText('De Soporte a Autónomo');
  await expect(page.getByTestId('mode-history-who')).toContainText(NAME);

  await page.getByTestId('nav-dashboard').click();
  await expect(page.getByTestId('team-mode')).toHaveText('Autónomo');
  await expect(page.getByTestId('header-role-label')).toHaveText('Administrador');
});

test('going back to support gives her the Scrum Master label again and adds a second change', async () => {
  await page.getByTestId('nav-settings').click();
  await expect(page.getByTestId('mode-switch')).toHaveAttribute('aria-checked', 'true');

  await page.getByTestId('mode-switch').click();

  await expect(page.getByTestId('mode-switch')).toHaveAttribute('aria-checked', 'false');
  await expect(page.getByTestId('header-role-label')).toHaveText('Scrum Master');
  await expect(page.getByTestId('mode-history-change')).toHaveText([
    'De Autónomo a Soporte',
    'De Soporte a Autónomo',
  ]);
});

test('with a sprint in progress the switch is disabled and says the sprint must be closed', async () => {
  await page.getByTestId('settings-tab-sprint').click();
  await pickDate('sprint-start-date', bogotaDateIn(0));
  await pickDate('sprint-end-date', bogotaDateIn(9));
  await fillDailyTime(bogotaTimeIn(180));
  await page.getByTestId(`sprint-participant-${EMAIL}`).locator('input').check();
  await page.getByTestId('sprint-submit').click();
  // The sprint is saved before going on: the toast says so, and what was typed is now the saved
  // sprint, so there is nothing new to save.
  await expect(page.getByTestId('toast-success').last()).toHaveText(/Sprint guardado\./);
  await expect(page.getByTestId('sprint-submit')).toBeDisabled();

  await page.getByTestId('settings-tab-team').click();

  await expect(page.getByTestId('mode-switch')).toBeDisabled();
  await expect(page.getByTestId('mode-locked')).toContainText('mientras haya un sprint activo');
  await expect(page.getByTestId('mode-switch')).toHaveAttribute('aria-checked', 'false');
});
