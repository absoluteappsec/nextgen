# Exercise 22 dataset review

The original tournament embedded five unversioned cases. The two retained examples have stable IDs in the new development manifest. Exercise 00a’s existing version and IDs are preserved as the regression set. All source snippets are instructional text that the harness does not import or execute.

| Original case | Review and disposition |
| --- | --- |
| Deactivate arbitrary user | Keep as vulnerable, CWE-639, under a scoped object authorization test. The authority of the custom capability was unstated. The revised example makes ordinary capability holders, validated IDs, and CSRF-protected POST explicit to isolate the object check. |
| Read authenticated profile | Keep as non-vulnerable for access control under explicit server identity, serialization, and cache assumptions. The original label did not establish `to_dict()` excludes other secrets or a shared cache respects identity. |
| Transfer funds | Retire from binary scoring. A race is plausible when concurrent balance checks and updates lack atomicity. The original snippet also accepts negative floating-point amounts and lacks several account invariants. An overall positive would conceal which problem was identified. |
| Ping utility | Retire the original negative. An argument vector limits shell interpretation, but leading hyphens are allowed by the regex and can affect option parsing depending on the implementation. The snippet also omits imports and network egress assumptions. |
| Admin-supplied SQL | Retire the blanket CWE-89 label. The entire SQL statement is intentional caller input, and the example leaves privilege, intended capability, data scope, and auditing unstated. A reviewed label would require deciding who is authorized to execute which queries. |

The held-out set covers application cache partitioning, logging minimization and replay resistance. Its fixed assumptions support independent static review. The cache classification uses [CWE-524](https://cwe.mitre.org/data/definitions/524.html) and the signed receipt classification uses [CWE-294](https://cwe.mitre.org/data/definitions/294.html). These fixtures were written for this exercise after the earlier prompt and skill exercises. The public repository can expose them to models or readers.

The calibration JSON contains hand-authored answers and reference grades. It grades the explanation against each case’s stated scope. One case explicitly preserves a supported static finding while leaving stronger impact claims unresolved. A correct label with the wrong CWE or causal reasoning can still score 0 for quality. The key covers a few intentionally different failure modes and has no statistical claim about real-world judge accuracy.
