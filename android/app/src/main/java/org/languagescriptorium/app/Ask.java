package org.languagescriptorium.app;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;

/** What the page's links open, without anything to see: scriptorium://remind?on=1&at=18:00 turns the reminders on, and
 * scriptorium://popups?on=1&every=30&cards=1&from=09:00&to=21:00&lock=1 the pop-ups, after asking whether the app may; and
 * scriptorium://settings is where that can be changed. */
public final class Ask extends Activity {
    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        Uri its = getIntent().getData();
        if (saved != null || its == null) return;       // (made again while Android asks)
        if ("settings".equals(its.getHost())) {
            startActivity(new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, getPackageName()));
            finish();
            return;
        }
        boolean on = "1".equals(its.getQueryParameter("on"));
        if ("popups".equals(its.getHost())) {
            PopUps.set(this, on, number(its, "every", 5, 24 * 60, 30), number(its, "cards", 1, 20, 1), time(its, "from", "09:00"),
                    time(its, "to", "21:00"), !"0".equals(its.getQueryParameter("lock")));
        } else Reminders.set(this, on, time(its, "at", Reminders.TIME));
        if (on && Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[] {Manifest.permission.POST_NOTIFICATIONS}, 0);
        } else done();
    }

    private static String time(Uri its, String name, String otherwise) {
        String at = its.getQueryParameter(name);
        return Due.isTime(at) ? at : otherwise;
    }

    private static int number(Uri its, String name, int least, int most, int otherwise) {
        String n = its.getQueryParameter(name);
        return n != null && n.matches("\\d{1,4}") ? Math.max(least, Math.min(most, Integer.parseInt(n))) : otherwise;
    }

    @Override public void onRequestPermissionsResult(int code, String[] names, int[] results) { done(); }

    private void done() {
        Page.tell();
        finish();
    }
}
