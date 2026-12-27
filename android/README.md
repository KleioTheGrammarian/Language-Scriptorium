# The Android app

A thin shell around the [phone app](../docs/phone.md) at <https://www.languagescriptorium.org/app/>. Chrome shows the page in it, without its
own bars (a *Trusted Web Activity*), so everything is as in the installed web app, and what somebody had there is there too: both keep it
in Chrome's storage. The shell adds what a page can't do:

- **cards that come by themselves**, as on a computer: a notification with the front, then the back with four buttons to say how well it was
  known. Nobody has to open the app for that;
- **a reminder** once a day, if cards are due then;
- **a widget** with the number of cards due;
- **text from other apps**: shared with Scriptorium, or marked and then *Scriptorium* in the menu that comes up, a word or two is looked up,
  and more becomes a text of your own;
- what shows when the icon is held: Review, Look up a word, Read.

The phone's own clock wakes it, so there's no server. It has no permission to use the internet, and sees nothing of the page but what the
page tells it.

| | |
|---|---|
| `Launcher` | what the icon opens |
| `Page` | has Chrome show the page, and has the line to it |
| `PopUps`, `Pressed` | the cards that come by themselves, and the buttons on them |
| `Deck` | the cards it was handed, and the answers they've been given |
| `Reminders`, `Alarm` | the reminder, and what wakes all this |
| `Ask` | asks whether the app may show notifications; the page opens it with a link |
| `Widget` | the widget |
| `Due` | how many cards there'll be at a time, and when it's that time next |

## What the two say to each other

When the page has loaded, Chrome opens a port between them (`Page`, and `phone/reminders.js` on the other side).

- The page says how many cards there'll be if none are done till then, now, every few hours of the next two days and at the reminder's time
  on the thirty days after: `{"due": [[1798278000, 4], …]}` (`ahead` in `scriptorium/phone/cards.py`). It says so again whenever it has changed.
- With that go the next cards, if the pop-ups are on (`pop_ups` in `cards.py`; those with pictures stay in the app), and after how many
  minutes a forgotten one comes back: `{"cards": "…", "knows": 4, "retry": 15}`.
- The app says how both stand, and what has been answered: `{"reminders": {"on": true, "at": "18:00", "allowed": true}, "popups": {…},
  "answers": [[5, "the card's id", 7, 1798278000]]}`. Answers are numbered. The page saves them as given at that time (`popped`), and says
  `{"took": 5}`. Till then the app keeps them, and tells of them again. `knows` is the last one that the page had taken when it chose the
  cards, so an answer given meanwhile isn't lost, nor its card brought up again.
- A text from another app is told as `"shared"`, till the page says `{"got": true}`.

## Building it

It takes Java 17, Gradle 8.13 or later, and Android's SDK 36:

    cd android
    gradle assembleRelease

The app has to be signed, always with the same key. Android takes a new version only if it's signed as the last one was. On Windows

    powershell -ExecutionPolicy Bypass -File android\sign.ps1

signs what was built, and asks for the key's password. The first time it makes the key. The key isn't in the repository, and mustn't be.
**If it's lost, the app can never be brought up to date again.** (Or say where it is in `SCRIPTORIUM_KEY` and its password in
`SCRIPTORIUM_KEY_PASSWORD` before building, and Gradle signs it.)

What people install is `website/files/Scriptorium-<version>.apk`: put a new one there in place of the last, and its name in
`website/pages/phone.html`. A test says so if the version here is another.

The key's public part is here, `scriptorium-public.pem`. The website says with it that the app is ours, in `/.well-known/assetlinks.json`
(`maintenance/build_site.py`). Without that Chrome shows its bars above the page, and there are no reminders.

`versionCode` in `app/build.gradle` goes up by one with every version that's given to anybody. The page needs no new version of the app: it
comes from the site.
