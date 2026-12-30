"""Merge several layers on top of the defaults."""
from settings.defaults import DEFAULTS
from settings.reader import read


def merge(texts):
    result = {}
    for section in DEFAULTS:
        result[section] = dict(DEFAULTS[section])
    for text in texts:
        for section, values in read(text).items():
            if section not in result:
                raise ValueError("unknown section " + section)
            result[section].update(values)
    return result


def dump(settings):
    lines = []
    for section in sorted(settings):
        lines.append("[" + section + "]")
        for key in sorted(settings[section]):
            lines.append(key + " = " + settings[section][key])
    return "\n".join(lines)
