import logging
import re

from app.core.config import get_settings


class HttpxRequestSecretFilter(logging.Filter):
    _secret_query_parameter = re.compile(
        r"(?i)([?&](?:api[_-]?key|key|access_token|token)=)[^&\s\"']+"
    )

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        if record.name == "httpx" and message.startswith("HTTP Request:"):
            record.msg = self._secret_query_parameter.sub(r"\1[REDACTED]", message)
            record.args = ()
        return True


def configure_logging() -> None:
    settings = get_settings()
    logging.getLogger("httpx").addFilter(HttpxRequestSecretFilter())
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
