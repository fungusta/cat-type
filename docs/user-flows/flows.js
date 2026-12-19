// Every user flow in the Cat Type Mac app, as data. board.js draws it.
//
// A flow has nodes and links. A node sits at [col, row] and is one of:
//   shot   a screenshot in shots/   (crop and hot are fractions of the picture: x, y, w, h)
//   cat    the cat beside the pointer, over a drawn document
//   banner a macOS notification, drawn from the app's wording
//   step   something outside Cat Type, described in words
//   ask    a decision      start / end / stop   where a flow begins and finishes
//   note   something worth a look
// A link is [from, to, label, "bad"?]. "bad" draws it dashed and red.

const FOOT = [0.42, 0.8, 0.58, 0.2]; // the strip of the Settings window that holds the updater

const FLOWS = [
  {
    id: "download", group: "Getting started", title: "Find and download the cat",
    from: "Starts on the Cat Type website", nodes: {
      s: { at: [0, 0], start: "Hears about Cat Type" },
      hero: { at: [1, 0], shot: "site-hero", w: 520, cap: "Landing page", sub: "The button matches the visitor's Mac and downloads the file straight away.", hot: [0.047, 0.575, 0.205, 0.077] },
      dmg: { at: [2, 0], step: "Open the disk image", sub: "Drag Cat Type to Applications, then open it from there." },
      e: { at: [3, 0], end: "Cat Type is installed" },
      mix: { at: [1, 1], shot: "site-mix", w: 520, cap: "Make it yours", sub: "Choose a cat and press Mix it up. The cat they dress moves to the top of the page.", hot: [0.64, 0.565, 0.1, 0.055] },
      foot: { at: [2, 1], shot: "site-download", w: 520, cap: "Adopt one now", sub: "Every download, plus Help, What's new, Privacy policy and GitHub.", hot: [0.395, 0.815, 0.36, 0.07] },
      rel: { at: [3, 1], shot: "site-releases", w: 520, cap: "What's new", sub: "Release notes for each version." },
    },
    links: [["s", "hero"], ["hero", "dmg", "Download for Mac"], ["dmg", "e"], ["hero", "mix", "Scrolls down"], ["mix", "foot", "Keeps scrolling"], ["foot", "dmg", "Picks a Mac"], ["foot", "rel", "What's new"]],
  },
  {
    id: "setup", group: "Getting started", title: "Let the cat see you type",
    from: "Starts the first time Cat Type opens, and on every launch until access is on", nodes: {
      s: { at: [0, 0], start: "Opens Cat Type" },
      q: { at: [1, 0], ask: "Input Monitoring on?" },
      g1: { at: [2, 0], shot: "guide-start", w: 380, cap: "Setup guide", sub: "Opens by itself with three steps.", hot: [0.615, 0.903, 0.33, 0.055] },
      sys: { at: [3, 0], step: "System Settings", sub: "Privacy & Security, then Input Monitoring. Switch on Cat Type. macOS may show its own popup first." },
      g2: { at: [4, 0], shot: "guide-waiting", w: 380, cap: "Waiting", sub: "Checks once a second, so there is nothing to press." },
      g3: { at: [5, 0], shot: "guide-granted", w: 380, cap: "All set", sub: "Comes to the front as soon as access arrives.", hot: [0.835, 0.903, 0.115, 0.055] },
      set: { at: [6, 0], shot: "settings-first-run", w: 480, cap: "Settings opens", sub: "Only on the very first run." },
      e: { at: [7, 0], end: "Ready to type" },
      off: { at: [3, 1], shot: "settings-no-permission", w: 480, cap: "Settings, with the cat off", sub: "“Show my cat while I type” is off until access is on. Set Up… opens the guide again.", hot: [0.845, 0.325, 0.11, 0.06] },
      help: { at: [4, 1], shot: "site-help", w: 480, cap: "Help page", sub: "Fixes for a missing cat, from most to least likely." },
      menu: { at: [2, 1], shot: "menu-no-permission", w: 300, cap: "Menu bar, without access", sub: "The extra item stays until access is on. Choosing Enabled opens the guide too.", hot: [0.11, 0.268, 0.78, 0.1] },
    },
    links: [["s", "q"], ["q", "g1", "No"], ["q", "e", "Yes, not the first run", "top"], ["g1", "sys", "Open System Settings"], ["sys", "g2", "Guide waits"], ["g2", "g3", "Access arrives"], ["g3", "set", "Done"], ["set", "e"], ["g1", "off", "Not Now", "bad"], ["g2", "help", "Having trouble?", "bad"], ["menu", "g1", "Set Up Input Monitoring…"]],
  },
  {
    id: "type", group: "Every day", title: "Type with the cat",
    from: "Starts with any key press, in any app", nodes: {
      s: { at: [0, 0], start: "Starts typing" },
      q: { at: [1, 0], ask: "Can Cat Type see it?" },
      a: { at: [2, 0], cat: "cat-left", words: "Dear team", cap: "The cat pops up", sub: "Beside the pointer, in the favorite spot. A left-hand key taps the left paw." },
      b: { at: [3, 0], cat: "cat-both", words: "Dear team, ", cap: "Space taps both paws", sub: "Soft taps play too, if cat sounds are on." },
      c: { at: [4, 0], cat: "cat-excited", words: "Dear team, big news about", cap: "Fast typing excites it", sub: "Item effects, such as dragon fire, play here." },
      d: { at: [5, 0], cat: "cat-idle", words: "Dear team, big news about lunch.", cap: "Typing stops", sub: "It stays for 1.5 seconds unless Hang around is changed." },
      e: { at: [6, 0], end: "The cat slips away" },
      h: { at: [3, 1], cat: "cat-idle", fade: 1, words: "Dear team, big news", cap: "Pointer over the cat", sub: "It fades to 20% so the person can see what is underneath." },
      x: { at: [2, 1], stop: "No cat, no sound", sub: "Cat Type is paused, access is off, or a password field or another app is hiding typing." },
    },
    links: [["s", "q"], ["q", "a", "Yes"], ["a", "b", "Presses space"], ["b", "c", "Speeds up"], ["c", "d", "Pauses"], ["d", "e"], ["b", "h", "Moves onto the cat"], ["q", "x", "No", "bad"]],
  },
  {
    id: "pause", group: "Every day", title: "Pause, resume or quit",
    from: "Starts from the cat in the menu bar", nodes: {
      s: { at: [0, 0], start: "Clicks the menu bar cat" },
      m: { at: [1, 0], shot: "menu-normal", w: 270, cap: "Menu", sub: "A tick means the cat is on.", hot: [0.12, 0.315, 0.76, 0.11] },
      p: { at: [2, 0], shot: "menu-paused", w: 260, cap: "Paused", sub: "No tick. Keys are not counted while paused.", hot: [0.12, 0.315, 0.76, 0.11] },
      w: { at: [3, 0], shot: "settings-paused", w: 480, cap: "Settings agrees", sub: "The first switch does the same job.", hot: [0.885, 0.105, 0.075, 0.06] },
      e: { at: [4, 0], end: "The cat is back" },
      x: { at: [2, 1], end: "Cat Type quits", sub: "Counts are saved first." },
    },
    links: [["s", "m"], ["m", "p", "Enabled"], ["p", "w", "Opens Settings"], ["w", "e", "Switches it on"], ["m", "x", "Quit Cat Type"]],
  },
  {
    id: "again", group: "Every day", title: "Open Cat Type again",
    from: "Starts when a second copy is launched", nodes: {
      s: { at: [0, 0], start: "Opens a second copy" },
      d: { at: [1, 0], shot: "dialog-running", w: 330, cap: "Already running", hot: [0.13, 0.672, 0.74, 0.1] },
      e: { at: [2, 0], end: "The first copy carries on" },
      n2: { at: [3, 0], note: "Opening it again may do nothing", text: "Normally macOS just wakes the running copy, and the code has no reply to that, so most people would not see this message. Read from the code, not tested." },
    },
    links: [["s", "d"], ["d", "e", "OK"]],
  },
  {
    id: "settings", group: "Make it yours", title: "Change how the cat looks and behaves",
    from: "Starts from Settings… in the menu", nodes: {
      s: { at: [0, 0], shot: "menu-normal", w: 270, cap: "Menu", hot: [0.12, 0.165, 0.76, 0.11] },
      a: { at: [1, 0], shot: "settings-main", w: 480, cap: "Settings", sub: "Point at an ⓘ for what a row does.", hot: [0.735, 0.445, 0.225, 0.2] },
      b: { at: [2, 0], shot: "settings-appearance", w: 480, cap: "Appearance", sub: "Seven cat styles with Mix it up, four spots, 60% to 175%. The cat stage updates at once.", hot: [0.69, 0.715, 0.275, 0.13] },
      c: { at: [3, 0], shot: "settings-sound", w: 480, cap: "Timing and sound", sub: "Stay for 0.5 to 5 seconds. Volume wakes up when sounds are on." },
      e: { at: [4, 0], end: "Saved, with nothing to press" },
      d: { at: [1, 1], shot: "settings-main-dark", w: 480, cap: "Dark mode", sub: "Follows the Mac." },
      l: { at: [2, 1], step: "Start Cat Type when I sign in", sub: "Off at first. Once on, the cat is ready after each sign-in." },
    },
    links: [["s", "a", "Settings…"], ["a", "b", "Cat style, spot, size"], ["b", "c", "Hang around, sounds"], ["c", "e", "Closes the window"], ["a", "l", "Start at sign-in"]],
  },
  {
    id: "dress", group: "Make it yours", title: "Dress the cat",
    from: "Starts from Wardrobe in Settings", nodes: {
      s: { at: [0, 0], start: "Opens Wardrobe" },
      a: { at: [1, 0], shot: "wardrobe-main", w: 480, cap: "Accessory locker", sub: "Six sections, five tiles at a time. Outfits, such as tees and suits, are new.", hot: [0.685, 0.095, 0.125, 0.125] },
      b: { at: [2, 0], shot: "wardrobe-try-on", w: 480, cap: "Try-on", sub: "Pointing at a tile dresses the cat stage. Locked items work too, and nothing is saved.", hot: [0.432, 0.095, 0.125, 0.125] },
      c: { at: [3, 0], shot: "wardrobe-wear", w: 480, cap: "Wearing it", sub: "One item per section, marked with a tick. An outfit and neckwear go on together.", hot: [0.1, 0.167, 0.124, 0.042] },
      d: { at: [4, 0], shot: "wardrobe-mix", w: 480, cap: "Mix it up", sub: "Picks one unlocked item for each section that has any." },
      e: { at: [5, 0], end: "Every cat wears it" },
      lock: { at: [2, 1], step: "Locked tile", sub: "The tooltip says what unlocks it and how close it is, such as “100,000 keystrokes · 48,210 / 100,000”. Clicking does not wear it." },
      off: { at: [3, 1], shot: "wardrobe-off", w: 480, cap: "Taken off", sub: "Clicking the worn tile removes it." },
      empty: { at: [1, 1], shot: "wardrobe-empty", w: 480, cap: "On day one", sub: "Everything is locked, but every tile can be tried on." },
    },
    links: [["s", "a"], ["a", "b", "Points at a tile"], ["b", "c", "Clicks an unlocked tile"], ["c", "d", "Mix it up"], ["d", "e"], ["b", "lock", "Clicks a locked tile", "bad"], ["c", "off", "Clicks the worn tile"]],
  },
  {
    id: "about", group: "Make it yours", title: "Redeem an unlock code",
    from: "Starts from About in Settings", nodes: {
      s: { at: [0, 0], start: "Opens About" },
      a: { at: [1, 0], shot: "about-main", w: 480, cap: "About page", sub: "Four links that open in the browser, and a box for codes.", hot: [0.293, 0.505, 0.278, 0.045] },
      t: { at: [2, 0], shot: "about-typed", w: 480, cap: "A code is typed", sub: "Capitals, spaces and dashes do not matter. Return works too.", hot: [0.585, 0.511, 0.1, 0.034] },
      u: { at: [3, 0], shot: "about-unlocked", w: 480, cap: "It worked", sub: "Names up to four items. With more, it says how many." },
      w: { at: [4, 0], shot: "wardrobe-gift", w: 480, cap: "Wardrobe", sub: "The gift is there at once, marked New.", hot: [0.432, 0.603, 0.125, 0.122] },
      e: { at: [5, 0], end: "The cat wears it" },
      l: { at: [1, 1], step: "Website, Help, Privacy or What's new", sub: "Opens that page in the browser." },
      x: { at: [2, 1], shot: "about-wrong", w: 480, cap: "Not a code", sub: "The text stays, so it can be corrected." },
      o: { at: [3, 1], shot: "about-owned", w: 480, cap: "Used before", sub: "Nothing changes, and nothing is lost." },
    },
    links: [["s", "a"], ["a", "t", "Enters a code"], ["t", "u", "Redeem"], ["u", "w", "Clicks Wardrobe"], ["w", "e", "Clicks the New tile"], ["a", "l", "Clicks a link"], ["t", "x", "Mistyped", "bad"], ["u", "o", "Enters it again"]],
  },
  {
    id: "unlock", group: "See progress", title: "Earn a new accessory",
    from: "Starts while typing, when a target is reached", nodes: {
      s: { at: [0, 0], start: "Types key 10,000" },
      n: { at: [1, 0], banner: "New accessory unlocked", text: "Beanie is ready to try on in your Wardrobe.", pic: "unlock-notice", cap: "Notification", sub: "The picture is the one the app makes." },
      m: { at: [2, 0], shot: "menu-new-item", w: 290, cap: "Menu", sub: "The mark stays until Settings is opened.", hot: [0.12, 0.165, 0.76, 0.11] },
      w: { at: [3, 0], shot: "wardrobe-new", w: 480, cap: "Wardrobe opens by itself", sub: "Each section turns to the page with the new item.", hot: [0.31, 0.095, 0.125, 0.125] },
      e: { at: [4, 0], end: "The cat wears it" },
      x: { at: [2, 1], stop: "Misses the notification", sub: "Nothing is lost. The item stays unlocked and the menu still shows the mark." },
    },
    links: [["s", "n"], ["n", "m", "Clicks the menu bar cat"], ["m", "w", "Settings… · New item"], ["w", "e", "Clicks the New tile"], ["n", "x", "Notifications off", "bad"], ["x", "m", "Next time"]],
  },
  {
    id: "metrics", group: "See progress", title: "Look back at your typing",
    from: "Starts from Metrics in Settings", nodes: {
      s: { at: [0, 0], start: "Opens Metrics" },
      a: { at: [1, 0], shot: "metrics-7d", w: 480, cap: "Last 7 days", sub: "Pointing at the chart shows the exact count.", hot: [0.297, 0.303, 0.036, 0.038] },
      b: { at: [2, 0], shot: "metrics-1d", w: 480, cap: "One day, by the hour", hot: [0.394, 0.303, 0.044, 0.038] },
      c: { at: [3, 0], shot: "metrics-30d-columns", w: 480, cap: "30 days, as columns", sub: "Line or Columns is remembered for next time.", hot: [0.732, 0.303, 0.037, 0.038] },
      d: { at: [4, 0], shot: "metrics-previous", w: 480, cap: "An earlier period", sub: "The arrows step back and forward." },
      e: { at: [5, 0], end: "Knows the busy times" },
      x: { at: [1, 1], shot: "metrics-empty", w: 480, cap: "Nothing typed yet", sub: "“Start typing to see your daily rhythm.”" },
    },
    links: [["s", "a"], ["a", "b", "1d"], ["b", "c", "30d, Columns"], ["c", "d", "Previous period"], ["d", "e"], ["s", "x", "First day", "bad"]],
  },
  {
    id: "update", group: "Keep it working", title: "Update Cat Type",
    from: "Starts only when someone asks. Cat Type never checks on its own", nodes: {
      s: { at: [0, 0], shot: "update-check-failed-after", w: 400, crop: FOOT, cap: "Foot of the Settings window", sub: "Check for Updates in the menu does the same.", hot: [0.765, 0.955, 0.15, 0.03] },
      c: { at: [1, 0], shot: "update-checking", w: 400, crop: FOOT, cap: "Checking" },
      q: { at: [2, 0], ask: "Newer version?" },
      a: { at: [3, 0], shot: "update-available", w: 400, crop: FOOT, cap: "Update offered", sub: "Open release page shows what changed.", hot: [0.588, 0.952, 0.152, 0.034] },
      d: { at: [4, 0], shot: "update-downloading", w: 400, crop: FOOT, cap: "Downloading", sub: "Also checks the file and gets it ready." },
      r: { at: [5, 0], shot: "update-ready", w: 400, crop: FOOT, cap: "Ready", sub: "A notification says so too.", hot: [0.75, 0.952, 0.165, 0.034] },
      i: { at: [6, 0], ask: "Did it install?" },
      e: { at: [7, 0], end: "Reopens on the new version" },
      cf: { at: [1, 1], shot: "update-check-failed", w: 400, crop: FOOT, cap: "Offline", sub: "Shows for 4 seconds, then the link returns." },
      u: { at: [2, 1], shot: "update-none", w: 400, crop: FOOT, cap: "Up to date", sub: "Shows for 4 seconds, then the link returns." },
      f: { at: [4, 1], shot: "update-failed", w: 400, crop: FOOT, cap: "Download failed", sub: "Stays until it works.", hot: [0.555, 0.955, 0.195, 0.03] },
      o: { at: [6, 1], shot: "update-install-failed", w: 480, crop: [0, 0.76, 1, 0.24], cap: "The old version reopens", sub: "A notification appears, and the message waits for the next time Settings opens." },
      n: { at: [7, 1], note: "Easy to miss, hard to act on", text: "This message shows for 4 seconds, and its web address is plain text that cannot be clicked. After that the footer looks normal again." },
      mb: { at: [3, 1], shot: "menu-update", w: 310, cap: "The same from the menu", sub: "A check started here answers with a notification.", hot: [0.11, 0.465, 0.78, 0.11] },
    },
    links: [["s", "c", "Check for updates"], ["c", "q"], ["q", "a", "Yes"], ["a", "d", "Update to 1.4.0"], ["d", "r", "File is ready"], ["r", "i", "Restart to update"], ["i", "e", "Yes"], ["c", "cf", "No connection", "bad"], ["q", "u", "No"], ["d", "f", "It fails", "bad"], ["mb", "a", "Same offer"], ["i", "o", "No", "bad"]],
  },
  {
    id: "secure", group: "Keep it working", title: "Find out why the cat vanished",
    from: "Starts when another app keeps Secure Keyboard Entry on for over 30 seconds", nodes: {
      s: { at: [0, 0], start: "The cat stops appearing" },
      b: { at: [1, 0], banner: "Your cat can't see your typing", text: "Terminal has Secure Keyboard Entry on, which hides typing from other apps. Click the cat in the menu bar to see how to fix it.", cap: "Notification", sub: "Once per app each time Cat Type runs." },
      m: { at: [2, 0], shot: "menu-secure", w: 330, cap: "Menu names the app", sub: "The item goes away when the app lets go.", hot: [0.1, 0.262, 0.8, 0.1] },
      h: { at: [3, 0], shot: "site-help-secure", w: 520, cap: "Help page", sub: "Opens at the right section." },
      f: { at: [4, 0], step: "Turn it off in that app", sub: "In Terminal, untick Secure Keyboard Entry in the Terminal menu." },
      e: { at: [5, 0], end: "The cat is back" },
    },
    links: [["s", "b"], ["b", "m", "Clicks the menu bar cat"], ["m", "h", "Typing Hidden by Terminal…"], ["h", "f", "Follows the steps"], ["f", "e"]],
  },
];
