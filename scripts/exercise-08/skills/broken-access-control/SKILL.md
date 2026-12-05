---
name: broken-access-control
description: "Review OWASP 2025 A01 Broken Access Control in Django and fixture-style request handlers by tracing authorization along the registered request path."
license: MIT
metadata:
  author: absoluteappsec
  version: "1.1"
---

# A01:2025 Broken Access Control

1. Identify the caller, protected resource or operation, and the policy that should apply. Keep application assumptions explicit.
2. Follow the actual route, middleware, decorators, view, and resource lookup or mutation. Check whether each control runs on this path and whether denial stops the operation.
3. Check authentication and authorization separately. Global login establishes identity. A URL prefix or UUID does not grant permission. A control attached to another route has no bearing on this route.
4. For Django, inspect per-view decorators and mixins, DRF permission classes and object checks, queryset scoping for reads and lists, server-derived ownership for creates, and permission checks for mutations. Each pattern depends on how the view is registered and invoked.
5. Check role-gated operations and any client-supplied ownership fields where applicable. Explain why a boundary is absent before skipping a check. Mark it unknown when information is missing.
6. Cite the precise route and code evidence. Recommend server-side checks that enforce the expected object or operation permission. Classify unresolved cases separately from findings supported by static evidence.

## References

- https://owasp.org/Top10/2025/A01_2025-Broken_Access_Control/
- CWE-639, Authorization Bypass Through User-Controlled Key
- CWE-862, Missing Authorization
