# Express authorization

- Follow application and router mounts to the matched HTTP method. Middleware registered for one router, prefix, or method does not establish policy coverage for another.
- Inspect middleware order and how the authenticated identity is attached to the request. Treat route parameters and ordinary request fields as caller-controlled.
- Follow the handler into the data or service layer. Look for server-derived scope on the specific object or operation. Check that a denied request ends the path before the handler or sensitive operation.
- Establish separately how access applies to lists, individual records, and writes, even if they use the same router.

[Using Express middleware](https://expressjs.com/en/guide/using-middleware/)
