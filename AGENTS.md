# Course pull requests

For every pull request, check both student instructions and instructor notes for each exercise the change affects. Shared changes can affect downstream exercises.

- Review the student workflow from setup and exact commands through expected outputs, comparison steps, and interpretation.
- Review the instructor walkthrough, including timing, discussion prompts, and any reference results or limitations that the change affects. Instructor notes may be in the exercise's `INSTRUCTIONS.md`.
- Update the relevant instructions when the workflow or teaching guidance changes. Record the affected files or a brief reason no update is needed for each audience in the PR's **Student and instructor instructions** section.

Use [.github/pull_request_template.md](.github/pull_request_template.md) when drafting PRs through the GitHub CLI or API as well as the web interface.

## Classroom model choices

- Treat each exercise's default model and inference profile as deliberate. Preserve them when modifying an exercise unless the model is unavailable, the task changes, or a comparison supports a better choice. Keep the model fixed when students are comparing prompts, evidence, or workflows.
- For new models or defaults, compare candidates on the exercise's own fixtures under matching conditions. Choose the lowest-cost option that reliably meets the teaching objective. Check the quality and validity of its answers, latency, and access from the course's Bedrock region.
- Estimate usage for a typical class of 30–40 students. Account for calls per run, likely repetitions, measured token usage when available, and students starting together. Record the rationale, comparison results, and unverified assumptions in the PR or instructor notes.
