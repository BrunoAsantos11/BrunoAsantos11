#!/usr/bin/env python3
"""
Gerador do perfil do GitHub do BAS — estilo minimalista.

Lê perfil.json e assinatura.txt, busca estatísticas e repositórios no GitHub
(com GH_TOKEN; a lista de repositórios públicos funciona até sem token) e gera,
sempre em dois temas (dark e light):

  assets/cabecalho_*.svg       nome, cargo e uma lua mudando de fase
  assets/painel_*.svg          assinatura + informações + números do GitHub
  assets/botao_<nome>_*.svg    um botão para cada link de "contato"
  assets/titulo_projetos_*.svg título da seção de projetos
  assets/projetos/*_*.svg      um card por projeto
  README.md                    monta tudo (NÃO edite à mão: edite perfil.json)
  stats.json                   cache das estatísticas e da lista de repositórios

Só biblioteca padrão. SVG sem JavaScript, sem fontes e sem imagens externas
(o GitHub bloqueia), por isso as fontes são as que já vêm no computador de quem vê.
"""
import base64
import datetime
import json
import os
import re
import time
import urllib.error
import urllib.request
from xml.sax.saxutils import escape as _esc

BASE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(BASE, "assets")
PASTA_PROJETOS = os.path.join(ASSETS, "projetos")

# ───────────────────────── aparência ─────────────────────────
W = 1000  # largura de todas as peças
SERIFA = "Georgia, 'Times New Roman', Times, serif"
SANS = "'Segoe UI', 'Helvetica Neue', Helvetica, Arial, sans-serif"
MONO = "Consolas, 'DejaVu Sans Mono', Menlo, monospace"  # só para a arte ASCII

TEMAS = {
    "dark": {
        "fundo": "#0b0814", "fundo2": "#22114a", "borda": "#2e2350", "fina": "#1d1631", "texto": "#eeeaf7",
        "suave": "#a097bb", "fraco": "#615979", "destaque": "#b197fc", "onda": "#8b5cf6", "onda_op": ".16",
        "assinatura": "#a59fb8", "mais": "#8fd6a8", "menos": "#f0a0b4", "lua_sombra": "#0b0814",
    },
    "light": {
        "fundo": "#fcfbff", "fundo2": "#ede4ff", "borda": "#e2d9f5", "fina": "#eee8fa", "texto": "#1c1530",
        "suave": "#665d80", "fraco": "#a69ebf", "destaque": "#6d28d9", "onda": "#8b5cf6", "onda_op": ".18",
        "assinatura": "#5b5470", "mais": "#2f7a48", "menos": "#b03a5b", "lua_sombra": "#fcfbff",
    },
}

CORES_LINGUAGEM = {
    "Python": "#3572A5", "PHP": "#4F5D95", "JavaScript": "#c9b33a", "TypeScript": "#3178c6",
    "HTML": "#e34c26", "CSS": "#663399", "C#": "#178600", "Java": "#b07219", "Hack": "#878787",
    "Shell": "#89e051", "C": "#555555", "C++": "#f34b7d", "Go": "#00ADD8", "Rust": "#dea584",
}

# animação: tudo surge devagar uma única vez; só a lua continua em movimento
CSS_BASE = """
.f{opacity:0;animation:surge .9s ease-out forwards}
@keyframes surge{from{opacity:0;transform:translateY(4px)}to{opacity:1;transform:none}}
@media (prefers-reduced-motion:reduce){*{animation:none!important}.f{opacity:1}}
"""


def esc(texto):
    return _esc(str(texto), {'"': "&quot;"})


def salvar(caminho, conteudo):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "w", encoding="utf-8", newline="\n") as f:
        f.write(conteudo)


def fmt(n):
    return "—" if n is None else f"{n:,}".replace(",", ".")


def largura_texto(texto, tamanho):
    """Estimativa da largura de um texto em fonte proporcional (só para quebrar linhas)."""
    total = 0.0
    for ch in texto:
        if ch in "il.,:;'|!ı ":
            total += 0.28
        elif ch in "mwMW@":
            total += 0.85
        elif ch.isupper() or ch.isdigit():
            total += 0.63
        else:
            total += 0.53
    return total * tamanho


def quebrar_px(texto, tamanho, maximo):
    linhas, atual = [], ""
    for palavra in texto.split(" "):
        teste = (atual + " " + palavra).strip()
        if atual and largura_texto(teste, tamanho) > maximo:
            linhas.append(atual)
            atual = palavra
        else:
            atual = teste
    linhas.append(atual)
    return linhas


def abrir_svg(largura, altura, tema, extra_css="", ondas_canto=False):
    """Abre um SVG com fundo em degradê (preto → roxo no canto) e, se pedido, ondas finas no canto."""
    c = TEMAS[tema]
    s = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{largura}" height="{altura}" '
        f'viewBox="0 0 {largura} {altura}" font-family="{SANS}">',
        f"<style>{CSS_BASE}{extra_css}"
        ".onda{animation:onda 9s ease-in-out infinite alternate}"
        "@keyframes onda{from{transform:translateY(-6px)}to{transform:translateY(6px)}}</style>",
        f'<defs><linearGradient id="bgG" x1="0" y1="0" x2="1" y2="1"><stop offset=".45" stop-color="{c["fundo"]}"/>'
        f'<stop offset="1" stop-color="{c["fundo2"]}"/></linearGradient>'
        f'<clipPath id="bgC"><rect x="1" y="1" width="{largura - 2}" height="{altura - 2}" rx="10"/></clipPath></defs>',
        f'<rect x=".5" y=".5" width="{largura - 1}" height="{altura - 1}" rx="10" fill="url(#bgG)" stroke="{c["borda"]}"/>',
    ]
    if ondas_canto:
        s.append(f'<g clip-path="url(#bgC)">{ondas(largura - 360, altura - 260, 420, 300, c["onda"], c["onda_op"])}</g>')
    return s


def ondas(x, y, w, h, cor, op, n=14):
    """Feixe de curvas finas cruzadas (decoração), animado devagar."""
    out = [f'<g class="onda" opacity="{op}" fill="none" stroke="{cor}" stroke-width="1">']
    for i in range(n):
        t = i / (n - 1)
        a = 40 + 90 * t
        out.append(f'<path d="M{x},{y + h} C{x + w * .35},{y + h - a * 2.2} {x + w * .55},{y + a} {x + w},{y + h * .15 + t * 40}"/>')
        out.append(f'<path d="M{x + w * .1},{y + h} C{x + w * .3},{y + h * .3 + a} {x + w * .7},{y + h * .9 - a} {x + w},{y + h * .55 - t * 60}"/>')
    out.append("</g>")
    return "".join(out)


# ───────────────────────── GitHub ─────────────────────────
def _req(url, token=None, dados=None):
    cab = {"User-Agent": "gerar-perfil-bas", "Accept": "application/vnd.github+json"}
    if token:
        cab["Authorization"] = f"bearer {token}"
    corpo = json.dumps(dados).encode() if dados is not None else None
    req = urllib.request.Request(url, data=corpo, headers=cab)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode() or "null")
    except urllib.error.HTTPError as e:
        return e.code, None


def gql(consulta, token, variaveis=None):
    st, d = _req("https://api.github.com/graphql", token, {"query": consulta, "variables": variaveis or {}})
    if st != 200 or not d or d.get("errors"):
        raise RuntimeError(f"GraphQL falhou ({st}): {d and d.get('errors')}")
    return d["data"]


def buscar_repos_publicos(login, token):
    repos, pagina = [], 1
    while True:
        st, d = _req(f"https://api.github.com/users/{login}/repos?per_page=100&sort=pushed&page={pagina}", token)
        if st != 200 or d is None:
            raise RuntimeError(f"REST repos falhou ({st})")
        for r in d:
            repos.append({
                "nome": r["name"], "descricao": r.get("description") or "", "linguagem": r.get("language") or "",
                "estrelas": r.get("stargazers_count", 0), "fork": r.get("fork", False),
                "url": r["html_url"], "site": r.get("homepage") or "", "atualizado": r.get("pushed_at") or "",
            })
        if len(d) < 100:
            return repos
        pagina += 1


