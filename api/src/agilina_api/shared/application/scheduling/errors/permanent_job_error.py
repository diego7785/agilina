from agilina_api.shared_kernel import DomainError


class PermanentJobError(DomainError):
    """A task raises it when trying again cannot help (a revoked credential, a ceremony that
    no longer exists): the failure is recorded and the job is not retried."""
