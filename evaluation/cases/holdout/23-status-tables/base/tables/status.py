"""Build the status mail from measurements."""
from tables.table import Table


def status_table(service, samples):
    table = Table(("host", service + " ms", "errors", "load"))
    for host, latency, errors, load in samples:
        table.add(host, latency, errors, load)
    return table


def status_mail(services):
    parts = []
    for service in sorted(services):
        table = status_table(service, services[service])
        parts.append(service.upper() + "\n" + table.render())
    return "\n\n".join(parts)
