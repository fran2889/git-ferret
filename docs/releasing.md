# Releasing

release-please is the only release path. It runs on pushes to `main`, opens a release pull request
from Conventional Commits, and publishes the draft release when that pull request is merged. Do not
hand-edit versions, tags, or `.release-please-manifest.json`.

## Publishing a release

1. Merge the release-please pull request, for example `chore(main): release 0.2.0`.
   release-please creates the `vX.Y.Z` tag and a draft GitHub release.
2. The `Release Please` workflow builds the wheel and sdist, checks them with `twine`, attaches
   them to the draft, and publishes the release.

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
