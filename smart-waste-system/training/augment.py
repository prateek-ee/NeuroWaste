import os
import cv2
import numpy as np
from glob import glob

BASE_DIR = os.path.dirname(__file__)
DATASET_DIR = os.path.join(BASE_DIR, "dataset")
DATASET_ORIGINAL = os.path.join(DATASET_DIR, "original")
DATASET_STD_256 = os.path.join(DATASET_DIR, "standardized_256")
OUTPUT_DIR = os.path.join(BASE_DIR, "dataset_augmented")
ALLOWED_CLASSES = ["plastic", "paper", "metal", "biological"]


def augment_image(img):
    h, w = img.shape[:2]
    # Random rotation
    angle = np.random.uniform(-20, 20)
    M = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    img = cv2.warpAffine(img, M, (w, h), borderMode=cv2.BORDER_REFLECT)

    # Random brightness
    value = np.random.randint(-30, 30)
    img = np.clip(img + value, 0, 255).astype(np.uint8)

    return img


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    if os.path.isdir(DATASET_STD_256):
        dataset_root = DATASET_STD_256
    elif os.path.isdir(DATASET_ORIGINAL):
        dataset_root = DATASET_ORIGINAL
    else:
        dataset_root = DATASET_DIR

    class_dirs = [
        d for d in glob(os.path.join(dataset_root, "*"))
        if os.path.isdir(d) and os.path.basename(d) in ALLOWED_CLASSES
    ]

    for class_dir in class_dirs:
        class_name = os.path.basename(class_dir)
        out_class_dir = os.path.join(OUTPUT_DIR, class_name)
        os.makedirs(out_class_dir, exist_ok=True)

        images = glob(os.path.join(class_dir, "*.jpg")) + glob(os.path.join(class_dir, "*.png"))
        for img_path in images:
            img = cv2.imread(img_path)
            if img is None:
                continue

            base_name = os.path.splitext(os.path.basename(img_path))[0]
            for i in range(3):
                aug_img = augment_image(img)
                out_path = os.path.join(out_class_dir, f"{base_name}_aug{i}.jpg")
                cv2.imwrite(out_path, aug_img)

    print("Augmentation complete. Output at:", OUTPUT_DIR)


if __name__ == "__main__":
    main()
