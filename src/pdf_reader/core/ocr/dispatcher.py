"""OCR engine dispatcher.

Implements the strategy pattern for multi-engine OCR selection.
Automatically chooses the best available engine based on detected
language and user preferences, with graceful degradation.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from PIL import Image

from pdf_reader.core.ocr.base import OCREngine, OCRResult

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)

# Engine preference by language: ordered from most preferred to least
LANGUAGE_ENGINE_PREFERENCE: dict[str, list[str]] = {
    "zh": ["paddle", "tesseract"],  # Chinese: PaddleOCR preferred
    "en": ["tesseract", "paddle"],  # English: Tesseract preferred (lighter)
    "zh+en": ["paddle", "tesseract"],  # Mixed: PaddleOCR handles both well
}

# Default preference when language is unknown
DEFAULT_ENGINE_PREFERENCE = ["paddle", "tesseract"]


class OCRDispatcher:
    """Dispatches OCR requests to the best available engine.

    Manages engine lifecycle (lazy initialization, caching) and
    implements automatic engine selection with fallback.
    """

    def __init__(self) -> None:
        self._engines: dict[str, OCREngine] = {}
        self._initialized = False

    def _ensure_initialized(self) -> None:
        """Lazily register all known engines."""
        if self._initialized:
            return

        # Import and register engines
        from pdf_reader.core.ocr.paddle_engine import PaddleOCREngine
        from pdf_reader.core.ocr.tesseract_engine import TesseractEngine

        self._engines["paddle"] = PaddleOCREngine()
        self._engines["tesseract"] = TesseractEngine()
        self._initialized = True

        # Log availability
        for name, engine in self._engines.items():
            status = "available" if engine.is_available() else "not available"
            logger.info("OCR engine '%s': %s", name, status)

    def get_available_engines(self) -> list[str]:
        """Get names of all available OCR engines."""
        self._ensure_initialized()
        return [name for name, engine in self._engines.items() if engine.is_available()]

    def select_engine(
        self,
        languages: list[str] | None = None,
        preferred_engine: str | None = None,
    ) -> OCREngine:
        """Select the best OCR engine based on language and preference.

        Selection logic:
        1. If preferred_engine is specified and available, use it.
        2. Otherwise, use language-based preference order.
        3. Fall back to any available engine.

        Args:
            languages: Language hints for engine selection.
            preferred_engine: User-specified engine name to force.

        Returns:
            The selected OCREngine instance.

        Raises:
            RuntimeError: If no OCR engine is available.
        """
        self._ensure_initialized()

        # 1. User-specified engine
        if preferred_engine:
            engine = self._engines.get(preferred_engine)
            if engine and engine.is_available():
                logger.info("Using user-specified OCR engine: %s", preferred_engine)
                return engine
            logger.warning(
                "Requested engine '%s' is not available, falling back to auto-select.",
                preferred_engine,
            )

        # 2. Language-based selection
        lang_key = self._get_language_key(languages)
        preference_order = LANGUAGE_ENGINE_PREFERENCE.get(
            lang_key, DEFAULT_ENGINE_PREFERENCE
        )

        for engine_name in preference_order:
            engine = self._engines.get(engine_name)
            if engine and engine.is_available():
                logger.info(
                    "Auto-selected OCR engine '%s' for language '%s'",
                    engine_name,
                    lang_key,
                )
                return engine

        # 3. Fallback to any available engine
        for engine in self._engines.values():
            if engine.is_available():
                logger.warning(
                    "No preferred engine available for '%s', falling back to '%s'",
                    lang_key,
                    engine.name,
                )
                return engine

        raise RuntimeError(
            "No OCR engine is available. Please install at least one:\n"
            "  - PaddleOCR: pip install paddleocr paddlepaddle\n"
            "  - Tesseract: pip install pytesseract && brew install tesseract"
        )

    def recognize(
        self,
        image: Image.Image,
        languages: list[str] | None = None,
        preferred_engine: str | None = None,
    ) -> OCRResult:
        """Perform OCR using the best available engine.

        Convenience method that combines engine selection and recognition.

        Args:
            image: PIL Image to recognize text from.
            languages: Language hints for engine selection.
            preferred_engine: User-specified engine name.

        Returns:
            OCRResult from the selected engine.
        """
        engine = self.select_engine(languages, preferred_engine)
        return engine.recognize(image, languages)

    def detect_language_from_sample(
        self,
        image: Image.Image,
    ) -> list[str]:
        """Detect the primary language of an image using a quick OCR sample.

        Uses PaddleOCR (if available) for a quick scan to detect
        whether the content is primarily Chinese, English, or mixed.

        Args:
            image: PIL Image to analyze.

        Returns:
            List of detected language codes (e.g., ['zh', 'en']).
        """
        self._ensure_initialized()

        # Prefer PaddleOCR for language detection (it handles both zh/en)
        paddle = self._engines.get("paddle")
        if paddle and paddle.is_available():
            result = paddle.recognize(image)
            return self._analyze_language(result.text)

        # Fall back to Tesseract
        tesseract = self._engines.get("tesseract")
        if tesseract and tesseract.is_available():
            result = tesseract.recognize(image, languages=["zh", "en"])
            return self._analyze_language(result.text)

        # No engine available for detection, default to zh+en
        return ["zh", "en"]

    @staticmethod
    def _analyze_language(text: str) -> list[str]:
        """Analyze text to determine its primary language(s).

        Simple heuristic: count Chinese characters vs Latin characters.
        """
        if not text.strip():
            return ["zh", "en"]

        chinese_count = 0
        english_count = 0

        for char in text:
            if "\u4e00" <= char <= "\u9fff":
                chinese_count += 1
            elif char.isascii() and char.isalpha():
                english_count += 1

        total = chinese_count + english_count
        if total == 0:
            return ["zh", "en"]

        chinese_ratio = chinese_count / total
        if chinese_ratio > 0.3:
            if english_count > 0:
                return ["zh", "en"]
            return ["zh"]
        return ["en"]

    @staticmethod
    def _get_language_key(languages: list[str] | None) -> str:
        """Convert language list to a lookup key."""
        if not languages:
            return "zh+en"  # Default: assume mixed
        if "zh" in languages and "en" in languages:
            return "zh+en"
        if "zh" in languages:
            return "zh"
        if "en" in languages:
            return "en"
        return "zh+en"
