package br.nextnews.app;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.Calendar;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import org.json.JSONArray;
import org.json.JSONObject;

/** Confere as notícias em segundo plano e mostra os avisos. */
public class Vigia extends JobService {
    static final int TAREFA = 1;
    static final String CANAL = "noticias";
    static volatile boolean appAberto;

    static SharedPreferences dados(Context c) { return c.getSharedPreferences("avisos", MODE_PRIVATE); }

    static JSONObject config(Context c) {
        try { return new JSONObject(dados(c).getString("config", "{}")); } catch (Exception e) { return new JSONObject(); }
    }

    static void agendar(Context c) {
        JobScheduler js = c.getSystemService(JobScheduler.class);
        if (!config(c).optBoolean("ligado")) { js.cancel(TAREFA); return; }
        c.getSystemService(NotificationManager.class).createNotificationChannel(
            new NotificationChannel(CANAL, "Notícias", NotificationManager.IMPORTANCE_DEFAULT));
        if (js.getPendingJob(TAREFA) != null) return;
        js.schedule(new JobInfo.Builder(TAREFA, new ComponentName(c, Vigia.class))
            .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).setPersisted(true)
            .setRequiresBatteryNotLow(true).setPeriodic(30 * 60 * 1000L).build());
    }

    @Override public boolean onStartJob(JobParameters p) {
        new Thread(() -> {
            boolean falhou = false;
            try { conferir(this); } catch (Exception e) { falhou = true; }
            jobFinished(p, falhou);
        }).start();
        return true;
    }

    @Override public boolean onStopJob(JobParameters p) { return true; }

    static synchronized void conferir(Context c) throws Exception {
        JSONObject cfg = config(c);
        if (!cfg.optBoolean("ligado") || Filtro.silencio(cfg, Calendar.getInstance().get(Calendar.HOUR_OF_DAY))) return;
        SharedPreferences d = dados(c);
        String[] etag = {d.getString("etag", null)};
        String corpo = baixar(BuildConfig.SITE + "avisos.json", etag);
        if (corpo == null) return; // nada mudou: nem baixa o arquivo
        JSONArray lista = new JSONObject(corpo).getJSONArray("noticias");
        boolean primeira = !d.contains("vistas");
        Set<String> vistas = new HashSet<>(d.getStringSet("vistas", new HashSet<>()));
        List<JSONObject> novas = Filtro.novas(cfg, lista, vistas, primeira);
        Set<String> atuais = new HashSet<>();
        for (int i = 0; i < lista.length(); i++) atuais.add(lista.getJSONObject(i).getString("id"));
        vistas.retainAll(atuais);
        d.edit().putStringSet("vistas", vistas).putString("etag", etag[0]).apply();
        if (!appAberto) mostrar(c, novas);
    }

    static void mostrar(Context c, List<JSONObject> novas) {
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        if (novas.size() > 4) {
            Notification.InboxStyle linhas = new Notification.InboxStyle();
            for (JSONObject n : novas.subList(0, Math.min(6, novas.size()))) linhas.addLine(n.optString("titulo"));
            nm.notify("resumo", 0, new Notification.Builder(c, CANAL).setSmallIcon(R.drawable.aviso)
                .setContentTitle(novas.size() + " notícias novas").setContentText(novas.get(0).optString("titulo"))
                .setStyle(linhas).setAutoCancel(true).setContentIntent(PendingIntent.getActivity(c, 0,
                    new Intent(c, Tela.class), PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT)).build());
            return;
        }
        for (JSONObject n : novas) {
            Uri link = Uri.parse(n.optString("url"));
            Intent abrir = "https".equals(link.getScheme()) ? new Intent(Intent.ACTION_VIEW, link) : new Intent(c, Tela.class);
            String resumo = n.optString("resumo");
            nm.notify(n.optString("id"), 1, new Notification.Builder(c, CANAL).setSmallIcon(R.drawable.aviso)
                .setContentTitle(n.optString("titulo")).setContentText(resumo).setSubText(n.optString("fonte"))
                .setStyle(new Notification.BigTextStyle().bigText(resumo)).setAutoCancel(true)
                .setContentIntent(PendingIntent.getActivity(c, n.optString("id").hashCode(), abrir,
                    PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT)).build());
        }
    }

    static String baixar(String url, String[] etag) throws Exception {
        HttpURLConnection h = (HttpURLConnection) new URL(url).openConnection();
        h.setConnectTimeout(20000); h.setReadTimeout(30000);
        h.setUseCaches(false);
        if (etag[0] != null) h.setRequestProperty("If-None-Match", etag[0]);
        try {
            if (h.getResponseCode() == HttpURLConnection.HTTP_NOT_MODIFIED) return null;
            InputStream e = h.getInputStream();
            etag[0] = h.getHeaderField("ETag");
            ByteArrayOutputStream s = new ByteArrayOutputStream();
            byte[] b = new byte[16384];
            for (int q; (q = e.read(b)) > 0; ) s.write(b, 0, q);
            return s.toString(StandardCharsets.UTF_8.name());
        } finally { h.disconnect(); }
    }
}
