# Update Button Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace update pop-ups with an Update → Restart to update button (Settings and tray), and discover releases through the github.com releases link instead of the rate-limited REST API.

**Architecture:** `auto_update.UpdateService.check` follows the `/releases/latest` redirect with a HEAD request to learn the tag, then reads that release's `SHA256SUMS.txt` to confirm this platform's package and keep its digest. `CatTypeApp` holds one `UpdateUiState` (phase + status + version) that the Settings Updates card and a tray item render; Update downloads, verifies and runs `installer.prepare` on the update worker, Restart runs `installer.start` on the Tk thread and calls the existing `shutdown()`.

**Tech Stack:** Python 3.12, Tkinter, pystray, `urllib.request`, `unittest`.

**Spec:** `docs/superpowers/specs/2026-12-17-update-button-design.md`

## Global Constraints

- No request may go to `api.github.com`.
- Latest-release URL: `https://github.com/fungusta/cat-type/releases/latest`; tag pages: `https://github.com/fungusta/cat-type/releases/tag/<tag>`; files: `https://github.com/fungusta/cat-type/releases/download/<tag>/<name>`.
- Tags are exactly `v` + `MAJOR.MINOR.PATCH` (existing `_VERSION_PATTERN`).
- Limits stay: `MAX_METADATA_BYTES = 1024 * 1024`, `MAX_PACKAGE_BYTES = 256 * 1024 * 1024`, HTTPS-only final URLs, SHA-256 must match.
- Automatic checks never open a window or dialog and never take focus.
- Status copy (exact): `Checking for updates…`, `Cat Type is up to date.`, `Cat Type {v} is available.`, `Downloading update… {n}%` (or `Downloading update…` when the size is unknown), `Verifying Cat Type {v}…`, `Preparing Cat Type {v}…`, `Cat Type {v} is ready. Restart to finish updating.`, `Update failed: {detail}`.
- Settings button copy (exact): `Check for updates`, `Update to {v}`, `Updating…`, `Restart to update`.
- Tray copy (exact): `Update to Cat Type {v}`, `Downloading Update…`, `Restart to Update`.
- Ready notification: title `Cat Type update ready`, message `Cat Type {v} is ready — restart to update.`, identifier `update-ready`.
- Only the Updates card of `settings_window.py` changes (other in-progress work touches that file on another branch).
- Tests run with: `..\..\.venv\Scripts\python.exe -m unittest <module> -v` from the worktree root.

## Review Focus

1. A release is published but `SHA256SUMS.txt` has no line for this platform's package yet → no Update button, no error (Task 1 test `test_check_returns_none_when_checksums_do_not_list_this_platform`).
2. The download server omits Content-Length → download completes and verifies; status reads `Downloading update…` rather than a stuck `0%` (Task 1 `test_download_without_content_length_verifies_digest`, Task 2 `test_progress_without_total_shows_no_percent`).
3. The person quits while the update is being prepared or is Ready → the staged copy is discarded (Linux would otherwise leave a `.new` file beside the executable) (Task 2 `test_shutdown_while_ready_discards_prepared_update`, existing `test_shutdown_during_prepare_returns_promptly_and_discards_it` kept).
4. The hourly automatic check fires while Downloading or Ready → the button and status are left alone and no second download starts (Task 2 `test_automatic_check_is_skipped_while_downloading_or_ready`).
5. Restart's installer launch fails → Cat Type keeps running, the staged copy is discarded, and the button offers `Update to {v}` again (Task 2 `test_restart_failure_discards_and_offers_retry`).

---

### Task 1: Discover releases through the releases link

**Files:**
- Modify: `auto_update.py`
- Test: `tests/test_auto_update.py`

**Interfaces:**
- Produces:
  - `RELEASES_URL = "https://github.com/fungusta/cat-type/releases/latest"` (unchanged name), `RELEASE_TAG_URL_PREFIX = "https://github.com/fungusta/cat-type/releases/tag/"`, `RELEASE_DOWNLOAD_URL_PREFIX = "https://github.com/fungusta/cat-type/releases/download/"`. Delete `GITHUB_LATEST_RELEASE_URL`.
  - `ReleaseAsset(name: str, url: str)` (frozen; `size` removed).
  - `AvailableUpdate(version: str, tag_name: str, html_url: str, package: ReleaseAsset, sha256: str)` (frozen; `checksums` removed, `sha256` is lowercase hex).
  - `UpdateService.check(platform: str, machine: str) -> AvailableUpdate | None`
  - `UpdateService.download_verified(update: AvailableUpdate, progress: Callable[[int, int], None] | None = None) -> Path` — `progress(received, total)` with `total == 0` when the size is unknown.
  - `UpdateStateStore` without `skipped_version`/`skip_version`; it keeps `is_due`, `record_success`, `record_install_attempt`, `take_install_attempt`.