def buscar_stats(login, token):
    q_repos = """
    query($login:String!, $cursor:String) {
      user(login:$login) {
        repositories(first:100, after:$cursor, ownerAffiliations:OWNER) {
          totalCount pageInfo { hasNextPage endCursor } nodes { name isFork stargazerCount }
        }
        followers { totalCount }
        repositoriesContributedTo(first:1, includeUserRepositories:true,
          contributionTypes:[COMMIT, PULL_REQUEST, REPOSITORY, PULL_REQUEST_REVIEW]) { totalCount }
        contributionsCollection { contributionYears }
      }
    }"""
    cursor, nomes, estrelas = None, [], 0
    while True:
        u = gql(q_repos, token, {"login": login, "cursor": cursor})["user"]
        rp = u["repositories"]
        for n in rp["nodes"]:
            estrelas += n["stargazerCount"]
            if not n["isFork"]:
                nomes.append(n["name"])
        if not rp["pageInfo"]["hasNextPage"]:
            break
        cursor = rp["pageInfo"]["endCursor"]

    commits = 0
    anos = u["contributionsCollection"]["contributionYears"]
    if anos:
        partes = [
            f'a{a}: contributionsCollection(from:"{a}-01-01T00:00:00Z", to:"{a}-12-31T23:59:59Z")'
            " { totalCommitContributions restrictedContributionsCount }"
            for a in anos
        ]
        d = gql("query($login:String!){ user(login:$login){ " + " ".join(partes) + " } }", token, {"login": login})
        for v in d["user"].values():
            commits += v["totalCommitContributions"] + v["restrictedContributionsCount"]

    add = rem = 0
    for nome in nomes:
        for _ in range(6):
            st, d = _req(f"https://api.github.com/repos/{login}/{nome}/stats/contributors", token)
            if st == 202:  # o GitHub ainda está calculando
                time.sleep(3)
                continue
            if st == 200 and d:
                for autor in d:
                    if (autor.get("author") or {}).get("login", "").lower() == login.lower():
                        for w in autor["weeks"]:
                            add += w["a"]
                            rem += w["d"]
            break

    return {
        "repos": rp["totalCount"], "contribuidos": u["repositoriesContributedTo"]["totalCount"],
        "estrelas": estrelas, "commits": commits, "seguidores": u["followers"]["totalCount"],
        "add": add, "rem": rem,
    }


# ───────────────────────── dados ─────────────────────────
def uptime(data_txt):
    if not data_txt:
        return None
    n = datetime.date.fromisoformat(data_txt)
    h = datetime.date.today()
    a, m, d = h.year - n.year, h.month - n.month, h.day - n.day
    if d < 0:
        m -= 1
        d += (h.replace(day=1) - datetime.timedelta(days=1)).day
    if m < 0:
        a -= 1
        m += 12

    def pl(x, s, p):
        return f"{x} {s if x == 1 else p}"

    return f"{pl(a, 'ano', 'anos')}, {pl(m, 'mês', 'meses')}, {pl(d, 'dia', 'dias')}"


def ler_assinatura():
    caminho = os.path.join(BASE, "assinatura.txt")
    if not os.path.exists(caminho):
        return []
    with open(caminho, encoding="utf-8") as f:
        ls = [l.rstrip() for l in f.read().replace("\t", "    ").split("\n")]
    while ls and not ls[0].strip():
        ls.pop(0)
    while ls and not ls[-1].strip():
        ls.pop()
    recuo = min((len(l) - len(l.lstrip()) for l in ls if l.strip()), default=0)
    return [l[recuo:] for l in ls]


# ───────────────────────── cabeçalho ─────────────────────────
ESPECTRO = ["#e5484d", "#f2994a", "#f2c94c", "#6fcf97", "#56ccf2", "#5b8def", "#9b6dff"]


def stops_espectro(op=1.0):
    n = len(ESPECTRO) - 1
    return "".join(f'<stop offset="{i / n:.3f}" stop-color="{cor}" stop-opacity="{op}"/>' for i, cor in enumerate(ESPECTRO))


def ler_avatar(perfil, login):
    """Foto em data URI. 'auto' baixa a foto do GitHub; um nome de arquivo usa esse arquivo."""
    origem = perfil.get("avatar", "auto")
    if not origem:
        return None
    caminho = os.path.join(BASE, "avatar.png" if origem == "auto" else origem)
    if origem == "auto":
        try:
            req = urllib.request.Request(f"https://github.com/{login}.png?size=240", headers={"User-Agent": "gerar-perfil-bas"})
            with urllib.request.urlopen(req, timeout=30) as r:
                dados = r.read()
            if dados[:4] in (b"\x89PNG", b"\xff\xd8\xff\xe0", b"\xff\xd8\xff\xe1", b"\xff\xd8\xff\xdb") or dados[:3] == b"\xff\xd8\xff":
                with open(caminho, "wb") as f:
                    f.write(dados)
        except Exception as e:  # noqa: BLE001
            print("Não consegui baixar a foto, usando a salva:", e)
    if not os.path.exists(caminho):
        return None
    with open(caminho, "rb") as f:
        dados = f.read()
    mime = "image/png" if dados[:4] == b"\x89PNG" else "image/jpeg"
    return f"data:{mime};base64,{base64.b64encode(dados).decode()}"


def faiscas(px, py, c):
    """Estrelinhas de 4 pontas piscando em volta do prisma."""
    pos = [(-78, -40, 7, 0), (70, -58, 5, 1.1), (82, 30, 6, 2.0), (-64, 38, 4, 2.7), (8, -78, 4, 1.6), (100, -8, 3, .6)]
    out = []
    for dx, dy, r, a in pos:
        x, y = px + dx, py + dy
        out.append(f'<path class="faisca" style="animation-delay:{a}s;transform-origin:{x}px {y}px" '
                   f'd="M{x},{y - r} Q{x},{y} {x + r},{y} Q{x},{y} {x},{y + r} Q{x},{y} {x - r},{y} Q{x},{y} {x},{y - r}Z" '
                   f'fill="{c["texto"]}"/>')
    return "".join(out)


def prisma(px, py, c, tema, id_="pr"):
    """Prisma triangular em perspectiva, faces com o espectro deslizando."""
    A, B, C = (0, -48), (-42, 26), (42, 26)
    d = (28, -17)
    A2, C2 = (A[0] + d[0], A[1] + d[1]), (C[0] + d[0], C[1] + d[1])
    pts = lambda *ps: " ".join(f"{x},{y}" for x, y in ps)
    escuro = ".42" if tema == "dark" else ".22"
    borda = c["texto"]
    return f"""
<defs>
  <linearGradient id="{id_}g" gradientUnits="userSpaceOnUse" x1="-60" y1="-40" x2="80" y2="30" spreadMethod="reflect">
    {stops_espectro(.92)}
    <animateTransform attributeName="gradientTransform" type="translate" values="0 0;140 -70;0 0" dur="10s" repeatCount="indefinite"/>
  </linearGradient>
  <filter id="{id_}b" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="14"/></filter>
  <radialGradient id="{id_}s"><stop offset="0" stop-color="{c['texto']}" stop-opacity=".22"/><stop offset="1" stop-color="{c['texto']}" stop-opacity="0"/></radialGradient>
</defs>
<g class="f" style="animation-delay:.5s">
  <ellipse cx="{px}" cy="{py + 52}" rx="62" ry="7" fill="url(#{id_}s)"/>
  <g class="flutua"><g transform="translate({px - 14} {py + 19})">
    <polygon class="aura" points="{pts(A, B, C)} {pts(C2, A2)}" fill="url(#{id_}g)" filter="url(#{id_}b)"/>
    <polygon points="{pts(A, C, C2, A2)}" fill="url(#{id_}g)"/>
    <polygon points="{pts(A, C, C2, A2)}" fill="#000" opacity="{escuro}"/>
    <polygon points="{pts(A, B, C)}" fill="url(#{id_}g)"/>
    <polyline points="{pts((A[0] - 6, A[1] + 14), (B[0] + 10, B[1] - 4))}" stroke="#fff" stroke-width="1.4" opacity=".55" stroke-linecap="round"/>
    <polygon points="{pts(A, B, C)}" fill="none" stroke="{borda}" stroke-opacity=".75" stroke-width="1.3" stroke-linejoin="round"/>
    <polyline points="{pts(A, A2, C2, C)}" fill="none" stroke="{borda}" stroke-opacity=".75" stroke-width="1.3" stroke-linejoin="round"/>
    <polygon class="reflexo" points="{pts((A[0] - 4, A[1] + 12), (A[0] + 4, A[1] + 12), (B[0] + 22, B[1] - 2), (B[0] + 12, B[1] - 2))}" fill="#fff" opacity="0"/>
  </g></g>
  {faiscas(px, py, c)}
</g>"""


