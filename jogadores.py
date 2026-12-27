"""Monta site/jogadores.json, usado em Esportes > Promessas.

Fonte: transfermarkt-datasets, de David Cariboo (domínio público, CC0), uma base pronta com dados do Transfermarkt.
Só baixa de novo quando a base muda; em geral este passo termina em um segundo.
"""
import csv, gzip, io, json, sys, tempfile, urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

BASE = "https://pub-e682421888d945d684bcae8890b0ec20.r2.dev/data/"
ARQ = Path(__file__).parent / "site" / "jogadores.json"
VERSAO = 1
csv.field_size_limit(10_000_000)


def pedir(nome, metodo="GET"):
    return urllib.request.urlopen(urllib.request.Request(BASE + nome, method=metodo, headers={"User-Agent": "NextNews/1.0"}), timeout=120)


def tabela(nome):
    """Lê o CSV linha a linha, sem carregar tudo na memória."""
    with tempfile.TemporaryFile() as tmp:
        with pedir(nome + ".csv.gz") as r:
            while b := r.read(1 << 20):
                tmp.write(b)
        tmp.seek(0)
        yield from csv.DictReader(io.TextIOWrapper(gzip.open(tmp), encoding="utf-8", newline=""))


def main():
    with pedir("appearances.csv.gz", "HEAD") as r:
        marca = f"{VERSAO} {r.headers.get('ETag') or r.headers.get('Last-Modified')}"
    if ARQ.exists() and json.loads(ARQ.read_text("utf-8")).get("marca") == marca:
        return print("Jogadores: base sem mudança")
    comp = {c["competition_id"]: c for c in tabela("competitions")}
    ligas = {i: c for i, c in comp.items() if c.get("type") == "domestic_league" or c.get("sub_type") == "first_tier"}
    print("Ligas:", ", ".join(sorted(f"{c.get('country_name')} ({i})" for i, c in ligas.items())))
    linhas = [a for a in ((a["player_id"], a["date"], a["goals"], a["assists"], a["yellow_cards"], a["red_cards"], a["minutes_played"])
                          for a in tabela("appearances")) if a[1] >= "2025"]
    ate = max(a[1] for a in linhas)
    desde = (datetime.fromisoformat(ate) - timedelta(days=365)).strftime("%Y-%m-%d")
    soma = defaultdict(lambda: [0] * 6)
    for p, d, *n in linhas:
        if d > desde:
            s = soma[p]; s[0] += 1
            for k, v in enumerate(n):
                s[k + 1] += int(float(v or 0))
    saida, corte = [], str(int(ate[:4]) - 1)
    for p in tabela("players"):
        nasc = (p.get("date_of_birth") or "")[:10]
        if len(nasc) < 10 or (p.get("last_season") or "0") < corte or p.get("position") in ("", "Missing"):
            continue
        c = ligas.get(p.get("current_club_domestic_competition_id")) or {}
        saida.append([p["name"], nasc, p.get("sub_position") or p.get("position"), p.get("country_of_citizenship") or "", p.get("current_club_name") or "",
                      c.get("country_name") or "", int(float(p.get("market_value_in_eur") or 0)), int(p["player_id"]), *soma.get(p["player_id"], [0] * 6)])
    saida.sort(key=lambda j: -j[6])
    if len(saida) < 1000:
        sys.exit("Jogadores: base veio incompleta, mantendo a anterior")
    ARQ.write_text(json.dumps({"marca": marca, "desde": desde, "ate": ate, "jogadores": saida}, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"Jogadores: {len(saida)}, de {desde} a {ate}, {ARQ.stat().st_size // 1024} KB, com valor {sum(j[6] > 0 for j in saida)}, com jogos {sum(j[8] > 0 for j in saida)}")
    print("Por liga:", Counter(j[5] for j in saida).most_common(60)); print("Colombianos:", sum(j[3] == "Colombia" for j in saida)); print("Posições:", Counter(j[2] for j in saida))
    print("Exemplos:", [j for j in saida if j[0] in ("Kaio César", "Gabriel Paulista", "Yuri Alberto")], saida[0])


main()
