import copy
import json
import math
import os
from datetime import datetime, timezone
from threading import Lock

import numpy as np
from flask import Flask, jsonify, request, send_from_directory

from utils.postprocess import enrich_prediction
from utils.preprocess import preprocess_image

try:
    import onnxruntime as ort
except ImportError:
    ort = None

BASE_DIR = os.path.dirname(__file__)
WEB_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "web"))
MODEL_PATH = os.path.join(BASE_DIR, "model", "model.onnx")
LABELS_PATH = os.path.join(BASE_DIR, "model", "labels.txt")
DATA_PATH = os.path.join(BASE_DIR, "dashboard_data.json")
USERS_PATH = os.path.join(BASE_DIR, "users_data.json")

DEMO_USERS = {
    "admin": {"password": "admin123", "name": "MCD Control Admin", "role": "Control Room"},
    "mcd_operator": {"password": "mcd2026", "name": "Field Operator", "role": "Truck Dispatch"},
}

DEFAULT_DATA = {
    "truck": {
        "id": "MCD-TRUCK-07",
        "driver": "Rajesh Kumar",
        "phone": "+91-98100-11223",
        "coordinates": {"lat": 28.6519, "lng": 77.2315},
        "last_updated": "2026-03-24T09:00:00+00:00",
    },
    "bins": [
        {
            "id": "BIN-101",
            "number": "NW-101",
            "area": "Rohini Sector 18",
            "location": "Pocket A Market",
            "coordinates": {"lat": 28.7402, "lng": 77.0910},
            "plastic_fill": 78.0,
            "biowaste_fill": 42.0,
            "last_prediction": "plastic",
            "last_confidence": 0.91,
            "last_updated": "2026-03-24T08:30:00+00:00",
        },
        {
            "id": "BIN-102",
            "number": "CT-204",
            "area": "Connaught Place",
            "location": "Outer Circle Gate 3",
            "coordinates": {"lat": 28.6315, "lng": 77.2167},
            "plastic_fill": 58.0,
            "biowaste_fill": 87.0,
            "last_prediction": "organic",
            "last_confidence": 0.88,
            "last_updated": "2026-03-24T08:42:00+00:00",
        },
        {
            "id": "BIN-103",
            "number": "SD-305",
            "area": "Saket",
            "location": "District Centre",
            "coordinates": {"lat": 28.5245, "lng": 77.2066},
            "plastic_fill": 66.0,
            "biowaste_fill": 36.0,
            "last_prediction": "paper",
            "last_confidence": 0.72,
            "last_updated": "2026-03-24T08:48:00+00:00",
        },
        {
            "id": "BIN-104",
            "number": "ET-112",
            "area": "Laxmi Nagar",
            "location": "V3S Mall Roadside",
            "coordinates": {"lat": 28.6306, "lng": 77.2773},
            "plastic_fill": 89.0,
            "biowaste_fill": 81.0,
            "last_prediction": "plastic",
            "last_confidence": 0.95,
            "last_updated": "2026-03-24T08:55:00+00:00",
        },
    ],
}

MAP_CONFIG = {
    "title": "Delhi Service Map",
    "bounds": {
        "north": 28.90,
        "south": 28.40,
        "west": 76.85,
        "east": 77.40,
    },
}

app = Flask(__name__, static_folder=WEB_DIR, static_url_path="")

with open(LABELS_PATH, "r", encoding="utf-8") as f:
    CLASS_NAMES = [line.strip() for line in f if line.strip()]

if ort is not None:
    session = ort.InferenceSession(MODEL_PATH, providers=["CPUExecutionProvider"])
    input_name = session.get_inputs()[0].name
else:
    session = None
    input_name = None
data_lock = Lock()


def softmax(x):
    x = x - np.max(x)
    exp_x = np.exp(x)
    return exp_x / np.sum(exp_x)


