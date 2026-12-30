"""Built-in settings, every known section has to be listed here."""

SECTIONS = ["server", "storage", "mail", "logging"]

DEFAULTS = {
    "server": {"host": "localhost", "port": "8080"},
    "storage": {"path": "/var/data", "compress": "no"},
    "mail": {"sender": "noreply@example.org"},
    "logging": {"level": "info"},
}
