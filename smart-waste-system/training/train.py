import os
import torch
from torch import nn, optim
from torch.utils.data import DataLoader, Subset
from torchvision import datasets, transforms, models

BASE_DIR = os.path.dirname(__file__)
DATASET_DIR = os.path.join(BASE_DIR, "dataset")
DATASET_ORIGINAL = os.path.join(DATASET_DIR, "original")
DATASET_STD_256 = os.path.join(DATASET_DIR, "standardized_256")
OUTPUT_MODEL = os.path.join(BASE_DIR, "..", "server", "model", "model.onnx")
LABELS_PATH = os.path.join(BASE_DIR, "..", "server", "model", "labels.txt")

IMG_SIZE = 224
BATCH_SIZE = 16
EPOCHS = 5
LEARNING_RATE = 1e-3
LABELS = ["plastic", "paper", "organic"]
CLASS_MAP = {
    "plastic": "plastic",
    "paper": "paper",
    "organic": "organic",
    "biological": "organic",
}


class MappedImageFolder(datasets.ImageFolder):
    def __init__(self, root, class_map, labels, **kwargs):
        self.class_map = class_map
        self.labels = labels
        super().__init__(root, **kwargs)
        self._remap_samples()

    def _remap_samples(self):
        label_to_idx = {c: i for i, c in enumerate(self.labels)}
        new_samples = []
        for path, target in self.samples:
            class_name = self.classes[target]
            if class_name not in self.class_map:
                continue
            mapped_label = self.class_map[class_name]
            if mapped_label not in label_to_idx:
                continue
            new_samples.append((path, label_to_idx[mapped_label]))

        if not new_samples:
            raise FileNotFoundError(
                f"No mapped classes found in dataset. Expected: {sorted(self.labels)}"
            )

        self.samples = new_samples
        self.targets = [s[1] for s in new_samples]
        self.classes = list(self.labels)
        self.class_to_idx = label_to_idx


def build_model(num_classes):
    model = models.mobilenet_v2(weights=models.MobileNet_V2_Weights.DEFAULT)
    model.classifier[1] = nn.Linear(model.last_channel, num_classes)
    return model


def main():
    if os.path.isdir(DATASET_STD_256):
        dataset_root = DATASET_STD_256
    elif os.path.isdir(DATASET_ORIGINAL):
        dataset_root = DATASET_ORIGINAL
    else:
        dataset_root = DATASET_DIR

    train_transform = transforms.Compose([
        transforms.Resize((IMG_SIZE, IMG_SIZE)),
        transforms.RandomHorizontalFlip(),
        transforms.RandomRotation(20),
        transforms.ColorJitter(brightness=0.2, contrast=0.2, saturation=0.2),
        transforms.ToTensor(),
        transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
    ])

    val_transform = transforms.Compose([
        transforms.Resize((IMG_SIZE, IMG_SIZE)),
        transforms.ToTensor(),
        transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
    ])

    train_dataset = MappedImageFolder(
        dataset_root, class_map=CLASS_MAP, labels=LABELS, transform=train_transform
    )
    val_dataset = MappedImageFolder(
        dataset_root, class_map=CLASS_MAP, labels=LABELS, transform=val_transform
    )

    # Simple split: use 80% for training, 20% for validation
    total_size = len(train_dataset)
    val_size = int(0.2 * total_size)
    train_size = total_size - val_size
    indices = torch.randperm(total_size).tolist()
    train_idx = indices[:train_size]
    val_idx = indices[train_size:]
    train_subset = Subset(train_dataset, train_idx)
    val_subset = Subset(val_dataset, val_idx)

    train_loader = DataLoader(train_subset, batch_size=BATCH_SIZE, shuffle=True, num_workers=2)
    val_loader = DataLoader(val_subset, batch_size=BATCH_SIZE, shuffle=False, num_workers=2)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = build_model(num_classes=len(LABELS)).to(device)

    criterion = nn.CrossEntropyLoss()
    optimizer = optim.Adam(model.parameters(), lr=LEARNING_RATE)

    for epoch in range(EPOCHS):
        model.train()
        running_loss = 0.0
        for images, labels in train_loader:
            images, labels = images.to(device), labels.to(device)

            optimizer.zero_grad()
            outputs = model(images)
            loss = criterion(outputs, labels)
            loss.backward()
            optimizer.step()
            running_loss += loss.item()

        model.eval()
        correct = 0
        total = 0
        with torch.no_grad():
            for images, labels in val_loader:
                images, labels = images.to(device), labels.to(device)
                outputs = model(images)
                _, predicted = torch.max(outputs, 1)
                total += labels.size(0)
                correct += (predicted == labels).sum().item()

        val_acc = 100.0 * correct / max(total, 1)
        print(f"Epoch {epoch + 1}/{EPOCHS} - Loss: {running_loss:.4f} - Val Acc: {val_acc:.2f}%")

    os.makedirs(os.path.dirname(OUTPUT_MODEL), exist_ok=True)
    model.eval()

    dummy_input = torch.randn(1, 3, IMG_SIZE, IMG_SIZE, device=device)
    torch.onnx.export(
        model,
        dummy_input,
        OUTPUT_MODEL,
        input_names=["input"],
        output_names=["output"],
        opset_version=18,
    )

    with open(LABELS_PATH, "w", encoding="utf-8") as f:
        for name in LABELS:
            f.write(f"{name}\n")

    print("Training complete.")
    print(f"Saved ONNX model to: {OUTPUT_MODEL}")
    print(f"Saved labels to: {LABELS_PATH}")


if __name__ == "__main__":
    main()
