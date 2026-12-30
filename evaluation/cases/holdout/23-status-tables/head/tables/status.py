"""Build the status mail from measurements."""
from tables.table import Table


def status_table(service, samples):
    table = Table(("host", service + " ms", "errors", "load"))
    for host, latency, errors, load in samples:
        table.add(host, latency, errors, load)
    return table


def status_section(service, samples):
    """Title and table of one service."""
    return f"{service.upper()}\n{status_table(service, samples).render()}"


def status_mail(services):
    """The mail body, services in alphabetical order."""
    return "\n\n".join([status_section(service, services[service]) for service in sorted(services)])
