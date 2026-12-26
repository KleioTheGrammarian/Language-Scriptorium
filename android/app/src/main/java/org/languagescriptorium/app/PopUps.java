package org.languagescriptorium.app;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.service.notification.StatusBarNotification;
import android.util.AtomicFile;
import android.widget.RemoteViews;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Calendar;

/** Cards that come by themselves, as notifications: the front, then with a tap the back and four buttons to say how well it was known. The
 * cards are those the page has handed over, and it's given the answers when it's there again. */
final class PopUps {
    static final String SHOW = "show", RATE = "rate", UNDO = "undo", CARD = "card", RATING = "rating";
    private static final String CHANNEL = "cards", ON = "on", EVERY = "every", CARDS = "cards", FROM = "from", TO = "to", LOCK = "lock",
            RETRY = "retry", LEFT = "left";
    private static final int NOTICE = 2, SOON = 2, UNDO_FOR = 8000;             // (minutes; milliseconds that the last answer can be taken back there)
    private static final int[] BUTTONS = {R.id.forgot, R.id.hard, R.id.good, R.id.easy},
            NAMES = {R.string.forgot, R.string.hard, R.string.good, R.string.easy};

    private PopUps() {}

    private static SharedPreferences kept(Context context) { return context.getSharedPreferences("popups", Context.MODE_PRIVATE); }

    /** The cards and answers are in a file of their own, whole at any moment. (Settings are XML, which can't have the signs between them.) */
    private static AtomicFile file(Context context) { return new AtomicFile(new File(context.getFilesDir(), "deck")); }

    private static Deck deck(Context context) {
        try { return Deck.of(new String(file(context).readFully(), StandardCharsets.UTF_8)); }
        catch (IOException e) { return Deck.of(""); }   // (there's none yet)
    }

    private static void keep(Context context, Deck deck) {
        AtomicFile file = file(context);
        FileOutputStream to = null;
        try {
            to = file.startWrite();
            to.write(deck.text().getBytes(StandardCharsets.UTF_8));
            file.finishWrite(to);
        } catch (IOException e) { file.failWrite(to); } // (the phone is full: what was there stays)
    }

    private static long now() { return System.currentTimeMillis() / 1000; }

    private static NotificationManager notices(Context context) {
        NotificationManager its = context.getSystemService(NotificationManager.class);
        NotificationChannel channel = new NotificationChannel(CHANNEL, context.getString(R.string.popups), NotificationManager.IMPORTANCE_HIGH);
        channel.setSound(null, null);                   // (it comes up over what's on the screen, without a sound; that can be changed in the phone's settings)
        channel.enableVibration(false);
        its.createNotificationChannel(channel);
        return its;
    }

    private static boolean allowed(Context context) {
        NotificationManager its = notices(context);
        return its.areNotificationsEnabled() && its.getNotificationChannel(CHANNEL).getImportance() != NotificationManager.IMPORTANCE_NONE;
    }

    // ---------------------------------------------------------------- what the page is told, and says
    static JSONObject state(Context context) throws JSONException {
        SharedPreferences its = kept(context);
        return new JSONObject().put(ON, its.getBoolean(ON, false)).put(EVERY, its.getInt(EVERY, 30)).put(CARDS, its.getInt(CARDS, 1))
                .put(FROM, its.getString(FROM, "09:00")).put(TO, its.getString(TO, "21:00")).put(LOCK, its.getBoolean(LOCK, true))
                .put("allowed", allowed(context));
    }

    /** The answers that the page hasn't taken yet: [[number, card, rating, time], …]. */
    static JSONArray answers(Context context) {
        JSONArray out = new JSONArray();
        for (Deck.Answer a : deck(context).answers()) out.put(new JSONArray().put(a.n).put(a.before.id).put(a.rating).put(a.at));
        return out;
    }

    /** The page has handed over its cards ("cards", knowing of the answers up to "knows"), or has taken answers ("took"). */
    static void told(Context context, JSONObject its) {
        Deck deck = deck(context);
        if (its.has("took")) deck.taken(its.optLong("took"));
        if (its.has("cards")) {
            int retry = its.optInt(RETRY, 15);
            kept(context).edit().putInt(RETRY, retry).apply();
            deck.take(its.optString("cards"), its.optLong("knows"), retry);
        }
        keep(context, deck);
    }

    /** How many cards have been done here that the page still counts. */
    static int done(Context context) { return deck(context).done(); }

    // ---------------------------------------------------------------- when
    static void set(Context context, boolean on, int every, int cards, String from, String to, boolean lock) {
        kept(context).edit().putBoolean(ON, on).putInt(EVERY, every).putInt(CARDS, cards).putString(FROM, from).putString(TO, to)
                .putBoolean(LOCK, lock).apply();
        if (!on) notices(context).cancel(NOTICE);
        plan(context, SOON);                            // (so that somebody sees what they've turned on)
    }

    /** Have the next one come at the pace that was chosen. */
    static void plan(Context context) { plan(context, kept(context).getInt(EVERY, 30)); }

