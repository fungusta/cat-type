# SwiftUI windows inside Cat Type's Tk process: spike findings

**Question:** can a SwiftUI dynamic library, loaded with `ctypes` into the
Python + Tk process, host real windows that behave like a native Mac app,
without a second process?

**Answer:** yes. Every check passed, hover and pointer tracking included.

## Setup

- A throwaway `libspike.dylib` (SwiftUI, `@_cdecl` C entry points) loaded by
  a Tk host script with `ctypes.CDLL`.
- Events were synthesized as `NSEvent`s inside Tk's main loop, so the test
  exercised the real event path rather than calling SwiftUI directly.
- Packaged once with PyInstaller as a regular-policy app to get screen
  recording and accessibility grants. The pointer checks ran later, against
  the finished windows.

## Results

| Check | Result |
| --- | --- |
| Typing into a `TextField` | Pass |
| `onKeyPress` arrow keys | Pass |
| `Picker` menu opens; Escape dismisses it | Pass |
| ⌘W and Escape close the window | Pass |
| `closed` event reaches Python once | Pass |
| Open and close ten times | Pass |
| Quit with a window open | Pass: exit 0, Tk main loop ends cleanly |
| Callbacks arrive on the main thread | Pass |
| SwiftUI animation while Tk runs | Pass: about 43 ticks/s |
| Tk timers while a SwiftUI window is open | 33–38/s against a 45/s baseline |
| Hover, chart hover selection, clicks | Pass, checked in the finished Settings window with real pointer input |
| Tooltips (`.help`) | Pass |

## The one hard rule: the event callback must not touch Tk

When AppKit delivers a SwiftUI event inside `Tcl_DoOneEvent`, `_tkinter`
already holds its non-reentrant `tcl_lock`. Calling any Tk API from the
`ctypes` callback, `root.after` included, deadlocks. A sampled stack showed
`_tkinter_tkapp_createcommand → PyThread_acquire_lock_timed`.

The bridge (`macos_ui_bridge.py`) therefore:

- appends each event to a `deque` in the callback and returns at once;
- drains the deque from a `root.after(16)` poll that runs only while a
  SwiftUI window is open.

Tk's loop does drain the GCD main queue, so work the library schedules on the
main actor runs normally.

## Safety net

- The library loads lazily, only when a window first opens, and only on
  macOS 14+.
- A crash marker file exists while any SwiftUI window is open. If a launch
  finds one left behind, that run uses the Tk windows and clears it.
- `CAT_TYPE_TK_WINDOWS=1` forces the Tk windows. Every fallback logs one
  `Cat Type: using Tk windows: <reason>` line.

## What only a live window showed

Off-screen snapshots of the finished windows missed four things that real
windows got wrong, all fixed:

- `.borderedProminent` draws its label white in a real window, ignoring the
  foreground style; white on Butter Sun is unreadable. The guide's primary
  button now uses a hand-drawn Butter Sun style with dark ink.
- A tinted segmented picker draws its selected label white too. The Metrics
  pickers are untinted and use the system's raised segment.
- A borderless icon button takes the window tint, so the stage's shuffle
  button was Butter Sun on Butter Sun.
- The chart callout spilled over the controls above the chart. It now fits
  in a band of headroom above the busiest point.

Off-screen snapshots also skip `.saturation(0)`; on screen, locked tiles are
grey as intended.
