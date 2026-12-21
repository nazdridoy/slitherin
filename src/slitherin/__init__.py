"""Slitherin — Modern 2D Arcade Snake."""

from __future__ import annotations


def main() -> None:
    from .app import SnakeApp

    SnakeApp().run()


__all__ = ["main"]
