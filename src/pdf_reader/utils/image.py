"""Image preprocessing utilities for PDF Reader.

Provides functions for rendering PDF pages to images and preprocessing
them for optimal OCR recognition.
"""

from __future__ import annotations

import logging

import cv2
import fitz  # PyMuPDF
import numpy as np
from PIL import Image

logger = logging.getLogger(__name__)

# Default DPI for rendering PDF pages to images
DEFAULT_DPI = 300
HIGH_DPI = 450  # For small text or low-quality scans


def render_page_to_image(
    page: fitz.Page,
    dpi: int = DEFAULT_DPI,
) -> Image.Image:
    """Render a PDF page to a PIL Image.

    Args:
        page: PyMuPDF page object.
        dpi: Resolution for rendering. Higher = better quality but slower.

    Returns:
        PIL Image of the rendered page.
    """
    # Calculate zoom factor from DPI (PyMuPDF default is 72 DPI)
    zoom = dpi / 72.0
    matrix = fitz.Matrix(zoom, zoom)

    # Render to pixmap
    pixmap = page.get_pixmap(matrix=matrix, alpha=False)

    # Convert to PIL Image
    img = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)

    return img


def preprocess_for_ocr(
    image: Image.Image,
    denoise: bool = True,
    deskew: bool = False,
) -> Image.Image:
    """Preprocess an image to improve OCR accuracy.

    Applies a series of image processing steps:
    1. Convert to grayscale
    2. Denoise (optional)
    3. Contrast enhancement
    4. Deskew (optional, for tilted scans)

    Args:
        image: Input PIL Image.
        denoise: Whether to apply denoising.
        deskew: Whether to attempt deskewing.

    Returns:
        Preprocessed PIL Image optimized for OCR.
    """
    img_array = np.array(image)

    # Convert to grayscale
    if len(img_array.shape) == 3:
        gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
    else:
        gray = img_array

    # Denoise
    if denoise:
        gray = cv2.fastNlMeansDenoising(gray, h=10)

    # Contrast enhancement using CLAHE
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(gray)

    # Deskew
    if deskew:
        enhanced = _deskew_image(enhanced)

    return Image.fromarray(enhanced)


def crop_region(
    image: Image.Image,
    bbox: tuple[float, float, float, float],
) -> Image.Image:
    """Crop a region from an image.

    Args:
        image: Source PIL Image.
        bbox: Bounding box (x0, y0, x1, y1).

    Returns:
        Cropped PIL Image.
    """
    return image.crop((int(bbox[0]), int(bbox[1]), int(bbox[2]), int(bbox[3])))


def get_image_text_density(image: Image.Image) -> float:
    """Estimate the text density of an image.

    Uses edge detection and thresholding to estimate how much
    of the image contains text-like content.

    Args:
        image: PIL Image to analyze.

    Returns:
        Float between 0 and 1 representing text density.
    """
    img_array = np.array(image)

    if len(img_array.shape) == 3:
        gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
    else:
        gray = img_array

    # Apply Otsu's thresholding
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)

    # Count dark pixels (potential text)
    total_pixels = binary.shape[0] * binary.shape[1]
    text_pixels = np.count_nonzero(binary)

    return text_pixels / total_pixels if total_pixels > 0 else 0.0


def _deskew_image(image: np.ndarray) -> np.ndarray:
    """Correct slight rotation/tilt in a scanned image.

    Uses the Hough Line Transform to detect the dominant angle
    and rotates the image to correct it.

    Args:
        image: Grayscale numpy array.

    Returns:
        Deskewed image as numpy array.
    """
    # Edge detection
    edges = cv2.Canny(image, 50, 150, apertureSize=3)

    # Hough Line Transform
    lines = cv2.HoughLinesP(
        edges, 1, np.pi / 180, threshold=100, minLineLength=100, maxLineGap=10
    )

    if lines is None:
        return image

    # Calculate median angle from detected lines
    angles = []
    for line in lines:
        x1, y1, x2, y2 = line[0]
        if x2 - x1 == 0:
            continue
        angle = np.degrees(np.arctan2(y2 - y1, x2 - x1))
        # Only consider small angles (slight tilt)
        if abs(angle) < 15:
            angles.append(angle)

    if not angles:
        return image

    median_angle = float(np.median(angles))

    # Only correct if the angle is significant enough
    if abs(median_angle) < 0.5:
        return image

    # Rotate the image
    h, w = image.shape[:2]
    center = (w // 2, h // 2)
    rotation_matrix = cv2.getRotationMatrix2D(center, median_angle, 1.0)
    rotated = cv2.warpAffine(
        image,
        rotation_matrix,
        (w, h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )

    return rotated
