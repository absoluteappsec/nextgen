# Course pull requests

For every pull request, check both student instructions and instructor notes for each exercise the change affects. Shared changes can affect downstream exercises.

- Review the student workflow from setup and exact commands through expected outputs, comparison steps, and interpretation.
- Review the instructor walkthrough, including timing, discussion prompts, and any reference results or limitations that the change affects. Instructor notes may be in the exercise's `INSTRUCTIONS.md`.
- Update the relevant instructions when the workflow or teaching guidance changes. Record the affected files or a brief reason no update is needed for each audience in the PR's **Student and instructor instructions** section.

Use [.github/pull_request_template.md](.github/pull_request_template.md) when drafting PRs through the GitHub CLI or API as well as the web interface.

## Classroom model choices

When you create or modify a course exercise, apply these instructions:

- Preserve the exercise's selected default model and Bedrock inference profile through refactors, prompt changes, and shared helper migrations. Change the default only when the user asks, the current choice is unavailable, or a task-specific comparison supports the change. Keep the model fixed when the lesson compares prompts, evidence sources, or workflows.
- Avoid arbitrary output token caps such as copying `max_tokens=256` from Exercise 00a's `baseline_eval.py`. Set an explicit cap only when the exercise needs one, verify on its fixtures that complete responses fit, and document why the cap was chosen. Keep the cap fixed across runs that compare prompts, evidence sources, or workflows.
- When selecting a model for a new exercise or proposing a replacement, test candidates on the exercise's own fixtures under matching conditions. Choose the lowest-cost candidate that reliably meets the teaching objective. Check answer quality, valid output rate, latency, and access from the course's Bedrock region.
- Estimate usage for a typical class of 30–40 students. Include calls per run, likely repetitions, measured token usage when available, and students starting together. Record the chosen model and profile, the rationale, and any unverified assumptions in the PR or instructor notes.
