package org.languagescriptorium.app;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** A button on a card that came by itself. */
public final class Pressed extends BroadcastReceiver {
    @Override public void onReceive(Context context, Intent intent) { PopUps.pressed(context, intent); }
}
