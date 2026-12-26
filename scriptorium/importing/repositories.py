"""The collections of texts on GitHub, and where their files are. sources.py takes texts from them, and translation_tei.py their
translations, which a phone does too: this needs nothing of either."""
from __future__ import annotations

SOURCES = {
    "greekLit": "https://raw.githubusercontent.com/PerseusDL/canonical-greekLit/master/data",
    "first1k": "https://raw.githubusercontent.com/OpenGreekAndLatin/First1KGreek/master/data",
    "latinLit": "https://raw.githubusercontent.com/PerseusDL/canonical-latinLit/master/data",
}
TREES = {
    "greekLit": "https://api.github.com/repos/PerseusDL/canonical-greekLit/git/trees/master?recursive=1",
    "first1k": "https://api.github.com/repos/OpenGreekAndLatin/First1KGreek/git/trees/master?recursive=1",
    "latinLit": "https://api.github.com/repos/PerseusDL/canonical-latinLit/git/trees/master?recursive=1",
}
SOURCE_LANG = {"greekLit": "grc", "first1k": "grc", "latinLit": "la"}
REPOSITORIES = {"greekLit": "canonical-greekLit", "first1k": "First1KGreek", "latinLit": "canonical-latinLit"}
