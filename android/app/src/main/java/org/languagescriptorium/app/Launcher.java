package org.languagescriptorium.app;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.widget.Toast;

import androidx.annotation.Nullable;

/** What the icon opens: it has Chrome show the page over it, and goes when that's closed. */
public final class Launcher extends Activity {
    private static final String GO = "go";

    /** What opens the app: at "review", "find" or "read", or where it was. */
    static Intent at(Context context, String go) {
        return new Intent(context, Launcher.class).putExtra(GO, go)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK);
    }

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        if (saved != null) {                            // (Android has made it again, to come back to from the page)
            finish();
            return;
        }
        String go = getIntent().getStringExtra(GO), shared = shared(getIntent());
        if (shared != null) {                           // (this is among the other app's windows: go on in our own)
            if (shared.length() > Page.LONGEST) Toast.makeText(this, R.string.too_long, Toast.LENGTH_LONG).show();
            else {
                Page.share(shared);
                startActivity(at(this, null));
            }
            finish();
            return;
        }
        Uri.Builder address = Page.APP.buildUpon();
        if (go != null && go.matches("[a-z]+")) address.appendQueryParameter(GO, go);
        Page.open(this, address.build());
    }

    /** What another app has shared, or somebody has marked in it; or null. */
    @Nullable private static String shared(Intent its) {
        CharSequence text = its.getCharSequenceExtra(Intent.ACTION_PROCESS_TEXT.equals(its.getAction()) ? Intent.EXTRA_PROCESS_TEXT : Intent.EXTRA_TEXT);
        return text == null || text.toString().trim().isEmpty() ? null : text.toString();
    }

    @Override protected void onRestart() {
        super.onRestart();
        finish();
    }
}
