from PySide6.QtCore import QSettings

ORG_NAME = 'PsychWard'
APP_NAME = 'PsychWard'


def get_settings() -> QSettings:
    return QSettings(ORG_NAME, APP_NAME)


AUTOSTART_DEFAULT = False


def get_bool(key: str, default: bool) -> bool:
    value = get_settings().value(key, default)
    if isinstance(value, str):
        return value.lower() in ('1', 'true', 'yes')
    return bool(value)


def set_bool(key: str, value: bool) -> None:
    get_settings().setValue(key, value)
