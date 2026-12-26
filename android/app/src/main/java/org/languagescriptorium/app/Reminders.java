package org.languagescriptorium.app;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.Calendar;

/** A notification once a day, if cards are due then. The phone's clock wakes it, with nothing asked of anybody else. */
final class Reminders {
    static final String TIME = "18:00";
    private static final String CHANNEL = "due", ON = "on", AT = "at", DUE = "due";
    private static final int NOTICE = 1, MOST = 200, SECONDS = 10;          // (what a card takes, about)

    private Reminders() {}

    private static SharedPreferences kept(Context context) { return context.getSharedPreferences("reminders", Context.MODE_PRIVATE); }

    private static NotificationManager notices(Context context) {
        NotificationManager its = context.getSystemService(NotificationManager.class);
        its.createNotificationChannel(new NotificationChannel(CHANNEL, context.getString(R.string.channel),
                NotificationManager.IMPORTANCE_DEFAULT));
        return its;
    }

    /** Whether Android lets the app show one. */
    static boolean allowed(Context context) {
        NotificationManager its = notices(context);
        return its.areNotificationsEnabled() && its.getNotificationChannel(CHANNEL).getImportance() != NotificationManager.IMPORTANCE_NONE;
    }

    /** How many cards are due now, or -1. */
    static int due(Context context) { return Due.at(kept(context).getString(DUE, ""), System.currentTimeMillis() / 1000); }

    /** What the page is told. */
    static String state(Context context) {
        SharedPreferences its = kept(context);
        try {
            return new JSONObject().put("reminders", new JSONObject().put("on", its.getBoolean(ON, false))
                    .put("at", its.getString(AT, TIME)).put("allowed", allowed(context))).toString();
        } catch (JSONException e) { return "{}"; }
    }

    /** The page has said how many cards there'll be: {"due": [[time, how many], …]}. */
    static void told(Context context, String message) {
        StringBuilder out = new StringBuilder();
        try {
            JSONArray due = new JSONObject(message).getJSONArray("due");
            for (int i = 0; i < Math.min(due.length(), MOST); i++) {
                JSONArray one = due.getJSONArray(i);
                out.append(i > 0 ? "," : "").append(one.getLong(0)).append(':').append(one.getInt(1));
            }
        } catch (JSONException e) { return; }           // (it's something that a newer page says)
        kept(context).edit().putString(DUE, out.toString()).apply();
        if (due(context) == 0) notices(context).cancel(NOTICE);
        Widget.show(context);
    }

    /** Somebody has turned them on or off, or chosen another time. */
    static void set(Context context, boolean on, String at) {
        kept(context).edit().putBoolean(ON, on).putString(AT, at).apply();
        plan(context);
    }

    /** Have the phone's clock wake the app at the next time, or not. (It may be some minutes late, which needs no permission.) */
    static void plan(Context context) {
        SharedPreferences its = kept(context);
        AlarmManager clock = context.getSystemService(AlarmManager.class);
        PendingIntent wake = PendingIntent.getBroadcast(context, 0, new Intent(context, Alarm.class).setAction(Alarm.NOW),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        clock.cancel(wake);
        if (its.getBoolean(ON, false)) {
            clock.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, Due.next(its.getString(AT, TIME), Calendar.getInstance()), wake);
        }
    }

    /** It's time. */
    static void remind(Context context) {
        int n = due(context);
        if (n <= 0 || !kept(context).getBoolean(ON, false) || !allowed(context)) return;
        int minutes = Math.max(1, Math.round(n * SECONDS / 60f));
        PendingIntent open = PendingIntent.getActivity(context, 0, Launcher.at(context, "review"),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        notices(context).notify(NOTICE, new Notification.Builder(context, CHANNEL).setSmallIcon(R.drawable.notice)
                .setColor(context.getColor(R.color.accent)).setContentTitle(context.getResources().getQuantityString(R.plurals.due, n, n))
                .setContentText(context.getResources().getQuantityString(R.plurals.minutes, minutes, minutes))
                .setContentIntent(open).setAutoCancel(true).setNumber(n).build());
    }
}
