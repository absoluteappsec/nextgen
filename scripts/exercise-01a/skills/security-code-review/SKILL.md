---
name: security-code-review
description: Review supplied source code and application assumptions for security weaknesses, including broken access control and injection. Use when asked for a code-supported vulnerability classification.
---

1. Identify the caller, the trust boundaries, and the protected data or sensitive operations.
2. Trace caller-controlled inputs to those resources or operations. Distinguish them from server-established identity and permissions.
3. Follow the security controls on the relevant path. For access control, check whether the caller is authorized for the specific resource or operation. For injection, check whether untrusted input becomes part of an interpreted instruction or stays data.
4. Decide whether the supplied code and assumptions establish a vulnerability. Do not assume an unshown control protects the path or invent application behavior to make a vulnerability possible.
5. Give a concise reason that identifies the relevant code or control and connects it to the outcome.
