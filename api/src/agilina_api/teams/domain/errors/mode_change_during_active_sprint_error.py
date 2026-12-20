from agilina_api.shared_kernel import DomainError


class ModeChangeDuringActiveSprintError(DomainError):
    """The team's mode does not change while it has a sprint in progress (HU-11)."""