- [ ] **Step 1: Rewrite the check and download tests**

Change `FakeResponse`'s default `url` to `"https://github.com/fungusta/cat-type/releases/tag/v1.1.0"`. Delete tests that exist only for the API payload (draft/prerelease, published_at, asset lists, release-size mismatches, malformed JSON) and the skip-version state tests. Adapt the platform-selection tests to assert on `update.package.name`/`update.package.url`. Add:

```python
def test_check_reads_version_from_latest_release_redirect(self):
    digest = "a" * 64
    opener = FakeOpener([
        FakeResponse(b"", url=TAG + "v1.1.0"),
        FakeResponse(f"{digest}  Cat-Type-Windows-x64.exe\n".encode()),
    ])
    update = UpdateService("1.0.0", opener=opener).check("win32", "AMD64")
    head, sums = (call[0] for call in opener.calls)
    self.assertEqual((head.get_method(), head.full_url), ("HEAD", RELEASES_URL))
    self.assertEqual(sums.full_url, DOWNLOAD + "v1.1.0/SHA256SUMS.txt")
    self.assertEqual(update.version, "1.1.0")
    self.assertEqual(update.html_url, TAG + "v1.1.0")
    self.assertEqual(update.package.url, DOWNLOAD + "v1.1.0/Cat-Type-Windows-x64.exe")
    self.assertEqual(update.sha256, digest)
    self.assertFalse(any("api.github.com" in c[0].full_url for c in opener.calls))

def test_check_returns_none_without_fetching_checksums_when_not_newer(self):
    # final url TAG + "v1.0.0", current "1.0.0" -> None, len(opener.calls) == 1

def test_check_returns_none_when_checksums_do_not_list_this_platform(self):
    # SUMS lists only Cat-Type-Linux-x64.tar.gz, platform win32 -> None (no raise)

def test_check_rejects_redirect_outside_release_tags(self):
    for final in (
        "https://github.com/fungusta/cat-type/releases",
        "https://github.com/someone/else/releases/tag/v9.0.0",
        "http://github.com/fungusta/cat-type/releases/tag/v9.0.0",
        TAG + "v9.0.0-beta",
        TAG + "v9.0.0/extra",
        TAG + "v9.0.0?x=1",
    ):  # each -> assertRaises(UpdateError)

def test_check_rejects_malformed_or_duplicate_checksum_entries(self):
    # duplicate line for the package, and a non-"<64 hex>  <name>" line -> UpdateError

def test_download_without_content_length_verifies_digest(self):
    # package body b"installer", no Content-Length; update.sha256 = sha256(body)
    # -> returns cache_dir / package name with that content; progress calls use total 0

def test_rejects_package_above_max_size_declared_or_streamed(self):
    # with patch.object(auto_update, "MAX_PACKAGE_BYTES", 8):
    #   Content-Length 9 -> UpdateError before reading; no header + 9 bytes -> UpdateError
    #   no .part file left in cache_dir in either case

def test_rejects_package_shorter_than_declared_length(self):
    # Content-Length 20, body 10 bytes -> UpdateError, no partial left

def test_old_skipped_version_state_is_dropped_on_next_write(self):
    # file {"skipped_version": "1.2.0", "last_successful_check": ...}
    # record_install_attempt("1.3.0") -> file has install_attempt and
    # last_successful_check, and no "skipped_version" key
```

(`TAG` and `DOWNLOAD` are the two new module constants.) Keep the existing checksum-mismatch, interrupted-download, HTTPS-redirect, cleanup and state-store tests, adapted to the new dataclasses.

- [ ] **Step 2: Run to see them fail**

Run: `..\..\.venv\Scripts\python.exe -m unittest tests.test_auto_update -v`
Expected: FAIL/ERROR (`ImportError` for `RELEASE_TAG_URL_PREFIX`, then `TypeError` on the new dataclass shapes).

