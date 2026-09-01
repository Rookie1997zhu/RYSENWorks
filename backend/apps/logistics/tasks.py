import logging

logger = logging.getLogger(__name__)


def generate_shipment_documents(shipment_id: int, user_id: int | None = None) -> None:
    from apps.logistics.document_builder import generateAndAttachDocuments

    generateAndAttachDocuments(shipment_id, user_id)


def enqueue_shipment_document_generation(shipment_id: int, user_id: int | None = None) -> None:
    import django_rq
    from rq import Retry

    queue = django_rq.get_queue("pdf")
    queue.enqueue(
        generate_shipment_documents,
        shipment_id,
        user_id,
        job_timeout=600,
        result_ttl=3600,
        failure_ttl=86400,
        retry=Retry(max=1, interval=[30]),
    )
