package org.languagescriptorium.app;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;

/** What the page's links open, without anything to see: scriptorium://remind?on=1&at=18:00 turns the reminders on, after asking whether the
 * app may, and scriptorium://settings is where that can be changed. */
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
        String at = its.getQueryParameter("at");
        boolean on = "1".equals(its.getQueryParameter("on"));
        Reminders.set(this, on, Due.isTime(at) ? at : Reminders.TIME);
        if (on && Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[] {Manifest.permission.POST_NOTIFICATIONS}, 0);
        } else done();
    }

    @Override public void onRequestPermissionsResult(int code, String[] names, int[] results) { done(); }

    private void done() {
        Page.tell();
        finish();
    }
}
