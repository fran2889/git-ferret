# PyPI publishing

release-please is the only release path. It runs on pushes to `main`, opens a release pull request
from Conventional Commits, and publishes the draft release when that pull request is merged. Do not
hand-edit versions, tags, or `.release-please-manifest.json`.

## Publishing a release

1. Merge the release-please pull request, for example `chore(main): release 0.2.0`.
   release-please creates the `vX.Y.Z` tag and a draft GitHub release.
2. The `Release Please` workflow builds the wheel and sdist, checks them with `twine`, smoke-tests
   the wheel, attaches the artifacts to the draft, and publishes the release.

The workflow verifies that the tag names the commit it checked out before it builds anything. A tag
for an earlier commit fails the run instead of attaching artifacts to the wrong release.

## Recovering a failed release build

A failed `Release Please` run is not retried. The build steps only run when release-please creates a
release in that run, so a re-run after the draft already exists does not rebuild its assets or
repair the draft. If the first run failed before release-please created the draft, a re-run can
still create it and build the assets.

If the run fails before the release is published, the draft can be left with missing or partial
assets. Roll forward instead:

1. Delete only the draft GitHub release:
   `gh release delete vX.Y.Z --yes`. Do not pass `--cleanup-tag`.
2. Fix the problem on `main` with a commit that increments the release-please version. A commit that
   does not bump it does not open the next release pull request. See
   [release-please: releasable units](https://github.com/googleapis/release-please#release-please-bot-does-not-create-a-release-pr-why).
3. Merge the next release pull request when it appears. It bumps to the next version.

The release-please config sets `force-tag-creation`, so the tag exists while the release is a draft.
The `Protect release tags` ruleset makes every `v*` tag immutable: it cannot be deleted or moved.
release-please uses the tag to find the previous release
([how release-please determines the previous release](https://github.com/googleapis/release-please/blob/main/docs/troubleshooting.md#how-does-release-please-determine-the-previous-release)),
so the next release covers only newer commits. Do not change the tag ruleset.

If the build and asset upload succeeded and only the final publish failed, the assets are already
attached. Publish the draft from the Releases page, or run `gh release edit vX.Y.Z --draft=false`,
instead of rolling forward.

If the run failed the tag check, the draft has no assets and the tag names the earlier commit.
Delete only the draft and roll forward. Do not upload assets built from a different commit to that
tag.

## Publishing to PyPI

Publishing to PyPI is not automatic. The workflow exists at
`.github/workflows/publish-to-pypi.yml`, but it runs only when a person dispatches it with a release
tag. That is the step that stays manual until the project decides to publish.

To enable it:

1. On PyPI, add a trusted publisher for `git-ferret`: owner `fran2889`, repository `git-ferret`,
   workflow `publish-to-pypi.yml`, environment `pypi`. Until the project exists on PyPI, register a
   pending publisher from your account's Publishing settings instead; the first successful publish
   converts it into a normal publisher. A pending publisher does not reserve the name, so set it up
   only when you are ready to publish.
2. In the GitHub repository, create an environment named `pypi` and restrict deployments to `main`
   and `v*` tags, so a dispatch from a side branch fails at the environment gate. It has no required
   reviewers. There is no stored token; the workflow uses OpenID Connect.
3. From `main`, dispatch **Publish to PyPI** and enter the tag of a published GitHub release, for
   example `v0.2.0`. Dispatching from a side branch fails at the environment gate.

The workflow checks the tag format in a `verify-release` job before the `pypi` environment is
deployed, and runs for the same tag are serialized so two dispatches cannot publish at once. It then
downloads the artifacts already attached to the published GitHub release. A draft release is
invisible to the job's `contents: read` token, so a draft or missing release fails at the download;
publish the release first. The artifacts are not rebuilt, so what reaches PyPI is what was tested on
GitHub.

## Failure handling

- A run that fails with an environment protection error before its first step was not dispatched
  from `main` or a `v*` tag. Dispatch it from `main`.
- A draft or missing release makes the artifact download fail. Publish the release first; the
  workflow never rebuilds artifacts.
- A publish is not retried. PyPI rejects a second upload of the same version, so a failed publish is
  recovered by rolling forward to a new version, not by re-dispatching the same tag. A failed release
  build is handled as described in
  [Recovering a failed release build](#recovering-a-failed-release-build).

Once PyPI publishing is live, switch the primary install instruction in the README to
`uv tool install git-ferret`; keep the checkout path for contributors.
