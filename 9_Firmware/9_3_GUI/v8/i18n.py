"""UI translations (Qt Linguist workflow).

Sources are marked with ``qsTr()`` in QML and ``QCoreApplication.translate()``
/ ``QT_TRANSLATE_NOOP()`` in Python.  Catalogues live in ``v8/translations/``:

    # from 9_Firmware/9_3_GUI: extract strings into the .ts (keeps translations)
    pyside6-lupdate v8/*.py v8/qml/*.qml -ts v8/translations/aeris10_ru.ts -no-obsolete
    # translate the .ts (Qt Linguist or any TS editor), then compile the runtime catalogue
    pyside6-lrelease v8/translations/aeris10_ru.ts -qm v8/translations/aeris10_ru.qm

Both tools ship with ``pyside6-essentials`` (dev only; the console itself needs only
PyQt6 and the committed ``.qm``).
Qt's own catalogues (``qtbase``, ``qtdeclarative``: file dialogs, standard
buttons) are loaded from the PyQt6 installation when present.
"""

from __future__ import annotations

import logging
from pathlib import Path

from PyQt6.QtCore import QCoreApplication, QLibraryInfo, QLocale, QTranslator

log = logging.getLogger("v8.i18n")

I18N_DIR = Path(__file__).resolve().parent / "translations"
CATALOGUE = "aeris10"
SOURCE_LANGUAGE = "en"
# code -> native name (shown untranslated so a user can always find their language)
LANGUAGES: dict[str, str] = {"en": "English", "ru": "Русский"}
QT_CATALOGUES = ("qtbase", "qtdeclarative")


def resolve(code: str) -> str:
    """``auto`` -> system UI language if a catalogue exists, else English."""
    if code in LANGUAGES:
        return code
    for name in QLocale.system().uiLanguages():
        lang = name.replace("-", "_").split("_")[0].lower()
        if lang in LANGUAGES:
            return lang
    return SOURCE_LANGUAGE


class Translations:
    """Installs/removes the console and Qt translators on the application."""

    def __init__(self, app: QCoreApplication) -> None:
        self._app = app
        self._installed: list[QTranslator] = []
        self.language = SOURCE_LANGUAGE

    def apply(self, code: str) -> str:
        """Switch to *code* (``auto``, ``en``, ``ru``); returns the language in effect."""
        lang = resolve(code)
        for t in self._installed:
            self._app.removeTranslator(t)
        self._installed.clear()
        if lang != SOURCE_LANGUAGE:
            own = QTranslator()
            if own.load(f"{CATALOGUE}_{lang}", str(I18N_DIR)):
                self._install(own)
            else:
                log.warning("No %s translation in %s; using English", lang, I18N_DIR)
                lang = SOURCE_LANGUAGE
        if lang != SOURCE_LANGUAGE:
            qt_dir = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
            for name in QT_CATALOGUES:
                t = QTranslator()
                if t.load(f"{name}_{lang}", qt_dir):
                    self._install(t)
        self.language = lang
        return lang

    def _install(self, translator: QTranslator) -> None:
        self._app.installTranslator(translator)
        self._installed.append(translator)
