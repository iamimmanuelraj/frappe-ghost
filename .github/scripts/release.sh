#!/usr/bin/env bash
# Sets the app's version, tags it and publishes a GitHub release, so the version
# in presence/__init__.py (what `bench version` and the apps list show), the tag
# and the release always match. Run by .github/workflows/release.yml.
#
# Expects, in the current directory, a checkout of the default branch (for the
# release notes) and, in ./target, a full checkout of the release branch.
#
# Environment:
#   BRANCH    release branch, version-16 or version-15
#   BUMP      keep (release the version already set), patch or minor
#   VERSION   optional exact version, such as 16.1.0; overrides BUMP
#   LATEST    true to mark the release as the latest one
#   DRY_RUN   true to change nothing on GitHub and only print what would happen
#   GIT_NAME, GIT_EMAIL  author of the version commits
set -euo pipefail

VERSION_FILE=presence/__init__.py
DEFAULT_BRANCH=$(git rev-parse --abbrev-ref HEAD)

read_version() {
	sed -n 's/^__version__ = "\(.*\)"$/\1/p' "$1/$VERSION_FILE"
}

write_version() {
	sed -i "s/^__version__ = \".*\"$/__version__ = \"$2\"/" "$1/$VERSION_FILE"
}

fail() {
	echo "::error::$*"
	exit 1
}

run() {
	if [ "${DRY_RUN:-false}" = "true" ]; then
		echo "dry run: $*"
	else
		"$@"
	fi
}

major_of_branch=${BRANCH#version-}
current=$(read_version target)
[ -n "$current" ] || fail "No __version__ in $VERSION_FILE on $BRANCH"
[[ $current =~ ^([0-9]+)\.([0-9]+)\.([0-9]+)$ ]] || fail "$BRANCH declares $current, which is not a MAJOR.MINOR.PATCH version"
cur_major=${BASH_REMATCH[1]} cur_minor=${BASH_REMATCH[2]} cur_patch=${BASH_REMATCH[3]}
[ "$cur_major" = "$major_of_branch" ] || fail "$BRANCH declares $current, which is not a $major_of_branch.x version"

if [ -n "${VERSION:-}" ]; then
	new=$VERSION
	[[ $new =~ ^([0-9]+)\.([0-9]+)\.([0-9]+)$ ]] || fail "$new is not a MAJOR.MINOR.PATCH version"
	[ "${BASH_REMATCH[1]}" = "$major_of_branch" ] || fail "$new is not a $major_of_branch.x version, so it can't be released from $BRANCH"
	if [ "$(printf '%s\n%s\n' "$current" "$new" | sort -V | tail -1)" != "$new" ]; then
		fail "$new is lower than $current, the version $BRANCH declares now"
	fi
else
	case "${BUMP:-keep}" in
		keep) new=$current ;;
		patch) new="$cur_major.$cur_minor.$((cur_patch + 1))" ;;
		minor) new="$cur_major.$((cur_minor + 1)).0" ;;
		*) fail "Unknown bump: $BUMP (use keep, patch or minor)" ;;
	esac
fi
tag="v$new"

if gh release view "$tag" > /dev/null 2>&1; then
	fail "Release $tag already exists. Pick patch or minor to release a new version."
fi
if git ls-remote --exit-code --tags origin "refs/tags/$tag" > /dev/null; then
	fail "Tag $tag already exists. Pick patch or minor to release a new version."
fi

git config --global user.name "$GIT_NAME"
git config --global user.email "$GIT_EMAIL"

if [ "$new" != "$current" ]; then
	echo "Setting $BRANCH from $current to $new"
	write_version target "$new"
	git -C target commit --quiet -am "chore: Release $new"
	run git -C target push origin "HEAD:$BRANCH"

	# The default branch carries the newest line's code too, so keep its version
	# in step when it is on the same major.
	default_version=$(read_version .)
	if [ "$DEFAULT_BRANCH" != "$BRANCH" ] && [ "${default_version%%.*}" = "$major_of_branch" ]; then
		echo "Setting $DEFAULT_BRANCH from $default_version to $new"
		write_version . "$new"
		git commit --quiet -am "chore: Release $new"
		run git push origin "HEAD:$DEFAULT_BRANCH"
	fi
fi
sha=$(git -C target rev-parse HEAD)

notes=".github/release-notes/$tag.md"
if [ -f "$notes" ]; then
	notes_args=(--notes-file "$notes")
else
	notes_args=(--generate-notes)
fi
run gh release create "$tag" \
	--target "$sha" \
	--title "Presence $new for Frappe v$major_of_branch" \
	--latest="${LATEST:-false}" \
	"${notes_args[@]}"

echo "version=$new" >> "${GITHUB_OUTPUT:-/dev/null}"
echo "sha=$sha" >> "${GITHUB_OUTPUT:-/dev/null}"
if [ "${DRY_RUN:-false}" = "true" ]; then
	summary="Dry run: would publish Presence $new ($tag) from $BRANCH at $sha. Nothing was pushed or published."
else
	summary="Published [Presence $new](${GITHUB_SERVER_URL:-https://github.com}/${GITHUB_REPOSITORY:-}/releases/tag/$tag) from $BRANCH at $sha."
fi
echo "$summary"
echo "$summary" >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
