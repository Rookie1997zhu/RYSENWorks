import logging

logger = logging.getLogger(__name__)


def generate_bom_document(bom_id: int, user_id: int | None = None) -> None:
    from apps.boms.document_builder import generateAndAttachBomDocument

    generateAndAttachBomDocument(bom_id, user_id)


def enqueue_bom_document_generation(bom_id: int, user_id: int | None = None) -> None:
    import django_rq
    from rq import Retry

    queue = django_rq.get_queue("pdf")
    queue.enqueue(
        generate_bom_document,
        bom_id,
        user_id,
        job_timeout=600,
        result_ttl=3600,
        failure_ttl=86400,
        retry=Retry(max=1, interval=[30]),
    )
