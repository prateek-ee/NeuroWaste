RECYCLABLE_CLASSES = {"plastic", "paper", "metal", "glass"}


def enrich_prediction(pred_class, confidence):
    return {
        "class": pred_class,
        "confidence": float(confidence),
        "recyclable": pred_class in RECYCLABLE_CLASSES,
    }