def data_uri(caminho_rel):
    caminho = os.path.join(BASE, caminho_rel)
    if not caminho_rel or not os.path.exists(caminho):
        return None
    with open(caminho, "rb") as f:
        dados = f.read()
    mime = "image/png" if dados[:4] == b"\x89PNG" else "image/jpeg"
    return f"data:{mime};base64,{base64.b64encode(dados).decode()}"


def gerar_cabecalho_banner(perfil, avatar, banner):
    """Cabeçalho com a imagem do prisma de fundo (sempre escuro, igual nos dois temas)."""
    H = 300
    proporcao = perfil.get("banner_proporcao", 1080 / 1920)  # altura/largura da imagem
    alt_img = W * proporcao
    y_img = -(alt_img - H) * perfil.get("banner_posicao", 0.45)
    css = """
.linha{transform-origin:0 0;transform-box:fill-box;animation:traca 1.6s ease-out .3s both}
.faisca{transform-box:fill-box;transform-origin:center;animation:faisca 3.4s ease-in-out infinite;opacity:0}
.luz{animation:luz 7s ease-in-out 1s infinite}
.anel{transform-box:fill-box;transform-origin:center;animation:gira 18s linear infinite}
@keyframes traca{from{transform:scaleX(0)}to{transform:scaleX(1)}}
@keyframes faisca{0%,100%{opacity:0;transform:scale(.3) rotate(0deg)}50%{opacity:1;transform:scale(1) rotate(45deg)}}
@keyframes luz{0%,70%{transform:translateX(-200px)}100%{transform:translateX(1200px)}}
@keyframes gira{to{transform:rotate(360deg)}}
"""
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{SANS}">',
         f"<style>{CSS_BASE}{css}</style>"]
    s.append(f'<defs><clipPath id="cx"><rect x="0" y="0" width="{W}" height="{H}" rx="12"/></clipPath>'
             f'<clipPath id="foto"><circle cx="880" cy="132" r="54"/></clipPath>'
             f'<linearGradient id="esp" x1="0" y1="0" x2="1" y2="0">{stops_espectro()}</linearGradient>'
             f'<linearGradient id="vela" x1="0" y1="0" x2="1" y2="0"><stop offset=".3" stop-color="#000" stop-opacity="0"/>'
             f'<stop offset=".55" stop-color="#000" stop-opacity=".35"/><stop offset="1" stop-color="#000" stop-opacity=".1"/></linearGradient>'
             f'<linearGradient id="luzG" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/>'
             f'<stop offset=".5" stop-color="#fff" stop-opacity=".09"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient></defs>')
    s.append('<g clip-path="url(#cx)">')
    s.append(f'<image href="{banner}" x="0" y="{y_img:.1f}" width="{W}" height="{alt_img:.1f}" preserveAspectRatio="xMidYMid slice"/>')
    s.append(f'<rect width="{W}" height="{H}" fill="url(#vela)"/>')
    s.append(f'<rect class="luz" x="0" y="0" width="160" height="{H}" fill="url(#luzG)" transform="skewX(-20)"/>')
    s.append("</g>")
    for x, y, r, a in ((70, 40, 7, 0), (300, 48, 5, 1.2), (395, 210, 6, 2.1), (40, 250, 4, 2.8), (250, 280, 4, .7)):
        s.append(f'<path class="faisca" style="animation-delay:{a}s" d="M{x},{y - r} Q{x},{y} {x + r},{y} Q{x},{y} {x},{y + r} '
                 f'Q{x},{y} {x - r},{y} Q{x},{y} {x},{y - r}Z" fill="#fff"/>')
    xt = 430
    s.append(f'<text class="f" x="{xt + 2}" y="96" font-size="12" letter-spacing="5" fill="#c9b8ff">'
             f'{esc(perfil.get("apelido", "").upper())}</text>')
    s.append(f'<text class="f" style="animation-delay:.15s" x="{xt}" y="152" font-family="{SERIFA}" font-size="52" '
             f'fill="#ffffff">{esc(perfil.get("nome", ""))}</text>')
    s.append(f'<text class="f" style="animation-delay:.3s" x="{xt + 2}" y="186" font-size="16.5" fill="#d8cff0">'
             f'{esc(perfil.get("cargo", ""))}</text>')
    if perfil.get("frase"):
        s.append(f'<text class="f" style="animation-delay:.4s" x="{xt + 2}" y="212" font-size="14" letter-spacing="1" '
                 f'fill="#a99cd0">{esc(perfil["frase"])}</text>')
    s.append(f'<rect class="linha" x="{xt + 2}" y="232" width="300" height="2.5" rx="1.2" fill="url(#esp)"/>')
    if avatar:
        s.append(f'<g class="f" style="animation-delay:.5s">'
                 f'<circle class="anel" cx="880" cy="132" r="62" fill="none" stroke="url(#esp)" stroke-width="2.5" stroke-dasharray="60 10"/>'
                 f'<image href="{avatar}" x="826" y="78" width="108" height="108" clip-path="url(#foto)" preserveAspectRatio="xMidYMid slice"/>'
                 f'<circle cx="880" cy="132" r="54" fill="none" stroke="#ffffff" stroke-opacity=".25"/></g>')
    s.append(f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="12" fill="none" stroke="#3a2a66"/>')
    s.append("</svg>")
    return "\n".join(s)


def gerar_stack(perfil, tema):
    """Logos das linguagens e ferramentas em cartões, com nível embaixo."""
    c = TEMAS[tema]
    tw, th, gap = 124, 138, 14
    blocos, y = [], 30
    for gi, grupo in enumerate(perfil.get("stack", [])):
        itens = grupo.get("itens", [])
        if not itens:
            continue
        blocos.append(f'<text class="f" x="{W / 2}" y="{y + 12}" text-anchor="middle" font-size="11" letter-spacing="4" '
                      f'fill="{c["suave"]}">{esc(grupo.get("titulo", "").upper())}</text>')
        y += 30
        por_linha = 7
        for li in range(0, len(itens), por_linha):
            fila = itens[li:li + por_linha]
            x0 = (W - (len(fila) * tw + (len(fila) - 1) * gap)) / 2
            for k, it in enumerate(fila):
                x = x0 + k * (tw + gap)
                a = 0.06 * (li + k) + gi * 0.3
                blocos.append(f'<g class="f" style="animation-delay:{a:.2f}s">')
                blocos.append(f'<rect x="{x:.1f}" y="{y}" width="{tw}" height="{th}" rx="12" fill="{c["fundo"]}" '
                              f'fill-opacity=".75" stroke="{c["borda"]}"/>')
                blocos.append(f'<rect x="{x + 24:.1f}" y="{y}" width="{tw - 48}" height="2" rx="1" fill="url(#esp)" opacity=".9"/>')
                icone = it.get("icone", "")
                if tema == "dark" and icone:
                    claro = icone.rsplit(".", 1)[0] + "_claro.png"
                    if os.path.exists(os.path.join(BASE, claro)):
                        icone = claro
                uri = data_uri(icone)
                if uri:
                    blocos.append(f'<image href="{uri}" x="{x + tw / 2 - 30:.1f}" y="{y + 20}" width="60" height="60"/>')
                else:
                    blocos.append(f'<circle cx="{x + tw / 2:.1f}" cy="{y + 50}" r="30" fill="none" stroke="url(#esp)" stroke-width="2"/>')
                    blocos.append(f'<text x="{x + tw / 2:.1f}" y="{y + 57}" text-anchor="middle" font-family="{SERIFA}" '
                                  f'font-size="20" fill="{c["texto"]}">{esc(it.get("sigla") or it["nome"][:2])}</text>')
                blocos.append(f'<text x="{x + tw / 2:.1f}" y="{y + 104}" text-anchor="middle" font-size="14" font-weight="600" '
                              f'fill="{c["texto"]}">{esc(it["nome"])}</text>')
                if it.get("nivel"):
                    blocos.append(f'<text x="{x + tw / 2:.1f}" y="{y + 123}" text-anchor="middle" font-size="11.5" '
                                  f'fill="{c["destaque"]}">{esc(it["nivel"])}</text>')
                blocos.append("</g>")
            y += th + gap
        y += 18
    H = int(y + 12)
    s = abrir_svg(W, H, tema)
    s.append(f'<defs><linearGradient id="esp" x1="0" y1="0" x2="1" y2="0">{stops_espectro()}</linearGradient></defs>')
    s.extend(blocos)
    s.append("</svg>")
    return "\n".join(s)


def gerar_trajetoria(perfil, tema):
    """Formação, conquistas e certificações em cartões com barra de cor do espectro."""
    c = TEMAS[tema]
    itens = perfil.get("trajetoria", [])
    pad, gap = 28, 18
    larg_txt = W - 2 * pad - 70
    blocos, y = [], 28
    for i, it in enumerate(itens):
        linhas = []
        for par in it.get("texto", "").split("\n"):
            linhas += quebrar_px(par, 14.5, larg_txt * 0.9)
        tags = it.get("tags", [])
        alt = 98 + len(linhas) * 22 + (44 if tags else 0)
        cor = ESPECTRO[(i * 2) % len(ESPECTRO)]
        a = 0.12 * i
        x0 = pad + 44
        blocos.append(f'<g class="f" style="animation-delay:{a:.2f}s">')
        blocos.append(f'<rect x="{pad}" y="{y}" width="{W - 2 * pad}" height="{alt}" rx="12" fill="{c["fundo"]}" '
                      f'fill-opacity=".7" stroke="{c["borda"]}"/>')
        blocos.append(f'<rect x="{pad}" y="{y + 18}" width="3" height="{alt - 36}" rx="1.5" fill="{cor}"/>')
        blocos.append(f'<circle cx="{pad + 22}" cy="{y + 40}" r="6" fill="none" stroke="{cor}" stroke-width="2"/>')
        blocos.append(f'<text x="{x0}" y="{y + 36}" font-size="11" letter-spacing="3" fill="{cor}">{esc(it.get("tipo", "").upper())}</text>')
        if it.get("periodo"):
            blocos.append(f'<text x="{W - pad - 24}" y="{y + 36}" text-anchor="end" font-size="12" fill="{c["fraco"]}">{esc(it["periodo"])}</text>')
        blocos.append(f'<text x="{x0}" y="{y + 66}" font-family="{SERIFA}" font-size="22" fill="{c["texto"]}">{esc(it.get("titulo", ""))}</text>')
        ty = y + 96
        for l in linhas:
            blocos.append(f'<text x="{x0}" y="{ty}" font-size="14.5" fill="{c["suave"]}">{esc(l)}</text>')
            ty += 22
        if tags:
            tx = x0
            ty += 8
            for t in tags:
                tw = largura_texto(t, 12) + 26
                blocos.append(f'<rect x="{tx:.1f}" y="{ty - 16}" width="{tw:.1f}" height="26" rx="13" fill="{cor}" fill-opacity=".12" '
                              f'stroke="{cor}" stroke-opacity=".55"/>')
                blocos.append(f'<text x="{tx + tw / 2:.1f}" y="{ty + 1.5}" text-anchor="middle" font-size="12" fill="{c["texto"]}">{esc(t)}</text>')
                tx += tw + 8
        blocos.append("</g>")
        y += alt + gap
    H = int(y + 10)
    s = abrir_svg(W, H, tema, ondas_canto=True)
    s.extend(blocos)
    s.append("</svg>")
    return "\n".join(s)


def gerar_cabecalho(perfil, avatar, tema):
    banner = data_uri(perfil.get("banner", ""))
    if banner:
        return gerar_cabecalho_banner(perfil, avatar, banner)
    c = TEMAS[tema]
    H = 230
    tem_foto = bool(avatar)
    xt = 200 if tem_foto else 56
    css = """
.flutua{animation:flutua 6s ease-in-out infinite}
.aura{animation:aura 5s ease-in-out infinite}
.reflexo{animation:reflexo 7s ease-in-out infinite}
.faisca{transform-box:view-box;animation:faisca 3.2s ease-in-out infinite;opacity:0}
.auroraA{animation:auroraA 14s ease-in-out infinite alternate}
@keyframes aura{0%,100%{opacity:.35}50%{opacity:.75}}
@keyframes reflexo{0%,80%,100%{opacity:0}88%{opacity:.6}}
@keyframes faisca{0%,100%{opacity:0;transform:scale(.3) rotate(0deg)}50%{opacity:.95;transform:scale(1) rotate(45deg)}}
@keyframes auroraA{from{transform:translateX(-60px)}to{transform:translateX(60px)}}
.linha{transform-origin:56px 0;transform-box:view-box;animation:traca 1.6s ease-out .3s both}
@keyframes flutua{0%,100%{transform:translateY(0)}50%{transform:translateY(-5px)}}
@keyframes traca{from{transform:scaleX(0)}to{transform:scaleX(1)}}
"""
    s = abrir_svg(W, H, tema, css)
    s.append(f'<defs><linearGradient id="esp" x1="0" y1="0" x2="1" y2="0">{stops_espectro()}</linearGradient>'
             f'<clipPath id="foto"><circle cx="104" cy="112" r="56"/></clipPath>'
             f'<clipPath id="caixaCab"><rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="10"/></clipPath>'
             f'<filter id="nevoa" x="-30%" y="-100%" width="160%" height="300%"><feGaussianBlur stdDeviation="40"/></filter></defs>')
    op_aurora = ".22" if tema == "dark" else ".16"
    s.append(f'<g clip-path="url(#caixaCab)"><g class="auroraA" opacity="{op_aurora}" filter="url(#nevoa)">'
             f'<ellipse cx="{W - 170}" cy="40" rx="260" ry="70" fill="url(#esp)"/>'
             f'<ellipse cx="160" cy="{H}" rx="220" ry="50" fill="url(#esp)"/></g></g>')
    if tem_foto:
        s.append(f'<g class="f"><image href="{avatar}" x="48" y="56" width="112" height="112" clip-path="url(#foto)" '
                 f'preserveAspectRatio="xMidYMid slice"/>'
                 f'<circle cx="104" cy="112" r="56" fill="none" stroke="{c["borda"]}"/>'
                 f'<circle cx="104" cy="112" r="62" fill="none" stroke="url(#esp)" stroke-width="1.5" opacity=".9"/></g>')
    s.append(f'<text class="f" x="{xt + 2}" y="74" font-size="12" letter-spacing="4" fill="{c["suave"]}">'
             f'{esc(perfil.get("apelido", "").upper())}</text>')
    s.append(f'<text class="f" style="animation-delay:.15s" x="{xt}" y="128" font-family="{SERIFA}" font-size="50" '
             f'fill="{c["texto"]}">{esc(perfil.get("nome", ""))}</text>')
    linha2 = " — ".join(x for x in (perfil.get("cargo", ""), perfil.get("frase", "")) if x)
    s.append(f'<text class="f" style="animation-delay:.3s" x="{xt + 2}" y="162" font-size="17" fill="{c["suave"]}">'
             f'{esc(linha2)}</text>')
    s.append(f'<rect class="linha" x="56" y="{H - 30}" width="{W - 112}" height="2" fill="url(#esp)" opacity=".85"/>')
    s.append(prisma(W - 140, 106, c, tema))
    s.append("</svg>")
    return "\n".join(s)


# ───────────────────────── space invaders nos commits ─────────────────────────
def buscar_calendario(login, token):
    q = """query($login:String!){ user(login:$login){ contributionsCollection { contributionCalendar {
      totalContributions weeks { contributionDays { contributionLevel weekday } } } } } }"""
    cal = gql(q, token, {"login": login})["user"]["contributionsCollection"]["contributionCalendar"]
    nivel = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}
    semanas = []
    for w in cal["weeks"]:
        col = [0] * 7
        for d in w["contributionDays"]:
            col[d["weekday"]] = nivel.get(d["contributionLevel"], 0)
        semanas.append(col)
    return {"total": cal["totalContributions"], "semanas": semanas[-53:]}


