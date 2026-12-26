package org.languagescriptorium.app;

import java.util.ArrayList;
import java.util.List;

/** The cards that the page has handed over for the pop-ups, and the answers they've been given, till the page takes those. Nothing of
 * Android is in here, so it can be tried anywhere (tests/test_android.py). Times are in seconds. */
final class Deck {
    /** What's between the parts of a card, and between the cards (phone/cards.py). */
    private static final String PART = "\u001f", CARD = "\u001e";
    static final int FORGOT = 2;
    /** What the four buttons give: Forgot, Hard, Good and Easy (phone/review.js). */
    static final int[] FOUR = {FORGOT, 5, 7, 10};

    /** A card: its id, when it's due, its sides, what it asks, and when it would come back after each of the four. */
    static final class Card {
        final String id, front, back, asks;
        final String[] when;
        long due;

        private Card(String[] its) {
            id = its[0];
            due = Long.parseLong(its[1]);
            front = its[2];
            back = its[3];
            asks = its[4];
            when = new String[] {its[5], its[6], its[7], its[8]};
        }

        private String text() { return String.join(PART, id, String.valueOf(due), front, back, asks, String.join(PART, when)); }
    }

    /** An answer: its number, which card, the rating and when; and the card as it was before, to take it back. */
    static final class Answer {
        final long n, at;
        final int rating;
        final Card before;

        private Answer(long n, int rating, long at, Card before) {
            this.n = n;
            this.rating = rating;
            this.at = at;
            this.before = before;
        }
    }

    private final List<Card> cards = new ArrayList<>();
    private final List<Answer> answers = new ArrayList<>();
    private long last;                                  // the number of the last answer there was

    private static List<Card> read(String told) {
        List<Card> out = new ArrayList<>();
        for (String one : told.split(CARD)) {
            String[] its = one.split(PART, -1);
            if (its.length == 9) out.add(new Card(its));
        }
        return out;
    }

    /** What text() gave, or nothing. */
    static Deck of(String kept) {
        Deck out = new Deck();
        String[] its = kept.split("\n\u001d\n", -1);
        if (its.length != 3) return out;
        out.last = Long.parseLong(its[0]);
        out.cards.addAll(read(its[1]));
        for (String one : its[2].split("\u001c")) {
            String[] parts = one.split("\u001b", -1);
            if (parts.length != 4) continue;
            out.answers.add(new Answer(Long.parseLong(parts[0]), Integer.parseInt(parts[1]), Long.parseLong(parts[2]), read(parts[3]).get(0)));
        }
        return out;
    }

    /** All of it, to be kept. */
    String text() {
        List<String> each = new ArrayList<>(), given = new ArrayList<>();
        for (Card c : cards) each.add(c.text());
        for (Answer a : answers) given.add(String.join("\u001b", String.valueOf(a.n), String.valueOf(a.rating), String.valueOf(a.at), a.before.text()));
        return String.join("\n\u001d\n", String.valueOf(last), String.join(CARD, each), String.join("\u001c", given));
    }

    /** The page has handed over the cards anew, knowing of the answers up to this number. Those given since still hold. */
    void take(String told, long knows, int retry) {
        List<Answer> since = new ArrayList<>();
        for (Answer a : answers) if (a.n > knows) since.add(a);
        cards.clear();
        cards.addAll(read(told));
        for (Answer a : since) after(a.before.id, a.rating, a.at, retry);
    }

    /** The page has these answers now, up to this number. */
    void taken(long n) { answers.removeIf(a -> a.n <= n); }

    List<Answer> answers() { return answers; }

    /** The card to bring up now, or null. */
    Card next(long now) {
        for (Card c : cards) if (c.due <= now) return c;
        return null;
    }

    Card card(String id) {
        for (Card c : cards) if (c.id.equals(id)) return c;
        return null;
    }

    /** Answer a card. One that was forgotten comes back after so many minutes, behind the others; any other waits for the page. */
    void answer(String id, int rating, long now, int retry) {
        Card card = card(id);
        if (card == null) return;
        answers.add(new Answer(++last, rating, now, read(card.text()).get(0)));
        after(id, rating, now, retry);
    }

    private void after(String id, int rating, long at, int retry) {
        Card card = card(id);
        if (card == null) return;
        cards.remove(card);
        if (rating > 3) return;
        card.due = at + retry * 60L;
        cards.add(card);
    }

    /** The last answer, if the page hasn't taken it. */
    Answer lastAnswer() { return answers.isEmpty() ? null : answers.get(answers.size() - 1); }

    /** Take the last answer back: its card, which is the next again. Null if there's none. */
    Card undo() {
        if (answers.isEmpty()) return null;
        Card was = answers.remove(answers.size() - 1).before, now = card(was.id);
        if (now != null) cards.remove(now);
        cards.add(0, was);
        return was;
    }

    /** How many cards have been done that the page still counts as due. */
    int done() {
        int n = 0;
        for (Answer a : answers) if (a.rating > 3) n++;
        return n;
    }
}
