"""Gera os cartões de estatísticas do perfil em profile/ (tema claro e escuro).

Uso: python scripts/estatisticas.py <usuario>

No GitHub Actions usa o GITHUB_TOKEN e a API GraphQL. No computador, sem token,
lê as contribuições da página pública do perfil. Só usa a biblioteca padrão.
Se alguma consulta falhar, o script para antes de gravar e os cartões antigos ficam.
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.request
from collections import Counter
from html import escape
from pathlib import Path

TOKEN = os.environ.get("GITHUB_TOKEN", "")
DESTINO = Path(__file__).resolve().parent.parent / "profile"
MESES = "jan fev mar abr mai jun jul ago set out nov dez".split()
DIAS = "seg ter qua qui sex sáb dom".split()
LARGURA, ALTURA = 410, 200
FONTE = "'Segoe UI', Ubuntu, 'Helvetica Neue', Arial, sans-serif"
TEMAS = {
    "light": {"fundo": "#FFFFFF", "borda": "#D1D9E0", "texto": "#1F2328", "apoio": "#59636E", "barra": "#0969DA", "trilho": "#EFF2F5"},
    "dark": {"fundo": "#0D1117", "borda": "#3D444D", "texto": "#F0F6FC", "apoio": "#9198A1", "barra": "#58A6FF", "trilho": "#212830"},
}


# ---------- dados ----------
def baixar(url, corpo=None):
    cabecalho = {"User-Agent": "estatisticas-do-perfil"}
    if TOKEN and url.startswith("https://api.github.com/"):
        cabecalho["Authorization"] = f"Bearer {TOKEN}"
    dados = json.dumps(corpo).encode() if corpo else None
    with urllib.request.urlopen(urllib.request.Request(url, dados, cabecalho), timeout=30) as r:
        return r.read().decode()


def contribuicoes(usuario):
    """Devolve {data: quantidade} do último ano."""
    if TOKEN:
        consulta = """query($u: String!) { user(login: $u) { contributionsCollection { contributionCalendar {
            weeks { contributionDays { date contributionCount } } } } } }"""
        r = json.loads(baixar("https://api.github.com/graphql", {"query": consulta, "variables": {"u": usuario}}))
        if r.get("errors"):
            raise RuntimeError(r["errors"])
        semanas = r["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
        dias = {d["date"]: d["contributionCount"] for s in semanas for d in s["contributionDays"]}
    else:
        pagina = baixar(f"https://github.com/users/{usuario}/contributions")
        datas = {}
        for celula in re.findall(r"<td[^>]*data-date[^>]*>", pagina):
            datas[re.search(r'\bid="([^"]+)"', celula)[1]] = re.search(r'data-date="([^"]+)"', celula)[1]
        dias = {}
        for alvo, texto in re.findall(r'<tool-tip[^>]*\bfor="([^"]+)"[^>]*>([^<]*)', pagina):
            if alvo in datas:
                n = re.match(r"([\d,]+) contribution", texto.strip())
                dias[datas[alvo]] = int(n[1].replace(",", "")) if n else 0
    if len(dias) < 300:
        raise RuntimeError(f"Só vieram {len(dias)} dias de contribuições")
    return {dt.date.fromisoformat(d): n for d, n in sorted(dias.items())}


def repositorios(usuario):
    """Repositórios públicos do próprio usuário, sem os forks."""
    todos, pagina = [], 1
    while True:
        lote = json.loads(baixar(f"https://api.github.com/users/{usuario}/repos?per_page=100&page={pagina}"))
        todos += lote
        if len(lote) < 100:
            return [r for r in todos if not r["fork"]]
        pagina += 1


def linguagens(repos):
    total = Counter()
    for r in repos:
        total.update(json.loads(baixar(r["languages_url"])))
    return total


def maior_sequencia(dias):
    maior = atual = 0
    for n in dias.values():
        atual = atual + 1 if n else 0
        maior = max(maior, atual)
    return maior


# ---------- desenho ----------
def texto(x, y, s, cor, tamanho=12, peso=400, ancora="start"):
    return f'<text x="{x:.1f}" y="{y:.1f}" fill="{cor}" font-size="{tamanho}" font-weight="{peso}" text-anchor="{ancora}">{escape(str(s))}</text>'


def cartao(tema, titulo, descricao, miolo):
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{LARGURA}" height="{ALTURA}" viewBox="0 0 {LARGURA} {ALTURA}" role="img" aria-labelledby="t d" font-family="{FONTE}">',
        f'<title id="t">{escape(titulo)}</title>',
        f'<desc id="d">{escape(descricao)}</desc>',
        f'<rect x="0.5" y="0.5" width="{LARGURA - 1}" height="{ALTURA - 1}" rx="6" fill="{tema["fundo"]}" stroke="{tema["borda"]}"/>',
        texto(20, 31, titulo, tema["texto"], 14, 600),
        *miolo, "</svg>", ""])


def resumo(t, itens):
    m = []
    for i, (valor, rotulo) in enumerate(itens):
        x, y = 20 + (i % 2) * 190, 82 + (i // 2) * 66
        m += [texto(x, y, valor, t["texto"], 28, 600), texto(x, y + 20, rotulo, t["apoio"])]
    return cartao(t, "Último ano no GitHub", "; ".join(f"{r}: {v}" for v, r in itens), m)


def colunas(t, titulo, itens, largura_barra):
    """Uma coluna por item, com o valor em cima (faz o papel do eixo)."""
    base, topo, esquerda, direita = 168, 66, 20, LARGURA - 20
    passo, maximo = (direita - esquerda) / len(itens), max(max(v for _, v in itens), 1)
    m = [f'<line x1="{esquerda}" y1="{base + .5}" x2="{direita}" y2="{base + .5}" stroke="{t["borda"]}"/>']
    for i, (rotulo, v) in enumerate(itens):
        centro = esquerda + passo * (i + .5)
        m.append(texto(centro, base + 17, rotulo, t["apoio"], 11, ancora="middle"))
        if v:
            h, x = max((base - topo) * v / maximo, 2), centro - largura_barra / 2
            r = min(4, h)
            m.append(f'<path d="M{x:.1f} {base}v{-(h - r):.1f}q0 {-r:.1f} {r:.1f} {-r:.1f}h{largura_barra - 2 * r:.1f}q{r:.1f} 0 {r:.1f} {r:.1f}v{h - r:.1f}z" fill="{t["barra"]}"/>')
            m.append(texto(centro, base - h - 6, v, t["texto"], 11, 600, "middle"))
    return cartao(t, titulo, ", ".join(f"{r}: {v}" for r, v in itens), m)


def barras(t, titulo, itens):
    m, x, largura = [], 122, 218
    for i, (nome, parte) in enumerate(itens):
        y = 58 + i * 22
        m += [texto(20, y + 4, nome, t["texto"]),
              f'<rect x="{x}" y="{y - 4}" width="{largura}" height="8" rx="4" fill="{t["trilho"]}"/>',
              f'<rect x="{x}" y="{y - 4}" width="{max(largura * parte, 4):.1f}" height="8" rx="4" fill="{t["barra"]}"/>',
              texto(LARGURA - 20, y + 4, f"{parte * 100:.1f}%".replace(".", ","), t["apoio"], ancora="end")]
    return cartao(t, titulo, ", ".join(f"{n}: {p * 100:.1f}%" for n, p in itens), m)


def main():
    usuario = sys.argv[1]
    dias, repos = contribuicoes(usuario), repositorios(usuario)
    codigo = linguagens(repos)

    por_mes, por_dia = Counter(), Counter({i: 0 for i in range(7)})
    for d, n in dias.items():
        por_mes[(d.year, d.month)] += n
        por_dia[d.weekday()] += n
    meses = [(MESES[m - 1], por_mes[(a, m)]) for a, m in sorted(por_mes)[-6:]]
    semana = [(DIAS[i], por_dia[i]) for i in range(7)]

    soma = sum(codigo.values()) or 1
    top = [(nome, n / soma) for nome, n in codigo.most_common(5)]
    if len(codigo) > 5:
        top.append(("Outras", 1 - sum(p for _, p in top)))

    sequencia = maior_sequencia(dias)
    itens = [(sum(dias.values()), "contribuições"), (sum(1 for n in dias.values() if n), "dias com contribuição"),
             (f"{sequencia} dia{'s' if sequencia != 1 else ''}", "maior sequência"), (len(repos), "repositórios públicos próprios")]

    prontos = {}
    for nome, t in TEMAS.items():
        prontos[f"resumo-{nome}.svg"] = resumo(t, itens)
        prontos[f"meses-{nome}.svg"] = colunas(t, "Contribuições nos últimos 6 meses", meses, 24)
        prontos[f"linguagens-{nome}.svg"] = barras(t, "Linguagens nos repositórios públicos", top)
        prontos[f"semana-{nome}.svg"] = colunas(t, "Contribuições por dia da semana", semana, 24)
    DESTINO.mkdir(exist_ok=True)
    for arquivo, svg in prontos.items():
        (DESTINO / arquivo).write_text(svg, encoding="utf-8", newline="\n")
    print(itens, meses, semana, [(n, round(p * 100, 1)) for n, p in top], sep="\n")


if __name__ == "__main__":
    main()
