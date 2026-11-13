import logging

logger = logging.getLogger(__name__)


def generate_ordersheet_document(ordersheet_id: int, user_id: int | None = None) -> None:
    from apps.ordersheets.document_builder import generateAndAttachOrdersheetDocument

    generateAndAttachOrdersheetDocument(ordersheet_id, user_id)


def enqueue_ordersheet_document_generation(
    ordersheet_id: int, user_id: int | None = None
) -> None:
    import django_rq
    from rq import Retry

    queue = django_rq.get_queue("pdf")
    queue.enqueue(
        generate_ordersheet_document,
        ordersheet_id,
        user_id,
        job_timeout=600,
        result_ttl=3600,
        failure_ttl=86400,
        retry=Retry(max=1, interval=[30]),
    )
