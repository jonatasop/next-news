package br.nextnews.app;

import java.text.Normalizer;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Decide quais notícias viram aviso, conforme o que a pessoa escolheu no app. */
final class Filtro {
    private Filtro() {}

    static String simples(String t) {
        return Normalizer.normalize(t, Normalizer.Form.NFD).replaceAll("\\p{M}+", "").toLowerCase(Locale.ROOT);
    }

    static boolean silencio(JSONObject cfg, int hora) {
        if (!cfg.optBoolean("silencio")) return false;
        int de = cfg.optInt("de", 22), ate = cfg.optInt("ate", 7);
        return de == ate ? false : de < ate ? hora >= de && hora < ate : hora >= de || hora < ate;
    }

    static boolean combina(JSONObject cfg, JSONObject n) {
        JSONObject areas = cfg.optJSONObject("areas");
        JSONObject a = areas == null ? null : areas.optJSONObject(n.optString("area"));
        if (a == null || !a.optBoolean("ligada")) return false;
        String texto = simples(n.optString("titulo") + " " + n.optString("resumo"));
        for (String p : cfg.optString("palavras").split(",")) {
            String s = simples(p).trim();
            if (!s.isEmpty() && texto.contains(s)) return true;
        }
        if (cfg.optBoolean("soPalavras")) return false;
        JSONArray fora = a.optJSONArray("fora");
        for (int i = 0; fora != null && i < fora.length(); i++) if (fora.optString(i).equals(n.optString("tema"))) return false;
        return !cfg.optBoolean("soImportantes") || n.optInt("peso", 2) >= 4;
    }

    /** Devolve as notícias para avisar e marca em "vistas" as que já foram avaliadas. */
    static List<JSONObject> novas(JSONObject cfg, JSONArray noticias, Set<String> vistas, boolean primeira) throws JSONException {
        List<JSONObject> saida = new ArrayList<>();
        for (int i = 0; i < noticias.length(); i++) {
            JSONObject n = noticias.getJSONObject(i);
            String id = n.getString("id");
            if (vistas.contains(id)) continue;
            boolean sim = combina(cfg, n);
            // sem a nota do Gemini ainda não dá para saber se é importante: avalia de novo na próxima vez
            if (!primeira && !sim && cfg.optBoolean("soImportantes") && !n.optBoolean("ia")) continue;
            vistas.add(id);
            if (sim && !primeira) saida.add(n);
        }
        return saida;
    }
}
