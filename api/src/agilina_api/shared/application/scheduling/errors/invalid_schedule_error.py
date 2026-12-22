from agilina_api.shared_kernel import DomainError


class InvalidScheduleError(DomainError):
    """The time expression of a job cannot be used: an instant without its zone, a crontab
    that is not five fields or never fires, or a zone that does not exist."""
