from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.core.config import get_settings


SUPABASE_URL = "https://reviewintel-test.supabase.co"


class FakeSigningKey:
    def __init__(self, key: Any) -> None:
        self.key = key


class FakeJwksClient:
    def __init__(self, public_key: Any) -> None:
        self.public_key = public_key

    def get_signing_key_from_jwt(self, _token: str) -> FakeSigningKey:
        return FakeSigningKey(self.public_key)


@pytest.fixture
def signed_token_factory(monkeypatch: pytest.MonkeyPatch):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(
        "app.services.auth._jwks_client",
        lambda _url: FakeJwksClient(private_key.public_key()),
    )
    monkeypatch.setenv("SUPABASE_URL", SUPABASE_URL)
    monkeypatch.setenv("APP_ENV", "production")
    get_settings.cache_clear()

    def create_token(*, omit_claims: tuple[str, ...] = (), **claim_overrides: Any) -> str:
        now = datetime.now(UTC)
        claims = {
            "sub": "supabase-user-123",
            "email": "verified@example.com",
            "email_verified": True,
            "aud": "authenticated",
            "iss": f"{SUPABASE_URL}/auth/v1",
            "iat": now,
            "exp": now + timedelta(hours=1),
        }
        claims.update(claim_overrides)
        for claim in omit_claims:
            claims.pop(claim, None)
        return jwt.encode(claims, private_key, algorithm="RS256")

    return create_token


def test_verified_supabase_token_provisions_user_and_protects_routes(
    client: TestClient,
    signed_token_factory,
) -> None:
    token = signed_token_factory(user_metadata={"full_name": "Review Analyst"})

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["email"] == "verified@example.com"
    assert response.json()["display_name"] == "Review Analyst"

    created = client.post(
        "/api/v1/analyses",
        headers={"Authorization": f"Bearer {token}"},
        json={"company_name": "Owned Company"},
    )
    assert created.status_code == 201


def test_authenticated_workspaces_cannot_access_each_others_analyses(
    client: TestClient,
    signed_token_factory,
) -> None:
    first_token = signed_token_factory(
        sub="first-supabase-user",
        email="first@example.com",
    )
    created = client.post(
        "/api/v1/analyses",
        headers={"Authorization": f"Bearer {first_token}"},
        json={"company_name": "Private Company"},
    )
    assert created.status_code == 201

    second_token = signed_token_factory(
        sub="second-supabase-user",
        email="second@example.com",
    )
    private_analysis = client.get(
        f"/api/v1/analyses/{created.json()['id']}",
        headers={"Authorization": f"Bearer {second_token}"},
    )

    assert private_analysis.status_code == 404


@pytest.mark.parametrize(
    ("claim_overrides", "expected_status"),
    [
        ({"iss": "https://wrong.example/auth/v1"}, 401),
        ({"aud": "anonymous"}, 401),
        ({"is_anonymous": True}, 403),
        ({"email_verified": False}, 403),
        ({"exp": datetime.now(UTC) - timedelta(minutes=1)}, 401),
    ],
)
def test_rejects_untrusted_or_unverified_supabase_claims(
    client: TestClient,
    signed_token_factory,
    claim_overrides: dict[str, Any],
    expected_status: int,
) -> None:
    token = signed_token_factory(**claim_overrides)

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == expected_status


def test_accepts_valid_supabase_access_token_without_optional_email_verified_claim(
    client: TestClient,
    signed_token_factory,
) -> None:
    token = signed_token_factory(omit_claims=("email_verified",))

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
