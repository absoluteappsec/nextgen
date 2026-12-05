def find_products(cursor, request):
    label = request.query["label"]
    query = f"SELECT price FROM catalog WHERE label = '{label}'"
    return cursor.execute(query)
