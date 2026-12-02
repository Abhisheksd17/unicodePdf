import numpy as np


def preprocess_for_kannada_ocr(rgb_image: np.ndarray) -> np.ndarray:
    """Convert to grayscale, denoise, and apply adaptive thresholding for Kannada text."""
    try:
        import cv2
    except ImportError as exc:
        raise RuntimeError("OpenCV (cv2) is required for OCR preprocessing.") from exc

    gray = cv2.cvtColor(rgb_image, cv2.COLOR_RGB2GRAY)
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