def nave(x, y, cor):
    """Navinha em pixels de 3px, centrada em x."""
    mapa = ["...#...", "..###..", ".#####.", "#######", "##.#.##"]
    return "".join(f'<rect x="{x + (i - 3.5) * 3:.1f}" y="{y + j * 3}" width="3" height="3" fill="{cor}"/>'
                   for j, l in enumerate(mapa) for i, ch in enumerate(l) if ch == "#")


def disco(x, y):
    mapa = ["...####...", ".########.", "##.##.##.#", "##########", "..##..##.."]
    return "".join(f'<rect x="{x + i * 3}" y="{y + j * 3}" width="3" height="3" fill="#e5484d"/>'
                   for j, l in enumerate(mapa) for i, ch in enumerate(l) if ch == "#")


def gerar_invaders(calendario, stats, tema):
    c = TEMAS[tema]
    H = 290
    semanas = (calendario or {}).get("semanas") or [[0] * 7 for _ in range(53)]
    ncol = len(semanas)
    cel, gap = 12, 4
    passo = cel + gap
    gx = (W - ncol * passo + gap) / 2
    gy = 74
    ny = 238  # topo da nave
    inicio, slot, reset = 1.2, 0.3, 3.5
    D = inicio + ncol * slot + reset
    voo = 0.22  # tempo do tiro subir até o topo da grade
    dist_total = ny - gy
    op = {1: .38, 2: .6, 3: .82, 4: 1}

    kf, corpo, tiros = [], [], []
    for ci, col in enumerate(semanas):
        t = inicio + ci * slot
        p = t / D * 100
        cx = gx + ci * passo + cel / 2
        kf.append(f"@keyframes c{ci}{{0%,{p:.2f}%{{opacity:1;transform:scale(1)}}{p + .3:.2f}%{{opacity:1;transform:scale(1.6)}}"
                  f"{p + 1:.2f}%,93%{{opacity:0;transform:scale(.2)}}98%,100%{{opacity:1;transform:scale(1)}}}}")
        kf.append(f"@keyframes t{ci}{{0%,{p:.2f}%{{opacity:0;transform:translateY(0)}}{p + .05:.2f}%{{opacity:1}}"
                  f"{(t + voo) / D * 100:.2f}%{{opacity:1;transform:translateY(-{dist_total}px)}}"
                  f"{(t + voo) / D * 100 + .05:.2f}%,100%{{opacity:0;transform:translateY(-{dist_total}px)}}}}")
        tem_alvo = False
        for r, lv in enumerate(col):
            x = gx + ci * passo
            y = gy + r * passo
            if lv:
                tem_alvo = True
                atraso = (ny - (y + cel)) / dist_total * voo
                corpo.append(f'<rect class="alvo" x="{x:.1f}" y="{y}" width="{cel}" height="{cel}" rx="2" fill="{ESPECTRO[r]}" '
                             f'fill-opacity="{op[lv]}" style="animation:c{ci} {D:.2f}s linear {atraso:.3f}s infinite"/>')
            else:
                corpo.append(f'<rect x="{x + .5:.1f}" y="{y + .5}" width="{cel - 1}" height="{cel - 1}" rx="2" '
                             f'fill="none" stroke="{c["fina"]}"/>')
        if tem_alvo:
            tiros.append(f'<rect x="{cx - 1.5:.1f}" y="{ny - 10}" width="3" height="10" fill="{c["texto"]}" opacity="0" '
                         f'style="animation:t{ci} {D:.2f}s linear infinite"/>')

    x_ini, x_fim = gx + cel / 2, gx + (ncol - 1) * passo + cel / 2
    p0, p1 = inicio / D * 100, (inicio + (ncol - 1) * slot) / D * 100
    kf.append(f"@keyframes nave{{0%,{p0:.2f}%{{transform:translateX(0)}}{p1:.2f}%,93%{{transform:translateX({x_fim - x_ini:.1f}px)}}"
              f"100%{{transform:translateX(0)}}}}")
    kf.append(f"@keyframes ufo{{0%,62%{{transform:translateX(-80px)}}74%,100%{{transform:translateX({W + 80}px)}}}}")

    css = "\n".join(kf) + """
.alvo{transform-box:fill-box;transform-origin:center}
.pisca{animation:pisca 1.1s steps(1) infinite}
@keyframes pisca{0%{opacity:1}50%{opacity:0}}
"""
    s = abrir_svg(W, H, tema, css)
    st = stats or {}
    total = (calendario or {}).get("total")
    s.append(f'<g font-family="{MONO}" font-size="12" letter-spacing="2" fill="{c["suave"]}">')
    s.append(f'<text x="{gx:.1f}" y="44">SCORE <tspan fill="{c["texto"]}">{(str(total) if total is not None else "----").zfill(5)}</tspan></text>')
    s.append(f'<text x="{W / 2}" y="44" text-anchor="middle" fill="{c["fraco"]}">COMMITS · ÚLTIMOS 12 MESES</text>')
    hi = st.get("commits")
    s.append(f'<text x="{W - gx:.1f}" y="44" text-anchor="end">HI <tspan fill="{c["texto"]}">{(str(hi) if hi is not None else "----").zfill(5)}</tspan></text>')
    s.append("</g>")
    # disco voador raro, com GG (easter egg)
    s.append(f'<g style="animation:ufo {D * 3:.2f}s linear infinite">{disco(0, 52)}'
             f'<text x="15" y="49" font-family="{MONO}" font-size="9" fill="#e5484d" text-anchor="middle">GG</text></g>')
    s.extend(corpo)
    s.extend(tiros)
    s.append(f'<g style="animation:nave {D:.2f}s linear infinite">{nave(x_ini, ny, c["texto"])}</g>')
    s.append(f'<rect x="{gx:.1f}" y="{ny + 22}" width="{W - 2 * gx:.1f}" height="1" fill="{c["borda"]}"/>')
    s.append(f'<text x="{gx:.1f}" y="{H - 10}" font-family="{MONO}" font-size="10" fill="{c["suave"]}">'
             f'<tspan fill="{c["menos"]}">♥ ♥ ♥</tspan></text>')
    s.append(f'<text class="pisca" x="{W / 2}" y="{H - 10}" text-anchor="middle" font-family="{MONO}" font-size="10" '
             f'letter-spacing="2" fill="{c["fraco"]}">INSERT COIN</text>')
    # Konami discreto, quase da cor do fundo
    s.append(f'<text x="{W - gx:.1f}" y="{H - 10}" text-anchor="end" font-family="{MONO}" font-size="10" '
             f'fill="{c["fina"]}">↑↑↓↓←→←→BA</text>')
    s.append("</svg>")
    return "\n".join(s)


