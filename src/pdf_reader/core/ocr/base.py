"""Abstract base class for OCR engines.

Defines the unified interface that all OCR engine implementations must follow.
This enables the strategy pattern for multi-engine OCR dispatch.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from PIL import Image


@dataclass
class OCRTextBlock:
    """A text block recognized by OCR."""

    text: str
    confidence: float  # 0.0 to 1.0
    bbox: tuple[float, float, float, float]  # x0, y0, x1, y1

    def __str__(self) -> str:
        return self.text


@dataclass
class OCRResult:
    """Result from OCR processing of a single image/page."""

    blocks: list[OCRTextBlock]
    language: str | None = None  # Detected language if available
    engine_name: str = ""

    @property
    def text(self) -> str:
        """Get full text by joining all blocks."""
        return "\n".join(block.text for block in self.blocks if block.text.strip())

    @property
    def average_confidence(self) -> float:
        """Average confidence across all blocks."""
        if not self.blocks:
            return 0.0
        return sum(b.confidence for b in self.blocks) / len(self.blocks)


class OCREngine(ABC):
    """Abstract base class for OCR engines.

    All OCR engine implementations must inherit from this class
    and implement the required interface methods.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable name of the engine."""
        ...

    @property
    @abstractmethod
    def supported_languages(self) -> list[str]:
        """List of supported language codes (e.g., ['zh', 'en'])."""
        ...

    @abstractmethod
    def is_available(self) -> bool:
        """Check if the engine and its dependencies are available.

        Returns:
            True if the engine can be used, False otherwise.
        """
        ...

    @abstractmethod
    def recognize(
        self,
        image: Image.Image,
        languages: list[str] | None = None,
    ) -> OCRResult:
        """Perform OCR on an image.

        Args:
            image: PIL Image to recognize text from.
            languages: Optional list of language hints (e.g., ['zh', 'en']).
                       If None, the engine uses its default language.

        Returns:
            OCRResult containing recognized text blocks.
        """
        ...

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(name={self.name!r}, available={self.is_available()})"
