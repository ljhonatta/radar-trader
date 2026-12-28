#!/usr/bin/env python3
"""Gera carrosséis prontos (JPG 1080x1350 + legenda) na pasta do VPR Insta Studio. Não usa IA nem gasta crédito.

  python3 carrossel/gerar.py                      próximo conteúdo da fila
  python3 carrossel/gerar.py --edicao manha       manha e noite: notícias coletadas na hora; tarde: próximo tema de conteudos
  python3 carrossel/gerar.py --todos              todos os conteúdos que ainda não saíram
  opções: --perfil traderjhonatta  --layout cinema|impacto|jornal|mesa  --saida PASTA

Conteúdo novo = um arquivo em carrossel/conteudos. Sem "layout" no arquivo, entra o próximo do rodízio.
"""
import argparse, base64, html, json, re, shutil, sys
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
SAIDA = Path.home() / "Insta Auto" / "Carrosseis"
LAYOUTS = ["cinema", "impacto", "jornal", "mesa"]
CHAMADA = "Fuja da corrida de ratos. Clique no link da bio e venha para a Trader School Wendell Guimarães."


def dado(p):
    tipo = "png" if str(p).endswith("png") else "jpeg"
    return f"data:image/{tipo};base64," + base64.b64encode(Path(p).read_bytes()).decode()


def rico(t):
    return re.sub(r"\*(.+?)\*", r"<em>\1</em>", html.escape(t or ""))


def velas():
    """Gráfico ilustrativo do layout mesa (sem escala nem valores)."""
    fech, x, s = [60, 52, 58, 44, 49, 38, 46, 57, 50, 66, 61, 74, 69, 80, 72, 88, 83, 95], 0, ""
    for i in range(1, len(fech)):
        a, b = fech[i - 1], fech[i]
        c = "#ff6a13" if b >= a else "#4a4a4a"
        x = i * 60 - 30
        s += (f'<path d="M{x} {200-max(a,b)*1.8-14}V{200-min(a,b)*1.8+14}" stroke="{c}" stroke-width="3"/>'
              f'<rect x="{x-15}" y="{200-max(a,b)*1.8}" width="30" height="{max(6,abs(a-b)*1.8)}" fill="{c}"/>')
    return f'<svg class="velas" viewBox="0 0 1040 220" preserveAspectRatio="none">{s}</svg>'


def slide(s, i, n, layout, tema, perfil, fotos, logo):
    t = s["t"]
    if t == "cta":  # final padrão da Trader School, igual nos 4 layouts
        return (f'<section class="cta"><div class="foto" style="background-image:url({fotos["corrida"]})"></div><img class="logo" src="{logo}">'
                f'<main></main><div class="bio"><b>Clique no link da bio</b><span>e venha para a Trader School</span></div></section>')
    foto = f'<div class="foto" style="background-image:url({fotos[s["img"]]})"></div>' if s.get("img") else ""
    corpo = ""
    if t == "numero":
        corpo += f'<div class="valor">{html.escape(s["valor"])}</div>'
    corpo += f'<h1>{rico(s["titulo"])}</h1>'
    if t == "tabela":
        corpo += "<table><tr>" + "".join(f"<th>{html.escape(c)}</th>" for c in s["cab"]) + "</tr>"
        corpo += "".join(("<tr class=total>" if l[0] == "Total" else "<tr>") + "".join(f"<td>{html.escape(c)}</td>" for c in l) + "</tr>" for l in s["linhas"]) + "</table>"
    if t == "lista":
        corpo += "<ol>" + "".join(f"<li><b>{k:02d}</b><span>{html.escape(x)}</span></li>" for k, x in enumerate(s["itens"], 1)) + "</ol>"
    if s.get("texto"):
        corpo += f'<p>{rico(s["texto"])}</p>'
    if t == "noticia":
        corpo = f'<h1>{html.escape(s["titulo"])}</h1><div class="fonte">Fonte: {html.escape(s["fonte"])}</div><p><strong>Por que importa:</strong> {rico(s["texto"])}</p>'
    seta = '<span class="seta">arraste <i></i></span>' if i < n else ""
    return (f'<section class="{layout} {t} {"com-foto f-" + s["img"] if foto else "sem-foto"} {"par" if i % 2 == 0 else "impar"}{" longa" if t == "capa" and len(s["titulo"]) > 48 else ""}">{foto}'
            f'{velas() if layout == "mesa" and t == "numero" else ""}'
            f'<header><span>{html.escape(tema)}</span><span>{i}/{n}</span></header><main>{corpo}</main>'
            f'<footer><span>{perfil["handle"]}</span>{seta}</footer></section>')


