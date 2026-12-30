"""Merge several layers on top of the defaults."""
import copy

from settings.defaults import DEFAULTS, SECTIONS
from settings.reader import read


def check_sections(layer):
    """Raise ValueError if a layer has a section that does not exist."""
    unknown = [section for section in layer if section not in SECTIONS]
    if unknown:
        raise ValueError(f"unknown section {unknown[0]}")


def merge(texts):
    """Later texts win over earlier ones and over the defaults."""
    result = copy.deepcopy(DEFAULTS)
    for text in texts:
        layer = read(text)
        check_sections(layer)
        for section in SECTIONS:
            for name, values in layer.items():
                if name == section:
                    result[section].update(values)
    return result


def dump(settings):
    lines = []
    for section in sorted(settings):
        lines.append(f"[{section}]")
        for key in sorted(settings[section]):
            lines.append(key + " = " + settings[section][key])
    return "\n".join(lines)
