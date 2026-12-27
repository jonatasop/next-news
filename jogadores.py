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
VERSAO = 3
ANOS = 7  # anos que o app deixa filtrar
PARTES = 128  # a ficha completa fica dividida em arquivos pequenos: o celular baixa só o do jogador aberto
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
    clubes = {c["club_id"]: (c["name"], (ligas.get(c.get("domestic_competition_id")) or {}).get("country_name", "")) for c in tabela("clubs")}
    pessoas = [p for p in tabela("players") if len(p.get("date_of_birth") or "") >= 10 and p.get("position") not in ("", "Missing")]
    corte = str(max(int(p.get("last_season") or 0) for p in pessoas) - 1)
    pessoas = {p["player_id"]: p for p in pessoas if (p.get("last_season") or "0") >= corte}
    jogos = [(a["player_id"], a["date"][:10], a["competition_id"], a["player_club_id"], *(int(float(a[k] or 0)) for k in ("goals", "assists", "yellow_cards", "red_cards", "minutes_played")))
             for a in tabela("appearances") if a["player_id"] in pessoas]
    ate = max(a[1] for a in jogos); fim = int(ate[:4])
    desde = (datetime.fromisoformat(ate) - timedelta(days=365)).strftime("%Y-%m-%d")
    soma, porano, ficha, noclube = defaultdict(lambda: [0] * 6), defaultdict(lambda: [0] * 6), defaultdict(lambda: [0] * 6), defaultdict(Counter)
    for p, d, c, k, *n in jogos:
        a = int(d[:4]); noclube[p, a][k] += 1
        for alvo in ([soma[p]] if d > desde else []) + [porano[p, a], ficha[p, a, k, c]]:
            alvo[0] += 1
            for i, v in enumerate(n):
                alvo[i + 1] += v
    valores = defaultdict(list)
    for v in tabela("player_valuations"):
        if v["player_id"] in pessoas:
            valores[v["player_id"]].append((v["date"][:10], int(float(v["market_value_in_eur"] or 0)), v.get("current_club_name") or ""))
    for v in valores.values():
        v.sort()

    def em(p, dia, maximo=800):
        """Último valor conhecido até o dia, se não for antigo demais."""
        ult = next((x for x in reversed(valores.get(p, [])) if x[0] <= dia), None)
        return ult if ult and (datetime.fromisoformat(dia) - datetime.fromisoformat(ult[0])).days < maximo else ("", 0, "")
    umano = (datetime.fromisoformat(ate) - timedelta(days=330)).strftime("%Y-%m-%d")
    saida = []
    for i, p in pessoas.items():
        c = ligas.get(p.get("current_club_domestic_competition_id")) or {}
        saida.append([p["name"], p["date_of_birth"][:10], p.get("sub_position") or p["position"], p.get("country_of_citizenship") or "", p.get("current_club_name") or "",
                      c.get("country_name") or "", int(float(p.get("market_value_in_eur") or 0)), int(i), *soma.get(i, [0] * 6), em(i, umano)[1],
                      (p.get("contract_expiration_date") or "")[:7], (p.get("foot") or "")[:1], int(float(p.get("height_in_cm") or 0)), int(float(p.get("highest_market_value_in_eur") or 0))])
    # clube de país cujo campeonato não está na base (Colômbia, Uruguai...): vale o país da grande maioria do elenco
    elenco, pais = defaultdict(Counter), {}
    for j in saida:
        if j[4] and not j[5]:
            elenco[j[4]][j[3]] += 1
    for clube, c in elenco.items():
        (nome, n), = c.most_common(1)
        if n >= 8 and n >= .7 * sum(c.values()):
            pais[clube] = nome
    for j in saida:
        j[5] = j[5] or pais.get(j[4], "")
        if j[4] and j[5]:
            pais.setdefault(j[4], j[5])
    saida.sort(key=lambda j: -j[6])
    if len(saida) < 1000:
        sys.exit("Jogadores: base veio incompleta, mantendo a anterior")
    pasta = ARQ.parent / "jogadores"; pasta.mkdir(exist_ok=True)
    grava = lambda arq, d: arq.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), "utf-8")
    anos = list(range(fim, fim - ANOS, -1))
    for a in anos:
        # [id, jogos, gols, assistências, amarelos, vermelhos, minutos, valor no fim do ano, valor um ano antes, clube, país do clube]
        dia, linhas = min(f"{a}-12-31", ate), []
        for i in pessoas:
            v, n = em(i, dia), porano.get((i, a))
            if not n and not v[1]:
                continue
            k = clubes.get(noclube[i, a].most_common(1)[0][0], ("", "")) if n else (v[2], "")
            linhas.append([int(i), *(n or [0] * 6), v[1], em(i, f"{a - 1}{dia[4:]}" if dia[5:] != "02-29" else f"{a - 1}-02-28")[1], k[0], k[1] or pais.get(k[0], "")])
        grava(pasta / f"ano-{a}.json", linhas)
    partes = [{} for _ in range(PARTES)]
    for (i, a, k, c), n in sorted(ficha.items(), key=lambda x: (-x[0][1], -x[1][0])):
        partes[int(i) % PARTES].setdefault(i, [[], []])[0].append([a, clubes.get(k, ("",))[0], (comp.get(c) or {}).get("name", c), *n])
    for i, v in valores.items():
        # um ponto por semestre basta para o gráfico
        partes[int(i) % PARTES].setdefault(i, [[], []])[1] = [[d, x] for d, x in {f"{d[:4]}{d[5:7] > '06'}": (d[:7], x) for d, x, _ in v if x}.values()][-24:]
    for i, d in enumerate(partes):
        grava(pasta / f"{i}.json", d)
    grava(ARQ, {"marca": marca, "desde": desde, "ate": ate, "anos": anos, "partes": PARTES, "jogadores": saida})
    kb = sum(x.stat().st_size for x in pasta.iterdir()) // 1024
    print(f"Jogadores: {len(saida)}, de {desde} a {ate}, {ARQ.stat().st_size // 1024} KB, fichas {kb} KB, ano {fim}: {(pasta / f'ano-{fim}.json').stat().st_size // 1024} KB")
    print("Colômbia:", Counter(j[4] for j in saida if j[5] == "Colombia")); print("Competições:", sorted({(comp.get(c) or {}).get("name", c) for _, _, _, c in ficha}))
    print("Exemplos:", [j for j in saida if j[0] in ("Kaio César", "Juan Rengifo", "Pedro Bravo", "Alex Matos")])


main()
