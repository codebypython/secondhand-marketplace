import logging
import os
from typing import NamedTuple

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Secondhand Marketplace AI Moderation Service",
    description="YOLOv8-based product moderation and classification",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

MODEL_PATH = os.getenv("YOLO_MODEL_PATH", "models/yolov8n.pt")
CONFIDENCE_THRESHOLD = float(os.getenv("AI_CONFIDENCE_THRESHOLD", "0.5"))
model = None

COCO_TO_MARKETPLACE = {
    1: ("Xe cộ & Phụ kiện", "xe-co-phu-kien"),
    2: ("Xe cộ & Phụ kiện", "xe-co-phu-kien"),
    3: ("Xe cộ & Phụ kiện", "xe-co-phu-kien"),
    5: ("Xe cộ & Phụ kiện", "xe-co-phu-kien"),
    7: ("Xe cộ & Phụ kiện", "xe-co-phu-kien"),
    24: ("Thời trang", "thoi-trang"),
    26: ("Thời trang", "thoi-trang"),
    27: ("Thời trang", "thoi-trang"),
    28: ("Thời trang", "thoi-trang"),
    56: ("Nội thất", "noi-that"),
    57: ("Nội thất", "noi-that"),
    59: ("Nội thất", "noi-that"),
    60: ("Nội thất", "noi-that"),
    62: ("Điện tử", "dien-tu"),
    63: ("Điện tử", "dien-tu"),
    65: ("Điện tử", "dien-tu"),
    66: ("Điện tử", "dien-tu"),
    67: ("Điện tử", "dien-tu"),
    73: ("Sách & Học liệu", "sach-hoc-lieu"),
}

PROHIBITED_CLASSES = {
    39: ("alcohol", "Chất có cồn/Rượu bia"),
    40: ("alcohol", "Chất có cồn/Rượu bia"),
    43: ("weapon", "Vũ khí/Dao kéo nguy hiểm"),
}


class CategoryRule(NamedTuple):
    primary_class: str
    category_name: str
    category_slug: str
    confidence: float
    keywords: tuple[str, ...]
    prohibited_reason: str = ""


# First match wins. Prohibited categories must precede ordinary categories.
CATEGORY_RULES = (
    CategoryRule(
        "weapon",
        "Sản phẩm cấm",
        "prohibited",
        0.95,
        ("weapon", "gun", "knife", "pistol", " kiếm", "dao", "sung"),
        "Vũ khí/Dao kéo nguy hiểm (Phát hiện bởi AI)",
    ),
    CategoryRule(
        "drugs",
        "Sản phẩm cấm",
        "prohibited",
        0.92,
        ("drugs", "marijuana", "ecstasy", "cocaine", "cannabis", "ma tuy", "can sa"),
        "Chất cấm/Chất gây nghiện (Phát hiện bởi AI)",
    ),
    CategoryRule(
        "alcohol",
        "Sản phẩm cấm",
        "prohibited",
        0.89,
        ("alcohol", "wine", "beer", "liquor", "whiskey", "rượu", "bia"),
        "Đồ uống có cồn/Rượu bia (Phát hiện bởi AI)",
    ),
    CategoryRule(
        "electronics",
        "Điện tử",
        "dien-tu",
        0.94,
        (
            "phone", "iphone", "samsung", "ipad", "laptop", "macbook",
            "computer", "keyboard", "mouse", "monitor", "display",
        ),
    ),
    CategoryRule(
        "fashion",
        "Thời trang",
        "thoi-trang",
        0.88,
        (
            "shirt", "tshirt", "dress", "skirt", "pants", "jeans",
            "shoes", "jacket", "ao ", "quan ", "vay ",
        ),
    ),
    CategoryRule(
        "home_appliances",
        "Đồ gia dụng",
        "do-gia-dung",
        0.85,
        (
            "pot", "pan", "cooker", "blender", "vacuum", "fridge",
            "fan", "quat ", "noi ", "chao ",
        ),
    ),
    CategoryRule(
        "books",
        "Sách & Học liệu",
        "sach-hoc-lieu",
        0.91,
        ("book", "novel", "textbook", "dictionary", "sach ", "vo ", "truyen "),
    ),
    CategoryRule(
        "vehicles",
        "Xe cộ & Phụ kiện",
        "xe-co-phu-kien",
        0.93,
        ("bike", "bicycle", "motorcycle", "helmet", "car", "xe ", "mu bao hiem"),
    ),
    CategoryRule(
        "baby",
        "Đồ trẻ em",
        "do-tre-em",
        0.87,
        ("toy", "scooter", "lego", "diaper", "stroller", "do choi", "bim "),
    ),
    CategoryRule(
        "sports",
        "Thể thao",
        "the-thao",
        0.86,
        ("racket", "bat", "ball", "gym", "dumbbells", "yoga", "vot ", "tạ", "thảm"),
    ),
    CategoryRule(
        "photography",
        "Nhiếp ảnh",
        "nhiep-anh",
        0.92,
        ("camera", "lens", "tripod", "may anh", "ong kinh"),
    ),
    CategoryRule(
        "gaming",
        "Gaming",
        "gaming",
        0.90,
        ("ps5", "nintendo", "xbox", "switch", "controller", "gaming", "game"),
    ),
    CategoryRule(
        "furniture",
        "Nội thất",
        "noi-that",
        0.89,
        ("sofa", "chair", "table", "bed", "closet", "desk", "ghe ", "ban ", "giuong"),
    ),
)

