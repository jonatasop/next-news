"""Classificação, mata-mata e placares dos campeonatos do Corinthians, lidos das páginas da Wikipédia (CC BY-SA)."""
import json, re, sys, time, unicodedata, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path

ARQ = Path(__file__).parent / "site" / "torneios.json"
HOJE = datetime.now(timezone(timedelta(hours=-3)))
VAZIAS = {"br", "img", "hr", "input", "link", "meta", "wbr", "col", "source", "area", "base", "embed", "track"}
CURTO = {"Athletico Paranaense": "Athletico-PR", "Atlético Paranaense": "Atlético-PR", "América de Natal": "América-RN", "Atlético Mineiro": "Atlético-MG", "Atlético Goianiense": "Atlético-GO", "Vasco da Gama": "Vasco",
         "Red Bull Bragantino": "Bragantino", "RB Bragantino": "Bragantino", "Grêmio Novorizontino": "Novorizontino", "América Mineiro": "América-MG",
         "Operário Ferroviário": "Operário-PR", "Sport Recife": "Sport", "Botafogo (SP)": "Botafogo-SP", "Velo Clube Rioclarense": "Velo Clube"}
FASES = [(r"fifth round|quinta fase", "5ª fase"), (r"knockout round play-?offs|play-?offs", "Playoffs"), (r"round of 16|oitavas", "Oitavas de final"),
         (r"quarter-?\s?finals?|quartas", "Quartas de final"), (r"semi-?\s?finals?|semifina", "Semifinal"), (r"^(the )?finals?$|^fina(l|is)$|^match$", "Final")]


def T(nome, tipo, paginas, **k):
    return {"nome": nome, "tipo": tipo, "paginas": paginas, **k}


REGRA_SP = "Não é pontos corridos nem tem grupos. Cada time faz só 8 jogos, e todos ficam na mesma tabela. Os 8 primeiros vão ao mata-mata: 1º x 8º, 2º x 7º, 3º x 6º e 4º x 5º."
FAIXAS_SP = [[1, "1º ao 8º: vão às quartas de final"], [9, "9º ao 14º: eliminados"], [15, "15º e 16º: rebaixados"]]
TEMPORADAS = {
    "2027": [
        T("Paulistão", "misto", ["2027 Campeonato Paulista"], tv="HBO Max passa todos. Record, CazéTV e TNT dividem os principais.",
          regra=REGRA_SP, faixas=FAIXAS_SP, zonas=[[1, 8, "Quartas de final", "a"], [15, 16, "Rebaixamento", "r"]],
          potes=[["A", "Corinthians, Palmeiras, Santos e São Paulo"], ["B", "Bragantino, Capivariano, Novorizontino e Portuguesa"],
                 ["C", "Botafogo-SP, Guarani, Mirassol e Primavera"], ["D", "Ferroviária, Juventus, Noroeste e São Bernardo"]],
          fases=[["Quartas de final", ["2027-02-21"]], ["Semifinal", ["2027-02-28"]], ["Final", ["2027-03-07"]]]),
        T("Brasileirão", "pontos", ["2027 Campeonato Brasileiro Série A"], tv="Globo, SporTV, GE TV, Premiere, Record, CazéTV ou Prime Video. O canal de cada jogo sai perto da rodada.",
          zonas=[[1, 4, "Libertadores", "a"], [5, 6, "Pré-Libertadores", "b"], [7, 12, "Sul-Americana", "c"], [17, 20, "Rebaixamento", "r"]]),
        T("Copa do Brasil", "copa", ["2027 Copa do Brasil"], tv="Globo, SporTV, GE TV, Premiere, ESPN, Disney+ ou Prime Video, conforme o jogo.",
          nota="O Corinthians entra na 5ª fase. O adversário sai em sorteio.",
          fases=[["5ª fase", ["2027-02-24", "2027-03-03", "2027-03-17", "2027-04-21"]], ["Oitavas de final", ["2027-05-12", "2027-06-02", "2027-06-20", "2027-06-23"]],
                 ["Quartas de final", ["2027-08-22", "2027-08-29"]], ["Semifinal", ["2027-10-31", "2027-11-07"]], ["Final", ["2027-12-05"]]]),
        T("Sul-Americana", "misto", ["2027 Copa Sudamericana", "2027 Copa Sudamericana group stage", "2027 Copa Sudamericana final stages"],
          tv="ESPN e Disney+. Alguns jogos de graça no canal da TNT Sports no YouTube.", nota="O sorteio dos grupos é em 17 de março. A fase de grupos vai de 6 de abril a 27 de maio.",
          fases=[["Playoffs", ["2027-07-21", "2027-07-28"]], ["Oitavas de final", ["2027-08-11", "2027-08-18"]], ["Quartas de final", ["2027-09-08", "2027-09-15"]],
                 ["Semifinal", ["2027-10-13", "2027-10-20"]], ["Final", ["2027-11-20"]]]),
    ],
    "2026": [
        T("Paulistão", "misto", ["2026 Campeonato Paulista"], regra=REGRA_SP, faixas=FAIXAS_SP, zonas=[[1, 8, "Quartas de final", "a"], [15, 16, "Rebaixamento", "r"]]),
        T("Brasileirão", "pontos", ["2026 Campeonato Brasileiro Série A"]),
        T("Copa do Brasil", "copa", ["2026 Copa do Brasil"]),
        T("Supercopa", "copa", ["2026 Supercopa do Brasil"]),
        T("Libertadores", "misto", ["2026 Copa Libertadores", "2026 Copa Libertadores group stage", "2026 Copa Libertadores final stages"]),
    ],
}


