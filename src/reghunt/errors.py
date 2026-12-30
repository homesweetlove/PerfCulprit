class ReghuntError(Exception):
    """A problem the user can act on.  The CLI prints the message without a traceback."""


class ConfigError(ReghuntError):
    pass


class GitError(ReghuntError):
    pass


class WorkloadError(ReghuntError):
    """The measured code failed, timed out or produced no result."""
