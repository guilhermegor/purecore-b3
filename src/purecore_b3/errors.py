"""Errors this package raises on purpose."""

from __future__ import annotations


class PurecoreB3Error(Exception):
    """Base of every error of this package."""


class UncoveredPositionError(PurecoreB3Error):
    """A position whose margin this version cannot calculate; it is never counted as zero."""
