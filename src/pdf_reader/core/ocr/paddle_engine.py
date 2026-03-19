"""PaddleOCR engine implementation.

Wraps PaddleOCR for high-quality Chinese and Chinese-English mixed OCR.
Supports lazy loading to avoid heavy initialization cost on startup.
"""

from __future__ import annotations

import logging

from PIL import Image

from pdf_reader.core.ocr.base import OCREngine, OCRResult, OCRTextBlock

logger = logging.getLogger(__name__)


class PaddleOCREngine(OCREngine):
    """OCR engine using PaddleOCR.

    Optimized for Chinese and Chinese-English mixed text recognition.
    The PaddleOCR model is lazily loaded on first use to avoid slow startup.
    """

    def __init__(self) -> None:
        self._ocr = None
        self._available: bool | None = None

    @property
    def name(self) -> str:
        return "paddle"

    @property
    def supported_languages(self) -> list[str]:
        return ["zh", "en"]

    def is_available(self) -> bool:
        """Check if PaddleOCR is installed and can be imported."""
        if self._available is not None:
            return self._available
        try:
            import paddleocr  # noqa: F401

            self._available = True
        except ImportError:
            logger.info(
                "PaddleOCR is not installed. Install with: pip install paddleocr paddlepaddle"
            )
            self._available = False
        return self._available

    def _get_ocr(self):
        """Lazily initialize PaddleOCR instance."""
        if self._ocr is None:
            if not self.is_available():
                raise RuntimeError(
                    "PaddleOCR is not installed. "
                    "Install with: pip install paddleocr paddlepaddle"
                )
            from paddleocr import PaddleOCR

            logger.info("Initializing PaddleOCR model (this may take a moment)...")
            self._ocr = PaddleOCR(
                use_angle_cls=True,  # Enable text angle classification
                lang="ch",  # Chinese model (also handles English)
                show_log=False,  # Suppress PaddleOCR's verbose logging
                use_gpu=False,  # CPU mode for compatibility
            )
            logger.info("PaddleOCR model initialized successfully.")
        return self._ocr

    def recognize(
        self,
        image: Image.Image,
        languages: list[str] | None = None,
    ) -> OCRResult:
        """Perform OCR using PaddleOCR.

        Args:
            image: PIL Image to recognize.
            languages: Language hints (not actively used since PaddleOCR
                       Chinese model handles both zh and en well).

        Returns:
            OCRResult with recognized text blocks.
        """
        import numpy as np

        ocr = self._get_ocr()

        # Convert PIL Image to numpy array for PaddleOCR
        img_array = np.array(image)

        # PaddleOCR expects BGR format if it's a color image
        if len(img_array.shape) == 3 and img_array.shape[2] == 3:
            import cv2

            img_array = cv2.cvtColor(img_array, cv2.COLOR_RGB2BGR)

        result = ocr.ocr(img_array, cls=True)

        blocks: list[OCRTextBlock] = []

        if result and result[0]:
            for line in result[0]:
                # PaddleOCR result format: [[box_coords], (text, confidence)]
                box = line[0]  # [[x1,y1], [x2,y2], [x3,y3], [x4,y4]]
                text_info = line[1]  # (text, confidence)

                text = text_info[0]
                confidence = float(text_info[1])

                # Convert 4-point polygon to bounding box
                xs = [p[0] for p in box]
                ys = [p[1] for p in box]
                bbox = (min(xs), min(ys), max(xs), max(ys))

                blocks.append(
                    OCRTextBlock(
                        text=text,
                        confidence=confidence,
                        bbox=bbox,
                    )
                )

        # Sort blocks by vertical position (top to bottom), then horizontal
        blocks.sort(key=lambda b: (b.bbox[1], b.bbox[0]))

        return OCRResult(
            blocks=blocks,
            language="zh" if languages and "zh" in languages else None,
            engine_name=self.name,
        )
