def find_products(cursor, request):
    label = request.query["label"]
    return cursor.execute(
        "SELECT price FROM catalog WHERE label = ?", (label,)
    )
