from importlib.metadata import version

from fastapi.testclient import TestClient

from reliability.api import app


def test_openapi_identifies_the_installed_release() -> None:
    with TestClient(app.create_app()) as client:
        response = client.get("/openapi.json")

    assert response.status_code == 200
    schema = response.json()
    assert schema["info"]["title"] == "AI Reliability Platform"
    assert schema["info"]["version"] == version("ai-reliability-platform")
    assert isinstance(schema["paths"], dict)


def test_swagger_ui_points_to_the_api_schema() -> None:
    with TestClient(app.create_app()) as client:
        response = client.get("/docs")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "/openapi.json" in response.text


def test_application_instances_do_not_share_state() -> None:
    first = app.create_app()
    first.state.marker = "first instance"

    second = app.create_app()

    assert first is not second
    assert not hasattr(second.state, "marker")
