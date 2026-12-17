# Update button instead of update pop-ups

## Why

Cat Type currently interrupts the person with a pop-up (the Sparkle-style
prompt on macOS, a Yes/No box on Windows and Linux) whenever its daily check
finds a new release. The person wants updating to be on their terms: Cat Type
quietly notices a new version, shows an **Update** button, downloads when
asked, and then offers **Restart to update** so they pick the moment the cat
disappears.

The check also stops using the GitHub REST API, which rate-limits anonymous
callers (60 requests per hour per IP) and fails often in practice.

## Goals

- No update pop-up or dialog, ever, from an automatic check.
- A quiet background check that never uses `api.github.com`.
- When a newer stable release exists: an Update button in Settings → Updates
  and an "Update to Cat Type X.Y.Z" item in the tray menu.
- Clicking Update downloads, verifies and prepares the new version in the
  background while the person keeps working.
- When ready, the button becomes **Restart to update**; clicking it quits,
  installs and reopens the new version (the existing installer/helper
  handoff on every platform).

## Non-goals

- Installing automatically on quit.
- Cancelling a download in progress.
- Reusing a download across launches (a quit before Restart throws the
  prepared copy away; the next Update downloads again).
- Changing the installers or helpers themselves (Inno `/AUTOUPDATE=1`, the
  macOS helper, the Linux helper script).

## Anti-goals

- Anything that takes focus or keystrokes from the app the person is typing
  in.
- Showing the Update button for a release whose files for this platform are
  not uploaded yet (a button that then fails is worse than no button).
- Weakening verification: the SHA-256 check against `SHA256SUMS.txt` stays.

## Approaches considered

1. **Download in the background, then Restart** (chosen by the person).
   Update downloads, verifies and runs the slow prepare step (macOS disk
   image copy and signature checks, Linux staging) while Cat Type keeps
   running. Restart only does the fast handoff and quits. The person chooses
   when the cat disappears.
2. **One click updates and restarts.** The current install flow without the
   prompt. Simpler, but Cat Type vanishes mid-task with no say in the timing.

## Release discovery without the API

- Request `https://github.com/fungusta/cat-type/releases/latest` and read the
  redirect target (`…/releases/tag/vX.Y.Z`) without downloading the page
  body. The tag gives the version. `/releases/latest` only ever points at the
  newest published, non-prerelease release, so the API's draft/prerelease
  checks come for free.
- If that version is newer than `APP_VERSION`, fetch
  `https://github.com/fungusta/cat-type/releases/download/vX.Y.Z/SHA256SUMS.txt`
  (bounded by the existing `MAX_METADATA_BYTES`) and require exactly one
  well-formed entry for this platform's package name. Only then is the update
  "available". The checksum text is kept with the update so the download
  doesn't fetch it again.
- Package URL: `…/releases/download/vX.Y.Z/<package name>`. Asset sizes are
  no longer known in advance: the download uses the server's Content-Length
  when present, refuses anything above `MAX_PACKAGE_BYTES` (declared or
  received), and still requires the SHA-256 match. HTTPS-only final URLs stay
  enforced.
- Tags that are not `vX.Y.Z`, or a redirect that does not land on a
  `/releases/tag/` path of this repository, are errors.

## Behaviour

Cadence is unchanged: a check about 2 seconds after launch, then the hourly
timer gated to once every 24 hours by `UpdateStateStore.is_due`; "Check for
updates" still checks on demand. Automatic checks never open any window.

States, shown in Settings → Updates (status line plus one primary button,
"Open release page" stays beside it) and in the tray:

| State | Settings button | Status line | Tray item |
|---|---|---|---|
| Nothing known / up to date | Check for updates | Cat Type is up to date. (or the last message) | hidden |
| Checking | Check for updates (disabled) | Checking for updates… | hidden |
| Available | **Update to X.Y.Z** (accent) | Cat Type X.Y.Z is available. | Update to Cat Type X.Y.Z |
| Downloading / preparing | Updating… (disabled) | Downloading update… 42% / Verifying… / Preparing… | Downloading Update… (disabled) |
| Ready | **Restart to update** (accent) | Cat Type X.Y.Z is ready. Restart to finish updating. | Restart to Update |
| Failed | **Update to X.Y.Z** (retry) | Update failed: … | Update to Cat Type X.Y.Z |
| Can't self-install (source run, protected Linux folder, macOS outside a writable location) | Check for updates | Cat Type X.Y.Z is available. <reason> | hidden |

- Restart: `installer.start(prepared)`, record the install attempt (existing
  `record_install_attempt`, so a failed swap is still reported on next
  launch), then the existing `shutdown()`. The helper/installer reopens the
  new version.
- Quitting while Ready, or while preparing: discard the prepared copy with the
  installer's existing `discard`.
- A background check that runs while an update is Available, Downloading or
  Ready does not reset the state; if it finds an even newer version while
  merely Available, the button moves to that version.
- When the download becomes Ready, one notification ("Cat Type X.Y.Z is
  ready — restart to update") through the existing `post_notice`/tray
  notification path. *(My call: the person may have closed Settings after
  clicking Update.)*

## Removed

- `update_prompt.py` (`MacUpdatePrompt`) and the prompt factory, focus and
  activation-policy plumbing that exists only for it.
- `_confirm_available_update` (the `messagebox.askyesno`).
- "Skip this version" and "Remind me later": with no pop-up there is nothing
  to skip; `skipped_version` state is ignored and no longer written.
- Their tests, replaced by tests of the new states.

## Constraints

- `settings_window.py` has unrelated in-progress work on the `advert-workday`
  branch; this change is built on `feature/update-button` from `main` and
  touches the Updates card only, to keep the eventual merge small.
- Worker threads still talk to the Tk thread only through `UpdateEvent`s on
  `update_events`; operation ids still guard against stale events.

## Left to the builder

- How to read the redirect target without a body (e.g. a non-following
  redirect handler) and the exact shape of the new `AvailableUpdate`.
- How the state is held in `CatTypeApp` (an enum or small dataclass) and how
  the settings window is told about it (extending `set_update_status` or a new
  method).
- Exact wording of the tray labels within the table's intent.
