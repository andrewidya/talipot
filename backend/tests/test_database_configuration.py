from talipot.core.config import DEFAULT_DATABASE_URL, Settings


def test_default_database_configuration_uses_talipot_identifiers() -> None:
    settings = Settings(database_url=DEFAULT_DATABASE_URL)

    assert DEFAULT_DATABASE_URL == (
        "postgresql+psycopg://talipot:talipot_dev@localhost:5433/talipot"
    )
    assert settings.database_url == DEFAULT_DATABASE_URL
    assert settings.session_cookie_name == "talipot_session"
