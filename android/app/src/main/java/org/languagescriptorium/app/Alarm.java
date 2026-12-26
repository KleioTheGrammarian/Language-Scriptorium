package org.languagescriptorium.app;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** The phone's clock says it's time. Or the phone was started, its clock was set, or the app is a new version: then what was planned is
 * gone, or for another time, and is planned again. */
public final class Alarm extends BroadcastReceiver {
    static final String NOW = "org.languagescriptorium.app.NOW";

    @Override public void onReceive(Context context, Intent intent) {
        if (NOW.equals(intent.getAction())) Reminders.remind(context);
        Reminders.plan(context);
        Widget.show(context);
    }
}