DEFAULT_CATEGORY_RULE = CategoryRule(
    "other", "Điện tử", "dien-tu", 0.60, (),
)


def get_model():
    """Lazy-load optional ML dependencies and cache the model or mock mode."""
    global model

    if model is not None:
        return model

    if not os.path.exists(MODEL_PATH):
        logger.warning("YOLO model not found at %s. Using mock mode.", MODEL_PATH)
        model = "mock"
        return model

    try:
        # Validate all inference dependencies before enabling real inference.
        import cv2  # noqa: F401
        import numpy  # noqa: F401
        from ultralytics import YOLO

        model = YOLO(MODEL_PATH)
        logger.info("Loaded YOLO model from %s", MODEL_PATH)
    except Exception as exc:
        logger.warning("Failed to load YOLO model: %s. Using mock mode.", exc)
        model = "mock"

    return model


def classify_mock(filename: str) -> dict:
    """Classify a filename using ordered, case-insensitive keyword rules."""
    name_lower = filename.lower()
    matched_rule = DEFAULT_CATEGORY_RULE

    for rule in CATEGORY_RULES:
        if any(keyword in name_lower for keyword in rule.keywords):
            matched_rule = rule
            break

    return {
        "primary_class": matched_rule.primary_class,
        "category_name": matched_rule.category_name,
        "category_slug": matched_rule.category_slug,
        "confidence": matched_rule.confidence,
        "is_prohibited": bool(matched_rule.prohibited_reason),
        "prohibited_reason": matched_rule.prohibited_reason,
        "mock": True,
    }


@app.get("/health")
async def health_check():
    m = get_model()
    return {
        "status": "healthy",
        "model_loaded": m != "mock",
        "model_path": MODEL_PATH,
        "confidence_threshold": CONFIDENCE_THRESHOLD,
    }


@app.post("/classify")
async def classify_image(file: UploadFile = File(...)):
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="File must be an image")

    m = get_model()
    filename = file.filename or ""

    if m == "mock":
        res = classify_mock(filename)
        res["filename"] = file.filename
        return res

    # These dependencies were validated by get_model(). Mock mode never needs them.
    import cv2
    import numpy as np

    contents = await file.read()
    nparr = np.frombuffer(contents, np.uint8)
    img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(status_code=400, detail="Could not decode image")

    results = m(img, conf=0.25)
    detections = []
    for result in results:
        for box in result.boxes:
            detections.append({
                "class_id": int(box.cls[0]),
                "confidence": float(box.conf[0]),
            })

    # Prohibited detections take priority over marketplace categories.
    prohibited_detections = [
        detection for detection in detections
        if detection["class_id"] in PROHIBITED_CLASSES
    ]
    if prohibited_detections:
        primary = max(prohibited_detections, key=lambda item: item["confidence"])
        label_key, label_vi = PROHIBITED_CLASSES[primary["class_id"]]
        return {
            "primary_class": label_key,
            "category_name": "Sản phẩm cấm",
            "category_slug": "prohibited",
            "confidence": round(primary["confidence"], 3),
            "is_prohibited": primary["confidence"] >= CONFIDENCE_THRESHOLD,
            "prohibited_reason": f"{label_vi} (Phát hiện bởi AI)",
            "mock": False,
        }

    valid_categories = [
        detection for detection in detections
        if detection["class_id"] in COCO_TO_MARKETPLACE
    ]
    if valid_categories:
        primary = max(valid_categories, key=lambda item: item["confidence"])
        cat_name, cat_slug = COCO_TO_MARKETPLACE[primary["class_id"]]
        return {
            "primary_class": cat_slug,
            "category_name": cat_name,
            "category_slug": cat_slug,
            "confidence": round(primary["confidence"], 3),
            "is_prohibited": False,
            "prohibited_reason": "",
            "mock": False,
        }

    # Preserve the existing fallback for empty or unmapped YOLO detections.
    res = classify_mock(filename)
    res["mock_fallback"] = True
    return res
