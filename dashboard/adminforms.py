"""Form fields for the admin: a list is typed the way a person writes one, not as JSON."""
from django import forms


class ListField(forms.CharField):
    """A list of short texts, typed as plain text and kept as a list.

    `separator` is "," for labels (tags) or "\\n" for sentences (facts, which may hold
    a comma). Empty pieces go and a repeat is kept once, in the order it was typed.
    The model's own validators still run on the list, so its limits hold here too."""

    def __init__(self, *, separator: str = ",", rows: int = 3, **kwargs):
        self.separator = separator
        kwargs.setdefault("widget", forms.Textarea(attrs={"rows": rows, "cols": 60}))
        kwargs.setdefault("required", False)
        super().__init__(**kwargs)

    def prepare_value(self, value):
        if isinstance(value, (list, tuple)):
            return ("\n" if self.separator == "\n" else ", ").join(str(item) for item in value)
        return value

    def to_python(self, value):
        text = super().to_python(value)
        pieces = (piece.strip() for piece in (text or "").split(self.separator))
        seen: list[str] = []
        for piece in pieces:
            if piece and piece not in seen:
                seen.append(piece)
        return seen

    def has_changed(self, initial, data):
        return self.to_python(data) != list(initial or [])
