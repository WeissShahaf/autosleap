# Notes on plan version 5

These notes go with [PLAN.md](PLAN.md). Written 27.12.2026.

**What should I change in version 5?** The plan card came back declined without a comment, so I've stopped there. Nothing has been built or changed in the repo.

These are the parts that are new, in case one of them is the reason:

1. **A model library replaces the CSV.** You add a model once. A top-down model's two folders become one entry, so both are always passed to SLEAP. The type and keypoints are read from the model's own files.
2. **The library keeps its own copy of each model.** Runs would still work if the original folder moves or the server is offline, but it uses more disk space. The alternative is to store only the location.
3. **Each model loads once per batch**, not once per video. In my test, a 20-frame video took 6.6 seconds, and only 0.6 of that was prediction [proof: test run on CPU]. Reusing a loaded model gave identical results for top-down, bottom-up and old UNet sample models [proof: 6 test runs]. The gain on your GPU is {unverified}.
4. **Your full list is in**, and each of the eight bugs gets its own automatic test.
5. **The mock-up now comes first**, before the uv setup. Approving the plan would also have started it.