class Leitor(HTMLParser):
    """Guarda, na ordem da página, os títulos e as tabelas (inclusive uma tabela dentro da outra)."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.pilha, self.pula, self.saida, self.tabelas, self.titulo = [], 0, [], [], None

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag in VAZIAS:
            if tag == "br":
                self.handle_data(" ")
            return
        c = a.get("class", "").split()
        some = tag in ("style", "script") or bool({"reference", "navbar", "mw-editsection", "sortkey"} & set(c)) or "display:none" in a.get("style", "").replace(" ", "")
        self.pilha.append((tag, some)); self.pula += some
        if self.pula:
            return
        if tag in ("h2", "h3", "h4", "h5"):
            self.titulo = [int(tag[1]), ""]
        elif tag == "table":
            t = {"linhas": [], "classe": c}; self.tabelas.append(t); self.saida.append(("t", t))
        elif self.tabelas and tag == "tr":
            self.tabelas[-1]["linhas"].append([])
        elif self.tabelas and tag in ("td", "th"):
            if not self.tabelas[-1]["linhas"]:
                self.tabelas[-1]["linhas"].append([])
            self.tabelas[-1]["linhas"][-1].append({"x": "", "c": c})

    def handle_endtag(self, tag):
        if tag not in [t for t, _ in self.pilha]:
            return
        while self.pilha:
            t, some = self.pilha.pop()
            if not self.pula:
                if t == "table" and self.tabelas:
                    self.tabelas.pop()
                elif t in ("h2", "h3", "h4", "h5") and self.titulo:
                    self.saida.append(("h", (self.titulo[0], limpa(self.titulo[1])))); self.titulo = None
            self.pula -= some
            if t == tag:
                break

    def handle_data(self, d):
        if self.pula:
            return
        if self.titulo:
            self.titulo[1] += d
        elif self.tabelas and self.tabelas[-1]["linhas"] and self.tabelas[-1]["linhas"][-1]:
            self.tabelas[-1]["linhas"][-1][-1]["x"] += d


def limpa(x):
    return re.sub(r"\s+", " ", re.sub(r"\[[^\]]{1,8}\]", "", x.replace("\xa0", " ").replace("\u200b", ""))).strip()


def simples(t):
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if c.isalnum())


def time_(x, paulista=False):
    x = re.sub(r"\s*\((?:[A-Z]{1,2}|[A-Z](?:, ?[A-Z])+|H|TH)\)$", "", limpa(x)).strip()
    x = CURTO.get(x, x)
    return "Botafogo-SP" if paulista and x == "Botafogo" else x


def placar(x):
    m = re.search(r"(?<!\d)(\d{1,2})\s*[–−-]\s*(\d{1,2})(?!\d)", x)
    return [int(m[1]), int(m[2])] if m else None


def penaltis(x):
    m = re.search(r"\((\d{1,2})\s*[–−-]\s*(\d{1,2})\s*p", x) or re.search(r"\(p\w*\.?\)?\s*(\d{1,2})\s*[–−-]\s*(\d{1,2})", x)
    return [int(m[1]), int(m[2])] if m else None


def classificacao(t, pau, antiga=False):
    """Tabela de pontos. Devolve (linhas, resultados das colunas de confronto, se houver)."""
    for i, cab in enumerate(t["linhas"][:3]):
        n = [limpa(c["x"]).rstrip(".") for c in cab]
        if "Pos" in n[:2] and "Pts" in n and "Pld" in n:
            break
    else:
        return None
    onde = {k: n.index(v) for k, v in (("pos", "Pos"), ("j", "Pld"), ("v", "W"), ("e", "D"), ("d", "L"), ("gp", "GF"), ("gc", "GA"), ("sg", "GD"), ("pts", "Pts")) if v in n}
    if len(onde) < 9:
        return None
    linhas, crus = [], []
    for l in t["linhas"][i + 1:]:
        x = [limpa(c["x"]) for c in l]
        if len(x) <= onde["pts"] or not re.fullmatch(r"\d+", x[onde["pos"]]):
            continue
        try:
            num = {k: int(re.sub(r"[^\d-]", "", x[p].replace("−", "-").replace("–", "-")) or 0) for k, p in onde.items()}
        except ValueError:
            continue
        linhas.append({"time": time_(x[onde["pos"] + 1], pau), **num}); crus.append(x)
    # confere as contas: linha adulterada ou coluna trocada não entra
    erradas = [l["time"] for l in linhas if l["j"] != l["v"] + l["e"] + l["d"] or l["sg"] != l["gp"] - l["gc"]]
    # nas edições antigas a própria fonte tem um ou outro número trocado: tolera poucas linhas
    if len(linhas) < 3 or len(erradas) > (max(1, len(linhas) // 5) if antiga else 0):
        return None
    q, jogos = len(linhas), []
    if all(len(x) >= q + onde["pts"] + 1 for x in crus):
        jogos = cruza([l["time"] for l in linhas], [x[-q:] for x in crus])
    return linhas, jogos


def cruza(times, celulas):
    """Quadro mandante x visitante. A diagonal precisa estar vazia, senão a ordem não é a que se pensa."""
    if any(placar(celulas[i][i]) for i in range(len(times))):
        return []
    return [(times[i], times[j], p) for i in range(len(times)) for j in range(len(times)) if i != j and (p := placar(celulas[i][j]))]


def quadro(t, pau):
    ls = t["linhas"]
    if not ls or not ls[0] or not re.match(r"home\b.*away", limpa(ls[0][0]["x"]), re.I):
        return None
    corpo = [[limpa(c["x"]) for c in l] for l in ls[1:] if len(l) == len(ls[0])]
    return cruza([time_(l[0], pau) for l in corpo], [l[1:] for l in corpo]) if len(corpo) == len(ls[0]) - 1 else None


def confrontos(t, pau):
    """Tabelas "Team 1 | Agg. | Team 2 | 1st leg | 2nd leg" e "Team 1 | Score | Team 2"."""
    if not t["linhas"]:
        return None
    n = [limpa(c["x"]).lower() for c in t["linhas"][0]]
    if len(n) < 3 or n[0] != "team 1" or n[2] != "team 2":
        return None
    r = []
    for l in t["linhas"][1:]:
        x = [limpa(c["x"]) for c in l]
        if len(x) < 3:
            continue
        c = {"a": time_(x[0], pau), "b": time_(x[2], pau), "total": placar(x[1]), "pen": penaltis(x[1])}
        if len(n) >= 5 and len(x) >= 5:
            c["ida"], c["volta"] = placar(x[3]), placar(x[4])
        r.append(c)
    return r


def jogo_solto(t, pau):
    """Caixa de um jogo só (fhome, fscore, faway)."""
    v = {k: limpa(c["x"]) for l in t["linhas"] for c in l for k in ("fhome", "fscore", "faway") if k in c["c"]}
    if len(v) < 3:
        return None
    pen, junto = None, [limpa(c["x"]) for l in t["linhas"] for c in l]
    if any(re.match(r"penalties", x, re.I) for x in junto):
        pen = next((p for i, x in enumerate(junto) if re.match(r"penalties", x, re.I) for y in junto[i + 1:i + 4] if (p := placar(y))), None)
    return {"a": time_(v["fhome"], pau), "b": time_(v["faway"], pau), "total": placar(v["fscore"]), "pen": pen}


def definido(x):
    return bool(x) and not re.search(r"winner|loser|vencedor|\bTBD\b|definir|^[A-H]?\d[A-H]?$|\d(st|nd|rd|th)\b|^match|^seed", x, re.I)


def ler_pagina(html, pau=False):
    p = Leitor(); p.feed(html); p.close()
    trilha, tabela, res, chave, soltos = {}, None, [], {}, {}
    for tipo, x in p.saida:
        if tipo == "h":
            trilha = {k: v for k, v in trilha.items() if k < x[0]}; trilha[x[0]] = x[1]
            continue
        nomes = [trilha[k] for k in sorted(trilha, reverse=True)]
        fase = next((f for t in nomes for er, f in FASES if re.search(er, t, re.I)), None)
        c = classificacao(x, pau)
        if c:
            if any(l["time"] == "Corinthians" for l in c[0]) and (not tabela or len(c[0]) > len(tabela["linhas"])):
                g = re.match(r"(?:Group|Grupo) ([A-H])\b", nomes[0]) if nomes else None
                tabela = {"titulo": f"Grupo {g[1]}" if g else "", "linhas": c[0]}
            res += c[1]; continue
        q = quadro(x, pau)
        if q is not None:
            res += q; continue
        c = confrontos(x, pau)
        if c is not None:
            if fase:
                chave.setdefault(fase, []).extend(c)
            continue
        j = jogo_solto(x, pau)
        if j and fase:
            soltos.setdefault(fase, []).append(j)
    for f, js in soltos.items():
        if f in chave:
            continue
        for j in js:  # ida e volta em caixas separadas viram um confronto só
            par = next((c for c in chave.get(f, []) if c["a"] == j["b"] and c["b"] == j["a"] and "volta" not in c and definido(c["a"]) and definido(c["b"])), None)
            if par:
                par["ida"], par["volta"] = par["total"], j["total"] and j["total"][::-1]  # sempre na ordem do time da ida
                par["total"] = [par["ida"][0] + j["total"][1], par["ida"][1] + j["total"][0]] if par["ida"] and j["total"] else None
                par["pen"] = j["pen"] and j["pen"][::-1]
            else:
                chave.setdefault(f, []).append(j)
    ordem = [f for _, f in FASES]
    lista = []
    for f in ordem:
        cs = [{k: v for k, v in {**c, "a": c["a"] if definido(c["a"]) else "", "b": c["b"] if definido(c["b"]) else ""}.items() if v not in (None, "")} for c in chave.get(f, [])]
        cs = [c for c in cs if c.get("a") or c.get("b")]
        if cs:
            lista.append({"fase": f, "confrontos": cs})
    return {"tabela": tabela, "chave": lista, "res": res}


# ---- Brasileirão dos anos anteriores: não muda mais, então cada ano é lido uma vez só ----
VERSAO, PRIMEIRO = 2, 1959
PALAVRAS = [(r"(?:final|overall|aggregate|general) (?:standings|table|classification|ranking)|^standings$", "Classificação final"), (r"league table|^table$|^classification$", "Classificação"),
            (r"repechage|repecharge|play-?\s?out", "Repescagem"), (r"(first|1st) (?:phase|stage|round)", "1ª fase"), (r"(second|2nd) (?:phase|stage|round)", "2ª fase"),
            (r"(third|3rd) (?:phase|stage|round)", "3ª fase"), (r"(fourth|4th) (?:phase|stage|round)", "4ª fase"), (r"(fifth|5th) (?:phase|stage|round)", "5ª fase"), (r"preliminar", "Fase preliminar"),
            (r"relegation", "Contra o rebaixamento"), (r"final (?:phase|stage|round|group)", "Fase final"), (r"group stage|group phase", "Fase de grupos"), (r"knock-?\s?out", "Mata-mata"),
            (r"third.place|3rd place", "Disputa do 3º lugar")] + FASES
# edições sem página própria: só o campeão, conforme a lista do artigo principal da Wikipédia
SO_CAMPEAO = {1959: "Bahia", 1960: "Palmeiras", 1961: "Santos", 1962: "Santos", 1963: "Santos"}
GRUPO = re.compile(r"\b(?:group|grupo)\s+([A-Z]{1,2}|\d{1,2})\b", re.I)


def traduz(trilha):
    """Nome da fase em português, a partir dos títulos da página (do maior para o menor)."""
    fase = grupo = turno = ""
    for t in trilha:
        fase = next((n for er, n in PALAVRAS if re.search(er, t, re.I)), fase)
        if g := GRUPO.search(t):
            grupo = f"Grupo {g[1].upper()}"
        if m := re.search(r"^(first|second|1st|2nd) (?:turn|leg|half)", t, re.I):
            turno = "1º turno" if m[1].lower() in ("first", "1st") else "2º turno"
        if m := re.search(r"\b(blue|white|green|yellow|red) (?:module|group)|m[oó]dulo (azul|branco|verde|amarelo)", t, re.I):
            grupo = "Módulo " + ({"blue": "Azul", "white": "Branco", "green": "Verde", "yellow": "Amarelo", "red": "Vermelho"}.get((m[1] or "").lower()) or (m[2] or "").title())
    return " · ".join(x for x in (fase, turno, grupo) if x)


def ler_historico(html):
    p = Leitor(); p.feed(html); p.close()
    trilha, tabelas, chave, res, campeao, soltos = {}, [], {}, [], "", {}
    for tipo, x in p.saida:
        if tipo == "h":
            trilha = {k: v for k, v in trilha.items() if k < x[0]}; trilha[x[0]] = x[1]
            continue
        if not campeao:
            for l in x["linhas"][:14]:
                if len(l) == 2 and re.fullmatch(r"champions?", limpa(l[0]["x"]), re.I):
                    campeao = time_(re.split(r"\s*\(|\s+\d+(?:st|nd|rd|th)\b", limpa(l[1]["x"]))[0])
        nome = traduz([trilha[k] for k in sorted(trilha)])
        if c := classificacao(x, False, True):
            tabelas.append([nome, c[0]]); res += c[1]
        elif (q := quadro(x, False)) is not None:
            res += q
        elif (c := confrontos(x, False)) is not None:
            chave.setdefault(nome or "Mata-mata", []).extend(c)
        elif j := jogo_solto(x, False):
            soltos.setdefault(nome or "Mata-mata", []).append(j)
        elif len(x["linhas"]) > 2 and any("Corinthians" in c["x"] for l in x["linhas"] for c in l) and len(x["linhas"][0]) > 2:
            print(f"  não entendi: {[*trilha.values()]} {[limpa(c['x'])[:14] for c in x['linhas'][0]][:14]} / {[limpa(c['x'])[:22] for c in x['linhas'][1]][:14]}")
    for f, js in soltos.items():
        if f not in chave:
            chave[f] = js
    ch = []
    for f, cs in chave.items():
        cs = [{k: v for k, v in c.items() if v is not None} for c in cs if definido(c["a"]) and definido(c["b"])]
        if cs:
            ch.append({"fase": f, "confrontos": cs})
    vistos = {f"{a} x {b}": {"jogo": f"{a} x {b}", "placar": pl} for a, b, pl in res if "Corinthians" in (a, b)}
    return {"campeao": campeao, "tabelas": [{"titulo": n, "linhas": [[l[k] for k in ("pos", "time", "pts", "j", "v", "e", "d", "sg")] for l in ls]} for n, ls in tabelas],
            "chave": ch, "jogos": [*vistos.values()]}


def titulos(ano):
    b = f"{ano} Campeonato Brasileiro Série A"
    if ano < 1971:
        return [f"{b} (Torneio Roberto Gomes Pedrosa)", f"{b} (Taça Brasil)", f"{ano} Torneio Roberto Gomes Pedrosa", f"{ano} Taça Brasil", b]
    return [b, "Copa João Havelange"] if ano == 2000 else [b, f"{ano} Campeonato Brasileiro"]


def historico(limite=200):
    arq, inicio = ARQ.with_name("historico.json"), time.time()
    h = json.loads(arq.read_text("utf-8")) if arq.exists() else {}
    if h.get("v") != VERSAO:
        h = {"v": VERSAO, "anos": {}, "falta": {}}
    hoje = HOJE.strftime("%Y-%m-%d")
    # ano que falhou só é tentado de novo uma semana depois
    fila = [a for a in range(int(min(TEMPORADAS)) - 1, PRIMEIRO - 1, -1) if str(a) not in h["anos"] and (a in SO_CAMPEAO or h["falta"].get(str(a), "") < (HOJE - timedelta(days=7)).strftime("%Y-%m-%d"))]
    for ano in fila:
        if time.time() - inicio > limite:
            break
        eds, vistos = [], set()
        for t in titulos(ano) + (["2008 Campeonato Brasileiro Série B"] if ano == 2008 else []):
            if eds and ano >= 1971 and "Série B" not in t:
                continue
            try:
                e = ler_historico(baixar(t))
            except LookupError:
                continue
            except Exception as x:
                print(f"{ano} {t}: {type(x).__name__} {x}"); continue
            finally:
                time.sleep(.7)
            sinal = json.dumps([e["tabelas"], e["chave"]])
            if sinal in vistos or not (e["tabelas"] or e["chave"]):
                continue
            vistos.add(sinal)
            e["nome"] = "Série B" if "Série B" in t else "Torneio Roberto Gomes Pedrosa" if "Roberto" in t else "Taça Brasil" if "Taça" in t else "Copa João Havelange" if ano == 2000 else ""
            e["fonte"] = "https://en.wikipedia.org/wiki/" + urllib.parse.quote(t.replace(" ", "_"))
            eds.append(e)
        if not eds and ano in SO_CAMPEAO:
            eds = [{"campeao": SO_CAMPEAO[ano], "tabelas": [], "chave": [], "jogos": [], "nome": "Taça Brasil", "fonte": "https://en.wikipedia.org/wiki/" + urllib.parse.quote("Campeonato_Brasileiro_Série_A")}]
        if eds:
            h["anos"][str(ano)] = eds; h["falta"].pop(str(ano), None)
            for e in eds:
                print(f"{ano} {e['nome']}: campeão {e['campeao'] or '?'}; tabelas {[(t['titulo'], len(t['linhas'])) for t in e['tabelas']]}; mata-mata {[(f['fase'], len(f['confrontos'])) for f in e['chave']]}; jogos {len(e['jogos'])}")
        else:
            h["falta"][str(ano)] = hoje; print(f"{ano}: nada encontrado")
    if fila:
        arq.write_text(json.dumps(h, ensure_ascii=False, separators=(",", ":")), "utf-8")


def baixar(titulo):
    q = urllib.parse.urlencode({"action": "parse", "page": titulo, "prop": "text", "format": "json", "formatversion": 2, "redirects": 1, "maxlag": 5})
    r = urllib.request.Request("https://en.wikipedia.org/w/api.php?" + q, headers={"User-Agent": "NextNews/1.0 (https://github.com/jonatasop/next-news)"})
    with urllib.request.urlopen(r, timeout=40) as f:
        d = json.load(f)
    if "error" in d:
        raise LookupError(d["error"].get("code"))
    return d["parse"]["text"]


def montar(ano, conf, velho):
    novo = {k: v for k, v in conf.items() if k != "paginas"}
    novo.update({k: velho[k] for k in ("tabela", "chave", "jogos", "fonte") if velho.get(k)})
    partes = []
    for i, pag in enumerate(conf["paginas"]):
        try:
            partes.append((pag, ler_pagina(baixar(pag), "Paulista" in pag)))
        except Exception as e:
            if not (isinstance(e, LookupError) and i):
                print(f"{ano} {pag}: {type(e).__name__} {e}")
        time.sleep(1)
    if not partes:
        return novo
    novo["fonte"] = "https://en.wikipedia.org/wiki/" + urllib.parse.quote(conf["paginas"][0].replace(" ", "_"))
    tab = next((p["tabela"] for _, p in reversed(partes) if p["tabela"]), None)
    chave = max((p["chave"] for _, p in partes), key=lambda c: sum(len(f["confrontos"]) for f in c))
    # página vandalizada ou pela metade não apaga o que já estava certo
    if tab and sum(l["j"] for l in tab["linhas"]) >= sum(l["j"] for l in (velho.get("tabela") or {"linhas": []})["linhas"]):
        novo["tabela"] = tab
    if chave:
        novo["chave"] = chave
    jogos = {}
    for _, p in partes:
        for a, b, r in p["res"]:
            if "Corinthians" in (a, b):
                jogos[f"{a} x {b}"] = {"jogo": f"{a} x {b}", "placar": r}
    for f in novo.get("chave", []):
        for c in f["confrontos"]:
            if "Corinthians" not in (c.get("a"), c.get("b")) or not (c.get("a") and c.get("b")):
                continue
            pares = [(c["a"], c["b"], c.get("ida"), None), (c["b"], c["a"], c.get("volta") and c["volta"][::-1], c.get("pen") and c["pen"][::-1])] if "ida" in c or "volta" in c else [(c["a"], c["b"], c.get("total"), c.get("pen"))]
            for a, b, r, pen in pares:
                if r:
                    jogos[f"{a} x {b} {f['fase']}"] = {"jogo": f"{a} x {b}", "placar": r, "fase": f["fase"], **({"pen": pen} if pen else {})}
    if jogos:
        novo["jogos"] = [*jogos.values()]
    print(f"{ano} {conf['nome']}: tabela {len((novo.get('tabela') or {'linhas': []})['linhas'])}, fases {[(f['fase'], len(f['confrontos'])) for f in novo.get('chave', [])]}, jogos do Corinthians {len(novo.get('jogos', []))}")
    return novo


def passar_placares(torneios, agenda):
    """Leva o placar da Wikipédia para a agenda. Só em jogo cuja data já chegou."""
    n, hoje = 0, HOJE.strftime("%Y-%m-%d")
    for t in torneios:
        for r in t.get("jogos", []):
            a, b = r["jogo"].split(" x ")
            for j in agenda:
                x, y = j["jogo"].split(" x ")
                if j["torneio"] == t["nome"] and (simples(a), simples(b)) == (simples(x), simples(y)) and j["de"] <= hoje and j.get("placar") != r["placar"] and (not r.get("fase") or r["fase"] == j.get("fase", r["fase"])):
                    j["placar"] = r["placar"]; n += 1
                    if r.get("pen"):
                        j["pen"] = r["pen"]
    return n


def main():
    velho = json.loads(ARQ.read_text("utf-8")) if ARQ.exists() else {}
    antes, agora = velho.get("temporadas", {}), datetime.now(timezone.utc)
    lido = velho.get("lido", {})
    fora = {}
    for ano, confs in TEMPORADAS.items():
        # a temporada que já acabou só é conferida uma vez por dia; a atual, a cada 50 minutos
        espera = timedelta(minutes=50) if ano == max(TEMPORADAS) else timedelta(hours=24)
        if ano in antes and [t["nome"] for t in antes[ano]] == [c["nome"] for c in confs] and lido.get(ano) and agora - datetime.fromisoformat(lido[ano]) < espera and "--tudo" not in sys.argv:
            guardado = {t["nome"]: t for t in antes[ano]}
            fora[ano] = [{**{k: guardado[c["nome"]][k] for k in ("tabela", "chave", "jogos", "fonte") if k in guardado[c["nome"]]}, **{k: v for k, v in c.items() if k != "paginas"}} for c in confs]
            continue
        guardado = {t["nome"]: t for t in antes.get(ano, [])}
        fora[ano] = [montar(ano, c, guardado.get(c["nome"], {})) for c in confs]
        lido[ano] = agora.isoformat(timespec="seconds")
    ARQ.write_text(json.dumps({"lido": lido, "temporadas": fora}, ensure_ascii=False, separators=(",", ":")), "utf-8")
    arq = ARQ.with_name("jogos.json")
    agenda = json.loads(arq.read_text("utf-8"))
    if n := passar_placares(fora[max(fora)], agenda):
        arq.write_text("[\n" + ",\n".join(json.dumps(j, ensure_ascii=False) for j in agenda) + "\n]\n", "utf-8")
        print(f"{n} placares levados para a agenda")


if __name__ == "__main__":
    main()
    historico()