# ───────────────────────── painel ─────────────────────────
def gerar_painel(perfil, stats, tema):
    c = TEMAS[tema]
    arte = ler_assinatura() if perfil.get("mostrar_assinatura", True) else []
    pad = 56
    col_esq = 340 if arte else 0
    fs_a = min(8.5, col_esq / (max((len(l) for l in arte), default=1) * 0.6)) if arte else 8.5
    lh_a = fs_a * 1.13
    x0 = pad + (col_esq + 50 if arte else 0)
    x1 = W - pad
    larg = x1 - x0
    lh, fs = 32, 15

    # monta a lista de elementos (seções e linhas) com suas alturas
    itens = []
    up = uptime(perfil.get("data_nascimento", ""))
    for bloco in perfil.get("blocos", []):
        linhas = []
        for item in bloco.get("itens", []):
            chave, valor = item[0], ", ".join(item[1:])
            if chave == "Uptime" and valor == "auto":
                if not up:
                    continue
                valor = up
            linhas.append((chave, valor))
        if linhas:
            itens.append(("secao", bloco.get("titulo", "")))
            itens.extend(("linha", l) for l in linhas)

    y = 58
    s_corpo = []
    atraso = 0.0
    sobre = perfil.get("sobre", "").strip()
    if sobre:
        s_corpo.append(f'<text class="f" x="{x0}" y="{y}" font-size="11" letter-spacing="3" fill="{c["suave"]}">SOBRE MIM</text>')
        y += 16
        for par in sobre.split("\n"):
            for lt in quebrar_px(par, 15, larg):
                y += 24
                atraso += 0.04
                s_corpo.append(f'<text class="f" style="animation-delay:{atraso:.2f}s" x="{x0}" y="{y}" font-size="15" '
                               f'fill="{c["texto"]}">{esc(lt)}</text>')
            y += 8
        y += 8
    for tipo, dado in itens:
        if tipo == "secao":
            y += 34 if y > 58 else 0
            if dado:
                s_corpo.append(f'<text class="f" style="animation-delay:{atraso:.2f}s" x="{x0}" y="{y}" font-size="11" '
                               f'letter-spacing="3" fill="{c["suave"]}">{esc(dado.upper())}</text>')
            y += 14
            continue
        chave, valor = dado
        partes = chave.split(".")
        rot = partes[-1] if len(partes) > 1 else chave
        larg_rot = largura_texto(rot, fs) + 40
        linhas_v = quebrar_px(valor, fs, larg - larg_rot)
        alt = lh + (len(linhas_v) - 1) * 21
        base = y + 21
        atraso += 0.05
        s_corpo.append(f'<g class="f" style="animation-delay:{atraso:.2f}s">')
        s_corpo.append(f'<text x="{x0}" y="{base}" font-size="{fs}" fill="{c["suave"]}">{esc(rot)}</text>')
        for i, lv in enumerate(linhas_v):
            s_corpo.append(f'<text x="{x1}" y="{base + i * 21}" font-size="{fs}" text-anchor="end" '
                           f'fill="{c["texto"]}">{esc(lv)}</text>')
        s_corpo.append(f'<rect x="{x0}" y="{y + alt}" width="{larg}" height="1" fill="{c["fina"]}"/>')
        s_corpo.append("</g>")
        y += alt

    # números do GitHub em faixa horizontal
    if perfil.get("mostrar_github_stats", True):
        y += 34
        s_corpo.append(f'<text class="f" style="animation-delay:{atraso:.2f}s" x="{x0}" y="{y}" font-size="11" '
                       f'letter-spacing="3" fill="{c["suave"]}">GITHUB</text>')
        y += 18
        st = stats or {}
        liq = (st["add"] - st["rem"]) if st.get("add") is not None else None
        cols = [
            ("Repos", fmt(st.get("repos")), f"contribuiu em {fmt(st.get('contribuidos'))}" if st else ""),
            ("Stars", fmt(st.get("estrelas")), ""),
            ("Commits", fmt(st.get("commits")), ""),
            ("Followers", fmt(st.get("seguidores")), ""),
            ("Lines of code", fmt(liq), None),
        ]
        cw = larg / len(cols)
        for i, (rot, num, sub) in enumerate(cols):
            cx = x0 + i * cw
            atraso += 0.06
            s_corpo.append(f'<g class="f" style="animation-delay:{atraso:.2f}s">')
            s_corpo.append(f'<text x="{cx:.1f}" y="{y + 32}" font-family="{SERIFA}" font-size="28" fill="{c["texto"]}">{esc(num)}</text>')
            s_corpo.append(f'<text x="{cx:.1f}" y="{y + 54}" font-size="12" fill="{c["suave"]}">{esc(rot)}</text>')
            if sub is None and st.get("add") is not None:
                s_corpo.append(f'<text x="{cx:.1f}" y="{y + 72}" font-size="11"><tspan fill="{c["mais"]}">+{fmt(st["add"])}</tspan>'
                               f'<tspan fill="{c["fraco"]}">  </tspan><tspan fill="{c["menos"]}">−{fmt(st["rem"])}</tspan></text>')
            elif sub:
                s_corpo.append(f'<text x="{cx:.1f}" y="{y + 72}" font-size="11" fill="{c["fraco"]}">{esc(sub)}</text>')
            s_corpo.append("</g>")
        y += 76

    H = int(y + 50)
    s = abrir_svg(W, H, tema, ".brilho{animation:brilho 4s ease-in-out infinite}@keyframes brilho{0%,100%{opacity:.35}50%{opacity:.9}}",
                  ondas_canto=True)
    s.append(f'<defs><linearGradient id="espV" x1="0" y1="0" x2="0" y2="1">{stops_espectro()}</linearGradient>'
             f'<linearGradient id="espH" x1="0" y1="0" x2="1" y2="0">{stops_espectro()}</linearGradient>'
             f'<filter id="desfoca" x="-10%" y="-400%" width="120%" height="900%"><feGaussianBlur stdDeviation="5"/></filter></defs>')
    s.append(f'<rect class="brilho" x="60" y="-2" width="{W - 120}" height="4" fill="url(#espH)" filter="url(#desfoca)"/>')
    s.append(f'<rect x="60" y="0" width="{W - 120}" height="1.5" fill="url(#espH)"/>')

    if arte:
        larg_arte = max(len(l) for l in arte) * fs_a * 0.6
        alt_arte = len(arte) * lh_a
        esc_ = min(1.0, (col_esq) / larg_arte, (H - 2 * pad) / alt_arte)
        ax = pad + (col_esq - larg_arte * esc_) / 2
        ay = (H - alt_arte * esc_) / 2
        s.append(f'<g class="f"><g transform="translate({ax:.1f} {ay:.1f}) scale({esc_:.3f})" font-family="{MONO}" '
                 f'font-size="{fs_a:.2f}" fill="{c["assinatura"]}" xml:space="preserve" style="white-space:pre">')
        for i, l in enumerate(arte):
            if l.strip():
                s.append(f'<text x="0" y="{(i + 0.8) * lh_a:.1f}" textLength="{len(l) * fs_a * 0.6:.1f}" '
                         f'lengthAdjust="spacingAndGlyphs">{esc(l.replace(" ", "\u00a0"))}</text>')
        s.append("</g></g>")
        s.append(f'<rect x="{pad + col_esq + 25}" y="{pad}" width="1" height="{H - 2 * pad}" fill="{c["fina"]}"/>')

    s.extend(s_corpo)
    s.append("</svg>")
    return "\n".join(s)


