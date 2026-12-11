import pytest

from src.cli import main


@pytest.mark.parametrize("timeout", ["-1", "0"])
def test_invalid_timeout_is_an_argument_error(
    timeout: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["https://example.com/", "--timeout", timeout])

    assert exit_info.value.code == 2
    assert "timeout_seconds" in capsys.readouterr().err


def test_non_http_url_is_an_argument_error() -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["ftp://example.com/"])
    assert exit_info.value.code == 2
