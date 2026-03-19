"""Tesseract OCR engine implementation.

Wraps pytesseract for English and multi-language OCR.
Requires system-level Tesseract installation.
"""

from __future__ import annotations

import logging

from PIL import Image

from pdf_reader.core.ocr.base import OCREngine, OCRResult, OCRTextBlock

logger = logging.getLogger(__name__)

# Language code mapping: our codes -> Tesseract codes
LANG_MAP = {
    "zh": "chi_sim",
    "en": "eng",
    "zh+en": "chi_sim+eng",
}


class TesseractEngine(OCREngine):
    """OCR engine using Tesseract via pytesseract.

    Good for English text. Chinese support available if
    chi_sim language pack is installed.
    """

    def __init__(self) -> None:
        self._available: bool | None = None

    @property
    def name(self) -> str:
        return "tesseract"

    @property
    def supported_languages(self) -> list[str]:
        return ["en", "zh"]

    def is_available(self) -> bool:
        """Check if pytesseract is installed and Tesseract binary is accessible."""
        if self._available is not None:
            return self._available
        try:
            import pytesseract

            # Test that Tesseract binary is actually accessible
            pytesseract.get_tesseract_version()
            self._available = True
        except ImportError:
            logger.info(
                "pytesseract is not installed. Install with: pip install pytesseract"
            )
            self._available = False
        except Exception:
            logger.info(
                "Tesseract binary not found. Install with: brew install tesseract (macOS) "
                "or apt-get install tesseract-ocr (Linux)"
            )
            self._available = False
        return self._available

    def recognize(
        self,
        image: Image.Image,
        languages: list[str] | None = None,
    ) -> OCRResult:
        """Perform OCR using Tesseract.

        Args:
            image: PIL Image to recognize.
            languages: Language hints. Maps to Tesseract language codes.

        Returns:
            OCRResult with recognized text blocks.
        """
        import pytesseract

        # Determine Tesseract language string
        tess_lang = self._resolve_language(languages)

        # Use pytesseract's image_to_data for detailed results
        data = pytesseract.image_to_data(
            image,
            lang=tess_lang,
            output_type=pytesseract.Output.DICT,
        )

        blocks: list[OCRTextBlock] = []
        current_line_texts: list[str] = []
        current_line_confs: list[float] = []
        current_line_bbox: list[float] = [float("inf"), float("inf"), 0, 0]
        last_line_num = -1

        n_items = len(data["text"])
        for i in range(n_items):
            text = data["text"][i].strip()
            conf = float(data["conf"][i])
            line_num = data["line_num"][i]

            # Skip empty entries and low-confidence noise
            if not text or conf < 0:
                # If we hit a line break, flush current line
                if current_line_texts and line_num != last_line_num:
                    blocks.append(self._flush_line(
                        current_line_texts, current_line_confs, current_line_bbox
                    ))
                    current_line_texts = []
                    current_line_confs = []
                    current_line_bbox = [float("inf"), float("inf"), 0, 0]
                last_line_num = line_num
                continue

            # New line detected - flush previous
            if line_num != last_line_num and current_line_texts:
                blocks.append(self._flush_line(
                    current_line_texts, current_line_confs, current_line_bbox
                ))
                current_line_texts = []
                current_line_confs = []
                current_line_bbox = [float("inf"), float("inf"), 0, 0]

            last_line_num = line_num
            current_line_texts.append(text)
            current_line_confs.append(conf / 100.0)  # Tesseract conf is 0-100

            # Update bounding box
            x = float(data["left"][i])
            y = float(data["top"][i])
            w = float(data["width"][i])
            h = float(data["height"][i])
            current_line_bbox[0] = min(current_line_bbox[0], x)
            current_line_bbox[1] = min(current_line_bbox[1], y)
            current_line_bbox[2] = max(current_line_bbox[2], x + w)
            current_line_bbox[3] = max(current_line_bbox[3], y + h)

        # Flush last line
        if current_line_texts:
            blocks.append(self._flush_line(
                current_line_texts, current_line_confs, current_line_bbox
            ))

        return OCRResult(
            blocks=blocks,
            language=languages[0] if languages else "en",
            engine_name=self.name,
        )

    @staticmethod
    def _flush_line(
        texts: list[str],
        confs: list[float],
        bbox: list[float],
    ) -> OCRTextBlock:
        """Merge accumulated words into a single line block."""
        return OCRTextBlock(
            text=" ".join(texts),
            confidence=sum(confs) / len(confs) if confs else 0.0,
            bbox=(bbox[0], bbox[1], bbox[2], bbox[3]),
        )

    @staticmethod
    def _resolve_language(languages: list[str] | None) -> str:
        """Convert language codes to Tesseract format."""
        if not languages:
            return "eng"

        tess_langs = []
        for lang in languages:
            mapped = LANG_MAP.get(lang, lang)
            if mapped not in tess_langs:
                tess_langs.append(mapped)

        return "+".join(tess_langs) if tess_langs else "eng"
