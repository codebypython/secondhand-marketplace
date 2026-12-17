import importlib.util
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


SERVICE_PATH = Path(__file__).resolve().parents[1] / "main.py"


def _load_service():
    """Load the AI service independently of the backend's main module."""
    spec = importlib.util.spec_from_file_location("ai_service_main", SERVICE_PATH)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def service(monkeypatch, tmp_path):
    module = _load_service()
    monkeypatch.setattr(module, "MODEL_PATH", str(tmp_path / "missing-model.pt"))
    monkeypatch.setattr(module, "model", None)
    return module


@pytest.fixture
def client(service):
    with TestClient(service.app) as test_client:
        yield test_client


def _classify(client, filename, content_type="image/jpeg"):
    return client.post(
        "/classify",
        files={"file": (filename, b"mock-image-content", content_type)},
    )


def test_health_in_mock_mode(client, service):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "model_loaded": False,
        "model_path": service.MODEL_PATH,
        "confidence_threshold": service.CONFIDENCE_THRESHOLD,
    }
    assert service.model == "mock"


def test_service_works_without_heavy_ml_dependencies(monkeypatch, tmp_path):
    # Block optional imports before loading main.py, even if locally installed.
    for dependency in ("numpy", "ultralytics", "cv2"):
        monkeypatch.setitem(sys.modules, dependency, None)

    model_path = tmp_path / "model.pt"
    model_path.touch()
    monkeypatch.setenv("YOLO_MODEL_PATH", str(model_path))

    service = _load_service()
    with TestClient(service.app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["status"] == "healthy"
        assert health.json()["model_loaded"] is False
        assert service.model == "mock"

        response = _classify(client, "laptop.jpg")
        assert response.status_code == 200
        assert response.json()["primary_class"] == "electronics"
        assert response.json()["mock"] is True


@pytest.mark.parametrize(
    ("filename", "primary_class", "category_name", "category_slug", "confidence"),
    [
        ("iPhone_15.JPG", "electronics", "Điện tử", "dien-tu", 0.94),
        ("laptop.png", "electronics", "Điện tử", "dien-tu", 0.94),
        ("macbook.jpg", "electronics", "Điện tử", "dien-tu", 0.94),
        ("summer_dress.jpg", "fashion", "Thời trang", "thoi-trang", 0.88),
        ("JEANS.png", "fashion", "Thời trang", "thoi-trang", 0.88),
        ("textbook.jpg", "books", "Sách & Học liệu", "sach-hoc-lieu", 0.91),
        ("novel.jpg", "books", "Sách & Học liệu", "sach-hoc-lieu", 0.91),
        ("blender.jpg", "home_appliances", "Đồ gia dụng", "do-gia-dung", 0.85),
        ("bicycle.jpg", "vehicles", "Xe cộ & Phụ kiện", "xe-co-phu-kien", 0.93),
        ("stroller.jpg", "baby", "Đồ trẻ em", "do-tre-em", 0.87),
        ("yoga.jpg", "sports", "Thể thao", "the-thao", 0.86),
        ("camera.jpg", "photography", "Nhiếp ảnh", "nhiep-anh", 0.92),
        ("ps5.jpg", "gaming", "Gaming", "gaming", 0.90),
        ("sofa.jpg", "furniture", "Nội thất", "noi-that", 0.89),
    ],
)
def test_classify_marketplace_categories(
    client, filename, primary_class, category_name, category_slug, confidence,
):
    response = _classify(client, filename)

    assert response.status_code == 200
    assert response.json() == {
        "primary_class": primary_class,
        "category_name": category_name,
        "category_slug": category_slug,
        "confidence": confidence,
        "is_prohibited": False,
        "prohibited_reason": "",
        "mock": True,
        "filename": filename,
    }


@pytest.mark.parametrize(
    ("filename", "primary_class", "confidence", "reason"),
    [
        (
            "knife.jpg",
            "weapon",
            0.95,
            "Vũ khí/Dao kéo nguy hiểm (Phát hiện bởi AI)",
        ),
        (
            "WEAPON.png",
            "weapon",
            0.95,
            "Vũ khí/Dao kéo nguy hiểm (Phát hiện bởi AI)",
        ),
        (
            "wine.jpg",
            "alcohol",
            0.89,
            "Đồ uống có cồn/Rượu bia (Phát hiện bởi AI)",
        ),
        (
            "BEER.jpg",
            "alcohol",
            0.89,
            "Đồ uống có cồn/Rượu bia (Phát hiện bởi AI)",
        ),
        (
            "drugs.jpg",
            "drugs",
            0.92,
            "Chất cấm/Chất gây nghiện (Phát hiện bởi AI)",
        ),
    ],
)
def test_classify_prohibited_items(client, filename, primary_class, confidence, reason):
    response = _classify(client, filename)

    assert response.status_code == 200
    assert response.json() == {
        "primary_class": primary_class,
        "category_name": "Sản phẩm cấm",
        "category_slug": "prohibited",
        "confidence": confidence,
        "is_prohibited": True,
        "prohibited_reason": reason,
        "mock": True,
        "filename": filename,
    }


@pytest.mark.parametrize(
    ("filename", "expected_class"),
    [
        ("laptop_knife.jpg", "weapon"),
        ("book_wine.jpg", "alcohol"),
        ("shirt_drugs.jpg", "drugs"),
        ("wine_knife.jpg", "weapon"),
    ],
)
def test_prohibited_rules_take_priority(client, filename, expected_class):
    response = _classify(client, filename)

    assert response.status_code == 200
    data = response.json()
    assert data["primary_class"] == expected_class
    assert data["category_slug"] == "prohibited"
    assert data["is_prohibited"] is True
    assert data["prohibited_reason"]


def test_classify_unknown_filename_fallback(client):
    filename = "unknown_item_12345.jpg"
    response = _classify(client, filename)

    assert response.status_code == 200
    assert response.json() == {
        "primary_class": "other",
        "category_name": "Điện tử",
        "category_slug": "dien-tu",
        "confidence": 0.60,
        "is_prohibited": False,
        "prohibited_reason": "",
        "mock": True,
        "filename": filename,
    }


def test_classify_mock_exact_response_contract(service):
    result = service.classify_mock("phone.jpg")

    assert set(result) == {
        "primary_class",
        "category_name",
        "category_slug",
        "confidence",
        "is_prohibited",
        "prohibited_reason",
        "mock",
    }
    assert isinstance(result["confidence"], float)
    assert isinstance(result["is_prohibited"], bool)
    assert isinstance(result["mock"], bool)


def test_classify_rejects_non_image(client):
    response = _classify(client, "document.txt", "text/plain")

    assert response.status_code == 400
    assert response.json() == {"detail": "File must be an image"}


def test_classify_requires_file(client):
    response = client.post("/classify")

    assert response.status_code == 422


def test_mock_results_are_independent(service):
    first = service.classify_mock("phone.jpg")
    first["category_name"] = "modified"
    first["is_prohibited"] = True

    second = service.classify_mock("phone.jpg")

    assert second["category_name"] == "Điện tử"
    assert second["is_prohibited"] is False
