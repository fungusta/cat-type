# Cat Type language

## Product

- **Cat Type** — the desktop companion that appears while someone types.
- **typing companion** — the animated cat experience; it reacts to keyboard activity and fades after typing stops.
- **cat style** — one of the six visual cats: gray, ginger, charcoal, brown-tabby, white, or black-and-white.
- **wardrobe** — the collection of equippable accessories that customize every cat.
- **achievement** — a permanent reward earned through typing activity or active days.
- **typing sounds** — optional soft paw taps as the cat types, a heavier pad for Enter, and a rare meow after a quiet cooldown. Off by default; Settings has a switch and a volume. Silent in password fields. Every sound is original and CC0.

## Website intent

- **new user** — a person discovering Cat Type who needs to understand the charm quickly and reach a platform download.
- **website visual direction** — the landing page shares the app's toybox language: neutral surfaces and dark ink, rounded shelves and pill actions, with Butter Sun reserved for the primary action and unlocked or selected things.
- **product proof** — real Cat Type artwork and believable app details that show the experience rather than relying on generic marketing imagery.
- **homepage promise** — a cute typing companion that brightens your day; then three supporting promises, each in its own **feature band**: customize the cat, unlock new clothing and accessories, and track your typing.
- **primary download** — the main landing-page action, which matches the visitor's computer and downloads that platform's file directly; every other offered platform stays one click away. The landing page offers Windows and Mac only, for now.
- **feature band** — one short section of the landing page devoted to a single supporting promise, carried by one picture and one sentence.
- **motion approach** — the hero cat performs on its own using the existing flat cat artwork; visitors watch rather than type, and the page does not need three.js or a 3D scene.
- **starter item** — a visible accessory earned within about a first week of ordinary use: at most 10,000 keystrokes or 7 active days. Secret rewards are never starter items. Only starter items appear in **Mix it up** on the landing page.
- **typing activity** — what the Track feature band describes: keystroke counts by hour and day, never the text itself. The landing page says it shows your most productive times, but never scores productivity or tracks focus, tasks or goals.
- **unlock showcase** — the Unlock feature band: locker-style tiles for one earned reward and a few locked ones with progress. Secret rewards are neither shown nor hinted at.
- **customization interaction** — visitors choose a cat style and press **Mix it up** to vary the outfit; they do not manage individual accessories on the landing page. The cat they dress becomes the hero cat.
- **copy voice** — calm product language with occasional dry cat asides.

## Settings design language

