def find_offices(cursor, request):
    submit = cursor.execute
    region = request.query["region"]
    return submit(f"SELECT town FROM offices WHERE region = '{region}'")
