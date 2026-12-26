package org.languagescriptorium.app;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** The phone's clock says it's time. Or the phone was started, its clock was set, or the app is a new version: then what was planned is
 * gone, or for another time, and is planned again. */
public final class Alarm extends BroadcastReceiver {
    static final String NOW = "org.languagescriptorium.app.NOW", CARD = "org.languagescriptorium.app.CARD";

    @Override public void onReceive(Context context, Intent intent) {
        boolean card = CARD.equals(intent.getAction()), now = NOW.equals(intent.getAction());
        if (now) Reminders.remind(context);
        if (card) PopUps.pop(context);
        if (!card) Reminders.plan(context);
        if (!now) PopUps.plan(context);
        Widget.show(context);
    }
}
