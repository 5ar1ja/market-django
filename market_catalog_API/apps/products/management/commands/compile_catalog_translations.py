from pathlib import Path

import polib
from django.conf import settings
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = (
        "Compile project translations without installing "
        "GNU gettext on Windows."
    )

    def handle(self, *args, **options) -> None:
        for directory in settings.LOCALE_PATHS:
            for source in Path(directory).glob(
                "*/LC_MESSAGES/django.po"
            ):
                polib.pofile(str(source)).save_as_mofile(
                    str(source.with_suffix(".mo"))
                )
                self.stdout.write(
                    f"Compiled {source.parent.parent.name}"
                )