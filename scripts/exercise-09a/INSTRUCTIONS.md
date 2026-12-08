# Exercise 09a · Review a dependency advisory in context

**Five-minute instructor demo.** Check a version range, then decide what the application evidence says about exposure.

## 1. Check the versions

From the repository root, run:

```console
python scripts/exercise-09a/composition_analysis.py
```

The report compares three synthetic deployments with a [fictional advisory](fixtures/advisory.json). Expect two versions inside the affected range and one outside it.

## 2. Read the usage evidence

Open the file listed under each deployment's `usage_source`, relative to this exercise. Which worker meets the advisory's conditions? What is missing from the startup-only snapshot? Why is the updated worker outside this advisory even though it retains the same usage? Check your decisions against the [answer key](fixtures/ground_truth.json).

## Optional model comparison

With [CheaperInference configured](../../README.md#cheaperinference-classroom-setup), run:

```console
python scripts/exercise-09a/composition_analysis.py --model
```

`glm-5.3-flash` reviews the two deployments inside the range. Compare its evidence and decisions with the answer key. Agreement includes both affected deployments, even if an answer fails validation.

<details>
<summary>Instructor notes</summary>

Spend one minute on the range check, two on usage, and two on model decisions or the answer key. Ask which deployment needs another artifact before drawing an exposure conclusion. The optional run makes two calls.

</details>
