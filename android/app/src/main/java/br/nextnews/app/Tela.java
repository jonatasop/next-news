package br.nextnews.app;

import android.Manifest;
import android.app.Activity;
import android.app.NotificationManager;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import org.json.JSONException;
import org.json.JSONObject;

/** Mostra o site do Next News e liga a página aos recursos do celular. */
public class Tela extends Activity {
    private WebView web;
    private ValueCallback<Uri[]> escolha;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        web = new WebView(this);
        setContentView(web);
        web.setBackgroundColor(0xFF000000);
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setDomStorageEnabled(true);
        web.getSettings().setAllowFileAccess(false);
        web.addJavascriptInterface(new Ponte(), "NextNewsApp");
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                if (r.getUrl().toString().startsWith(BuildConfig.SITE)) return false;
                try { startActivity(new Intent(Intent.ACTION_VIEW, r.getUrl())); } catch (ActivityNotFoundException e) { /* sem navegador */ }
                return true;
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) {
                if (escolha != null) escolha.onReceiveValue(null);
                escolha = cb;
                try { startActivityForResult(p.createIntent(), 1); } catch (ActivityNotFoundException e) { escolha = null; return false; }
                return true;
            }
        });
        if (b == null || web.restoreState(b) == null) web.loadUrl(BuildConfig.SITE);
        Vigia.agendar(this);
    }

    @Override protected void onActivityResult(int q, int r, Intent d) {
        if (q == 1 && escolha != null) { escolha.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(r, d)); escolha = null; }
    }

    @Override public void onRequestPermissionsResult(int q, String[] p, int[] r) { avisarPagina(); }
    @Override protected void onSaveInstanceState(Bundle b) { super.onSaveInstanceState(b); web.saveState(b); }
    @Override protected void onResume() { super.onResume(); web.onResume(); Vigia.appAberto = true; avisarPagina(); }
    @Override protected void onPause() { Vigia.appAberto = false; web.onPause(); super.onPause(); }
    @Override protected void onDestroy() { web.destroy(); super.onDestroy(); }
    @Override public void onBackPressed() { if (web.canGoBack()) web.goBack(); else super.onBackPressed(); }

    private void avisarPagina() { web.evaluateJavascript("window.avisosMudou&&window.avisosMudou()", null); }

    private final class Ponte {
        @JavascriptInterface public boolean permitido() { return getSystemService(NotificationManager.class).areNotificationsEnabled(); }

        @JavascriptInterface public void pedir() {
            runOnUiThread(() -> {
                if (Build.VERSION.SDK_INT >= 33 && !permitido()) requestPermissions(new String[] {Manifest.permission.POST_NOTIFICATIONS}, 2);
                else avisarPagina();
            });
        }

        @JavascriptInterface public void ajustes() {
            startActivity(new Intent(android.provider.Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                .putExtra(android.provider.Settings.EXTRA_APP_PACKAGE, getPackageName()));
        }

        @JavascriptInterface public void salvar(String json) {
            boolean ligado;
            try { ligado = new JSONObject(json).optBoolean("ligado"); } catch (JSONException e) { return; }
            android.content.SharedPreferences.Editor ed = Vigia.dados(Tela.this).edit().putString("config", json).remove("etag");
            if (!ligado) ed.remove("vistas"); // ao religar, começa do zero em vez de avisar tudo de uma vez
            ed.apply();
            Vigia.agendar(Tela.this);
            if (ligado && !Vigia.dados(Tela.this).contains("vistas")) new Thread(() -> { try { Vigia.conferir(Tela.this); } catch (Exception e) { /* tenta na próxima rodada */ } }).start();
        }

        @JavascriptInterface public void copiar(String texto) {
            runOnUiThread(() -> getSystemService(ClipboardManager.class).setPrimaryClip(ClipData.newPlainText("Next News", texto)));
        }
    }
}
