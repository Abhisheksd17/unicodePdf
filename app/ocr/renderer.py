import numpy as np


def render_page_to_rgb_array(page, *, dpi: int = 300) -> np.ndarray:
    """Rasterize a single PyMuPDF page to an RGB numpy array."""
    scale = dpi / 72.0
    try:
        import fitz
    except ImportError as exc:
        raise RuntimeError("PyMuPDF (fitz) is required for PDF rasterization.") from exc

    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    return arr.copy()
