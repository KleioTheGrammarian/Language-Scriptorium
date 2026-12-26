# The Android app

A thin shell around the [phone app](../docs/phone.md) at <https://www.languagescriptorium.org/app/>. Chrome shows the page in it, without its
own bars (a *Trusted Web Activity*), so everything is as in the installed web app, and what somebody had there is there too: both keep it
in Chrome's storage. The shell adds what a page can't do:

- **a reminder** once a day, if cards are due then. The phone's own clock wakes it, so there's no server;
- **a widget** with the number of cards due;
- what shows when the icon is held: Review, Look up a word, Read.

It has no permission to use the internet, and sees nothing of the page but what the page tells it.

| | |
|---|---|
| `Launcher` | what the icon opens |
| `Page` | has Chrome show the page, and has the line to it |
| `Reminders`, `Alarm` | the notification, and what wakes it |
| `Ask` | asks whether the app may show notifications; the page opens it with a link |
| `Widget` | the widget |
| `Due` | how many cards there'll be at a time, and when it's that time next |

## What the two say to each other

When the page has loaded, Chrome opens a port between them (`Page`, and `phone/reminders.js` on the other side).

- The page says how many cards there'll be if none are done till then, now, every few hours of the next two days and at the reminder's time
  on the thirty days after: `{"due": [[1798278000, 4], …]}` (`ahead` in `scriptorium/phone/cards.py`). It says so again whenever it has changed.
- The app says how the reminders stand: `{"reminders": {"on": true, "at": "18:00", "allowed": true}}`.

## Building it

It takes Java 17, Gradle 8.13 or later, and Android's SDK 36:

    cd android
    gradle assembleRelease

The app has to be signed, always with the same key. Android takes a new version only if it's signed as the last one was. On Windows

    powershell -ExecutionPolicy Bypass -File android\sign.ps1

signs what was built, and asks for the key's password. The first time it makes the key. The key isn't in the repository, and mustn't be.
**If it's lost, the app can never be brought up to date again.** (Or say where it is in `SCRIPTORIUM_KEY` and its password in
`SCRIPTORIUM_KEY_PASSWORD` before building, and Gradle signs it.)

The key's public part is here, `scriptorium-public.pem`. The website says with it that the app is ours, in `/.well-known/assetlinks.json`
(`maintenance/build_site.py`). Without that Chrome shows its bars above the page, and there are no reminders.

`versionCode` in `app/build.gradle` goes up by one with every version that's given to anybody. The page needs no new version of the app: it
comes from the site.
