#include <ESP32Servo.h>

#define TRIG_PIN 5
#define ECHO_PIN 27
#define SERVO_PIN 33

#define DIST_THRESHOLD 10

#define SERVO_RECYCLE 30
#define SERVO_NORMAL 105
#define SERVO_NONRECYCLE 180

Servo myServo;

long duration;
float distance;
bool objectDetected = false;

// Waste type IDs expected from the classifier:
// 0 = plastic
// 1 = paper
// 2 = organic

const int WASTE_PLASTIC = 0;
const int WASTE_PAPER = 1;
const int WASTE_ORGANIC = 2;

void setup() {

  Serial.begin(115200);

  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);

  myServo.attach(SERVO_PIN);

  myServo.write(SERVO_NORMAL);

  Serial.println("System Ready...");
}

void loop() {

  distance = getDistance();

  if (distance > 0 &&
      distance < DIST_THRESHOLD &&
      !objectDetected) {

    objectDetected = true;

    Serial.println("Object Detected -> Trigger Camera");

    // Wait for object stabilization
    delay(1500);

    // Send capture command to ESP32-CAM
    Serial.println("CAPTURE");
    
    
    // Wait for ESP32-CAM to flush frames
    // and prepare fresh image
    delay(1500);

    int wasteType = waitForResult();

    if (wasteType == -1) {

      Serial.println("No valid response");

    } else {

      controlServo(wasteType);
    }

    // Prevent repeated triggering
    delay(2000);

    objectDetected = false;
  }

  delay(200);
}

float getDistance() {

  digitalWrite(TRIG_PIN, LOW);
  delayMicroseconds(2);

  digitalWrite(TRIG_PIN, HIGH);
  delayMicroseconds(10);

  digitalWrite(TRIG_PIN, LOW);

  duration = pulseIn(ECHO_PIN, HIGH, 30000);

  if (duration == 0) {

    return -1;
  }

  return duration * 0.034 / 2.0;
}

int waitForResult() {

  long startTime = millis();

  while (millis() - startTime < 5000) {

    if (Serial.available()) {

      String msg = Serial.readStringUntil('\n');

      msg.trim();

      int value = msg.toInt();

      Serial.print("Received: ");
      Serial.println(value);

      return value;
    }
  }

  return -1;
}

void controlServo(int wasteType) {

  if (wasteType == WASTE_PLASTIC) {

    Serial.println("Non-Biodegradable -> 30");

    myServo.write(SERVO_RECYCLE);

  } else {

    Serial.println("Biodegradable -> 180");

    myServo.write(SERVO_NONRECYCLE);
  }

  delay(5000);

  Serial.println("Returning to Normal");

  myServo.write(SERVO_NORMAL);
}