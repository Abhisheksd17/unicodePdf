import numpy as np


def preprocess_for_kannada_ocr(
    rgb_image: np.ndarray, *, low_memory: bool = False
) -> np.ndarray:
    """Convert to grayscale, denoise, and apply adaptive thresholding for Kannada text."""
    try:
        import cv2
    except ImportError as exc:
        raise RuntimeError("OpenCV (cv2) is required for OCR preprocessing.") from exc

    gray = cv2.cvtColor(rgb_image, cv2.COLOR_RGB2GRAY)
    if low_memory:
        # Lightweight denoising for 512 MB / 0.1 CPU containers (avoids heavy float buffers)
        denoised = cv2.medianBlur(gray, 3)
    else:
        denoised = cv2.fastNlMeansDenoising(gray, h=8)
    binary = cv2.adaptiveThreshold(
        denoised,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        31,
        15,
    )
    return binary
