from unittest.mock import Mock

from talipot import cli
from talipot.core.config import Settings


def test_password_reset_cli_validates_production_before_opening_database(
    monkeypatch, capsys
) -> None:
    monkeypatch.setenv("TALIPOT_RECOVERY_OPERATOR_ID", "ops-test")
    monkeypatch.setenv("TALIPOT_RECOVERY_OPERATOR_AUTHORIZED", "1")
    monkeypatch.setattr(cli, "get_settings", lambda: Settings(app_env="production"))

    open_database = Mock(side_effect=AssertionError("database must not open"))
    monkeypatch.setattr(cli, "SessionLocal", open_database)

    result = cli.main(["password-reset", "--email", "user@example.com"])

    assert result == 1
    open_database.assert_not_called()
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err == "Password reset issuance failed.\n"
