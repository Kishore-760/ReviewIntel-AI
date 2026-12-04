from app.core.config import normalize_database_url


def test_normalizes_render_postgres_url_for_installed_driver() -> None:
    assert normalize_database_url("postgres://user:pass@host/db") == (
        "postgresql+psycopg://user:pass@host/db"
    )


def test_normalizes_standard_postgresql_url_for_installed_driver() -> None:
    assert normalize_database_url("postgresql://user:pass@host/db") == (
        "postgresql+psycopg://user:pass@host/db"
    )


def test_preserves_sqlite_url() -> None:
    assert normalize_database_url("sqlite:///./reviewintel.db") == (
        "sqlite:///./reviewintel.db"
    )
