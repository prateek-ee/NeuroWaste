# NeuroWaste

NeuroWaste is an IoT and machine-learning based smart waste monitoring system. It combines ESP32 hardware, an ESP32-CAM camera module, a Flask backend, an ONNX image classifier, and a browser dashboard to classify waste, update bin fill levels, raise alerts, and suggest collection routes.

The project is designed around a smart-bin workflow:

1. An ultrasonic sensor detects that waste has been dropped near the bin.
2. The controller ESP32 triggers the ESP32-CAM over serial.
3. A Python bridge fetches the latest camera frame from the ESP32-CAM `/capture` endpoint.
4. The Flask server runs ONNX Runtime inference on the image.
5. The predicted class is returned to the bridge and sent back to the ESP32 controller.
6. A servo motor moves according to the predicted waste type.
7. The dashboard updates fill-level, bin, alert, and route information.

## Features

- Waste image classification using a MobileNetV2 model exported to ONNX.
- Flask API for prediction, login, dashboard data, bin creation, fill levels, alerts, and route planning.
- Web dashboard for Delhi smart waste monitoring.
- Demo login system with admin and operator accounts.
- Bin detail view with hardware-linked bin registration.
- Plastic and biowaste fill tracking.
- Automatic critical alerts for bins above 85% fill.
- Nearest-stop route suggestion for high-fill bins.
- ESP32 ultrasonic sensor and servo controller firmware.
- ESP32-CAM camera web server with `/capture` support.
- Python serial/camera bridge for local hardware testing.
- Training scripts for retraining and exporting the model.

## Repository Structure

```text
NeuroWaste/
  CameraWebServer/
    CameraWebServer.ino      ESP32-CAM firmware
    app_httpd.cpp            Camera HTTP server routes
    board_config.h           Selected camera board
    camera_pins.h            Camera pin mappings
    camera_index.h           Camera web UI asset
    partitions.csv           ESP32 partition layout

  ESP32/
    ESP32.ino                Ultrasonic sensor and servo controller

  smart-waste-system/
    server/
      app.py                 Flask backend and API routes
      requirements.txt       Python runtime dependencies
      dashboard_data.json    Local dashboard sample/runtime data
      users_data.json        Local demo user data
      model/
        model.onnx           ONNX model graph
        model.onnx.data      ONNX external model weights
        labels.txt           Class labels
      utils/
        preprocess.py        Image decoding, resizing, normalization
        postprocess.py       Prediction enrichment

    web/
      index.html             Login page
      dashboard.html         Dashboard page
      app.js                 Frontend API calls and rendering
      styles.css             Dashboard styling

    training/
      train.py               PyTorch training and ONNX export
      augment.py             Image augmentation helper
      dataset/               Local training images, ignored by Git

    webcam_test.py           Serial and ESP32-CAM bridge utility
    README.md                Earlier module-level notes
```

## System Architecture

```text
Waste item
   |
   v
Ultrasonic sensor + ESP32 controller
   |
   | Serial: CAPTURE
   v
ESP32-CAM camera web server
   |
   | HTTP GET /capture
   v
Python bridge: smart-waste-system/webcam_test.py
   |
   | HTTP POST /predict
   v
Flask + ONNX Runtime classifier
   |
   | JSON prediction
   v
Python bridge sends class ID over serial
   |
   v
ESP32 servo moves waste gate
```

The dashboard uses the same Flask server. The frontend calls `/api/dashboard`, `/api/bins`, `/api/fill-levels`, `/api/navigation`, and `/api/alerts` to display the current smart-bin state.

## Waste Classes

The active model labels are:

- `plastic`
- `paper`
- `organic`

During training, the script maps `biological` images to the `organic` label. The post-processing helper marks `plastic`, `paper`, `metal`, and `glass` as recyclable classes, although the current exported model labels only contain `plastic`, `paper`, and `organic`.

## Backend API

