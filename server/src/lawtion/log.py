"""structlog setup: JSON in prod, pretty in dev. Never log transcripts or client PII."""

import logging

import structlog


def configure_logging(env: str) -> None:
    renderer = (
        structlog.processors.JSONRenderer() if env == "prod" else structlog.dev.ConsoleRenderer()
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
    )
