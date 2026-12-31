# The phone app

One app for iPhones and Android: a website of plain files, which the phone keeps and then needs no internet for. Its pages are new
(`phone/`). What they show comes from the same core as on the computer, which runs in the phone's browser, in
[Pyodide](https://pyodide.org). It has the dictionaries,
your cards, the Library and a reader, the exercises, and your notes and graphs, and it can be kept in step with a computer.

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

The file with the words and the Bible in both languages (`resources/greek_latin/across.db`) is in this repository, so it's put among the
dictionaries at every build (`SHIPPED` in `build_phone.py`).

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
| `texts.js`, `reader.js`, `panel.js` | The texts on the phone, and what's been saved from them; a page of one; the panel of a word that's been tapped |
| `library.js`, `search.js`, `own.js` | Every text there is, what to read next, reading sets, words to learn; searching; a text of your own |
| `uses.js` | A word's family, how your texts use it, and a text's rare words |
| `practice.js` | The list of the exercises, and what they share: a round of questions on the whole screen |
| `weeks.js`, `sentences.js`, `forms.js`, `scan.js`, `letters.js`, `write.js`, `both.js` | Each of them: the first weeks, whole sentences, forms, scansion, the letters, writing, Greek and Latin together |
| `notes.js`, `graph.js` | The list of your notes, reading and writing one, the trash; a graph |
| `markdown.js`, `sheet.js` | The text of a note, drawn; menus and questions that come up from below |
| `review.js`, `cards.js`, `copies.js` | Reviewing; the decks, a card, statistics, catching up and settings; copies of the cards |
| `reminders.js` | What the page says to the [Android app](../android/README.md) around it, and the page about reminders |
| `together.js` | The page about keeping in step with a computer |
| `shared.js`, `dropbox.js`, `folder.js` | Bringing and sending what the devices share; where that is: Dropbox, or a folder on the phone |
| `dropbox.json` | The app's key at Dropbox, which anybody may see, and the name of its folder there. Without a key the app doesn't offer it |
| `greek.js` | Accents, and Greek letters from Latin ones, under every field to write in |
| `parts.js`, `python.js` | Small pieces, and the way to the worker |
| `worker.js` | Runs Python, downloads dictionaries and texts, has the files |
| `network.js` | The network of OdyCy and LatinCy |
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
The most common thousand words have the short meanings of Scriptorium's own deck.

## Texts

The phone gets most texts ready-made, read by OdyCy and LatinCy on a computer. `build_phone.py` makes
a file of each text of the library that needn't be read again (`set_apart()` in `texts/taking_in.py`), and the phone puts it into a
library of its own (`taking_in()`), where the headwords have other numbers. A text is on the list only when all of it is there. A new
copy of a text takes the old one's place, and your place in it, your marks and the headwords you chose follow, as they do on a
computer (`texts/moves.py`).

`phone/reading.py` says what's on a page: rows, and in each the words, with what colours them. The pages are the same as on the
computer. The next page is always asked for before it's wanted, so turning takes no time. Highlights, notes, quotes, the reading log
and what's been finished are in `cards.db`, as on the computer.

In verse, the letters are as large as they can be with most lines still on one line of the screen (`letters()` in `reader.js`).
Scansion is drawn by the style sheet over pieces of the words, so that a line may wrap.

**Every other text** of the catalogue, and those that somebody pastes, the phone reads by itself (`phone/by_itself.py`): with OdyCy or
LatinCy, if somebody has downloaded them, or else with the tables a computer falls back on (`importing/by_tables.py`), a little less
reliably. Both read some thousand words a second. When there's a ready-made copy later, it takes the place of that one, and marks
follow.

### OdyCy and LatinCy

On a computer they need spaCy and numpy, and 57 and 82 MB of their own. A phone has neither, and `importing/by_network.py` does the same
steps without them: the cutting into words by spaCy's rules, its hashes, the network, and the headword from OdyCy's table or the rules
the network chooses. `maintenance/build_models.py` makes each model's file, 5 and 8 MB to download, from the real one. Nearly all of its
numbers are kept in one byte each, and LatinCy's vectors are multiplied out beforehand.

The multiplications are done by `phone/network.js`, in a little WebAssembly that it makes itself, ten times as fast as in JavaScript; a
browser that has no such thing does it in JavaScript. The same network is there in plain Python too, for the tests.

    <the Python with OdyCy>   -m maintenance.build_models grc_odycy_joint_sm <folder>
    <the Python with LatinCy> -m maintenance.build_models la_core_web_md <folder>
    <either> -m maintenance.build_models <the same> <folder> --compare <a data folder>        how often both say the same

On 15 Greek texts the two gave the same headword for 99.9 words in 100 and the same form for 99.8; on 10 Latin ones 99.5 and 99.8 (the
tables alone: 95 and 26). For `build_phone --data`, the two files go into the data folder.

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

## Practice

The exercises are the computer's own, with the same rounds, tables and wording in the core (`core/form_drill.py`, `speech/letters.py`,
`texts/sentences.py`, `texts/scansion_drill.py`, `texts/pair_drill.py`, `core/both.py`, `core/first_weeks.py`). `scriptorium/phone/` has
a module for each, which only says in JSON what a page is to show: `practice.py` (the letters, the first weeks, and `Rounds`),
`form_questions.py`, `reading_sentences.py`, `scanning.py`, `writing.py`, `both.py`.

