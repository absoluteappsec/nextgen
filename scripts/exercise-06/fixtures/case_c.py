def report_sort(cursor, request):
    column = {"cost": "price", "title": "label"}.get(request.query["sort"])
    if column is None:
        return []
    return cursor.execute(f"SELECT label, price FROM catalog ORDER BY {column}")