The Flask server is implemented in `smart-waste-system/server/app.py`.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/` | Serves the login page |
| `GET` | `/dashboard` | Serves the dashboard page |
| `GET` | `/health` | Health check |
| `POST` | `/api/login` | Login with demo user credentials |
| `GET` | `/api/profile` | Fetch profile by `user_id` |
| `POST` | `/api/change-password` | Change a demo user password |
| `GET` | `/api/dashboard` | Summary cards, truck data, bins, and map config |
| `GET` | `/api/bins` | List monitored bins |
| `POST` | `/api/bins` | Add a hardware-linked bin |
| `GET` | `/api/fill-levels` | Fill-level table data |
| `GET` | `/api/alerts` | Critical bin alerts |
| `GET` | `/api/navigation` | Suggested high-fill bin collection route |
| `POST` | `/predict` | Run model inference on an uploaded image |

### Prediction Request

`/predict` accepts either:

- multipart form data with an `image` field
- raw JPEG/PNG bytes in the request body

Optional metadata can be supplied as JSON fields, form fields, query parameters, or headers:

- `user_id` or `X-User-Id`
- `bin_id` or `X-Bin-Id`
- `timestamp` or `X-Timestamp`

If `bin_id` matches an existing bin, the backend updates that bin's fill level. Plastic predictions increase `plastic_fill`; organic predictions increase `biowaste_fill`.

Example raw-image request:

```bash
curl -X POST http://127.0.0.1:5000/predict \
  --data-binary @sample.jpg \
  -H "Content-Type: image/jpeg" \
  -H "X-Bin-Id: BIN-101"
```

Example response:

```json
{
  "class": "plastic",
  "confidence": 0.91,
  "recyclable": true,
  "bin_id": "BIN-101",
  "timestamp": "2026-03-24T08:30:00+00:00"
}
```

## Dashboard

The dashboard is served from `smart-waste-system/web`.

Main views:

- **Bin Detail**: shows each bin as a clickable tile and opens full bin details.
- **Fill Level**: shows plastic, biowaste, total fill, and status.
- **Navigation**: builds a route from the active truck to bins at or above 70% total fill.
- **Alerts**: lists bins at or above 85% total fill.

Demo users:

| User ID | Password | Role |
| --- | --- | --- |
| `admin` | `admin123` | Control Room |
| `mcd_operator` | `mcd2026` | Truck Dispatch |

These credentials are for local demonstration only.

## Requirements

### Backend

- Python 3.10 or newer
- Flask
- ONNX Runtime
- OpenCV
- NumPy

Install the backend dependencies from:

```text
smart-waste-system/server/requirements.txt
```

### Training

The training script additionally needs:

- PyTorch
- torchvision
- ONNX

### Hardware

- ESP32 development board for ultrasonic sensor and servo control
- ESP32-CAM board, currently configured for `CAMERA_MODEL_AI_THINKER`
- HC-SR04 or compatible ultrasonic sensor
- Servo motor
- Jumper wires and suitable power supply
- Arduino IDE with ESP32 board support
- `ESP32Servo` Arduino library

## Running the Web App Locally

From the repository root:

```bash
cd smart-waste-system/server
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

On macOS/Linux, activate the virtual environment with:

```bash
source .venv/bin/activate
```

The server starts at:

```text
http://127.0.0.1:5000
```

Open the URL in a browser and sign in with one of the demo users.

## Running an Inference Test

Start the Flask server first, then send an image to `/predict`:

```bash
curl -X POST http://127.0.0.1:5000/predict \
  --data-binary @path/to/image.jpg \
  -H "Content-Type: image/jpeg"
```

The server preprocesses the image by:

- decoding it with OpenCV
- converting BGR to RGB
- resizing it to `224 x 224`
- scaling pixels to `[0, 1]`
- normalizing with ImageNet mean and standard deviation
- converting from HWC to CHW format
- adding a batch dimension

## Hardware Setup

### ESP32 Controller

The controller sketch is `ESP32/ESP32.ino`.

Default pins:

| Component | Pin |
| --- | --- |
| Ultrasonic trigger | GPIO 5 |
| Ultrasonic echo | GPIO 27 |
| Servo signal | GPIO 33 |

The controller:

- reads distance from the ultrasonic sensor
- detects an object within `10 cm`
- prints `CAPTURE` over serial
- waits for a class ID
- moves the servo

Class IDs expected by the controller:

| ID | Class |
| --- | --- |
| `0` | plastic |
| `1` | paper |
| `2` | organic |

