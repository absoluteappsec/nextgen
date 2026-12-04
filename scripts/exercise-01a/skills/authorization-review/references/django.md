# Django authorization

- Trace the URL pattern to its view and inspect decorators, mixins, and the queryset actually used for the operation.
- `login_required` establishes that access requires a logged-in user. Check the separate policy that permits the specific view or object.
- With Django's default authentication backend, model-level permissions do not implement per-object policy. For private data, look for a queryset scoped to the authenticated user's permitted tenant, ownership, or membership, or an explicit object-level check before the read or write.
- Trace create, update, delete, list, and bulk paths separately. Verify where owner or tenant membership is established on the server.

[Using the Django authentication system](https://docs.djangoproject.com/en/5.2/topics/auth/default/)
