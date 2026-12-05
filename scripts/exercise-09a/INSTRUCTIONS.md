# Exercise 09a · Contextual Software Composition Analysis

**Instructor demonstration · about 5 minutes.** Use Python 3.12 and the pinned course environment. From the repository root, run:

```console
python scripts/exercise-09a/composition_analysis.py
```

1. Review the [synthetic manifest](fixtures/manifest.json) and the [fictional teaching advisory](fixtures/advisory.json). Python uses the pinned `packaging` library to normalize PyPI names and compare the named dependency's version against `>=1.4,<1.5` using PEP 440. This fixture covers final releases and one named package. It performs no dependency resolution, package imports, or advisory lookup.
2. Expect two affected versions and one unaffected version. The report cites the manifest entry and advisory. Check the advisory prerequisites against each `usage_source`. The upload worker processes caller-supplied archives with link preservation enabled and meets the fictional conditions. The startup-only snapshot lacks routing and extraction configuration, so exposure is unresolved. The updated worker retains the same usage but is outside the affected range for this advisory.
3. Run the optional model comparison with the course Bedrock and dotenv setup:

```console
python scripts/exercise-09a/composition_analysis.py --model
```

The optional comparison defaults to Nova Micro (`us.amazon.nova-micro-v1:0`). For a course account in a supported EU source region, add `--model-id eu.amazon.nova-micro-v1:0`. [Nova Micro model card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-nova-micro.html)

Python assesses the affected range first. The model only assesses the two affected deployments and cites application evidence. Compare its decisions to the independently readable [answer key](fixtures/ground_truth.json). The agreement denominator includes all affected deployments, including failed or invalid responses. The unaffected deployment has no exposure assessment for this advisory. Affected versions can have unresolved exposure. Even evidence of exposure to the fictional behavior has a specific scope and does not demonstrate runtime exploitability.

<details>
<summary>Instructor notes</summary>

Allow one minute for the range match, two minutes for comparing the usage and configuration excerpts, and two for inspecting model decisions or the offline answer key. Ask what additional artifact would help resolve the startup snapshot, and why the same call in the updated worker leads to a different conclusion for this advisory. The dataset contains three synthetic deployments and one fictional advisory. Use the local version assertions and answer key if the model is unavailable.

One instructor model run makes two Bedrock requests. Students can follow the version assertions and answer key locally during the demonstration.

</details>