Servo positions in the current sketch:

| Position | Angle |
| --- | --- |
| Recycle | `30` |
| Normal | `105` |
| Non-recycle/biodegradable | `180` |

### ESP32-CAM

The ESP32-CAM sketch is in `CameraWebServer/`.

Important settings in `CameraWebServer/CameraWebServer.ino`:

- WiFi SSID: `Hotspot`
- WiFi password: `00000000`
- static IP: `10.220.28.250`
- serial bridge: `HardwareSerial(1)` using RX `13` and TX `12`
- camera board: `CAMERA_MODEL_AI_THINKER`

Update the WiFi credentials and static IP for your network before uploading.

Camera HTTP endpoints include:

- `/`
- `/status`
- `/control`
- `/capture`
- `/stream`
- `/bmp`

The Python bridge uses `/capture`.

## Python Hardware Bridge

`smart-waste-system/webcam_test.py` connects the controller, camera, and Flask server.

Default configuration:

```python
SERVER_URL = "http://127.0.0.1:5000/predict"
CAMERA_FEED_URL = "http://10.220.28.250/capture"
SERIAL_PORT = "COM11"
SERIAL_BAUD = 115200
```

Workflow:

1. Opens the ESP32 controller serial port.
2. Waits for the controller to print `CAPTURE`.
3. Downloads a JPEG frame from the ESP32-CAM.
4. Sends the frame to the Flask `/predict` endpoint.
5. Converts the predicted class to an ID.
6. Sends the ID back to the ESP32 controller.
7. Displays the latest frame with a prediction overlay.

Install extra bridge dependencies if needed:

```bash
pip install requests pyserial opencv-python numpy
```

Run:

```bash
cd smart-waste-system
python webcam_test.py
```

Press `q` in the OpenCV window to quit.

## Training and Exporting the Model

The training script is `smart-waste-system/training/train.py`.

It uses:

- MobileNetV2 pretrained ImageNet weights
- image size `224 x 224`
- batch size `16`
- `5` epochs
- Adam optimizer
- learning rate `1e-3`
- 80/20 train/validation split
- ONNX opset `18`

Install training dependencies:

```bash
pip install torch torchvision onnx
```

Expected dataset locations, in priority order:

```text
smart-waste-system/training/dataset/standardized_256/
smart-waste-system/training/dataset/original/
smart-waste-system/training/dataset/
```

Supported training folders:

```text
plastic/
paper/
organic/
biological/
```

The current local dataset also contains additional folders such as `battery`, `cardboard`, `clothes`, `glass`, `metal`, `shoes`, and `trash`; the current training script only maps the configured classes.

Run training:

```bash
cd smart-waste-system/training
python train.py
```

Outputs:

```text
smart-waste-system/server/model/model.onnx
smart-waste-system/server/model/labels.txt
```

The current ONNX export also uses `model.onnx.data` for external weights, so keep that file with `model.onnx`.

## Dataset Augmentation

`smart-waste-system/training/augment.py` creates rotated and brightness-adjusted copies of images.

Run:

```bash
cd smart-waste-system/training
python augment.py
```

Output:

```text
smart-waste-system/training/dataset_augmented/
```

The generated augmented dataset is ignored by Git.

## GitHub Upload Notes

The root `.gitignore` excludes:

- Python virtual environments
- Python cache files
- local logs
- generated augmented datasets
- large local training datasets
- local runtime JSON data stores
- editor and OS metadata

The trained model files under `smart-waste-system/server/model/` are not ignored so the demo can run without retraining. If you do not want to upload model weights, remove those files before committing or add them to Git LFS.

## Limitations and Future Improvements

- Demo users are stored in local JSON and are not secure for production.
- Dashboard data is stored in a JSON file instead of a database.
- The route planner uses a simple nearest-neighbor approach, not a real road-network API.
- The model currently exports three labels, while the dataset contains more possible waste categories.
- Hardware IP addresses, serial ports, and WiFi credentials are hardcoded and should be moved to configuration files or environment variables.
- The ESP32-CAM capture flow relies on a local Python bridge instead of direct camera-to-server upload.

## License

No license file is currently included. Add a license before publishing if you want others to reuse or contribute to the project under clear terms.
