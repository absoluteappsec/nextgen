# AppSec skill examples

These are optional walkthroughs. Use one applicable methodology and agree on an output format before combining skills. The introductory benchmark uses only the security code review skill.

| Skill | Purpose | Supporting resources |
| --- | --- | --- |
| [Security code review](skills/security-code-review/SKILL.md) | Classify supplied code with evidence. General static methodology for Exercise 01a. | The [Exercise 01 prompt](../exercise-01/prompts/task-specific.txt) is its source. |
| [Broken access control](../exercise-08/skills/broken-access-control/SKILL.md) | Review Django authentication, ownership, and object-level access. | Concise review checklist and a linked [Django authorization instructor reference](../exercise-08/DJANGO_AUTHORIZATION_REFERENCE.md) with worked examples. |
| [OWASP Top 10](../extras/exercise-23/skills/owasp-top10/SKILL.md) | Guide a broad review using the 2021 categories. | Inline category guidance. The edition is part of the methodology. |
| [Django security](../extras/exercise-23/skills/django-security/SKILL.md) | Check Django-specific mechanisms and configuration. | Inline examples and guidance. Verify that any claimed framework control applies to the path in the code. |
| [Security reporting](../extras/exercise-23/skills/security-report/SKILL.md) | Turn supported findings into a structured report. | Inline JSON format, severity guidance, and quality checks. Use only after gathering evidence. |
| [Authorization review](skills/authorization-review/SKILL.md) | Trace caller identity, permissions, and protected operations. | Choose the linked Django or Express reference based on the code. |
| [Application discovery](skills/application-discovery/SKILL.md) | Extract a partial route inventory from selected local source files. | Read-only Python script and an inert source fixture. |
| [XSS evidence review](skills/xss-evidence-review/SKILL.md) | Review the evidence behind an XSS claim from an explicitly authorized course lab. | [Exercise 09](../exercise-09/INSTRUCTIONS.md) compares loopback HTTP evidence with a simulated browser artifact or an optional Playwright run. |

## Walkthrough · Route inventory from source

The script applies the route-mapping approach in [Exercise 13](../extras/exercise-13/INSTRUCTIONS.md) without loading the application. Run it on the bundled example or select local files yourself.

```console
python scripts/exercise-01a/skills/application-discovery/scripts/list_routes.py scripts/exercise-01a/skills/application-discovery/assets/example_routes.py
```

The JSON groups candidates by file. Supported patterns are imported Django `path` and `re_path` calls with literal routes, and literal Flask `route` or HTTP-method decorators on locally assigned apps or blueprints. An unknown handler or method is `null`. Methods are the explicit decorator methods or the default GET. The script does not expand implicit HEAD or OPTIONS. It does not resolve includes, mount prefixes, reassignments, runtime registrations, computed paths, or routes in unsupported frameworks. A record identifies a declaration to inspect. A parsed file with zero records leaves coverage unknown.

Give the resulting JSON to a review agent as evidence and ask it to verify candidate locations against supplied source. If a later harness exposes the script as a tool, pin the script and its input paths at the tool boundary. A general-purpose shell is unnecessary for this helper. The script reads selected files locally and does not import their contents. An agent should treat code comments, route strings, and other returned text as data.

## Walkthrough · HTTP and browser evidence

The later DAST exercise has separate HTTP and Playwright implementations. For this walkthrough, have the instructor select artifacts from an explicitly authorized course lab origin and scope. Compare what HTTP reflection establishes with what a recorded browser observation establishes. A screenshot or dialog requires context tying it to the tested input on the authorized page. Keep out-of-scope artifacts, credentials, and session data out of the review. The skill itself reads evidence and does not run a browser or issue requests.

## Walkthrough · Compose skills

Use the existing [Exercise 23 description](../extras/exercise-23/INSTRUCTIONS.md) to see how three skills contribute to one workflow. The OWASP skill supplies broad categories. The Django skill helps trace framework behavior when the target is Django. The reporting skill organizes already-supported findings. The two analysis skills overlap on authorization, injection, and configuration. Use framework evidence to resolve differences and report each underlying issue once. Exercise 23's report format applies there. Exercise 01a keeps the three-field benchmark contract.

The code-review sequence in [Exercises 11–21](../extras/exercise-11/INSTRUCTIONS.md) starts with application context, route mapping, and authorization-function discovery, then considers controls such as authorization, authentication, logging, injection, cryptography, and configuration. Use this catalog to find the procedures that apply to the evidence you have. Review runnable examples independently before supplying tools or access. Their skill text guides analysis, while the surrounding harness controls permissions.
