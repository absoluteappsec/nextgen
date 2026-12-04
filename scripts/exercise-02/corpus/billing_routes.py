from invoice_policy import require_invoice_owner
from invoice_views import get_invoice, get_receipt
from router import route, session_required

route("GET", "/invoices/{invoice_id}", session_required, require_invoice_owner, get_invoice)
route("GET", "/receipts/{invoice_id}", session_required, get_receipt)