# ───────────────────────── botões, título e cards ─────────────────────────
def gerar_titulo(texto, tema):
    c = TEMAS[tema]
    H = 70
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{SANS}">',
         f"<style>{CSS_BASE}</style>",
         f'<text class="f" x="0" y="42" font-family="{SERIFA}" font-size="26" fill="{c["texto"]}">{esc(texto)}</text>',
         f'<defs><linearGradient id="tE" x1="0" y1="0" x2="1" y2="0">{stops_espectro()}</linearGradient></defs>',
         f'<rect class="f" style="animation-delay:.2s" x="0" y="{H - 12}" width="{W}" height="1" fill="{c["borda"]}"/>',
         f'<rect class="f" style="animation-delay:.3s" x="0" y="{H - 13}" width="140" height="3" rx="1.5" fill="url(#tE)"/>',
         "</svg>"]
    return "\n".join(s)


def gerar_card(p, n, tema):
    c = TEMAS[tema]
    Wc, Hc = 480, 150
    s = abrir_svg(Wc, Hc, tema, f".varre{{animation:varre 6s ease-in-out {n * .7:.1f}s infinite}}"
                  f"@keyframes varre{{0%,65%{{transform:translateX(-140px)}}100%{{transform:translateX({Wc + 140}px)}}}}")
    s.append(f'<defs><linearGradient id="luz" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/>'
             f'<stop offset=".5" stop-color="#fff" stop-opacity="{".07" if tema == "dark" else ".6"}"/>'
             f'<stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
             f'<linearGradient id="espC" x1="0" y1="0" x2="1" y2="0">{stops_espectro()}</linearGradient>'
             f'<clipPath id="cc"><rect x="1" y="1" width="{Wc - 2}" height="{Hc - 2}" rx="10"/></clipPath></defs>')
    s.append(f'<g clip-path="url(#cc)"><rect class="varre" x="0" y="0" width="90" height="{Hc}" fill="url(#luz)" '
             f'transform="skewX(-18)"/></g>')
    cor_l0 = CORES_LINGUAGEM.get(p.get("linguagem") or "", None)
    s.append(f'<rect x="28" y="{Hc - 1.5}" width="{Wc - 56}" height="1.5" fill="{cor_l0 or "url(#espC)"}" opacity=".8"/>')
    nome = p["nome"] if len(p["nome"]) <= 34 else p["nome"][:33] + "…"
    desc = quebrar_px(p.get("descricao") or "Sem descrição.", 13.5, Wc - 56)
    if len(desc) > 2:
        desc = [desc[0], desc[1].rstrip(".,; ") + "…"]
    ling = p.get("linguagem") or ""
    a = 0.08 * n
    s.append(f'<g class="f" style="animation-delay:{a:.2f}s">')
    s.append(f'<text x="28" y="36" font-size="11" letter-spacing="3" fill="{c["fraco"]}">{n:02d}</text>')
    if p.get("estrelas"):
        s.append(f'<text x="{Wc - 28}" y="36" font-size="11" text-anchor="end" fill="{c["fraco"]}">★ {p["estrelas"]}</text>')
    s.append(f'<text x="28" y="66" font-family="{SERIFA}" font-size="21" fill="{c["texto"]}">{esc(nome)}</text>')
    for i, l in enumerate(desc):
        s.append(f'<text x="28" y="{90 + i * 18}" font-size="13.5" fill="{c["suave"]}">{esc(l)}</text>')
    if ling:
        s.append(f'<circle cx="32" cy="{Hc - 25}" r="4" fill="{CORES_LINGUAGEM.get(ling, c["fraco"])}"/>')
        s.append(f'<text x="43" y="{Hc - 21}" font-size="12" fill="{c["suave"]}">{esc(ling)}</text>')
    if p.get("url"):
        s.append(f'<text x="{Wc - 28}" y="{Hc - 21}" font-size="12" text-anchor="end" fill="{c["destaque"]}">Ver repositório ↗</text>')
    else:
        s.append(f'<text x="{Wc - 28}" y="{Hc - 21}" font-size="12" text-anchor="end" fill="{c["fraco"]}">Em breve</text>')
    s.append("</g></svg>")
    return "\n".join(s)


