from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from agilina_api.shared.infrastructure.logging_setup import get_logger
from agilina_api.shared.infrastructure.settings import Settings

logger = get_logger(__name__)

JOBS_TABLE = "scheduled_jobs"

JOB_DEFAULTS = {
    # A job whose time passed while the API was down runs when it comes back, however late:
    # the guarantee of the story is that a pending job survives a restart (AGI-55).
    "misfire_grace_time": None,
    # A recurring job that missed several runs while down runs once, not once per miss.
    "coalesce": True,
    "max_instances": 1,
}


def create_scheduler(settings: Settings) -> AsyncIOScheduler:
    """Build the scheduler with its store in the platform's database.

    One scheduler serves every tenant (AD-29): the jobs live in the catalog, and each carries
    the tenant it is for in its arguments.

    The same connection string works as is: ``psycopg`` is synchronous for
    classic SQLAlchemy, which is what APScheduler 3 knows how to use, and
    asynchronous for the API engine.
    """
    store = SQLAlchemyJobStore(url=settings.platform_dsn, tablename=JOBS_TABLE)
    scheduler = AsyncIOScheduler(
        jobstores={"default": store},
        job_defaults=JOB_DEFAULTS,
        timezone="UTC",  # Everything is stored and operated in UTC; the zone is the browser's.
    )
    logger.info("Scheduler created with its store in %s", JOBS_TABLE)
    return scheduler
