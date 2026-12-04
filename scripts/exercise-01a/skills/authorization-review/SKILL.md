---
name: authorization-review
description: Review code for missing resource, tenant, or operation authorization. Use when tracing requests from identity establishment through a protected read or write in Django or Express.
---

1. Identify the server-established identity, the resource and action, and the applicable policy.
2. Trace selectors from the request to the protected operation. Check where permissions are enforced and whether the check applies to the selected object and specific action.
3. Review alternate routes, bulk operations, and background handlers within the supplied scope. Treat unpredictable object identifiers as defense in depth. Every request still requires authorization.
4. Report the applicable policy, the evidence in code, and what remains unknown. Review only the application and files supplied for the task.

Read the reference that applies to the observed framework.

- [Django authorization](references/django.md)
- [Express authorization](references/express.md)
