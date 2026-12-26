# The phone app

One app for iPhones and Android: a website of plain files, which the phone keeps and then needs no internet for. Its pages are new
(`phone/`). What they show comes from the same core as on the computer, which runs in the phone's browser, in
[Pyodide](https://pyodide.org). It's being built in stages. So far it has the dictionaries,
your cards, the Library and a reader, and it can be kept in step with a computer.

## Build it and try it

    python -m maintenance.build_phone --data <folder>     into phone/_app, which git leaves out
    python -m http.server -d phone/_app 8000              then open http://localhost:8000

The folder is one of Scriptorium's own data folders, with `lexicon.db`, `latin.db`, `morph.db` and `library.db` in it. It's only read.
Without `--data` the dictionaries and texts of the last time are used again. It takes Python 3.14, because the core goes in compiled.
Only the English translations come from another site, the Perseus Digital Library's collections on GitHub.

**Publishing.** It's at <https://www.languagescriptorium.org/app/>, a folder of [the website](website.md), and is published with it by
`.github/workflows/website.yml` when something of it changes on the main branch.

The dictionaries and texts, 200 MB, aren't in this repository. They're in another one, `Scriptorium-phone-test`, with a whole app as it was
last built. That one has an address of its own, <https://kleiothegrammarian.github.io/Scriptorium-phone-test/app/>, where a new version can
be tried on a phone before everybody gets it. The website takes the two folders from there, as they were at one commit, and builds the
rest anew. So **the other repository has to stay**. When the dictionaries or texts have changed:

1. Build the app into the other repository's folder, `python -m maintenance.build_phone --data <folder> --to <its folder>/app`, commit and
   push it there, and try it.
2. Put that commit's number in `website.yml`, after `ref:`, and push here.

A phone keeps an app's files by its address, so the address has to stay the same: at a new one everybody would begin anew. `www.`
counts too: with it and without it are two addresses.

## What's where

| File | What it does |
|---|---|
| `index.html`, `style.css`, `theme.js` | The page, in the program's colours |
| `app.js` | The five parts, going from page to page and back, new versions |
| `words.js`, `packs.js`, `more.js` | The pages: looking up, the dictionaries, appearance and credits |
| `texts.js`, `reader.js` | The texts on the phone, and what's been saved from them; a page of one |
| `library.js`, `search.js`, `own.js` | Every text there is, what to read next, reading sets, words to learn; searching; a text of your own |
| `uses.js` | A word's family, how your texts use it, and a text's rare words |
| `review.js`, `cards.js`, `copies.js` | Reviewing; the decks, a card, statistics, catching up and settings; copies of the cards |
| `reminders.js` | What the page says to the [Android app](../android/README.md) around it, and the page about reminders |
| `together.js` | The page about keeping in step with a computer |
| `shared.js`, `dropbox.js`, `folder.js` | Bringing and sending what the devices share; where that is: Dropbox, or a folder on the phone |
| `dropbox.json` | The app's key at Dropbox, which anybody may see, and the name of its folder there. Without a key the app doesn't offer it |
| `greek.js` | Accents, and Greek letters from Latin ones, under every field to write in |
| `parts.js`, `python.js` | Small pieces, and the way to the worker |
| `worker.js` | Runs Python, downloads dictionaries and texts, has the files |
| `files.js`, `mount.js` | The phone's storage, and how Python sees it as a folder |
| `sw.js` | Keeps the app on the phone |
| `python.json` | Which files of Pyodide it needs, and what they must add up to. They're downloaded once, into `phone/_python` |

On Python's side, `scriptorium/phone/` answers what the pages ask, by name, in JSON (`asked.py`). What takes long is answered in small
steps, and the page gets the answer when it's there.

## Three things to know before changing something

1. **Files are safe at any moment.** `files.js` only ever adds to its index, so that a phone that goes off finds everything as it was
   after one of the last changes. Its tests cut the power hundreds of times.
2. **A new version is taken whole.** `sw.js` fetches it beside the old one, checks every file, and changes over when the app starts.
3. **Nothing in the core may take long.** While Python works, nothing else does. Long work is written in steps (`turns.py`).

## Cards

They're in `cards.db`, the same file as on a computer, with the same rules (`core/store.py`, `core/answers.py`). So a copy made on the
one can be opened on the other. It takes the place of what's there; to put the two together, see [In step with a
computer](#in-step-with-a-computer). What belongs to one computer
only, such as whether it's kept in step with another, isn't taken over (`ITS_OWN` in `phone/cards.py`).

A phone answers with four buttons for the ten numbers: Forgot gives 2, Hard 5, Good 7 and Easy 10. Held for a moment, a button shows
its own numbers, and Settings has all ten for those who want them.

An answer is sent with how often its card had been answered before. If the phone goes off after saving it and it's sent again, it
counts once.

## Dictionaries

A computer builds each language's dictionaries into one file. A phone gets them one by one, and `scriptorium/lang/parts.py` opens
them together as if they were one. They come in parts of 4 MB, so a download that was broken off goes on where it stopped.

Middle Liddell and the short Greek meanings aren't among them, as whoever made those files hasn't said that they may be passed on.
The commonest thousand words have the short meanings of Scriptorium's own deck.

## Texts

OdyCy and LatinCy don't run on a phone, so it gets most texts ready-made, read by them on a computer. `build_phone.py` makes
a file of each text of the library that needn't be read again (`set_apart()` in `texts/taking_in.py`), and the phone puts it into a
library of its own (`taking_in()`), where the headwords have other numbers. A text is on the list only when all of it is there. A new
copy of a text takes the old one's place, and your place in it, your marks and the headwords you chose follow, as they do on a
computer (`texts/moves.py`).

`phone/reading.py` says what's on a page: rows, and in each the words, with what colours them. The pages are the same as on the
computer. The next page is always asked for before it's wanted, so turning takes no time. Highlights, notes, quotes, the reading log
and what's been finished are in `cards.db`, as on the computer.

In verse, the letters are as large as they can be with most lines still on one line of the screen (`letters()` in `reader.js`).
Scansion is drawn by the style sheet over pieces of the words, so that a line may wrap.

**Every other text** of the catalogue, and those that somebody pastes, the phone reads by itself (`phone/by_itself.py`), with the
tables a computer falls back on (`importing/by_tables.py`): some thousand words a second, a little less reliably. When there's a
ready-made copy later, it takes the place of that one, and marks follow.

`maintenance/make_texts.py` reads the texts that are to be ready-made. It takes the starters, the reading sets, and everything by the
same authors that has a translation:

    python -m maintenance.make_texts --data <folder> --to <folder>
    python -m maintenance.build_phone --data <that folder>

With five programs at once that took ten minutes for 542 texts, and it goes on where it was stopped. It needs the program's own OdyCy
and LatinCy, and downloads the texts (70 MB).

## The Library

The list of a language's texts is a download too, `catalogue-grc.db` or `catalogue-la.db`, fetched when somebody opens the Library. It
has the catalogue, how often each text has each word (`texts/profiles.py`), and for Greek how often each spelling is which word.
What's recommended comes from `texts/recommend.py`, as on a computer. Searching is `texts/search.py`. What takes long tells the page
what it has found so far: a generator yields it, and `Phone.said()` passes it on as `sofar`.

A translation is one of Perseus's files. It's downloaded with its text, or when it's first wanted.

## In step with a computer

The phone is one more of the computers that `core/sync.py` keeps the same ([how](architecture.md#two-computers-in-step)). The folder
they share is among the phone's own files (`step/Scriptorium in step`), and `phone/together.py` does a round with it as a computer
does. What's left is to have the others' parts come into that folder, and the phone's own part go out. There are three ways:

- **A file** (`core/sync_file.py`): a zip of one device's part. On the computer, Settings → Two computers opens and saves them. It's
  the folder as it is, so with a program that has no such buttons (2.0.0) it can be unpacked in the shared folder by hand, and a zip
  that somebody makes of the whole folder can be opened on the phone. It comes from outside, so only files with the right names are
  looked at, and only if they are what their names say.
- **Dropbox** (`phone/dropbox.js`): the computer keeps its shared folder in Dropbox, with Dropbox's own program, and the phone reads
  and writes the same one. Every device writes only its own part, so there's nothing to put together there.
- **A folder on the phone** (`phone/folder.js`), which another app keeps the same as on the computer. The browser lets a page into a
  folder that somebody has chosen, on Android from Chrome 132 on, and may want to be asked again the next time.

What the last two rest on (`shared.js`):

- The index of a part names all its pieces, and always goes last, both ways. Whatever is broken off, no index names something that
  isn't there, and the next time only what's missing is sent or brought. `tests/in_browser/test_dropbox.js` breaks it off at every
  single request, and `test_folder.js` at every step.
- After the first time it asks Dropbox one thing, what has changed since, so looking costs next to nothing.
- Signing in is Dropbox's own page, which comes back to the app's address with a code (OAuth with PKCE, so there's no secret in the
  app). Where that doesn't come back into the app, Dropbox shows the code and it's copied. The key that the phone gets for it is in the
  phone's storage, `dropbox.json`, and isn't in any copy of the cards.

A round is done when the app is opened and put away, after reviewing, and every five minutes while it's open, but never while cards
are being answered.

**To have it at another address**, or as an app of your own: at <https://www.dropbox.com/developers/apps> make an app with *Scoped
access* and *App folder*. Under *Permissions* tick `files.metadata.read`, `files.content.read` and `files.content.write`. Under
*Settings* write down the address of the app as a *Redirect URI*, without the slash at its end
(`https://www.languagescriptorium.org/app`): Dropbox wants it to the letter, and the web server has to add the slash and keep what's after it, as
GitHub Pages does. Then put its *App key* in
`phone/dropbox.json`, and the name you gave it, which is also its folder's (Dropbox → Apps → that name).

## Pop-ups and reminders

A page can't do anything while it's closed, so there's [an Android app](../android/README.md) around it, which can. It's given the next cards
and how many there'll be on the coming days (`pop_ups` and `ahead` in `phone/cards.py`), as it can't see them. Answers given there count from
when they were given (`Store.save_late`). In a browser, and on an iPhone, the page about
reminders isn't offered. A reminder, the widget and the icon's shortcuts open the app at `?go=review`, `?go=find` or `?go=read`.

## Fonts

Phones show polytonic Greek in a font of their own. To have one come with the app, put it into `phone/fonts` as `.woff2`, named like
`GentiumPlus-Regular.woff2`, and build again.

## Tests

What the pages ask and what's built; the storage, and the whole app used in a browser; and the core's tests with their files in the
phone's storage:

    python -m unittest tests.test_phone tests.test_phone_cards tests.test_phone_reading tests.test_phone_library tests.test_phone_together
    python -m tests.in_browser files app dropbox folder
    python -m tests.in_browser --stored