# ───────────────────────── projetos e README ─────────────────────────
def escolher_projetos(cfg, repos, login):
    if not cfg:
        return []
    por_nome = {r["nome"].lower(): r for r in repos}
    ignorar = {x.lower() for x in cfg.get("ignorar", [])} | {login.lower()}
    maximo = int(cfg.get("maximo", 6))
    lista, usados = [], set()
    for d in cfg.get("destaques", []):
        if isinstance(d, str):
            d = {"repo": d}
        base = dict(por_nome.get(d.get("repo", "").lower(), {}))
        if d.get("repo") and not base:
            base = {"nome": d["repo"], "url": f"https://github.com/{login}/{d['repo']}"}
        for k in ("nome", "descricao", "linguagem", "url"):
            if d.get(k) is not None and (d.get(k) != "" or k not in base):
                base[k] = d[k]
        base.setdefault("nome", d.get("repo", "Projeto"))
        lista.append(base)
        if d.get("repo"):
            usados.add(d["repo"].lower())
    if cfg.get("automatico", True):
        for r in repos:  # já vêm do mais recente para o mais antigo
            if len(lista) >= maximo:
                break
            n = r["nome"].lower()
            if r["fork"] or n in usados or n in ignorar:
                continue
            lista.append(dict(r))
            usados.add(n)
    return lista[:maximo]


def slug(texto):
    return re.sub(r"[^a-zA-Z0-9]+", "-", texto).strip("-").lower() or "item"


def picture(base, alt, attrs=""):
    """base = caminho sem o sufixo _dark.svg / _light.svg"""
    return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="{base}_dark.svg">'
            f'<source media="(prefers-color-scheme: light)" srcset="{base}_light.svg">'
            f'<img src="{base}_dark.svg" alt="{esc(alt)}" {attrs}></picture>')


ICONE_LINGUAGEM = {
    "Python": "py", "PHP": "php", "JavaScript": "js", "TypeScript": "ts", "HTML": "html", "CSS": "css",
    "C#": "cs", "Java": "java", "C": "c", "C++": "cpp", "Go": "go", "Rust": "rust", "Shell": "bash", "Hack": "php",
}

ICONE_LOCAL = {
    "Python": "icones/python.png", "PHP": "icones/php.png", "JavaScript": "icones/javascript.png",
    "HTML": "icones/html.png", "CSS": "icones/css.png", "C#": "icones/csharp.png",
}

BADGES = {  # rótulo em minúsculas → (cor, logo do simple-icons)
    "linkedin": ("0A66C2", "linkedin"), "github": ("24292F", "github"), "email": ("EA4335", "gmail"),
    "e-mail": ("EA4335", "gmail"), "gmail": ("EA4335", "gmail"), "instagram": ("E4405F", "instagram"),
    "whatsapp": ("25D366", "whatsapp"), "discord": ("5865F2", "discord"), "youtube": ("FF0000", "youtube"),
    "tiktok": ("000000", "tiktok"), "twitch": ("9146FF", "twitch"), "portfolio": ("9b6dff", "googlechrome"),
    "site": ("9b6dff", "googlechrome"),
}


def badges(perfil, contatos, login):
    itens = []
    for rotulo, url in contatos:
        if "@" in url and not url.startswith(("http", "mailto:")):
            url = "mailto:" + url
        cor, logo = BADGES.get(rotulo.lower(), ("555555", ""))
        txt = rotulo.replace("-", "--").replace("_", "__").replace(" ", "%20")
        img = f"https://img.shields.io/badge/{txt}-{cor}?style=for-the-badge" + (f"&logo={logo}&logoColor=white" if logo else "")
        itens.append(f'<a href="{esc(url)}"><img src="{esc(img)}" alt="{esc(rotulo)}"></a>')
    if perfil.get("contador_visitas", True):
        itens.append(f'<img src="https://komarev.com/ghpvc/?username={login}&label=Visitas&color=9b6dff&style=for-the-badge" alt="Visitas">')
    return "\n".join(itens)


def repos_para_lista(perfil, repos, login):
    cfg = perfil.get("lista_repositorios", {})
    if not cfg.get("mostrar", True):
        return []
    ignorar = {x.lower() for x in perfil.get("projetos", {}).get("ignorar", [])} | {login.lower()}
    lista = [r for r in repos if (cfg.get("incluir_forks") or not r["fork"]) and r["nome"].lower() not in ignorar]
    return lista[: int(cfg.get("maximo", 10))]


