PUBLIC_SORT_COLUMNS = {"name", "priority"}


def check_sort(request, next_handler):
    sort_key = request.query.get("sort", "name")
    if sort_key not in PUBLIC_SORT_COLUMNS:
        return {"error": "invalid sort field"}, 400
    return next_handler(request)