def pct(i):
    try:
        return float(i["var"].replace("%", "").replace(".", "").replace(",", "."))
    except (KeyError, ValueError):
        return 0.0


ESTRANGEIRA = re.compile(r"wall street|nasdaq|s&p|dow jones|\bfed\b|\bbce\b|zona do euro|payroll|europ|[aá]sia|\beua\b|estados unidos|\bchina|jap[aã]o|treasur", re.I)
BRASIL = re.compile(r"ibovespa|\bb3\b|brasil|copom|selic|ipca", re.I)
# manchete de sobe e desce envelhece em horas e pode contradizer a capa: o movimento já está nos números
MOVIMENTO = re.compile(r"(ibovespa|min[eé]rio|\bsoja\b|\bprata\b|\bcobre\b|\bbolsa\b|d[oó]lar|wall street|nasdaq|s&p|dow jones|petr[oó]leo|bitcoin|\bouro\b|bolsas).{0,40}"
                       r"(\bsob|\bced|\bca[ií]|queda|\balta|avan[cç]|recu|\bperd|\bganh|\bvira|\bfecha|\babre|\bopera|\bdispara|tombo|desab|\bmist|est[aá]vel|m[aá]xima|m[ií]nima|sess[aã]o|renova|ensaia|melhora|desempenho)", re.I)
# nos posts só entra notícia de veículo conhecido
VEICULOS = re.compile(r"infomoney|bora investir|exame|money ?times|folha|estad[aã]o|valor|\bg1\b|cnn|bloomberg|seu dinheiro|veja|investnews|bp ?money|reuters|uol|globo|ag[eê]ncia brasil|investing|poder360", re.I)
RUIM = re.compile(r"^[\wÀ-ú ]+ - a[cç][oõ]es|\bmoex\b|r[uú]ssia|milei|argentin|core[ai]|turquia|\bcuba\b|ataque|guerra|(ibovespa|d[oó]lar|bolsas?) hoje|tempo real|calend[aá]rio econ|agenda econ|ao vivo|mercados? hoje|no radar|[|]|outras not[ií]cias|\(\d+\)|coisas para|veja\b|confira|saiba|entenda|\?|;|\bhoje\b.*\bhoje\b|m[aá]ximas? aos?|\.\.\.|…", re.I)
# fotos possíveis por assunto: a capa usa a primeira que não apareceu nas últimas capas
FOTO = {"Câmbio": ["dolar", "predios"], "Commodities": ["petroleo"], "Global": ["novayork", "predios"], "Inflação": ["compras", "caderno"],
        "Juros": ["cofre", "relogio", "predios"], "Empresas": ["predios", "mesa"], "Dividendos": ["predios", "cofre"],
        "Day trade": ["mesa", "relogio"], "Bolsa": ["touro", "mesa", "xadrez"]}


def realce(t):
    """Marca em laranja o número da manchete; sem número, o final da frase."""
    t = t.replace("*", "")
    m = re.search(r"(?:R\$ ?|US\$ ?)?\d[\d.,]*(?: ?%| mil\b| milh[õo]es| bilh[õo]es| trilh[õo]es)+", t)
    if m:
        return f"{t[:m.start()]}*{m.group(0)}*{t[m.end():]}"
    p = t.split()
    i = max(1, round(len(p) * .62))
    return " ".join(p[:i]) + " *" + " ".join(p[i:]) + "*"


