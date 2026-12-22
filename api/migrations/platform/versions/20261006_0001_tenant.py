"""tenant: the catalog of the organizations the platform serves (AD-29), and the log of the
scheduler (AGI-55, AD-35)

One row per tenant. The tenant's database and realm are not stored: they are derived from the
slug (``agilina_<slug>`` and ``agilina-<slug>``), so the catalog cannot disagree with them.

``job_run`` keeps one row per attempt of a scheduled job: pending, running, completed or
failed, with its error and when it is retried. What is scheduled lives in the scheduler
library's own table (``scheduled_jobs``), which it creates and manages outside Alembic.
``tenant`` is the slug of the tenant the job is for, or NULL for a job of the platform;
``payload`` repeats the arguments of the job, so an attempt a restart interrupted can be tried
again.

Written as SQL on purpose, like every migration of this project.

Revision ID: 0001_tenant
Previous revision: none
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0001_tenant"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE TYPE tenant_status AS ENUM ('active', 'suspended')")
    op.execute(
        """
        CREATE TABLE tenant (
            slug          TEXT PRIMARY KEY,
            display_name  TEXT          NOT NULL,
            language      TEXT          NOT NULL DEFAULT 'es',
            status        tenant_status NOT NULL DEFAULT 'active',
            created_at    TIMESTAMPTZ   NOT NULL DEFAULT now(),
            CONSTRAINT tenant_slug_format CHECK (slug ~ '^[a-z][a-z0-9]{1,30}$'),
            CONSTRAINT tenant_slug_reserved CHECK (slug NOT IN ('platform', 'admin', 'api')),
            CONSTRAINT tenant_display_name_not_blank CHECK (btrim(display_name) <> ''),
            CONSTRAINT tenant_language_known CHECK (language IN ('es', 'en'))
        )
        """
    )

    op.execute("CREATE TYPE job_run_status AS ENUM ('pending', 'running', 'completed', 'failed')")
    op.execute(
        """
        CREATE TABLE job_run (
            id             UUID           PRIMARY KEY,
            job_id         TEXT           NOT NULL,
            task           TEXT           NOT NULL,
            tenant         TEXT           NULL REFERENCES tenant (slug),
            attempt        INTEGER        NOT NULL,
            max_attempts   INTEGER        NOT NULL,
            status         job_run_status NOT NULL DEFAULT 'pending',
            scheduled_for  TIMESTAMPTZ    NOT NULL,
            started_at     TIMESTAMPTZ    NULL,
            finished_at    TIMESTAMPTZ    NULL,
            error          TEXT           NULL,
            retry_at       TIMESTAMPTZ    NULL,
            payload        JSONB          NOT NULL DEFAULT '{}',
            created_at     TIMESTAMPTZ    NOT NULL DEFAULT now(),
            CONSTRAINT job_run_attempt_in_range CHECK (attempt BETWEEN 1 AND max_attempts),
            CONSTRAINT job_run_error_only_when_failed
                CHECK ((status = 'failed') = (error IS NOT NULL)),
            CONSTRAINT job_run_retry_only_when_failed CHECK (retry_at IS NULL OR status = 'failed'),
            CONSTRAINT job_run_one_row_per_attempt UNIQUE (job_id, scheduled_for, attempt)
        )
        """
    )
    op.execute("CREATE INDEX job_run_status_idx ON job_run (status, scheduled_for DESC)")
    op.execute("CREATE INDEX job_run_job_idx ON job_run (job_id, scheduled_for DESC)")


def downgrade() -> None:
    op.execute("DROP TABLE job_run")
    op.execute("DROP TYPE job_run_status")
    op.execute("DROP TABLE tenant")
    op.execute("DROP TYPE tenant_status")