- What a round asks takes a while to think up, so the first question is shown as soon as it's there, and the others are thought up while
  somebody answers (`Rounds`).
- The sentences come from the texts on the phone, which are gone through once each (`texts/sentences.py`). A published translation is
  fetched when it's first wanted, and the part of it that is the sentence is marked (`texts/in_translation.py`).
- A card can be asked for in a sentence with its word missing, as on a computer (`texts/gaps.py`), in the Android app's pop-ups too.
- Writing has the Production tab's exercises (`production/exercises.py`), which are compared with model answers. Its checker, which says what's
  wrong with a sentence of your own, is only on the computer so far.
- Greek and Latin together is only shown to somebody who studies both, and the first weeks to somebody who's new to a language.

## Notes and graphs

The same Markdown files and `.canvas` files as on a computer, in the folder `notes` among the phone's own. The files, their index,
Markdown and the sums of a graph are `scriptorium/notebook/`'s. `phone/notes.py` and `phone/graphs.py` turn a note or a graph into plain lists of what's
to be drawn, and the pages only draw them.

- **A note** is saved about a second after the last letter, and when somebody leaves the page or puts the app away. If another device's
  version came meanwhile, that's kept beside it, as on a computer. The marks for bold, lists and so on, and what a new line begins
  with, are `notebook/editing.py`'s.
- **A graph** is drawn in the units of the file, one to a pixel, and the whole plane is moved and made larger with one CSS transform.
  Boxes that are out of sight aren't laid out (`content-visibility`). From so far that its letters couldn't be read, a box shows only what
  it's called. How the lines go is `between()` in `notebook/arrange.py`, for the computer too; the page only says where the words are
  that a line is from.
- **What a box shows of the app's own things**, such as a passage or a quiz, is worked out on a computer. The file keeps a copy, and
  that's what the phone shows. A kind of box that the phone doesn't know stays in the file as it is.
- On a graph the phone can put a text, a heading or a note, draw lines, move things, change what they say and take them off, and undo that.
  Writing by hand, frames, actions and scripts are left to the computer; handwriting is shown.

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

After the cards come your notes and graphs (`notebook/in_step.py`), in the same round: a list, `notes.list`, and the files it names, in
`notes/`. A file among them that's larger than 20 MB stays where it is, by any of the three ways.

What the last two rest on (`shared.js`):

- The index of a part names all its pieces, and the list of notes its files, and each always goes after them, both ways. Whatever is
  broken off, neither names something that isn't there, and the next time only what's missing is sent or brought. `tests/in_browser/test_dropbox.js` breaks it off at every
  single request, and `test_folder.js` at every step.
- After the first time it asks Dropbox one thing, what has changed since, so looking costs next to nothing.
- Signing in is Dropbox's own page, which comes back to the app's address with a code (OAuth with PKCE, so there's no secret in the
  app). Where that doesn't come back into the app, Dropbox shows the code and it's copied. The key that the phone gets for it is in the
  phone's storage, `dropbox.json`, and isn't in any copy of the cards.

A round is done when the app is opened and put away, after reviewing, a quarter of a minute after a note was written, and every five
minutes while it's open, but never while cards are being answered.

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

Greek and Latin are shown in [Gentium](https://software.sil.org/gentium/) 7.000, which comes with the app, as the fonts that phones have
of their own differ and some lack letters with several marks. It's in `phone/fonts`: regular, bold and italic, 1.1 MB together.

- The files are the makers' own web fonts (the folder `web` of `Gentium-7.000.zip`), **unchanged**. Its licence, `OFL.txt` beside them,
  lets nobody call a changed one Gentium, and leaving letters out to make it smaller is a change, too.
- `fonts()` in `maintenance/build_phone.py` makes the app's `fonts.css` from what's in the folder, by the files' names. It has Gentium shown
  at 112 %, as its letters are small for their size: with that, lines are as wide and as high as in Noto Serif, Android's own.
- To have another font, put it there as `.woff2`, named like `Gentium-SemiBold.woff2`, name it first in `--serif` in `style.css`, and build again.

## Tests

What the pages ask and what's built; the storage, and the whole app used in a browser; and the core's tests with their files in the
phone's storage:

    python -m unittest tests.test_phone tests.test_phone_cards tests.test_phone_reading tests.test_phone_library tests.test_phone_together
    python -m unittest tests.test_phone_practice tests.test_phone_notes tests.test_by_network
    python -m tests.in_browser files app dropbox folder network
    python -m tests.in_browser --stored
