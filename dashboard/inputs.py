"""What a request says, read the same way wherever it is asked."""

from math import isfinite

from rest_framework.exceptions import ParseError
from rest_framework.parsers import JSONParser


def limit_of(request, default, most):
    """How many rows to give: `?limit=`, held between 1 and `most`; `default` when it is
    not given or is no number."""
    try:
        return max(1, min(int(request.GET.get("limit", default)), most))
    except ValueError:
        return default


def storable(value) -> bool:
    """Whether Postgres can keep a value that came as JSON. It refuses a NUL, half of a
    surrogate pair and an endless number (`1e999`), all of which JSON can carry; a
    serializer's text field refuses the first two by itself. Walked without recursion,
    so a deep value is no trouble."""
    waiting = [value]
    while waiting:
        item = waiting.pop()
        if isinstance(item, str):
            if "\x00" in item or any("\ud800" <= letter <= "\udfff" for letter in item):
                return False
        elif isinstance(item, float):
            if not isfinite(item):
                return False
        elif isinstance(item, dict):
            waiting += [*item.keys(), *item.values()]
        elif isinstance(item, list):
            waiting += item
    return True


class BoundedJSONParser(JSONParser):
    """The JSON a request carries. One nested thousands deep is the sender's mistake (400):
    Python raises RecursionError for it, which the parser it extends lets through."""

    def parse(self, stream, media_type=None, parser_context=None):
        try:
            return super().parse(stream, media_type=media_type, parser_context=parser_context)
        except RecursionError:
            raise ParseError("JSON parse error - nested too deep") from None
