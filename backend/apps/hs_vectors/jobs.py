import logging

logger = logging.getLogger(__name__)


def rebuild_hs_vectors_job():
    from apps.hs_vectors.services import rebuild_hs_vectors

    try:
        return rebuild_hs_vectors()
    except Exception:
        logger.exception("hs vector rebuild job failed")
        return None
