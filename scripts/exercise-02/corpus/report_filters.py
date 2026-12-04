def check_report_date(request, next_handler):
    if request.query.get("period") not in {"week", "month"}:
        return {"error": "unknown period"}, 400
    return next_handler(request)