- [ ] **Step 3: Implement in `auto_update.py`**

- `check`: `Request(RELEASES_URL, method="HEAD", headers={"User-Agent": f"Cat-Type/{version}"})`. `urllib` keeps HEAD across redirects (confirmed on 3.12). Read the final URL as `_require_https_final_url` does; it must start with `RELEASE_TAG_URL_PREFIX`; the remainder is the tag, which must fully match `v` + `_VERSION_PATTERN`. Return `None` before any second request if it isn't newer. Then GET `{RELEASE_DOWNLOAD_URL_PREFIX}{tag}/SHA256SUMS.txt` via `_read_bounded(..., MAX_METADATA_BYTES)`.
- Split `_expected_checksum(payload, name) -> str | None`: malformed or duplicate → `UpdateError`, missing → `None` (and `check` returns `None`).
- `download_verified`: the declared Content-Length must be `<= MAX_PACKAGE_BYTES`, received must stay `<= MAX_PACKAGE_BYTES`, and when a length was declared, received must equal it. Report `progress(received, declared or 0)`. Compare the digest with `update.sha256`. Remove `_select_asset`, `_download_checksum` and the size checks in `_validate_download_asset`.
- `UpdateStateStore`: delete `skipped_version`/`skip_version` and drop `"skipped_version"` from every `_preserved_state` call.

- [ ] **Step 4: Run to see them pass**

Run: `..\..\.venv\Scripts\python.exe -m unittest tests.test_auto_update -v`
Expected: OK.

- [ ] **Step 5: Live smoke check (network)**

Run: `..\..\.venv\Scripts\python.exe -c "from auto_update import UpdateService; u=UpdateService('1.0.0').check('win32','AMD64'); print(u.version, u.package.url, len(u.sha256))"`
Expected: the current latest version (e.g. `1.0.65`), a `…/releases/download/v…/Cat-Type-Windows-x64.exe` URL, `64`.

- [ ] **Step 6: Commit**

```bash
git add auto_update.py tests/test_auto_update.py
git commit -m "feat(update): discover releases via the releases link instead of the API"
```

---

### Task 2: Controller — Update, then Restart, with no pop-ups

**Files:**
- Modify: `auto_update.py` (add `UpdateUiState`, extend `UpdateEvent`)
- Modify: `cat_type.py:1576-1760` (protocols, factories), `cat_type.py:1770-1925` (constructor), `cat_type.py:1990-2545` (controller), `cat_type.py:2850-2880` (shutdown), `cat_type.py:3495-3510` (settings wiring)
- Delete: `update_prompt.py`, `tests/test_update_prompt.py`
- Modify: `CatType.spec:36` (remove `"update_prompt"`), `scripts/run_ci_tests.py` (remove `"tests.test_update_prompt"`)
- Test: `tests/test_update_controller.py`

**Interfaces:**
- Consumes: Task 1's `AvailableUpdate`, `UpdateService.check`, `download_verified` (progress total 0 = unknown).
- Produces (in `auto_update.py`):
  - `UpdatePhase = Literal["idle", "checking", "available", "downloading", "ready"]`
  - `@dataclass(frozen=True) class UpdateUiState: phase: UpdatePhase; status: str; version: str | None = None`
  - `UpdateEvent.kind` gains `"ready"` and loses `"install-started"`; a new field `prepared: object | None = None`.
- Produces (on `CatTypeApp`):
  - `update_ui_state: UpdateUiState` (initial `UpdateUiState("idle", "Ready to check for updates.")`)
  - `primary_update_action() -> None`: idle → `check_for_updates(manual=True)`, available → `download_update()`, ready → `restart_to_update()`, other phases → no-op.
  - `download_update() -> None`, `restart_to_update() -> None`
  - `_set_update_ui(state: UpdateUiState) -> None`: stores the state, sets `_update_status = state.status`, calls `settings_window.set_update_state(state)` when Settings is open (Task 3), and calls `self._tray_icon.update_menu()` when there is a tray icon.

- [ ] **Step 1: Rewrite the controller tests**

