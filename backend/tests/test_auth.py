import app as app_module


def test_analysis_routes_require_authentication():
    client = app_module.app.test_client()

    assert client.get("/api/session").status_code == 401
    assert client.post("/api/analyze", json={"target": "example.com"}).status_code == 401
    assert client.get("/api/analyze/stream?target=example.com").status_code == 401


def test_login_requires_configured_credentials(monkeypatch):
    monkeypatch.delenv("APP_USERNAME", raising=False)
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    monkeypatch.setitem(app_module.app.config, "SECRET_KEY", None)

    response = app_module.app.test_client().post(
        "/api/login", json={"username": "admin", "password": "anything"}
    )

    assert response.status_code == 503


def test_configured_login_authenticates_and_logout_clears_session(monkeypatch):
    monkeypatch.setenv("APP_USERNAME", "test-user")
    monkeypatch.setenv("APP_PASSWORD", "test-password")
    monkeypatch.setitem(app_module.app.config, "SECRET_KEY", "test-only-secret")
    client = app_module.app.test_client()

    invalid = client.post("/api/login", json={"username": "test-user", "password": "wrong"})
    assert invalid.status_code == 401
    assert client.post("/api/analyze", json={"target": "example.com"}).status_code == 401

    valid = client.post("/api/login", json={"username": "test-user", "password": "test-password"})
    assert valid.status_code == 200
    assert valid.get_json() == {"username": "test-user"}
    assert client.get("/api/session").get_json() == {"username": "test-user"}

    assert client.post("/api/logout").status_code == 200
    assert client.get("/api/session").status_code == 401
    assert client.post("/api/analyze", json={"target": "example.com"}).status_code == 401