- **settings visual voice** — quiet companion: a calm, rounded humanist voice that keeps the settings surface warm and approachable while making controls easy to scan.
- **settings atmosphere** — playful toybox: an expressive settings surface that makes customization feel like part of the companion experience.
- **settings shape language** — full toybox: larger rounded surfaces, pill tabs, and pill actions that make customization feel tactile and playful while preserving clear semantic grouping.
- **settings color behavior** — accent on active states: a restrained visual language with neutral surfaces and dark text, where one accent signals selection, enabled controls, and focus.
- **settings accent theme** — butter sun: a soft pastel yellow accent that keeps the toybox mood cheerful while neutral surfaces and dark ink carry the interface structure.
- **settings typography** — system humanist: Segoe UI Variable on Windows 11 (Avenir Next on macOS, common UI sans on Linux), semibold display for titles and shelves, regular text for copy.
- **settings motion** — toybox snap: a lively cat loop with small lift feedback on interactive controls, kept quick enough that the settings surface still feels responsive. Hover lifts ease in over about 120ms and switches glide over about 170ms on a decelerating curve; both jump straight to their end state when the system turns animations off.
- **settings button treatment** — soft toybox pill: navigation, choices, and actions share one rounded face, warm hairline border, soft ambient shadow that lifts on hover, Butter selected state, and a small pressed shift. Navigation items stay flush with the rail until hovered or selected.
- **settings surface depth** — soft shelf: shelves use a hairline warm border and a faint diffuse shadow rather than heavy outlines; the scrollbar is a slim neutral thumb so Butter Sun stays reserved for active states.
- **settings spacing** — roomy playroom: generous spacing that lets each settings group feel like a distinct object while keeping the page calm to scan.
- **settings navigation** — toy rail: a stable vertical rail keeps Settings, Metrics, Wardrobe and About visible while the selected page owns the content area. There is no Achievements page; achievements still unlock wardrobe items.
- **About page** — a card of link rows (website, help, privacy and what's new), each opening in the browser, and the **unlock code** box. It doesn't repeat the app's name or version: the title bar and footer already show them.
- **unlock code** — a word typed on the About page that unlocks one or more wardrobe items at once, often **gifts**. Matching ignores case, spaces and dashes. Only hashes of codes live in the source; never write a real code in the repository.
- **gift** — a wardrobe item only an unlock code earns. Like secret rewards, gifts stay out of sight until redeemed and are never starter items.
- **cat stage** — the short, wide peach card at the top of the toy rail that shows the current cat and outfit. The rail stays pinned while pages scroll so the cat is always in view. On the Wardrobe page a small **Mix it up** pill sits on the stage.
- **wardrobe slot** — each slot holds one kind of thing: Hats on the head, Glasses over the eyes, Neckwear around the neck (collars, scarves, ties, pendants), Outfits over the chest (tees, sweaters, suits), Back behind the cat (wings, bags, balloons), and Ears clipped to the ear. A worn outfit and neckwear layer, neckwear on top.
- **accessory locker** — the Wardrobe page: one carousel per slot (Hats, Glasses, Neckwear, Outfits, Back, Ears), five tiles at a time between ‹ and › arrows, with the page number on the slot heading. A carousel opens on the page holding a newly unlocked item, or else the worn one. Tiles show the item alone; an outfit's tile shows it as a little shirt. Clicking an unlocked tile wears it; clicking the worn tile (Butter fill and a check mark) takes it off, so there are no None tiles. Locked tiles are faded grey with a padlock, and their tooltip says what unlocks them and how close it is. Every tooltip starts with the item's full name.
- **try-on** — hovering a locker tile, locked ones included, dresses the cat stage in that accessory without saving; the stage holds that look until the pointer leaves.
- **settings section grouping** — toy shelves: distinct rounded sections give Companion, Appearance, Behavior, and other settings groups equal visual weight.
- **settings focus treatment** — Butter + ink ring: a dark inner focus ring with a Butter Sun outer ring keeps keyboard focus unmistakable while fitting the toybox language.
- **macOS native windows** — on macOS 14 and later, Settings and the Input Monitoring setup guide are native SwiftUI windows in the System Settings style: a sidebar with the cat stage at the top, grouped forms, system switches, sliders, pop-up menus and Swift Charts, light and dark mode, with Butter Sun as the tint. The Wardrobe page is one tile grid per slot instead of carousels, and its tiles keep the paper colours in dark mode so the item art stays readable. Wording and behaviour stay in Python and are shared with the Tk windows. The toybox language above describes the Windows and Linux windows, and the Tk windows macOS falls back to (macOS 12–13, a missing library, `CAT_TYPE_TK_WINDOWS=1`, or a crash marker left by a SwiftUI window).
- **settings save feedback** — none: changes save automatically and silently, with no saving, saved, or retry display. A failed save is logged, retried on the next change, and tried once more when the window closes.
- **setup guide** — the small macOS window that walks a person through turning on Input Monitoring in three numbered steps, with a picture of the switch to flip. It opens System Settings at the right pane, notices access on its own, and links to the help page. It opens on every launch until access is granted.
- **secure input notice** — on macOS, when another app keeps Secure Keyboard Entry on for more than 30 seconds, Cat Type posts one notice per app per run and the menu bar names the app until it lets go. Short stretches in password fields stay silent.
- **help page** — `help.html` on the website: fixes for a missing cat, ordered from most to least likely, including Secure Keyboard Entry. The landing page links to it only from the footer.
- **settings empty state** — Friendly shelf: an empty section gets a small consistent visual anchor, a plain explanation, and one useful next step without becoming a promotional card grid.