def do_edicao(turno, est):
    """Capa com a manchete principal + cotações + notícias + a ponte para a Trader School. Coleta na hora, sem IA."""
    usadas, capas = set(est.get("usadas", [])), est.get("capas", [])
    sys.path.insert(0, str(RAIZ / "coletor"))
    from datetime import timedelta
    import coletar as C
    agora = C.agora()
    falhas = []
    pl = C.placar(agora, None, falhas)
    g = {i["k"]: i for i in (pl or {}).get("itens", [])}
    # antes da abertura o dólar vem sem variação: a tabela mostra "-" e o post sai assim mesmo
    if not (g.get("IBOV", {}).get("var") and g.get("USD")):
        sys.exit("Sem cotação do Ibovespa ou do dólar agora. Nada foi gerado.")
    fontes = json.loads((RAIZ / "coletor/fontes.json").read_text())
    textos = json.loads((AQUI / "textos.json").read_text())
    serve = lambda t: 35 <= len(t) <= 105 and not RUIM.search(t) and not MOVIMENTO.search(t) and C.norm(t.strip().rstrip('.')) not in usadas
    # as já postadas entram como "vistas": a mesma história em outro veículo também não repete
    ja = [{"titulo": t, "coletadoEm": C.iso(agora)} for t in est.get("usadas", [])[-30:]]
    escolhidas = []
    for horas in ({"manha": 18, "tarde": 12, "noite": 12}[turno], 30, 54):  # dia fraco (feriado): olha mais para trás
        boas = C.coleta_simples(C.coletar(fontes, agora - timedelta(hours=horas), falhas), ja, agora, 60, serve)
        escolhidas = []
        for rodada in (0, 1):  # 1ª volta: um assunto por slide; 2ª: completa se faltou
            for n in boas:
                t = n["titulo"].strip().rstrip(".")
                if ESTRANGEIRA.search(t) and not BRASIL.search(t):
                    n["categoria"] = "Global"
                elif re.search(r"petr[oó]leo|min[eé]rio|commodit", t, re.I):  # senão a explicação falaria só de bolsa
                    n["categoria"] = "Commodities"
                if len(escolhidas) == 3:
                    break
                if not VEICULOS.search(n["fonte"]) or n["categoria"] not in textos["importa"]:
                    continue
                if any(e["titulo"] == t for e in escolhidas) or (rodada == 0 and any(e["categoria"] == n["categoria"] for e in escolhidas)):
                    continue
                escolhidas.append({**n, "titulo": t, "fonte": n["fonte"].split(" - ")[0]})
        if len(escolhidas) == 3:
            break
    if len(escolhidas) < 2:
        sys.exit(f"Só achei {len(escolhidas)} notícia(s) boa(s) de mercado agora. Nada foi gerado.")
    # a capa é a manchete principal: de preferência curta e de um assunto que não esteve nas últimas capas
    recentes = [c["cat"] for c in capas[-2:]]
    escolhidas.sort(key=lambda e: (e["categoria"] in recentes, len(e["titulo"]) > 85, e["categoria"] == "Global"))

    dia = agora.timetuple().tm_yday * 3 + ["manha", "tarde", "noite"].index(turno)  # faz os textos girarem
    ib, us = pct(g["IBOV"]), pct(g["USD"])
    d = agora.strftime("%d/%m")
    v = lambda x, a, b, c: a if x >= 0.1 else b if x <= -0.1 else c
    def manchete(sobe, cai, lado, sobem, caem):
        if (ib >= 0.1 and us >= 0.1) or (ib <= -0.1 and us <= -0.1):
            return f"Ibovespa e dólar *{sobem if ib > 0 else caem}*"
        return f"Ibovespa {v(ib, sobe, cai, lado)} e dólar *{v(us, 'sobe', 'cai', 'fica parado')}*"
    mercado, fechou = "O mercado *em números*", ""
    if pl["obs"] == "Parcial do pregão":
        quando, curto = f"Parcial das {agora.hour}h, {d}", f"Parcial das {agora.hour}h"
        if g["USD"]["var"]:
            mercado = manchete("sobe", "cai", "anda de lado", "sobem juntos", "caem juntos")
    elif pl["obs"] == "Fechamento":
        quando, curto = f"Fechamento de {d}", "Fechamento"
        if g["USD"]["var"]:
            mercado = manchete("fecha em alta", "fecha em queda", "fecha estável", "fecham em alta", "fecham em queda")
    else:  # sem pregão hoje (ou ainda não abriu): a data é a do último pregão, não a de hoje
        y = C.yahoo("^BVSP")
        du = f"{datetime.fromtimestamp(y[2], tz=C.BRT):%d/%m}" if y and y[2] else ""
        quando, curto = "Mercado antes da abertura" if turno == "manha" and agora.weekday() < 5 else "Últimos preços", "Último preço"
        fechou = f", fechamento de {du}" if du else ""
    p = textos["ponte"][dia % len(textos["ponte"])]
    fotos_usadas = {p["img"]}

    def foto(cat, evitar=()):
        op = FOTO.get(cat, []) + ["touro", "mesa", "predios", "novayork", "relogio", "cofre", "dolar"]
        f = next((f for f in op if f not in fotos_usadas and f not in evitar), None) or next(f for f in op if f not in fotos_usadas)
        fotos_usadas.add(f)
        return f
    lider, resto = escolhidas[0], escolhidas[1:]
    capa = foto(lider["categoria"], [c["img"] for c in capas[-3:]])
    mais = "mais uma notícia" if len(resto) == 1 else f"mais {len(resto)} notícias"
    chamadas = [f"E {mais} que chegam no seu bolso.", f"Entenda o que isso muda. E {mais} do dia.", f"Veja por que importa, com {mais}."]
    if len(resto) == 1:
        chamadas[0] = "E mais uma notícia que chega no seu bolso."
    slides = [{"t": "capa", "img": capa, "titulo": realce(lider["titulo"]), "texto": f"Fonte: {lider['fonte']}. {chamadas[dia % 3]}"}]
    op = textos["importa"][lider["categoria"]]
    dois = op[dia % len(op)] + (" " + op[(dia + 1) % len(op)] if len(op) > 1 else "")
    slides.append({"t": "ponto", "img": foto(lider["categoria"]), "titulo": textos["virada"][dia % len(textos["virada"])], "texto": dois})
    for i, e in enumerate(resto, 2):
        op = textos["importa"][e["categoria"]]
        slides.append({"t": "noticia", "img": foto(e["categoria"]), "titulo": e["titulo"], "fonte": e["fonte"], "texto": op[(dia + i) % len(op)]})
    slides.append({"t": "tabela", "titulo": mercado, "cab": [curto, "Preço", "Dia"],
                   "linhas": [[{"USD": "Dólar", "BRENT": "Petróleo"}.get(k, g[k]["nome"]), g[k]["v"], g[k]["var"] or "-"]
                              for k in ("IBOV", "USD", "SPX", "BRENT", "OURO") if k in g]})
    slides.append({"t": "ponto", "img": p["img"], "titulo": p["titulo"], "texto": p["texto"]})
    nome = {"manha": "Manhã", "tarde": "Tarde", "noite": "Noite"}[turno]
    cot = lambda k: g[k]["v"] + (f" ({g[k]['var']})" if g[k]["var"] else "")
    leg = (f"{lider['titulo']}.\n\n{dois}\n\n{quando}\nIbovespa: {cot('IBOV')}{fechou}\nDólar: {cot('USD')}\n\nNotícias desta edição:\n"
           + "\n".join(f"{i}. {e['titulo']} ({e['fonte']})" for i, e in enumerate(escolhidas, 1))
           + f"\n\n{p['texto']}\n\n{CHAMADA}\n\nConteúdo educativo. Não é recomendação de investimento.\n\n"
             "#mercadofinanceiro #ibovespa #dolar #daytrade #traderschool")
    return {"tema": f"{nome}, {d}", "slides": slides, "legenda": leg, "usadas": [C.norm(e["titulo"]) for e in escolhidas],
            "links": [e["url"] for e in escolhidas], "capa": {"cat": lider["categoria"], "img": capa}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--perfil", default="trader_wendellguimaraes")
    ap.add_argument("--layout", choices=LAYOUTS)
    ap.add_argument("--edicao", choices=["manha", "tarde", "noite"])
    ap.add_argument("--todos", action="store_true")
    ap.add_argument("--saida", default=str(SAIDA))
    a = ap.parse_args()
    perfil = json.loads((RAIZ / "docs/data/perfis.json").read_text())[a.perfil]
    base = Path(a.saida) / a.perfil
    destino = base / "1 - Para postar"
    destino.mkdir(parents=True, exist_ok=True)
    (base / "2 - Postados").mkdir(exist_ok=True)
    arq = base / ".rodizio.json"
    est = json.loads(arq.read_text()) if arq.exists() else {"feitos": [], "ultimo": LAYOUTS[-1]}

    prontos = [(f.stem, json.loads(f.read_text())) for f in sorted((AQUI / "conteudos").glob("*.json")) if f.stem not in est["feitos"]]
    if a.edicao == "tarde" and prontos:  # à tarde sai um tema de day trade; manhã e noite, notícia
        fila = prontos[:1]
    elif a.edicao:
        try:
            fila = [(f"noticias-{a.edicao}", do_edicao(a.edicao, est))]
        except SystemExit as e:
            if not prontos:
                raise
            print("sem notícia, entrou um tema:", e)
            fila = prontos[:1]
    else:
        fila = prontos if a.todos else prontos[:1]
    if not fila:
        sys.exit("Todos os conteúdos já viraram carrossel. Crie outro em carrossel/conteudos ou use --edicao.")

    from playwright.sync_api import sync_playwright
    fotos = {p.stem: dado(p) for p in (AQUI / "imagens").glob("*.jpg")}
    logo = dado(RAIZ / "docs/data" / perfil["instLogo"])
    css = (AQUI / "layouts.css").read_text()
    problemas = []
    with sync_playwright() as pw:
        nav = pw.chromium.launch()
        pg = nav.new_page(viewport={"width": 1080, "height": 1350})
        for slug, c in fila:
            layout = a.layout or c.get("layout") or LAYOUTS[(LAYOUTS.index(est["ultimo"]) + 1) % 4]
            sl = c["slides"] + [{"t": "cta"}]
            corpo = "".join(slide(s, i, len(sl), layout, c["tema"], perfil, fotos, logo) for i, s in enumerate(sl, 1))
            pg.set_content(f'<!doctype html><html lang="pt-BR"><meta charset="utf-8"><style>{css}</style><body>{corpo}</body></html>', wait_until="networkidle")
            pg.evaluate("document.fonts.ready")
            if not pg.evaluate("[...document.fonts].some(f=>f.status=='loaded')"):
                sys.exit("As fontes não carregaram (sem internet?). Nada foi gerado.")
            # reduz o título até caber e confere se algo vazou
            ruins = pg.evaluate("""()=>[...document.querySelectorAll('section')].map((s,i)=>{
              const m=s.querySelector('main'),alvos=[...m.querySelectorAll('h1,.valor')];
              const vaza=()=>m.scrollHeight>m.clientHeight+2||m.scrollWidth>m.clientWidth+2||alvos.some(e=>e.scrollWidth>e.clientWidth+2);
              for(let k=0;k<30&&vaza();k++)alvos.forEach(e=>e.style.fontSize=parseFloat(getComputedStyle(e).fontSize)*.96+'px');
              return vaza()?i+1:0}).filter(Boolean)""")
            if ruins:
                problemas.append(f"{slug}: texto não coube nos slides {ruins}")
                continue
            nome = datetime.now().strftime("%Y-%m-%d") + (datetime.now().strftime("-%Hh%M") if a.edicao else "") + "-" + slug
            tmp = destino / ("." + nome)
            shutil.rmtree(tmp, ignore_errors=True)
            tmp.mkdir()
            for i, s in enumerate(pg.query_selector_all("section"), 1):
                s.screenshot(path=str(tmp / f"{i:02d}.jpg"), type="jpeg", quality=93)
            (tmp / "legenda.txt").write_text(c["legenda"] if CHAMADA in c["legenda"] else c["legenda"].replace("\n\nConteúdo educativo", f"\n\n{CHAMADA}\n\nConteúdo educativo"))
            (tmp / "carrossel.json").write_text(json.dumps({"perfil": a.perfil, "layout": layout, "tema": c["tema"], "slides": len(sl), "edicao": a.edicao, "links": c.get("links", []),
                                                            "criadoEm": datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False, indent=1))
            fim = destino / nome
            if fim.exists():
                shutil.rmtree(tmp)
                problemas.append(f"{slug}: já existe {fim}")
                continue
            tmp.rename(fim)  # a pasta só aparece quando está completa
            est["ultimo"] = layout
            if "usadas" in c:
                est["usadas"] = (est.get("usadas", []) + c["usadas"])[-60:]
            else:
                est["feitos"].append(slug)
            est["capas"] = (est.get("capas", []) + [c.get("capa") or {"cat": "Tema", "img": c["slides"][0].get("img")}])[-6:]
            arq.write_text(json.dumps(est, ensure_ascii=False))
            print("pronto:", layout, fim)
        nav.close()
    if problemas:
        sys.exit("\n".join(problemas))


if __name__ == "__main__":
    main()
