"""Two editors on one row: the second save never wipes the first one's in silence.

A row goes out with its `version`, made from what an editor can change on it and from
nothing else, so a claim or a share is not a change. The form sends back the version it
was opened with; when the row no longer has it, the save is a conflict (409) and nothing
is written. A save that names no version is taken as it is."""

from hashlib import sha256

from rest_framework import serializers
from rest_framework.exceptions import APIException

CHANGED = ("Someone changed this while you were editing, so it was not saved. "
           "Copy what you wrote, close the form and open it again.")


class ChangedMeanwhile(APIException):
    status_code = 409
    default_detail = CHANGED
    default_code = "changed_meanwhile"


class VersionedSerializer(serializers.ModelSerializer):
    """A row an editor changes in a form. List `version` in `fields`."""

    version = serializers.SerializerMethodField()

    def get_version(self, row):
        said = [(name, str(getattr(row, field.source))) for name, field in self.fields.items()
                if not field.read_only]
        return sha256(repr(sorted(said)).encode()).hexdigest()[:16]

    def is_valid(self, **kwargs):
        """Call it on the row as it is now, locked: the version is compared here."""
        opened = self.initial_data.get("version") if isinstance(self.initial_data, dict) else None
        if self.instance is not None and opened and opened != self.get_version(self.instance):
            raise ChangedMeanwhile
        return super().is_valid(**kwargs)
