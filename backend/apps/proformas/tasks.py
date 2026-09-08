import logging

logger = logging.getLogger(__name__)


def generate_proforma_document(proforma_id: int, user_id: int | None = None) -> None:
    from apps.proformas.document_builder import generateAndAttachProformaDocument

    generateAndAttachProformaDocument(proforma_id, user_id)


def enqueue_proforma_document_generation(proforma_id: int, user_id: int | None = None) -> None:
    import django_rq
    from rq import Retry

    queue = django_rq.get_queue("pdf")
    queue.enqueue(
        generate_proforma_document,
        proforma_id,
        user_id,
        job_timeout=600,
        result_ttl=3600,
        failure_ttl=86400,
        retry=Retry(max=1, interval=[30]),
    )
