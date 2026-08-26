import re

ORDER_NO_PATTERN = re.compile(r"^(\d+)-(\d{3,})$")


def parse_order_no(order_no: str):
    """Parse order_no like 12-001 -> (customer_id=12, customer_seq=1)."""
    match = ORDER_NO_PATTERN.match((order_no or "").strip())
    if not match:
        return None
    customer_id = int(match.group(1))
    customer_seq = int(match.group(2))
    return customer_id, customer_seq