def ensure_data_store():
    if os.path.exists(DATA_PATH):
        return
    with open(DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(DEFAULT_DATA, f, indent=2)


def ensure_users_store():
    if os.path.exists(USERS_PATH):
        return
    with open(USERS_PATH, "w", encoding="utf-8") as f:
        json.dump(DEMO_USERS, f, indent=2)


def load_dashboard_data():
    ensure_data_store()
    with data_lock:
        with open(DATA_PATH, "r", encoding="utf-8") as f:
            return json.load(f)


def load_users():
    ensure_users_store()
    with data_lock:
        with open(USERS_PATH, "r", encoding="utf-8") as f:
            return json.load(f)


def save_users(users):
    with data_lock:
        with open(USERS_PATH, "w", encoding="utf-8") as f:
            json.dump(users, f, indent=2)


def save_dashboard_data(data):
    with data_lock:
        with open(DATA_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)


def iso_now():
    return datetime.now(timezone.utc).isoformat()


def total_fill(bin_data):
    return round(max(bin_data["plastic_fill"], bin_data["biowaste_fill"]), 1)


def get_meta_field(name):
    if request.is_json:
        val = request.json.get(name)
        if val:
            return val
    if name in request.form:
        return request.form.get(name)
    if name == "user_id":
        return request.headers.get("X-User-Id") or request.args.get("user_id")
    if name == "bin_id":
        return request.headers.get("X-Bin-Id") or request.args.get("bin_id")
    if name == "timestamp":
        return request.headers.get("X-Timestamp") or request.args.get("timestamp")
    return None


def normalize_prediction_class(predicted_class):
    normalized = predicted_class.strip().lower()
    if normalized == "biological":
        return "organic"
    return normalized


def update_bin_from_prediction(bin_id, predicted_class, confidence):
    data = load_dashboard_data()
    normalized_class = normalize_prediction_class(predicted_class)
    updated_bin = None

    for bin_data in data["bins"]:
        if bin_data["id"] != bin_id:
            continue

        increment = round(4 + (confidence * 8), 1)
        if normalized_class == "plastic":
            bin_data["plastic_fill"] = min(100.0, round(bin_data["plastic_fill"] + increment, 1))
        elif normalized_class == "organic":
            bin_data["biowaste_fill"] = min(100.0, round(bin_data["biowaste_fill"] + increment, 1))

        bin_data["last_prediction"] = normalized_class
        bin_data["last_confidence"] = round(float(confidence), 4)
        bin_data["last_updated"] = iso_now()
        updated_bin = bin_data
        break

    if updated_bin is not None:
        save_dashboard_data(data)

    return updated_bin


def find_bin(data, bin_id):
    for bin_data in data["bins"]:
        if bin_data["id"] == bin_id:
            return bin_data
    return None


def serialize_bin(bin_data):
    item = copy.deepcopy(bin_data)
    item["total_fill"] = total_fill(bin_data)
    item["status"] = "Critical" if item["total_fill"] >= 85 else "Needs Attention" if item["total_fill"] >= 70 else "Normal"
    return item


def build_dashboard_summary():
    data = load_dashboard_data()
    bins = [serialize_bin(bin_data) for bin_data in data["bins"]]
    critical_bins = [bin_data for bin_data in bins if bin_data["total_fill"] >= 85]
    average_fill = round(sum(bin_data["total_fill"] for bin_data in bins) / max(len(bins), 1), 1)

    return {
        "generated_at": iso_now(),
        "totals": {
            "bins_monitored": len(bins),
            "critical_bins": len(critical_bins),
            "average_fill": average_fill,
            "truck_id": data["truck"]["id"],
        },
        "truck": data["truck"],
        "bins": bins,
        "map": MAP_CONFIG,
    }


def build_alerts():
    bins = build_dashboard_summary()["bins"]
    alerts = []
    for bin_data in bins:
        if bin_data["total_fill"] < 85:
            continue
        alerts.append(
            {
                "bin_id": bin_data["id"],
                "bin_number": bin_data["number"],
                "area": bin_data["area"],
                "location": bin_data["location"],
                "fill_level": bin_data["total_fill"],
                "message": f"{bin_data['number']} in {bin_data['area']} is above 85% fill.",
                "severity": "critical",
                "updated_at": bin_data["last_updated"],
            }
        )
    return alerts


def haversine_km(lat1, lng1, lat2, lng2):
    radius_km = 6371.0
    lat1_rad = math.radians(lat1)
    lng1_rad = math.radians(lng1)
    lat2_rad = math.radians(lat2)
    lng2_rad = math.radians(lng2)

    dlat = lat2_rad - lat1_rad
    dlng = lng2_rad - lng1_rad
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlng / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return round(radius_km * c, 2)


def build_navigation_data():
    summary = build_dashboard_summary()
    truck = summary["truck"]
    truck_lat = float(request.args.get("truck_lat", truck["coordinates"]["lat"]))
    truck_lng = float(request.args.get("truck_lng", truck["coordinates"]["lng"]))

    candidates = [bin_data for bin_data in summary["bins"] if bin_data["total_fill"] >= 70]
    current_lat = truck_lat
    current_lng = truck_lng
    ordered_stops = []
    remaining = candidates[:]

    while remaining:
        next_bin = min(
            remaining,
            key=lambda item: haversine_km(
                current_lat,
                current_lng,
                item["coordinates"]["lat"],
                item["coordinates"]["lng"],
            ),
        )
        distance = haversine_km(
            current_lat,
            current_lng,
            next_bin["coordinates"]["lat"],
            next_bin["coordinates"]["lng"],
        )
        stop = copy.deepcopy(next_bin)
        stop["distance_km"] = distance
        ordered_stops.append(stop)
        current_lat = next_bin["coordinates"]["lat"]
        current_lng = next_bin["coordinates"]["lng"]
        remaining.remove(next_bin)

    route_points = [{"label": truck["id"], "lat": truck_lat, "lng": truck_lng, "type": "truck"}]
    route_points.extend(
        {
            "label": stop["number"],
            "lat": stop["coordinates"]["lat"],
            "lng": stop["coordinates"]["lng"],
            "type": "bin",
        }
        for stop in ordered_stops
    )

    return {
        "truck": {
            **truck,
            "coordinates": {"lat": truck_lat, "lng": truck_lng},
        },
        "stops": ordered_stops,
        "route_points": route_points,
        "map": MAP_CONFIG,
    }


@app.route("/", methods=["GET"])
def index():
    return send_from_directory(WEB_DIR, "index.html")


@app.route("/dashboard", methods=["GET"])
def dashboard_page():
    return send_from_directory(WEB_DIR, "dashboard.html")


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


@app.route("/api/login", methods=["POST"])
def login():
    payload = request.get_json(silent=True) or {}
    user_id = (payload.get("user_id") or "").strip()
    password = payload.get("password") or ""
    users = load_users()
    user = users.get(user_id)

    if not user or user["password"] != password:
        return jsonify({"success": False, "error": "Invalid user ID or password."}), 401

    return jsonify(
        {
            "success": True,
            "user": {
                "user_id": user_id,
                "name": user["name"],
                "role": user["role"],
            },
        }
    )


@app.route("/api/profile", methods=["GET"])
def profile():
    user_id = (request.args.get("user_id") or "").strip()
    users = load_users()
    user = users.get(user_id)
    if not user:
        return jsonify({"error": "User not found."}), 404

    return jsonify(
        {
            "user": {
                "user_id": user_id,
                "name": user["name"],
                "role": user["role"],
            }
        }
    )


@app.route("/api/change-password", methods=["POST"])
def change_password():
    payload = request.get_json(silent=True) or {}
    user_id = (payload.get("user_id") or "").strip()
    current_password = payload.get("current_password") or ""
    new_password = payload.get("new_password") or ""

    if len(new_password) < 6:
        return jsonify({"error": "New password must be at least 6 characters long."}), 400

    users = load_users()
    user = users.get(user_id)
    if not user:
        return jsonify({"error": "User not found."}), 404
    if user["password"] != current_password:
        return jsonify({"error": "Current password is incorrect."}), 401

    user["password"] = new_password
    save_users(users)
    return jsonify({"success": True, "message": "Password updated successfully."})


@app.route("/api/dashboard", methods=["GET"])
def dashboard_data():
    return jsonify(build_dashboard_summary())


@app.route("/api/bins", methods=["GET"])
def bins_data():
    summary = build_dashboard_summary()
    return jsonify({"bins": summary["bins"], "generated_at": summary["generated_at"]})


@app.route("/api/bins", methods=["POST"])
def create_bin():
    payload = request.get_json(silent=True) or {}

    required_fields = ["id", "number", "area", "location", "lat", "lng"]
    missing_fields = [field for field in required_fields if payload.get(field) in (None, "")]
    if missing_fields:
        return jsonify({"error": f"Missing required fields: {', '.join(missing_fields)}"}), 400

    data = load_dashboard_data()
    bin_id = str(payload["id"]).strip().upper()
    if find_bin(data, bin_id):
        return jsonify({"error": f"Bin ID {bin_id} already exists."}), 409

    try:
        lat = float(payload["lat"])
        lng = float(payload["lng"])
        plastic_fill = float(payload.get("plastic_fill", 0) or 0)
        biowaste_fill = float(payload.get("biowaste_fill", 0) or 0)
    except (TypeError, ValueError):
        return jsonify({"error": "Latitude, longitude, and fill levels must be valid numbers."}), 400

    new_bin = {
        "id": bin_id,
        "number": str(payload["number"]).strip().upper(),
        "area": str(payload["area"]).strip(),
        "location": str(payload["location"]).strip(),
        "coordinates": {"lat": lat, "lng": lng},
        "plastic_fill": max(0.0, min(100.0, round(plastic_fill, 1))),
        "biowaste_fill": max(0.0, min(100.0, round(biowaste_fill, 1))),
        "last_prediction": str(payload.get("last_prediction", "linked")).strip().lower(),
        "last_confidence": 0.0,
        "hardware_id": str(payload.get("hardware_id", bin_id)).strip(),
        "sensor_type": str(payload.get("sensor_type", "ESP32-CAM")).strip(),
        "notes": str(payload.get("notes", "")).strip(),
        "last_updated": iso_now(),
    }

    data["bins"].append(new_bin)
    save_dashboard_data(data)

    return jsonify({"success": True, "bin": serialize_bin(new_bin)}), 201


@app.route("/api/fill-levels", methods=["GET"])
def fill_levels():
    summary = build_dashboard_summary()
    rows = [
        {
            "bin_id": bin_data["id"],
            "bin_number": bin_data["number"],
            "area": bin_data["area"],
            "location": bin_data["location"],
            "plastic_fill": bin_data["plastic_fill"],
            "biowaste_fill": bin_data["biowaste_fill"],
            "total_fill": bin_data["total_fill"],
            "status": bin_data["status"],
            "last_updated": bin_data["last_updated"],
        }
        for bin_data in summary["bins"]
    ]
    return jsonify({"fill_levels": rows, "map": summary["map"], "generated_at": summary["generated_at"]})


@app.route("/api/alerts", methods=["GET"])
def alerts():
    return jsonify({"alerts": build_alerts(), "generated_at": iso_now()})


@app.route("/api/navigation", methods=["GET"])
def navigation():
    return jsonify(build_navigation_data())


@app.route("/predict", methods=["POST"])
def predict():
    if session is None:
        return jsonify({"error": "Model inference is unavailable. Install server dependencies first."}), 503

    image_bytes = None

    if "image" in request.files:
        file = request.files["image"]
        if file.filename == "":
            return jsonify({"error": "Empty filename."}), 400
        image_bytes = file.read()
    elif request.data:
        image_bytes = request.data

    if not image_bytes:
        return jsonify({"error": "No image data found. Send multipart field 'image' or raw image bytes."}), 400

    try:
        image_tensor = preprocess_image(image_bytes)
    except Exception:
        return jsonify({"error": "Invalid image data."}), 400

    outputs = session.run(None, {input_name: image_tensor})
    logits = outputs[0][0]
    probs = softmax(logits)
    class_idx = int(np.argmax(probs))
    confidence = float(probs[class_idx])
    predicted_class = CLASS_NAMES[class_idx]

    result = enrich_prediction(predicted_class, confidence)

    user_id = get_meta_field("user_id")
    bin_id = get_meta_field("bin_id")
    timestamp = get_meta_field("timestamp") or iso_now()

    if user_id:
        result["user_id"] = user_id
    if bin_id:
        result["bin_id"] = bin_id
        updated_bin = update_bin_from_prediction(bin_id, predicted_class, confidence)
        if updated_bin:
            result["bin_status"] = serialize_bin(updated_bin)
    result["timestamp"] = timestamp

    return jsonify(result)


@app.route("/<path:path>", methods=["GET"])
def static_files(path):
    file_path = os.path.join(WEB_DIR, path)
    if os.path.isfile(file_path):
        return send_from_directory(WEB_DIR, path)
    return send_from_directory(WEB_DIR, "index.html")


if __name__ == "__main__":
    ensure_data_store()
    ensure_users_store()
    app.run(host="0.0.0.0", port=5000, debug=False)
