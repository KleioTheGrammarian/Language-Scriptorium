package org.languagescriptorium.app;

import java.util.Calendar;

/** How many cards there'll be at which time, as the page has said: "1798278000:4,1798288800:6", in the order of the times, which are
 * seconds. Nothing of Android is in here, so it can be tried anywhere (tests/test_android.py). */
final class Due {
    private static final long DAY = 24 * 60 * 60;

    private Due() {}

    /** How many there are at a time, or -1 if nobody knows: the page hasn't said anything yet, or it's too long ago. */
    static int at(String told, long when) {
        int n = -1;
        long last = 0;
        for (String one : told.split(",")) {
            int k = one.indexOf(':');
            if (k < 0) continue;
            last = Long.parseLong(one.substring(0, k));
            if (last <= when) n = Integer.parseInt(one.substring(k + 1));
        }
        return when > last + DAY ? -1 : n;
    }

    /** Whether it's a time of day, "18:00". */
    static boolean isTime(String at) { return at != null && at.matches("([01]\\d|2[0-3]):[0-5]\\d"); }

    /** When it's that time of day next, in milliseconds. */
    static long next(String at, Calendar now) {
        Calendar then = (Calendar) now.clone();
        then.set(Calendar.HOUR_OF_DAY, Integer.parseInt(at.substring(0, 2)));
        then.set(Calendar.MINUTE, Integer.parseInt(at.substring(3)));
        then.set(Calendar.SECOND, 0);
        then.set(Calendar.MILLISECOND, 0);
        if (!then.after(now)) then.add(Calendar.DATE, 1);
        return then.getTimeInMillis();
    }
}