In `make_app`, drop the `confirm` and `prompt_factory` parameters and their constructor arguments. Drop `skipped`/`skip_version` from `FakeState`. Build `available_update()` with the new `AvailableUpdate(..., sha256="0" * 64)`. Delete the tests that only exist for the prompt, the confirm dialog or skip/later (every test from `test_declining_available_update_performs_no_download` that names confirm, skip, prompt or focus, roughly lines 355-417 and 983-1345). Turn the install-path tests (`test_accepting_…`, `test_verification_and_preparation_statuses_…`, `test_shutdown_winning_…`, `test_start_failure_…`, `test_shutdown_waits_for_start_handoff_…`, `test_success_shutdown_…`, `test_tick_stops_after_install_started_…`) into the Ready/Restart flow below. Add:

```python
def test_automatic_check_finding_update_opens_nothing_and_offers_update(self):
    # FakeService(result=available_update()); patch("cat_type.messagebox") as box
    # check_for_updates(); drain ->
    # update_ui_state == UpdateUiState("available", "Cat Type 1.1.0 is available.", "1.1.0")
    # service.downloads == []; box.method_calls == []

def test_download_update_prepares_and_waits_for_restart(self):
    # after check + drain, download_update(); drain ->
    # installer.prepared has one entry; installer.started == []
    # update_ui_state == UpdateUiState("ready", "Cat Type 1.1.0 is ready. Restart to finish updating.", "1.1.0")
    # app.shutdown (Mock) not called

def test_restart_to_update_starts_installer_records_attempt_and_shuts_down(self):
    # from ready: restart_to_update() -> installer.started == [prepared]
    # state.install_attempt == "1.1.0"; app.shutdown.assert_called_once_with()

def test_restart_failure_discards_and_offers_retry(self):
    # installer.start_error = OSError(...) -> installer.discarded == [prepared]
    # phase "available", status starts with "Update failed: ", shutdown not called

def test_download_error_offers_retry(self):
    # FakeService(download_error=UpdateError("boom")) -> phase "available",
    # status == "Update failed: boom" (via _describe_update_error), installer.prepared == []

def test_progress_without_total_shows_no_percent(self):
    # handle UpdateEvent(op, "progress", received=10, total=0)
    # -> update_ui_state.status == "Downloading update…", phase "downloading"

def test_automatic_check_is_skipped_while_downloading_or_ready(self):
    # put the app in "downloading" (DeferredRunner holds the job), then in "ready";
    # check_for_updates() in each -> service.check_calls unchanged, state unchanged

def test_check_while_available_moves_to_newer_version(self):
    # available 1.1.0, then a manual check returns 1.2.0 -> version "1.2.0", phase "available"

def test_shutdown_while_ready_discards_prepared_update(self):
    # from ready: shutdown() -> installer.discarded == [prepared], installer.started == []

def test_ready_posts_one_notification(self):
    # patch("cat_type.post_notice", return_value=True) as notice; reach ready ->
    # notice.assert_called_once_with("Cat Type update ready",
    #     "Cat Type 1.1.0 is ready — restart to update.", "update-ready", ANY)

def test_primary_update_action_dispatches_by_phase(self):
    # patch check_for_updates / download_update / restart_to_update on the instance;
    # idle -> check_for_updates(manual=True); available -> download_update();
    # ready -> restart_to_update(); checking/downloading -> none called
```

Keep the source-checkout, protected-Linux, stale-generation, daemon-runner, periodic-scheduling, not-due, OS-error-text and install-attempt-on-next-launch tests, updated to assert on `update_ui_state`.

- [ ] **Step 2: Run to see them fail**

Run: `..\..\.venv\Scripts\python.exe -m unittest tests.test_update_controller -v`
Expected: ERROR (`ImportError: UpdateUiState`, unexpected `confirm_update`).

- [ ] **Step 3: Implement**

