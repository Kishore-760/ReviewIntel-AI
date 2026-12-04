from dataclasses import dataclass

from pydantic import SecretStr

from app.core.config import get_settings


@dataclass(frozen=True)
class ConnectorStatus:
    platform: str
    status: str
    message: str


@dataclass(frozen=True)
class ConnectorDefinition:
    platform: str
    required_environment: tuple[str, ...] = ()
    upload_only: bool = False

    def status(self) -> ConnectorStatus:
        if self.upload_only:
            return ConnectorStatus(
                platform=self.platform,
                status="ready_for_upload",
                message="User-provided CSV import is available for this source.",
            )

        settings = get_settings()
        missing = []
        for key in self.required_environment:
            value = getattr(settings, key.lower())
            if isinstance(value, SecretStr):
                value = value.get_secret_value()
            if not value:
                missing.append(key)
        if missing:
            return ConnectorStatus(
                platform=self.platform,
                status="not_configured",
                message=f"Server-side provider configuration is missing: {', '.join(missing)}.",
            )

        return ConnectorStatus(
            platform=self.platform,
            status="ready",
            message="Connector is configured. Start collection from the saved analysis.",
        )


class GooglePlayConnector(ConnectorDefinition):
    def __init__(self) -> None:
        super().__init__(
            platform="google_play",
            required_environment=("GOOGLE_PLAY_SERVICE_ACCOUNT_JSON",),
        )


class AppleAppStoreConnector(ConnectorDefinition):
    def __init__(self) -> None:
        super().__init__(
            platform="apple_app_store",
            required_environment=("APPLE_ISSUER_ID", "APPLE_KEY_ID", "APPLE_PRIVATE_KEY"),
        )


class RedditConnector(ConnectorDefinition):
    def __init__(self) -> None:
        super().__init__(
            platform="reddit",
            required_environment=(
                "REDDIT_CLIENT_ID",
                "REDDIT_CLIENT_SECRET",
                "REDDIT_REFRESH_TOKEN",
            ),
        )


class YouTubeConnector(ConnectorDefinition):
    def __init__(self) -> None:
        super().__init__(platform="youtube", required_environment=("YOUTUBE_API_KEY",))


class TrustpilotConnector(ConnectorDefinition):
    def __init__(self) -> None:
        super().__init__(platform="trustpilot", required_environment=("TRUSTPILOT_API_KEY",))


class CsvUploadConnector(ConnectorDefinition):
    def __init__(self) -> None:
        super().__init__(platform="csv_upload", upload_only=True)


class AuthorizedWebsiteConnector(ConnectorDefinition):
    def __init__(self) -> None:
        super().__init__(
            platform="authorized_website",
            required_environment=("REVIEW_PROVIDER_BASE_URL", "REVIEW_PROVIDER_API_KEY"),
        )


class ConnectorRegistry:
    def __init__(self) -> None:
        connectors = (
            GooglePlayConnector(),
            AppleAppStoreConnector(),
            RedditConnector(),
            YouTubeConnector(),
            TrustpilotConnector(),
            CsvUploadConnector(),
            AuthorizedWebsiteConnector(),
        )
        self._connectors = {connector.platform: connector for connector in connectors}

    def get_status(self, platform: str) -> ConnectorStatus:
        connector = self._connectors.get(platform)
        if connector is None:
            return ConnectorStatus(
                platform=platform,
                status="unsupported",
                message="No authorized connector is registered for this source.",
            )
        return connector.status()

    def get_requested_status(self, source_names: list[str]) -> ConnectorStatus:
        platform_by_source = {
            "google-play": "google_play",
            "app-store": "apple_app_store",
            "reddit": "reddit",
            "youtube": "youtube",
            "trustpilot": "trustpilot",
            "csv": "csv_upload",
            "authorized-website": "authorized_website",
        }
        platform = platform_by_source.get(source_names[0], source_names[0])
        return self.get_status(platform)
