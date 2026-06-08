import cv2
import requests
import numpy as np
import serial
from serial.tools import list_ports


SERVER_URL = "http://127.0.0.1:5000/predict"
CAMERA_FEED_URL = "http://10.220.28.250/capture"
SERIAL_PORT = "COM11"
SERIAL_BAUD = 115200
JPEG_QUALITY = 85
FRAME_COLOR = (0, 255, 0)
FRAME_THICKNESS = 3
LABEL_BG_COLOR = (0, 255, 0)
LABEL_TEXT_COLOR = (0, 0, 0)
CLASS_TO_ID = {"plastic": 0, "paper": 1, "organic": 2}


def resolve_serial_port(preferred_port):
    available = [p.device for p in list_ports.comports()]
    if preferred_port in available:
        return preferred_port

    if not available:
        raise SystemExit(
            "No serial ports found. Connect ESP32 and close Arduino Serial Monitor."
        )

    print(f"Preferred port {preferred_port} not found. Using {available[0]} instead.")
    return available[0]


def draw_prediction_overlay(frame, prediction):
    if not prediction:
        return frame

    height, width = frame.shape[:2]

    cv2.rectangle(
        frame,
        (FRAME_THICKNESS, FRAME_THICKNESS),
        (width - FRAME_THICKNESS, height - FRAME_THICKNESS),
        FRAME_COLOR,
        FRAME_THICKNESS,
    )

    class_name = prediction.get("class", "Unknown")
    confidence = prediction.get("confidence")
    if isinstance(confidence, (int, float)):
        label = f"{class_name} ({confidence * 100:.1f}%)"
    else:
        label = class_name

    font = cv2.FONT_HERSHEY_SIMPLEX
    font_scale = 0.7
    text_thickness = 2
    (text_width, text_height), baseline = cv2.getTextSize(label, font, font_scale, text_thickness)

    x1, y1 = 10, 10
    x2 = x1 + text_width + 16
    y2 = y1 + text_height + baseline + 16

    cv2.rectangle(frame, (x1, y1), (x2, y2), LABEL_BG_COLOR, -1)
    cv2.putText(
        frame,
        label,
        (x1 + 8, y2 - baseline - 8),
        font,
        font_scale,
        LABEL_TEXT_COLOR,
        text_thickness,
        cv2.LINE_AA,
    )

    return frame


def main():
    selected_port = resolve_serial_port(SERIAL_PORT)
    try:
        ser = serial.Serial(selected_port, SERIAL_BAUD, timeout=0.1)
    except serial.SerialException as e:
        raise SystemExit(f"Could not open serial port {selected_port}: {e}")

    print("Press 'q' to quit.")
    last_prediction = None
    last_frame = None
    print(f"Serial connected on {selected_port} @ {SERIAL_BAUD}")
    print(f"Camera URL: {CAMERA_FEED_URL}")
    print("Waiting for CAPTURE...")

    try:
        while True:
            line = ser.readline().decode("utf-8", errors="ignore").strip().upper()
            if line == "CAPTURE":
                try:
                    cam_resp = requests.get(CAMERA_FEED_URL, timeout=5)
                    if not cam_resp.ok:
                        print(f"Camera HTTP {cam_resp.status_code}")
                        continue
                    img_np = np.frombuffer(cam_resp.content, dtype=np.uint8)
                    frame = cv2.imdecode(img_np, cv2.IMREAD_COLOR)
                except requests.RequestException as e:
                    print(f"Camera request error: {e}")
                    continue

                if frame is None:
                    print("Failed to decode camera frame.")
                    continue

                last_frame = frame.copy()
                encode_params = [int(cv2.IMWRITE_JPEG_QUALITY), JPEG_QUALITY]
                ok, jpg = cv2.imencode(".jpg", frame, encode_params)
                if not ok:
                    print("Failed to encode frame.")
                    continue

                try:
                    pred_resp = requests.post(
                        SERVER_URL,
                        data=jpg.tobytes(),
                        headers={"Content-Type": "image/jpeg"},
                        timeout=5,
                    )
                    if pred_resp.ok:
                        last_prediction = pred_resp.json()
                        pred_class = str(last_prediction.get("class", "")).strip().lower()
                        class_id = CLASS_TO_ID.get(pred_class, -1)
                        ser.write(f"{class_id}\n".encode("utf-8"))
                        print(f"{last_prediction} -> sent id {class_id}")
                    else:
                        last_prediction = None
                        ser.write(b"-1\n")
                        print(f"HTTP {pred_resp.status_code}: {pred_resp.text}")
                except requests.RequestException as e:
                    last_prediction = None
                    ser.write(b"-1\n")
                    print(f"Request error: {e}")

            if last_frame is not None:
                annotated_frame = draw_prediction_overlay(last_frame.copy(), last_prediction)
                cv2.imshow("Webcam Test", annotated_frame)

            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        ser.close()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