    /** Have the next one come in so many minutes. It doesn't wake the phone: if that's asleep, the card is there when somebody takes it
     * up. */
    private static void plan(Context context, int minutes) {
        SharedPreferences its = kept(context);
        AlarmManager clock = context.getSystemService(AlarmManager.class);
        PendingIntent wake = PendingIntent.getBroadcast(context, 0, new Intent(context, Alarm.class).setAction(Alarm.CARD),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        clock.cancel(wake);
        if (!its.getBoolean(ON, false)) return;
        Calendar then = Calendar.getInstance();
        then.add(Calendar.MINUTE, minutes);
        String from = its.getString(FROM, "09:00");
        long when = Due.within(from, its.getString(TO, "21:00"), then) ? then.getTimeInMillis() : Due.next(from, Calendar.getInstance());
        clock.setAndAllowWhileIdle(AlarmManager.RTC, when, wake);
    }

    // ---------------------------------------------------------------- the card
    /** It's time for the next, unless one is still there. While the app is open it waits a little. */
    static void pop(Context context) {
        SharedPreferences its = kept(context);
        plan(context, Page.shown() ? SOON : its.getInt(EVERY, 30));
        if (!its.getBoolean(ON, false) || Page.shown() || !allowed(context)) return;
        if (!Due.within(its.getString(FROM, "09:00"), its.getString(TO, "21:00"), Calendar.getInstance())) return;
        for (StatusBarNotification n : notices(context).getActiveNotifications()) if (n.getId() == NOTICE) return;
        its.edit().putInt(LEFT, its.getInt(CARDS, 1)).apply();
        next(context, false);
    }

    private static void next(Context context, boolean undo) {
        Deck.Card card = deck(context).next(now());
        if (card == null || kept(context).getInt(LEFT, 0) <= 0) over(context); else front(context, card, undo);
    }

    /** One of the notification's buttons. */
    static void pressed(Context context, Intent it) {
        Deck deck = deck(context);
        SharedPreferences its = kept(context);
        String action = String.valueOf(it.getAction()), id = it.getStringExtra(CARD);
        if (action.equals(UNDO)) {
            Deck.Card was = deck.undo();
            if (was == null) { hide(context); return; }
            keep(context, deck);
            its.edit().putInt(LEFT, its.getInt(LEFT, 0) + 1).apply();
            back(context, was);
        } else {
            Deck.Card card = deck.card(id);
            if (card == null) { hide(context); return; }        // (the page has given other cards since)
            if (action.equals(SHOW)) { back(context, card); return; }
            deck.answer(id, it.getIntExtra(RATING, 0), now(), its.getInt(RETRY, 15));
            keep(context, deck);
            its.edit().putInt(LEFT, its.getInt(LEFT, 0) - 1).apply();
            next(context, true);                        // (the page is given the answer when somebody sees it again: till then it can be undone)
        }
        Widget.show(context);
    }

    static void hide(Context context) { notices(context).cancel(NOTICE); }

    private static PendingIntent press(Context context, String action, String card, int rating) {
        Intent its = new Intent(context, Pressed.class).setAction(action).putExtra(CARD, card).putExtra(RATING, rating);
        return PendingIntent.getBroadcast(context, rating, its, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    private static Notification.Builder one(Context context) {
        PendingIntent open = PendingIntent.getActivity(context, 0, Launcher.at(context, "review"),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        return new Notification.Builder(context, CHANNEL).setSmallIcon(R.drawable.notice).setColor(context.getColor(R.color.accent))
                .setCategory(Notification.CATEGORY_REMINDER).setOnlyAlertOnce(true).setShowWhen(false).setContentIntent(open)
                .setVisibility(kept(context).getBoolean(LOCK, true) ? Notification.VISIBILITY_PUBLIC : Notification.VISIBILITY_SECRET);
    }

    private static Notification.Action button(Context context, int name, PendingIntent does) {
        return new Notification.Action.Builder(null, context.getString(name), does).build();
    }

    private static void front(Context context, Deck.Card card, boolean undo) {
        // (a title has room for one line: any others are under it)
        String[] lines = card.front.split("\n", 2);
        String asks = card.asks.isEmpty() ? context.getString(R.string.do_you_know) : card.asks, under = lines.length > 1 ? lines[1] + "\n" + asks : asks;
        Notification.Builder its = one(context).setContentTitle(lines[0]).setContentText(under)
                .setStyle(new Notification.BigTextStyle().bigText(under))
                .addAction(button(context, R.string.show_answer, press(context, SHOW, card.id, 0)));
        if (undo) its.addAction(button(context, R.string.undo, press(context, UNDO, "", 0)));
        notices(context).notify(NOTICE, its.build());
    }

    private static void back(Context context, Deck.Card card) {
        RemoteViews large = new RemoteViews(context.getPackageName(), R.layout.answer);
        large.setTextViewText(R.id.front, card.front);
        large.setTextViewText(R.id.back, card.back);
        for (int i = 0; i < BUTTONS.length; i++) {
            large.setTextViewText(BUTTONS[i], context.getString(NAMES[i]) + "\n" + card.when[i]);
            large.setOnClickPendingIntent(BUTTONS[i], press(context, RATE, card.id, Deck.FOUR[i]));
        }
        RemoteViews small = new RemoteViews(context.getPackageName(), R.layout.answer_small);
        small.setTextViewText(R.id.front, card.front);
        small.setTextViewText(R.id.back, card.back);
        notices(context).notify(NOTICE, one(context).setStyle(new Notification.DecoratedCustomViewStyle())
                .setCustomContentView(small).setCustomBigContentView(large).setCustomHeadsUpContentView(large).build());
    }

    /** That was the last for now. For a moment it can still be taken back. */
    private static void over(Context context) {
        Deck.Answer last = deck(context).lastAnswer();
        if (last == null) { hide(context); return; }
        int i = 0;
        while (i < Deck.FOUR.length - 1 && Deck.FOUR[i] != last.rating) i++;
        notices(context).notify(NOTICE, one(context).setTimeoutAfter(UNDO_FOR)
                .setContentTitle(context.getString(NAMES[i]) + ": " + last.before.front)
                .setContentText(context.getString(R.string.comes_back, last.before.when[i]))
                .addAction(button(context, R.string.undo, press(context, UNDO, "", 0))).build());
    }
}
