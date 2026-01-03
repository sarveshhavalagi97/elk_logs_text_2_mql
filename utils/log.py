
"""
Elasticsearch-backed logger for Jett Visa OCR API.
Sends all log records to the configured ELK cluster (default index: jett.visa.ocr.api).
Falls back to console logging only if the cluster is unreachable at startup.
"""

import os
# Force Elasticsearch client to use v8 compatibility mode BEFORE importing
# Must be set unconditionally before any elasticsearch imports
os.environ["ELASTIC_CLIENT_APIVERSIONING"] = "1"

import logging
from datetime import datetime, timezone
from elasticsearch import BadRequestError, Elasticsearch
from config.jett_config import elastic_config


class ElasticSearchHandler(logging.Handler):
    def __init__(self, client: Elasticsearch, index: str, environment: str = "unknown"):
        super().__init__()
        self.client = client
        self.index = index
        self.environment = environment
        # Attribute used to detect duplicate handlers across hot reloads.
        self._is_elastic_handler = True

    def emit(self, record: logging.LogRecord) -> None:
        if record.name.startswith("elastic"):
            return
        try:
            payload = {
                "message": self.format(record),
                "level": record.levelname,
                "logger": record.name,
                "environment": self.environment,
                "source": "visa-chatbot",  # Unique identifier for chatbot logs
                "application": "jett-visa-chatbot",  # Application name
                "@timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            }
            self.client.index(index=self.index, document=payload)
        except BadRequestError as exc:
            if "maximum normal shards" in str(exc):
                return
            self.handleError(record)
        except Exception:
            self.handleError(record)


def _build_client_and_index() -> tuple[Elasticsearch, str]:
    cfg = elastic_config["logs"]
    # Force v8 compatibility headers for Elasticsearch 8.x cluster
    headers = {
        "Accept": "application/vnd.elasticsearch+json; compatible-with=8",
        "Content-Type": "application/vnd.elasticsearch+json; compatible-with=8",
    }
    client = Elasticsearch(
        cfg["url"],
        basic_auth=(cfg["username"], cfg["password"]),
        verify_certs=cfg.get("verify_certs", False),
        request_timeout=cfg.get("timeout", 120),
        headers=headers,
    )

    index_name = cfg.get("index", "jett.visa.ocr.api")

    if not client.indices.exists(index=index_name):
        try:
            client.indices.create(
                index=index_name,
                settings={"number_of_shards": 1, "number_of_replicas": 0},
                ignore=400
            )
        except BadRequestError as exc:
            if "maximum normal shards" not in str(exc):
                raise

    return client, index_name


def _configure_logger() -> logging.Logger:
    logger_name = elastic_config.get("logs", {}).get("logger_name", "jett.visa.ocr.api")
    logger = logging.getLogger(logger_name)

    if any(getattr(h, "_is_elastic_handler", False) for h in logger.handlers):
        return logger

    formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    logger.setLevel(elastic_config.get("logs", {}).get("level", logging.INFO))

    try:
        client, index_name = _build_client_and_index()
        environment = elastic_config.get("environment", "unknown")
        handler: logging.Handler = ElasticSearchHandler(client, index_name, environment)
        logger.propagate = False
    except BadRequestError as exc:
        handler = logging.StreamHandler()
        logger.propagate = True
        error_msg = f"BadRequestError: {exc.message if hasattr(exc, 'message') else str(exc)}"
        if hasattr(exc, 'info') and exc.info:
            error_msg += f" | Info: {exc.info}"
        logger.warning("Failed to initialize Elasticsearch logging (%s); falling back to console.", error_msg)
    except Exception as exc:
        handler = logging.StreamHandler()
        logger.propagate = True
        logger.warning("Failed to initialize Elasticsearch logging (%s: %s); falling back to console.", type(exc).__name__, str(exc))

    handler.setFormatter(formatter)
    logger.addHandler(handler)
    return logger


# Only one line to import anywhere
logger = _configure_logger()