- Add `UpdateUiState`/`UpdatePhase` and the `UpdateEvent` changes to `auto_update.py`.
- In `cat_type.py`, delete `_default_update_prompt_factory`, `_confirm_available_update`, `_open_update_prompt`, `_on_update_prompt_choice`, `_close_update_prompt`, `_on_update_prompt_closed`, `_make_update_prompt_clickable`, `_activate_for_update_prompt`, `UPDATE_PROMPT_CLICKABLE_DELAY_MS`, the constructor parameters `confirm_update`/`update_prompt_factory`, and `skipped_version`/`skip_version` from `ControllerUpdateState`. Replace every `_set_update_status(...)` with `_set_update_ui(...)` using the phases from the spec table. For a "can't self-install" or check error: phase `idle`. For a download or restart error: phase `available` with the same version.
- `check_for_updates`: an automatic call returns at once when the phase is `downloading` or `ready`; a manual call does nothing in those phases.
- `download_update`: start an operation and run the existing worker body up to `installer.prepare`. Instead of `start`, put `UpdateEvent(op, "ready", update=update, prepared=prepared)`. If the worker sees shutdown or cancel after preparing, it discards. Remove the `"start"` stage from `before_handoff`.
- On `"ready"` (Tk thread): finish the operation. If shutting down, discard `event.prepared`. Otherwise keep `self._ready_update = (update, prepared)`, set the ready state and post the ready notice through a shared `_post_update_notice(title, message, identifier)`, factored out of `_report_failed_update_install`.
- `restart_to_update` (Tk thread): `installer.start(prepared)`, then `record_install_attempt(version)` (ignore its errors), then `shutdown()`. On an exception: discard, set phase `available` with `Update failed: {_describe_update_error(e)}`.
- `shutdown`: discard `_ready_update`'s prepared copy if present (in addition to the existing cancel handling).
- Settings wiring (`cat_type.py:3505`): `on_check_for_updates=self.primary_update_action`, plus `update_state=self.update_ui_state` (the parameter is added in Task 3; until then pass only the callback change).
- Delete `update_prompt.py` and `tests/test_update_prompt.py`; remove `"update_prompt"` from `CatType.spec` and `"tests.test_update_prompt"` from `scripts/run_ci_tests.py`.

- [ ] **Step 4: Run to see them pass**

Run: `..\..\.venv\Scripts\python.exe -m unittest tests.test_update_controller tests.test_auto_update tests.test_ci_runner tests.test_package_smoke -v`
Expected: OK.

- [ ] **Step 5: Commit**

```bash
git add -A auto_update.py cat_type.py update_prompt.py tests/test_update_controller.py tests/test_update_prompt.py CatType.spec scripts/run_ci_tests.py
git commit -m "feat(update): Update then Restart to update, no update pop-ups"
```

---

### Task 3: Settings Updates card follows the update state

**Files:**
- Modify: `settings_window.py` (`__init__` parameters near line 387, `_build_updates_card` at line 3049, new method next to `set_update_status` at line 3914)
- Modify: `cat_type.py` (`_set_update_ui` calls it; settings construction passes `update_state`)
- Test: `tests/test_settings_window.py`

**Interfaces:**
- Consumes: `UpdateUiState` from `auto_update` (Task 2).
- Produces: a `SettingsWindow(..., update_state: UpdateUiState | None = None)` constructor keyword, and `SettingsWindow.set_update_state(state: UpdateUiState) -> None`. `set_update_status` stays for existing callers.

- [ ] **Step 1: Write the failing test** (in the class that holds `test_update_status_changes_live_and_disables_button_while_checking`)

```python
def test_update_state_drives_button_label_style_and_state(self):
    cases = [
        (UpdateUiState("idle", "Cat Type is up to date."), "Check for updates", "normal", False),
        (UpdateUiState("checking", "Checking for updates…"), "Check for updates", "disabled", False),
        (UpdateUiState("available", "Cat Type 1.1.0 is available.", "1.1.0"), "Update to 1.1.0", "normal", True),
        (UpdateUiState("downloading", "Downloading update… 42%", "1.1.0"), "Updating…", "disabled", False),
        (UpdateUiState("ready", "Cat Type 1.1.0 is ready. Restart to finish updating.", "1.1.0"), "Restart to update", "normal", True),
    ]
    button = self.settings_window.check_for_updates_button
    for state, label, enabled, accent in cases:
        self.settings_window.set_update_state(state)
        self.assertEqual(self.settings_window.update_status_text.get(), state.status)
        self.assertEqual(button.cget("text"), label)
        self.assertEqual(str(button.cget("state")), enabled)
        self.assertEqual(button._fill == BUTTON_ACCENT, accent)  # from ui_surfaces

def test_update_state_given_at_construction_is_shown(self):
    # build with update_state=UpdateUiState("ready", "...", "1.1.0")
    # -> button text "Restart to update"
```

- [ ] **Step 2: Run to see it fail**

Run: `..\..\.venv\Scripts\python.exe -m unittest tests.test_settings_window -k update_state -v`
Expected: `AttributeError: 'SettingsWindow' object has no attribute 'set_update_state'`.

