import logging

from app.core.logging import HttpxRequestSecretFilter


def test_httpx_request_log_redacts_secret_query_parameters() -> None:
    record = logging.LogRecord(
        name="httpx",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=(
            "HTTP Request: GET https://example.test/reviews"
            "?key=youtube-secret&apikey=trustpilot-secret "
            '"HTTP/1.1 200 OK"'
        ),
        args=(),
        exc_info=None,
    )

    assert HttpxRequestSecretFilter().filter(record)
    assert "youtube-secret" not in record.getMessage()
    assert "trustpilot-secret" not in record.getMessage()
    assert record.getMessage().count("[REDACTED]") == 2
