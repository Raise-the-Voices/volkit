"""What a request says, read the same way wherever it is asked."""


def limit_of(request, default, most):
    """How many rows to give: `?limit=`, held between 1 and `most`; `default` when it is
    not given or is no number."""
    try:
        return max(1, min(int(request.GET.get("limit", default)), most))
    except ValueError:
        return default
