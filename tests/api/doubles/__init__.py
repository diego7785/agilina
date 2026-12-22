"""Doubles of the ports: in-memory implementations the use case tests run against."""

from tests.api.doubles.access import (
    FakeAuthenticatedUsers,
    FakeAuthenticatedWorkers,
    FakeTeamAccess,
)
from tests.api.doubles.ceremonies import (
    FakeCeremoniesUnitOfWork,
    FakeCeremonyQueries,
    FakeCeremonyRoster,
    FakeParticipantContacts,
    FakeParticipantNames,
    FakeRooms,
    InMemoryCeremonyRepository,
)
from tests.api.doubles.clock import FakeClock
from tests.api.doubles.identity import (
    FakeIdentityProvider,
    FakeIdentityUnitOfWork,
    FakeInvitationQueries,
    FakeTeamContactsDirectory,
    FakeTeamMembership,
    FakeTokenGenerator,
    InMemoryInvitationRepository,
    InMemoryUserRepository,
)
from tests.api.doubles.keycloak import JWKS_URL, FakeRealmKeys
from tests.api.doubles.mail import FakeMailer, FakeRenderer
from tests.api.doubles.scheduling import (
    FakeJobRunQueries,
    FakeJobScheduler,
    FakeTaskCatalog,
    InMemoryJobRunLog,
    LoggedRun,
    RecordingTask,
)
from tests.api.doubles.teams import (
    FakeActiveSprints,
    FakeMemberContacts,
    FakeModeChangeLog,
    FakeModeChangeQueries,
    FakeSprintQueries,
    FakeTeamQueries,
    FakeTeamsUnitOfWork,
    InMemorySprintRepository,
    InMemoryTeamRepository,
)
from tests.api.doubles.tenancy import FakeTenantDirectory

__all__ = [
    "FakeJobRunQueries",
    "FakeJobScheduler",
    "FakeTaskCatalog",
    "InMemoryJobRunLog",
    "LoggedRun",
    "RecordingTask",
    "FakeActiveSprints",
    "FakeAuthenticatedUsers",
    "FakeAuthenticatedWorkers",
    "JWKS_URL",
    "FakeCeremoniesUnitOfWork",
    "FakeCeremonyQueries",
    "FakeCeremonyRoster",
    "FakeClock",
    "FakeIdentityProvider",
    "FakeIdentityUnitOfWork",
    "FakeInvitationQueries",
    "FakeMailer",
    "FakeMemberContacts",
    "FakeParticipantContacts",
    "FakeParticipantNames",
    "FakeRooms",
    "FakeRealmKeys",
    "FakeRenderer",
    "FakeSprintQueries",
    "FakeTeamAccess",
    "FakeTeamContactsDirectory",
    "FakeTeamMembership",
    "FakeTeamQueries",
    "FakeModeChangeLog",
    "FakeModeChangeQueries",
    "FakeTeamsUnitOfWork",
    "FakeTenantDirectory",
    "FakeTokenGenerator",
    "InMemoryCeremonyRepository",
    "InMemoryInvitationRepository",
    "InMemorySprintRepository",
    "InMemoryTeamRepository",
    "InMemoryUserRepository",
]