- [ ] **Step 3: Implement**

`set_update_state` sets the status text, `_update_checking = phase in {"checking", "downloading"}`, and configures `check_for_updates_button` with the label, `state` and `style=self.primary_button_style` for `available`/`ready` (otherwise `self.secondary_button_style`). If the card isn't built yet, store the state and apply it in `_build_updates_card` (where `set_update_status` is applied today). Then re-run the existing `reflow_update_actions` sizing so a longer label still fits. In `cat_type.py`, `_set_update_ui` calls `set_update_state`, and the settings construction passes `update_state=self.update_ui_state`.

- [ ] **Step 4: Run to see it pass**

Run: `..\..\.venv\Scripts\python.exe -m unittest tests.test_settings_window tests.test_update_controller -v`
Expected: OK.

- [ ] **Step 5: Commit**

```bash
git add settings_window.py cat_type.py tests/test_settings_window.py
git commit -m "feat(update): Settings Updates button shows Update and Restart to update"
```

---

### Task 4: Tray menu item

**Files:**
- Modify: `cat_type.py` (`_start_tray` at line 3381, the event loop at line 2946)
- Test: `tests/test_update_controller.py`

**Interfaces:**
- Consumes: `update_ui_state`, `primary_update_action()` (Task 2).
- Produces: `CatTypeApp._update_menu_label(item: object) -> str`, `CatTypeApp._update_menu_visible(item: object) -> bool`, `CatTypeApp._update_menu_enabled(item: object) -> bool`, and the `AppEvent` kind `"update-action"`.

- [ ] **Step 1: Write the failing tests**

```python
def test_tray_update_item_follows_phase(self):
    expected = {
        "idle": (False, None), "checking": (False, None),
        "available": (True, "Update to Cat Type 1.1.0"),
        "downloading": (True, "Downloading Update…"),
        "ready": (True, "Restart to Update"),
    }
    for phase, (visible, label) in expected.items():
        app.update_ui_state = UpdateUiState(phase, "", "1.1.0")
        self.assertEqual(app._update_menu_visible(None), visible)
        if label: self.assertEqual(app._update_menu_label(None), label)
    # enabled only for available/ready

def test_update_action_event_runs_primary_update_action(self):
    # app.events.put(AppEvent("update-action", 0.0)); run the event-drain part of _tick
    # (use the harness test_behavior uses for "toggle") -> primary_update_action called once
```

- [ ] **Step 2: Run to see them fail**

Run: `..\..\.venv\Scripts\python.exe -m unittest tests.test_update_controller -k tray -v`
Expected: `AttributeError: _update_menu_visible`.

- [ ] **Step 3: Implement**

In `_start_tray`, add `pystray.MenuItem(self._update_menu_label, lambda _i, _it: self.events.put(AppEvent("update-action", time.monotonic())), visible=self._update_menu_visible, enabled=self._update_menu_enabled)` directly above the separator before "Quit Cat Type". In the event loop, add `elif event.kind == "update-action": self.primary_update_action()`. Task 2's `_set_update_ui` already calls `update_menu()`.

- [ ] **Step 4: Run to see them pass**

Run: `..\..\.venv\Scripts\python.exe -m unittest tests.test_update_controller tests.test_behavior -v`
Expected: OK.

- [ ] **Step 5: Commit**

```bash
git add cat_type.py tests/test_update_controller.py
git commit -m "feat(update): tray menu offers Update and Restart to Update"
```

---

### Task 5: Whole-suite verification

- [ ] **Step 1:** Run: `..\..\.venv\Scripts\python.exe scripts\run_ci_tests.py`. Expected: every module OK.
- [ ] **Step 2:** Run: `..\..\.venv\Scripts\python.exe -m unittest discover -s tests`. Expected: OK. This catches modules that `run_ci_tests` does not list.
- [ ] **Step 3:** Run: `git grep -n "api.github.com\|update_prompt\|skip_version\|askyesno" -- "*.py" "*.spec"`. Expected: no matches.
- [ ] **Step 4:** Launch from source (`..\..\.venv\Scripts\python.exe cat_type.py`), open Settings → Updates and press Check for updates. Expected: the source-checkout message from `_UnavailableUpdateInstaller`, no window pops up, and no tray Update item. A packaged end-to-end test needs a release newer than the build, so it's left for the next release.
