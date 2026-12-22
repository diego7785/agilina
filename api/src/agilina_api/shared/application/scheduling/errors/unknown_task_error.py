from agilina_api.shared_kernel import DomainError


class UnknownTaskError(DomainError):
    """A job names a task the catalog of tasks does not have."""
