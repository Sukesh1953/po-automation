from fastapi.testclient import TestClient
from backend.app.main import app


def test_frontend_index_html_is_served():
    client = TestClient(app)
    response = client.get("/")
    assert response.status_code == 200
    assert "Purchase Order Processing MVP" in response.text
    assert "app.js" in response.text
    assert "styles.css" in response.text
    assert "notification-banner" in response.text


def test_frontend_static_assets_are_served():
    client = TestClient(app)
    css_resp = client.get("/styles.css")
    assert css_resp.status_code == 200
    assert "var(--primary)" in css_resp.text
    assert "@media (max-width: 768px)" in css_resp.text

    js_resp = client.get("/app.js")
    assert js_resp.status_code == 200
    assert "loadPOForReview" in js_resp.text
    assert "handleHashChange" in js_resp.text
    assert "showNotification" in js_resp.text

