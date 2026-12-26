package org.languagescriptorium.app;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.widget.RemoteViews;

/** The widget: how many cards are due. A tap begins with them. */
public final class Widget extends AppWidgetProvider {
    @Override public void onUpdate(Context context, AppWidgetManager manager, int[] ids) { show(context); }

    /** Bring those that are on the home screen up to date. */
    static void show(Context context) {
        int n = Reminders.due(context);
        RemoteViews its = new RemoteViews(context.getPackageName(), R.layout.widget);
        its.setTextViewText(R.id.number, n > 0 ? String.valueOf(n) : n == 0 ? "✓" : "–");
        its.setTextViewText(R.id.says, n < 0 ? context.getString(R.string.open_it) : n == 0 ? context.getString(R.string.nothing)
                : context.getResources().getQuantityString(R.plurals.cards_due, n));
        its.setOnClickPendingIntent(R.id.widget, PendingIntent.getActivity(context, 1, Launcher.at(context, n > 0 ? "review" : null),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE));
        AppWidgetManager.getInstance(context).updateAppWidget(new ComponentName(context, Widget.class), its);
    }
}
