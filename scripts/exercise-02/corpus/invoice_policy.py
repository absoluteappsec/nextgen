def require_invoice_owner(request, next_handler):
    invoice_id = request.path["invoice_id"]
    owner_id = invoice_index.owner_for(invoice_id)
    if owner_id is None or owner_id != request.user.id:
        return {"error": "not found"}, 404
    return next_handler(request)
