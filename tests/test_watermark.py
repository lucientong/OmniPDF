"""Tests for pdf_reader.core.watermark — watermark detection & filtering."""

from __future__ import annotations

import math

import pytest

from pdf_reader.core.watermark import (
    _direction_to_angle,
    _get_sample_indices,
    _is_light_color,
    filter_watermark_text,
)


# ── _direction_to_angle ───────────────────────────────────────


class TestDirectionToAngle:
    def test_horizontal(self):
        assert _direction_to_angle((1, 0)) == pytest.approx(0.0)

    def test_vertical(self):
        assert _direction_to_angle((0, 1)) == pytest.approx(90.0)

    def test_45_degrees(self):
        cos45 = math.cos(math.radians(45))
        sin45 = math.sin(math.radians(45))
        assert _direction_to_angle((cos45, sin45)) == pytest.approx(45.0)

    def test_negative_angle(self):
        cos_neg30 = math.cos(math.radians(-30))
        sin_neg30 = math.sin(math.radians(-30))
        assert _direction_to_angle((cos_neg30, sin_neg30)) == pytest.approx(-30.0)

    def test_180_degrees(self):
        assert _direction_to_angle((-1, 0)) == pytest.approx(180.0)


# ── _is_light_color ───────────────────────────────────────────


class TestIsLightColor:
    def test_white_is_light(self):
        # white = 0xFFFFFF
        assert _is_light_color(0xFFFFFF) is True

    def test_black_is_not_light(self):
        assert _is_light_color(0x000000) is False

    def test_light_gray_is_light(self):
        # RGB(200, 200, 200) = 0xC8C8C8
        assert _is_light_color(0xC8C8C8) is True

    def test_medium_gray_is_not_light(self):
        # RGB(128, 128, 128) = 0x808080
        assert _is_light_color(0x808080) is False

    def test_boundary_181_is_light(self):
        # RGB(181, 181, 181) = 0xB5B5B5
        assert _is_light_color(0xB5B5B5) is True

    def test_boundary_180_is_not_light(self):
        # RGB(180, 180, 180) = 0xB4B4B4
        assert _is_light_color(0xB4B4B4) is False

    def test_one_channel_dark(self):
        # R=200, G=200, B=100 → not light (B too low)
        assert _is_light_color(0xC8C864) is False


# ── _get_sample_indices ───────────────────────────────────────


class TestGetSampleIndices:
    def test_small_total_returns_all(self):
        assert _get_sample_indices(5) == [0, 1, 2, 3, 4]

    def test_includes_first_and_last(self):
        indices = _get_sample_indices(100, max_samples=5)
        assert 0 in indices
        assert 99 in indices

    def test_never_exceeds_max_samples(self):
        indices = _get_sample_indices(1000, max_samples=10)
        assert len(indices) <= 10

    def test_single_page(self):
        assert _get_sample_indices(1) == [0]

    def test_two_pages(self):
        assert _get_sample_indices(2) == [0, 1]

    def test_sorted_output(self):
        indices = _get_sample_indices(50, max_samples=8)
        assert indices == sorted(indices)


# ── filter_watermark_text ─────────────────────────────────────


class TestFilterWatermarkText:
    def test_removes_watermark_text(self):
        content = "Hello CONFIDENTIAL World"
        result = filter_watermark_text(content, {"CONFIDENTIAL"})
        assert "CONFIDENTIAL" not in result
        assert "Hello" in result
        assert "World" in result

    def test_no_watermarks_returns_original(self):
        content = "Normal text here"
        result = filter_watermark_text(content, set())
        assert result == content

    def test_multiple_watermarks(self):
        content = "Line1 DRAFT\nLine2 CONFIDENTIAL\nLine3"
        result = filter_watermark_text(content, {"DRAFT", "CONFIDENTIAL"})
        assert "DRAFT" not in result
        assert "CONFIDENTIAL" not in result

    def test_removes_blank_lines_after_filtering(self):
        content = "Before\nWATERMARK\nAfter"
        result = filter_watermark_text(content, {"WATERMARK"})
        lines = result.split("\n")
        # No empty lines should remain
        assert all(line.strip() for line in lines)

    def test_empty_input(self):
        assert filter_watermark_text("", {"DRAFT"}) == ""

    def test_chinese_watermark(self):
        content = "正文内容\n机密文件\n更多内容"
        result = filter_watermark_text(content, {"机密文件"})
        assert "机密文件" not in result
        assert "正文内容" in result
