class PerfCulpritError(Exception):
    """A problem the user can act on.  The CLI prints the message without a traceback."""


class ConfigError(PerfCulpritError):
    pass


class GitError(PerfCulpritError):
    pass


class WorkloadError(PerfCulpritError):
    """The measured code failed, timed out or produced no result."""