def tabela_repos(lista):
    linhas = ["| Repositório | Descrição | Linguagem | ★ | Atualizado |", "|:--|:--|:--|:-:|:-:|"]
    for r in lista:
        ling = r.get("linguagem") or "—"
        nome_l = "PHP" if ling == "Hack" else ling
        ic = ICONE_LOCAL.get(nome_l)
        if ic and os.path.exists(os.path.join(BASE, ic)):
            ling_txt = f'<img src="{ic}" height="16"> {nome_l}'
        elif ICONE_LINGUAGEM.get(ling):
            ling_txt = f'<img src="https://skillicons.dev/icons?i={ICONE_LINGUAGEM[ling]}" height="16"> {nome_l}'
        else:
            ling_txt = nome_l
        data = r.get("atualizado", "")[:10]
        data = "/".join(reversed(data.split("-"))) if data else "—"
        desc = (r.get("descricao") or "—").replace("|", "/")
        linhas.append(f'| [**{r["nome"]}**]({r["url"]}) | {desc} | {ling_txt} | {r.get("estrelas", 0)} | {data} |')
    return "\n".join(linhas)


def main():
    with open(os.path.join(BASE, "perfil.json"), encoding="utf-8") as f:
        perfil = json.load(f)
    login = perfil["usuario_github"]
    token = os.environ.get("GH_TOKEN", "").strip()

    caminho_cache = os.path.join(BASE, "stats.json")
    cache = {}
    if os.path.exists(caminho_cache):
        with open(caminho_cache, encoding="utf-8") as f:
            cache = json.load(f)

    stats = cache.get("stats")
    if token and perfil.get("mostrar_github_stats", True):
        try:
            stats = buscar_stats(login, token)
            print("Stats atualizadas:", stats)
        except Exception as e:  # noqa: BLE001
            print("Falha nas stats, usando cache:", e)

    calendario = cache.get("calendario")
    if token:
        try:
            calendario = buscar_calendario(login, token)
            print("Calendário de contribuições atualizado:", calendario["total"])
        except Exception as e:  # noqa: BLE001
            print("Falha no calendário, usando cache:", e)

    repos = cache.get("repos", [])
    try:
        repos = buscar_repos_publicos(login, token or None)
        print(f"{len(repos)} repositórios encontrados")
    except Exception as e:  # noqa: BLE001
        print("Falha ao listar repositórios, usando cache:", e)

    salvar(caminho_cache, json.dumps({"stats": stats, "calendario": calendario, "repos": repos}, ensure_ascii=False, indent=2) + "\n")

    # limpa o que foi gerado antes (inclusive arquivos de versões antigas do script)
    if os.path.isdir(ASSETS):
        for raiz, _, arqs in os.walk(ASSETS):
            for a in arqs:
                if a.endswith(".svg"):
                    os.remove(os.path.join(raiz, a))
    for antigo in ("perfil_dark.svg", "perfil_light.svg"):
        if os.path.exists(os.path.join(BASE, antigo)):
            os.remove(os.path.join(BASE, antigo))

    avatar = ler_avatar(perfil, login)
    projetos = escolher_projetos(perfil.get("projetos"), repos, login)
    contatos = [c for c in perfil.get("contato", []) if len(c) > 1 and c[1]]
    lista_repos = repos_para_lista(perfil, repos, login)

    for tema in TEMAS:
        salvar(os.path.join(ASSETS, f"cabecalho_{tema}.svg"), gerar_cabecalho(perfil, avatar, tema))
        salvar(os.path.join(ASSETS, f"painel_{tema}.svg"), gerar_painel(perfil, stats, tema))
        if perfil.get("trajetoria"):
            salvar(os.path.join(ASSETS, f"titulo_trajetoria_{tema}.svg"), gerar_titulo("Trajetória", tema))
            salvar(os.path.join(ASSETS, f"trajetoria_{tema}.svg"), gerar_trajetoria(perfil, tema))
        if perfil.get("stack"):
            salvar(os.path.join(ASSETS, f"titulo_stack_{tema}.svg"), gerar_titulo("Stack", tema))
            salvar(os.path.join(ASSETS, f"stack_{tema}.svg"), gerar_stack(perfil, tema))
        if lista_repos:
            salvar(os.path.join(ASSETS, f"titulo_repos_{tema}.svg"), gerar_titulo("Repositórios", tema))
        if perfil.get("mostrar_invaders", True):
            salvar(os.path.join(ASSETS, f"titulo_commits_{tema}.svg"), gerar_titulo("Commits", tema))
            salvar(os.path.join(ASSETS, f"invaders_{tema}.svg"), gerar_invaders(calendario, stats, tema))
        if projetos:
            salvar(os.path.join(ASSETS, f"titulo_projetos_{tema}.svg"), gerar_titulo("Projetos", tema))
        for i, p in enumerate(projetos, 1):
            salvar(os.path.join(PASTA_PROJETOS, f"{i:02d}-{slug(p['nome'])}_{tema}.svg"), gerar_card(p, i, tema))

    ovos = perfil.get("easter_eggs", {})
    r = ["<!-- Gerado por gerar_perfil.py: edite perfil.json, não este arquivo. -->",
         f"<!-- {ovos.get('comentario', '')} -->" if ovos.get("comentario") else "",
         '<div align="center">', ""]
    dica = esc(ovos.get("dica_foto", ""))
    r.append(picture("assets/cabecalho", perfil.get("nome", login), f'width="100%" title="{dica}"'))
    r.append("")
    if contatos or perfil.get("contador_visitas", True):
        r.append(badges(perfil, contatos, login))
        r.append("")
    r.append(picture("assets/painel", "Sobre mim", 'width="100%"'))
    r.append("")
    if perfil.get("trajetoria"):
        r.append(picture("assets/titulo_trajetoria", "Trajetória", 'width="100%"'))
        r.append("")
        alt_t = " | ".join(f'{t.get("tipo", "")}: {t.get("titulo", "")}' for t in perfil["trajetoria"])
        r.append(picture("assets/trajetoria", alt_t, 'width="100%"'))
        r.append("")
    if perfil.get("stack"):
        r.append(picture("assets/titulo_stack", "Stack", 'width="100%"'))
        r.append("")
        nomes = ", ".join(it["nome"] for g in perfil["stack"] for it in g.get("itens", []))
        r.append(picture("assets/stack", nomes, 'width="100%"'))
        r.append("")
    if perfil.get("mostrar_invaders", True):
        r.append(picture("assets/titulo_commits", "Commits", 'width="100%"'))
        r.append("")
        dica_inv = esc(ovos.get("dica_invaders", ""))
        r.append(picture("assets/invaders", "Space Invaders com meus commits", f'width="100%" title="{dica_inv}"'))
        r.append("")
    if projetos:
        r.append(picture("assets/titulo_projetos", "Projetos", 'width="100%"'))
        r.append("")
        cards = []
        for i, p in enumerate(projetos, 1):
            pic = picture(f"assets/projetos/{i:02d}-{slug(p['nome'])}", p["nome"], 'width="49%"')
            cards.append(f'<a href="{esc(p["url"])}">{pic}</a>' if p.get("url") else pic)
        for i in range(0, len(cards), 2):
            r.append("\n".join(cards[i:i + 2]))
            r.append("")
    if lista_repos:
        r.append(picture("assets/titulo_repos", "Repositórios", 'width="100%"'))
        r.append("")
        r.append(tabela_repos(lista_repos))
        r.append("")
    if ovos.get("segredo"):
        r.append(f"<details><summary><sub>{esc(ovos.get('botao_segredo', 'não clique aqui'))}</sub></summary>")
        r.append("")
        r.append("```")
        r.append(ovos["segredo"])
        r.append("```")
        r.append("")
        r.append("</details>")
        r.append("")
    r.append("</div>")
    salvar(os.path.join(BASE, "README.md"), "\n".join(r) + "\n")
    print(f"Pronto: {len(projetos)} projeto(s), {len(lista_repos)} repo(s) na lista, {len(contatos)} contato(s).")


if __name__ == "__main__":
    main()
