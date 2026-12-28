"""Application factory for the Reliability API."""

from importlib.metadata import version

from fastapi import FastAPI


def create_app() -> FastAPI:
    """Create an independent application for one server or test."""
    return FastAPI(
        title="AI Reliability Platform",
        version=version("ai-reliability-platform"),
    )
