"""Slitherin: Modern 2D Arcade Snake."""

from __future__ import annotations

from .config import APP_VERSION

__version__ = APP_VERSION


def main() -> None:
    from .app import SnakeApp

    SnakeApp().run()


__all__ = ["__version__", "main"]
