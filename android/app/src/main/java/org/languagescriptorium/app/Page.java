package org.languagescriptorium.app;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Bundle;
import android.widget.Toast;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.browser.customtabs.CustomTabColorSchemeParams;
import androidx.browser.customtabs.CustomTabsCallback;
import androidx.browser.customtabs.CustomTabsClient;
import androidx.browser.customtabs.CustomTabsService;
import androidx.browser.customtabs.CustomTabsServiceConnection;
import androidx.browser.customtabs.CustomTabsSession;
import androidx.browser.trusted.TrustedWebActivityIntentBuilder;

import org.json.JSONException;
import org.json.JSONObject;

/** The page in Chrome, and the line to it. Chrome shows it without its own bars once it has seen that the site knows this app
 * (assetlinks.json). When the page has loaded, a port is opened to it: it says how many cards there'll be, and is told how the
 * reminders stand (phone/reminders.js). */
final class Page extends CustomTabsServiceConnection {
    static final Uri SITE = Uri.parse("https://www.languagescriptorium.org"), APP = Uri.parse("https://www.languagescriptorium.org/app/");
    private static final String CHROME = "com.android.chrome";
    static final int LONGEST = 200_000;                 // letters that can be passed on at once
    private static Page page;                           // the last one that was opened
    @Nullable private static String shared;             // a text from another app, till the page has it

    private final Context context;
    private final Uri address;
    private Activity from;
    private CustomTabsSession session;
    private boolean ready, shown;

    private Page(Activity from, Uri address) {
        this.from = from;
        this.context = from.getApplicationContext();
        this.address = address;
    }

    /** Which browser is to show it. Chrome, if it's there, even if somebody uses another one: what's kept, the cards too, belongs to
     * the browser, so that with another one the app would begin with nothing. */
    @Nullable private static String browser(Context context) {
        for (String name : new String[] {CHROME, CustomTabsClient.getPackageName(context, null)}) {
            if (name == null) continue;
            Intent service = new Intent(CustomTabsService.ACTION_CUSTOM_TABS_CONNECTION)
                    .addCategory(CustomTabsService.TRUSTED_WEB_ACTIVITY_CATEGORY).setPackage(name);
            if (context.getPackageManager().resolveService(service, PackageManager.GET_RESOLVED_FILTER) != null) return name;
        }
        return null;
    }

    /** Show the page. Without a browser that can do it this way, it's opened as any other page is. */
    static void open(Activity from, Uri address) {
        if (page != null) page.close();
        page = new Page(from, address);
        Reminders.plan(page.context);                   // (what was planned is gone if somebody has stopped the app in the phone's settings)
        PopUps.plan(page.context);
        String browser = browser(from);
        if (browser != null && CustomTabsClient.bindCustomTabsService(page.context, browser, page)) return;
        try { from.startActivity(new Intent(Intent.ACTION_VIEW, address)); }
        catch (ActivityNotFoundException e) { Toast.makeText(from, R.string.needs_a_browser, Toast.LENGTH_LONG).show(); }
        from.finish();
    }

    /** Whether somebody sees the page now. */
    static boolean shown() { return page != null && page.shown; }

    /** Have this text ready for the page. */
    static void share(@Nullable String text) { shared = text; }

    /** Tell the page how the reminders and the pop-ups stand, what has been answered there, and what was shared, if it's there. */
    static void tell() {
        if (page == null || !page.ready) return;
        try {
            page.session.postMessage(new JSONObject().put("reminders", Reminders.state(page.context)).put("popups", PopUps.state(page.context))
                    .put("answers", PopUps.answers(page.context)).put("shared", shared).toString(), null);
        } catch (JSONException e) { throw new IllegalStateException(e); }
    }

    /** What the page says. */
    private void told(String message) {
        JSONObject its;
        try { its = new JSONObject(message); } catch (JSONException e) { return; }           // (something that a newer page says)
        if (its.has("got")) shared = null;
        PopUps.told(context, its);
        if (its.has("due")) Reminders.told(context, its);
    }

    private void close() {
        ready = shown = false;
        from = null;
        if (session == null) return;
        session = null;
        context.unbindService(this);
    }

    @Override public void onCustomTabsServiceConnected(@NonNull ComponentName name, @NonNull CustomTabsClient client) {
        client.warmup(0);
        session = client.newSession(new CustomTabsCallback() {
            @Override public void onNavigationEvent(int event, @Nullable Bundle extras) {
                if (session == null) return;
                if (event == NAVIGATION_FINISHED) session.requestPostMessageChannel(SITE, SITE, new Bundle());
                if (event == TAB_SHOWN || event == TAB_HIDDEN) shown = event == TAB_SHOWN;
                if (event == TAB_SHOWN) {
                    PopUps.hide(context);
                    tell();                             // (somebody may have been in the phone's settings)
                }
            }

            @Override public void onMessageChannelReady(@Nullable Bundle extras) {
                ready = session != null;
                tell();
            }

            @Override public void onPostMessage(@NonNull String message, @Nullable Bundle extras) { told(message); }
        });
        if (session == null || from == null || from.isFinishing()) return;
        session.validateRelationship(CustomTabsService.RELATION_USE_AS_ORIGIN, SITE, null);
        CustomTabColorSchemeParams colors = new CustomTabColorSchemeParams.Builder()
                .setToolbarColor(context.getColor(R.color.background)).setNavigationBarColor(context.getColor(R.color.bar)).build();
        new TrustedWebActivityIntentBuilder(address).setDefaultColorSchemeParams(colors).build(session).launchTrustedWebActivity(from);
        from = null;
    }

    @Override public void onServiceDisconnected(ComponentName name) { ready = shown = false; }
}
