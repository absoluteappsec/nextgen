def require_operator(request, next_handler):
    if not request.user.is_operator:
        return {"error": "forbidden"}, 403
    return next_handler(request)
