"""Textos do vídeo (ASS 1080x1920 + SRT), no padrão aprovado na Fabiola:
legenda minimal branca sem pontos, título T1b (rótulo + tema em serifa itálica + pergunta, mesma largura),
frases de destaque empilhadas (Poppins pop, serifa itálica, lettering na sans pesada) e palavra solta.
Entrada: tokens já no tempo do vídeo montado [{'tok','s','e','i'}] (i = índice da palavra no plano) e o plano da IA."""
import colorsys, os, re, unicodedata, warnings
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FD = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fonts')
FONTES = {  # nome ASS -> (arquivo, fator libass, topo das maiúsculas, linha de base) em fração de fs
    'Poppins Medium': ('Poppins-Medium.ttf', 0.5585, 0.24, 0.628),
    'Poppins SemiBold': ('Poppins-SemiBold.ttf', 0.557, 0.24, 0.628),
    'Poppins Bold': ('Poppins-Bold.ttf', 0.557, 0.24, 0.628),
    'Poppins Black': ('Poppins-Black.ttf', 0.5565, 0.24, 0.628),
    'Merriweather Black Italic': ('Merriweather-BlackItalic.ttf', 0.573, 0.28, 0.71),
    'Anton': ('Anton-Regular.ttf', 0.5697, 0.315, 0.805),
    'Sacramento': ('Sacramento-Regular.ttf', 0.6754, 0.155, 0.67),
    'Inter': ('Inter-Regular.otf', 0.8116, 0.185, 0.775),
    'Inter Bold': ('Inter-Bold.otf', 0.8108, 0.185, 0.775),
    'DM Serif Display': ('DMSerifDisplay-Regular.ttf', 0.727, 0.275, 0.7545),
    'DM Serif Display Italic': ('DMSerifDisplay-Italic.ttf', 0.725, 0.275, 0.7545),
    'MonteCarlo': ('MonteCarlo-Regular.ttf', 0.3245, 0.3475, 0.5834),
    'Great Vibes': ('GreatVibes-Regular.ttf', 0.5616, 0.2, 0.661),
    'Inter Oblique ExtraBold': ('InterOblique-ExtraBold.ttf', 0.8265, 0.1994, 0.8006),
    'Instrument Serif Italic': ('InstrumentSerif-Italic.ttf', 0.7692, 0.2077, 0.7615),
}
TAG = {'Poppins Bold': '\\fnPoppins\\b1', 'Inter Bold': '\\fnInter\\b1', 'DM Serif Display': '\\fnDM Serif Display\\b0\\i0', 'DM Serif Display Italic': '\\fnDM Serif Display\\b0\\i1',
       'Instrument Serif Italic': '\\fnInstrument Serif\\b0\\i1'}
_pil = {}
def largura(txt, fonte, fs, sp=0):
    arq, k = FONTES[fonte][0], FONTES[fonte][1]
    f = _pil.setdefault(arq, ImageFont.truetype(os.path.join(FD, arq), 100))
    bb = f.getbbox(txt)
    return (bb[2] - bb[0]) * k * fs / 100 + sp * (len(txt) - 1)

def cor_ass(hexa, padrao='#FFFFFF'):
    h = (hexa or padrao).lstrip('#')
    return f'&H{h[4:6]}{h[2:4]}{h[0:2]}&'.upper()

def degrade(cor, u):
    """Cor do degradê (cor no formato do ASS) na altura u: 0 = alto da letra, 1 = linha de base. Medido na referência azul: escurece até a base (lá uns 55%; aqui 48%, pra não sumir em vídeo escuro), e o tom anda um pouco pro azul frio."""
    b, g, r = (int(cor[k:k + 2], 16) / 255 for k in (2, 4, 6)); h, s, v = colorsys.rgb_to_hsv(r, g, b); u = min(1.15, max(0.0, u))
    falta = (250 / 360 - h + 0.5) % 1 - 0.5; h += max(-14 / 360, min(14 / 360, falta)) * u
    return '&H{2:02X}{1:02X}{0:02X}&'.format(*(round(255 * x) for x in colorsys.hsv_to_rgb(h % 1, s * (1 - 0.2 * u), v * (1 - 0.48 * u))))

def ts_ass(t):
    t = max(t, 0); return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"
def ts_srt(t):
    ms = int(round(max(t, 0) * 1000)); return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"

SOMBRA = '\\bord3\\3c&H000000&\\3a&H9A&\\blur7\\shad6\\4c&H000000&\\4a&H48&'
# Sombra solta (medida no Captions): uma nuvem preta atrás da FRASE inteira, afastada pra cima e que se dissipa. Proporções do tamanho da fonte.
# Uma sombra só por linha: antes cada letra do lettering tinha a dela, e uma manchava a vizinha.
SOLTA = {'dy': float(os.environ.get('BORA_SOMBRA_DY', '-0.05')), 'blur': float(os.environ.get('BORA_SOMBRA_BLUR', '0.24')),
         'op': float(os.environ.get('BORA_SOMBRA_OP', '0.72')), 'camadas': int(os.environ.get('BORA_SOMBRA_CAMADAS', '3'))}
# Entrada medida no Captions (gravação a 60 qps): nada se move; cada PALAVRA aparece no lugar, na hora em que é falada, com fade de ~0,1 s.
# Aqui 160 ms, porque o nosso vídeo tem 30 qps (uns 5 quadros de fade). Só o estilo 'pop' tem salto.
SUAVE, SUAVE_SAI = 160, 160
SH_LEG = '\\bord1\\3a&HFF&\\shad3\\4c&H000000&\\4a&H70&\\blur4'
Y_LEG = 1920 - 345            # linha de base da legenda (zona segura do Reels)
FUNDO_DESTAQUE = 1390         # base dos destaques: o corpo da letra e a sombra ficam acima da zona morta de baixo do Reels (y 1470); era 1478, descia até 1533
# Telas dos textos. Vertical = 1080x1920, como sempre. Horizontal (16:9) usa uma tela virtual com 1200 de altura: os mesmos tamanhos de letra ficam proporcionais
# à tela larga, sem a zona morta do Reels embaixo.
TELAS = {'vertical': {'W': 1080, 'H': 1920, 'fundo': FUNDO_DESTAQUE, 'mv': 420, 'caixa': (960, 860), 'impacto': (940, 920), 'premium': 1010, 'selo': 840},
         'horizontal': {'W': 2134, 'H': 1200, 'fundo': 1090, 'mv': 90, 'caixa': (620, 1400), 'impacto': (620, 1500), 'premium': 640, 'selo': 540}}
BAIXA = set('acemnorsuvwxz .,?!:;-–'); DESC = set('gjpqyç'); ACENTO_MAI = set('ÃÕÁÉÍÓÚÂÊÔÀ')
LIMPA = str.maketrans('', '', '.')

def capf(f): return FONTES[f][3] - FONTES[f][2]
def topo_glifo(txt, fs, f):
    c = capf(f)
    if any(ch in ACENTO_MAI for ch in txt): return 1.29 * c * fs
    return (c if any(ch not in BAIXA for ch in txt) else 0.78 * c) * fs
def desc_glifo(txt, fs, f): return 0.26 * capf(f) * fs if any(ch in DESC for ch in txt) else 0.0
def ajusta_fs(txt, fonte, alvo, sp, fs_max):
    fs = fs_max
    while largura(txt, fonte, fs, sp) > alvo and fs > 40: fs -= 2
    return fs

def tinta(txt, f, fs, sp=0):
    """Caixa da tinta em px, contada da linha de base (y pra baixo) e do começo da linha: (x0, topo, x1, fundo). Serve pra encostar uma linha na outra pelo desenho da letra."""
    arq, k = FONTES[f][0], FONTES[f][1]; largura(txt, f, fs)
    b = _pil[arq].getbbox(txt, anchor='ls'); q = k * fs / 100
    return b[0] * q, b[1] * q, b[2] * q + sp * (len(txt) - 1), b[3] * q
def cabe(txt, f, fs, alvo, aperto=0.0):
    """Maior corpo até fs com a linha dentro de `alvo` px; aperto = espaço entre letras em fração do corpo."""
    while fs > 40 and largura(txt, f, fs, aperto * fs) > alvo: fs -= 2
    return fs

# ---- encaixe ótico: a distância é medida entre os desenhos das letras, não pelas tabelas da fonte ----
_glifos = {}
def _glifo(c, f):
    """(avanço, borda esquerda por linha, borda direita por linha) da letra num corpo de 200 px; sem tinta na linha = nan."""
    if (c, f) not in _glifos:
        ft = _pil.setdefault((f, 200), ImageFont.truetype(os.path.join(FD, FONTES[f][0]), 200)); im = Image.new('L', (520, 420)); ImageDraw.Draw(im).text((110, 270), c, font=ft, fill=255, anchor='ls')
        m = np.asarray(im) > 100; tem = m.any(1); e = np.where(tem, m.argmax(1) - 110.0, np.nan); d = np.where(tem, 520 - m[:, ::-1].argmax(1) - 110.0, np.nan)
        _glifos[(c, f)] = (ft.getlength(c), e, d)
    return _glifos[(c, f)]
def _vizinha(v, fn, n=8):
    """Borda mais saliente até n linhas acima ou abaixo (a letra redonda não pode entrar no vão da vizinha)."""
    p = np.pad(v, n, constant_values=np.nan)
    with warnings.catch_warnings(): warnings.simplefilter('ignore'); return fn(np.lib.stride_tricks.sliding_window_view(p, 2 * n + 1), axis=1)
_pares = {}
def _vao(a, b, f):
    """Vão entre duas letras com espaço zero, em fração do corpo: (o menor, o que o olho vê)."""
    if (a, b, f) not in _pares:
        va, _, da = _glifo(a, f); _, eb, _ = _glifo(b, f); d = (va - _vizinha(da, np.nanmax)) + _vizinha(eb, np.nanmin); alt = slice(150, 272)          # faixa das minúsculas
        menor = np.nanmin(d) if np.isfinite(d).any() else 0.0; olho = np.nanmean(np.where(np.isfinite(d[alt]), np.minimum(d[alt], menor + 36), menor + 36))
        _pares[(a, b, f)] = (menor / 200, 0.55 * menor / 200 + 0.45 * olho / 200)
    return _pares[(a, b, f)]
def aperta(txt, f, vao=0.03, esp=0.29):
    """Espaço depois de cada letra (fração do corpo desenhado) pra todos os vãos parecerem iguais: `vao` entre letras, `esp` entre palavras."""
    out = []
    for j, c in enumerate(txt):
        if j == len(txt) - 1 or txt[j + 1] == ' ': out.append(0.0)
        elif c == ' ': menor, _ = _vao(txt[j - 1], txt[j + 1], f); out.append(esp - menor - _glifo(' ', f)[0] / 200)
        else: menor, olho = _vao(c, txt[j + 1], f); out.append(max(vao - olho, 0.002 - menor))
    return out
def canetas(p):
    """Onde a caneta começa cada letra, em px a partir de p['x']."""
    x, out = 0.0, []; q = FONTES[p['f']][1] * p['fs'] * p.get('ex', 1.0)
    for c, s in zip(p['txt'], p.get('sps') or [p.get('sp', 0.0) / q] * len(p['txt'])): out.append(x); x += (_glifo(c, p['f'])[0] / 200 + s) * q
    return out
def desenho(ps, x0, y0, W, H, so_acima=False):
    """Máscara (1/2 do tamanho) das peças na tela, pra encaixar uma na outra. so_acima: ignora o que desce da linha de base."""
    m = Image.new('L', (W // 2, H // 2)); 
    for p in ps:
        q = FONTES[p['f']][1] * p['fs']; ft = ImageFont.truetype(os.path.join(FD, FONTES[p['f']][0]), q / 2); ex = p.get('ex', 1.0); im = Image.new('L', (int(W / 2 / ex) + 2, H // 2)); d = ImageDraw.Draw(im)
        for c, x in zip(p['txt'], canetas(p)): d.text(((p['x'] - x0 + x) / 2 / ex, (p['y'] - y0) / 2), c, font=ft, fill=255, anchor='ls')
        if so_acima: d.rectangle([0, (p['y'] - y0) / 2 + 2, im.width, im.height], fill=0)
        m.paste(255, (0, 0), im.resize((W // 2, H // 2), Image.BILINEAR))
    return np.asarray(m) > 110
def nua(t):
    """A palavra sem acento, til, cedilha nem pingo: quem manda na distância entre as linhas é o corpo da palavra; esses sinais podem passar por cima da outra linha (o editor prefere assim)."""
    out = ''.join(unicodedata.normalize('NFD', c)[0] for c in t); return out.replace('i', '\u0131')
def despida(p): return {**p, 'txt': nua(p['txt'])}
def desce_ate(cima, p, folga, lado=6, **k):
    """y da linha de base de p pra ela encostar nas peças de cima: o menor vão vertical entre os desenhos fica igual a `folga` px (negativo = sobrepõe)."""
    a, b = desenho(cima, -200, -700, 1500, 1500), desenho([{**p, 'y': 0}], -200, -700, 1500, 1500, **k); n = b.shape[0]
    fa = np.where(a.any(0), n - a[::-1].argmax(0), -9999.0); tb = np.where(b.any(0), b.argmax(0), 9999.0)
    fa = np.lib.stride_tricks.sliding_window_view(np.pad(fa, lado, constant_values=-9999), 2 * lado + 1).max(1)
    return float((fa - tb).max() * 2 + folga)

def cruza(cima, p, y0, dxs, limite=0.1):
    """(dx, y) que deixa p o mais perto de y0 sem que as hastes dele cubram mais de `limite` da tinta de nenhuma letra das peças de cima. Escolhe também o lado: melhor a haste passar num vão."""
    X0, Y0, L, A = -400, -900, 1900, 1900; U = desenho(cima, X0, Y0, L, A); K = desenho([{**despida(p), 'y': 0.0}], X0, Y0, L, A); faixas = []
    for c in cima:
        q = FONTES[c['f']][1] * c['fs'] * c.get('ex', 1.0); xs = canetas(c)
        for ch, x in zip(c['txt'], xs):
            if ch != ' ': a = int((c['x'] + x - X0) / 2); b = a + max(1, int(_glifo(ch, c['f'])[0] / 200 * q / 2)); h0, h1 = int((c['y'] - Y0 - 0.95 * q * 1.2) / 2), int((c['y'] - Y0 + 0.3 * q) / 2); m = U[max(0, h0):h1, a:b]; faixas.append((a, b, max(0, h0), h1, m, max(1, m.sum())))
    ly, lx = np.where(K); y0h, melhor = int(round(y0 / 2)), None
    for dx in dxs:
        d = int(round(dx / 2))
        for sobe in range(0, 60, 3):                  # de 6 em 6 px pra baixo até caber
            custo = sobe * 2 + 0.12 * abs(dx)
            if melhor and custo >= melhor[0]: break
            G = np.zeros_like(U); yy, xx = ly + y0h + sobe, lx + d; ok = (yy >= 0) & (yy < U.shape[0]) & (xx >= 0) & (xx < U.shape[1]); G[yy[ok], xx[ok]] = True
            if all((G[h0:h1, a:b] & m).sum() <= limite * t for a, b, h0, h1, m, t in faixas): melhor = (custo, dx, y0 + sobe * 2); break
    return melhor[1:] if melhor else (0.0, y0 + 120)

def desvia(k, p, dxs):
    """Quanto a letra de mão p anda pro lado pra cedilha da palavra k cair num vão entre as letras (ou o mais perto disso)."""
    X0, Y0, L, A = -400, -900, 1900, 1900; K = desenho([k], X0, Y0, L, A); K[:int((k['y'] + 0.03 * k['fs'] - Y0) / 2)] = False; q = FONTES[k['f']][1] * k['fs'] * k.get('ex', 1.0); so = np.zeros(K.shape[1], bool)
    for c, x in zip(k['txt'], canetas(k)):
        if c in 'çÇ': a = int((k['x'] + x - X0) / 2); so[a:a + int(_glifo(c, k['f'])[0] / 400 * q)] = True
    K &= so
    if not K.any(): return 0
    K = K | np.roll(K, 3, 1) | np.roll(K, -3, 1) | np.roll(K, 3, 0); t = K.sum(); B = desenho([p], X0, Y0, L, A)
    return min(dxs, key=lambda dx: (K & np.roll(B, int(round(dx / 2)), axis=1)).sum() / t + abs(dx) / 900)

VAO_LINHA = 15                                     # distância entre a palavra principal e a linha de apoio de baixo (px na tela de 1080), igual em todos os estilos
def aninha(k, faz, e0, e1, pena, menor=0.74, folga_lado=22):
    """Linha de apoio colada embaixo da palavra principal k. Se a palavra tem perna (ç, g, p, q, j), a linha vai pro lado dela em vez de descer: procura o lugar e o tamanho
    que deixam a distância igual à padrão. faz(z) devolve as peças em escala z, com a primeira linha em y=0 e x a partir de 0; pena(x0, x1) = quanto o lugar foge do alinhamento."""
    X0, Y0, L, A = -300, -500, 1700, 1700; m = desenho([{**k, 'y': 0.0}], X0, Y0, L, A); n = m.shape[0]
    fundo = np.where(m.any(0), (n - m[::-1].argmax(0)) * 2.0 + Y0, -9999.0); corpo = np.minimum(fundo, 0.0); perna = np.where(fundo > 0.04 * FONTES[k['f']][1] * k['fs'], fundo, corpo)      # 0 = linha de base; a curva do "o" passa um tiquinho e não conta
    d = folga_lado // 2; perna = np.lib.stride_tricks.sliding_window_view(np.pad(perna, d, constant_values=-9999.0), 2 * d + 1).max(1); melhor = None
    z = 1.0
    while z >= menor - 1e-9:
        P = faz(z); t = desenho([despida(p) for p in P], X0, Y0, L, A); topo = np.where(t.any(0), t.argmax(0) * 2.0 + Y0, 9999.0); col = np.where(t.any(0))[0]; w0, w1 = col[0] * 2 + X0, col[-1] * 2 + X0; alto = topo.min(); ideal = VAO_LINHA - alto
        for x in sorted({e0, e1 - (w1 - w0), (e0 + e1 - (w1 - w0)) / 2, *np.arange(e0, max(e0, e1 - (w1 - w0)) + 1, 6)}):
            dx = int(round((x - w0) / 2)); a, b = max(0, dx), min(len(topo), len(topo) + dx); y = max(ideal, float((perna[a:b] - topo[a - dx:b - dx]).max()) + VAO_LINHA * 0.7)
            nota = (y - ideal) / 45 + (1 - z) * 1.5 + pena(x, x + w1 - w0) + max(0, w1 - w0 - (e1 - e0)) / 300
            if melhor is None or nota < melhor[0] - 1e-6: melhor = (nota, [{**p, 'x': p['x'] + dx * 2, 'y': k['y'] + p['y'] + y} for p in P])
        z -= 0.02
    return melhor[1]

# Composições tiradas das referências do editor (dez/2026): fontes misturadas, linhas encostando uma na outra e cada palavra com a sua entrada.
VARIADOS, TITULOS_VARIADOS = ('cascata', 'empilhado', 'manuscrito', 'foco'), ('manuscrito', 'cascata')      # os que entram sozinhos no "Variado"
ANIMACOES = ('desfoque', 'manifestar', 'desce', 'flash', 'torcao', 'desfoque2', 'desliza', 'revela')      # entradas que o editor pode pôr no lugar da entrada de cada estilo
COMPOSTOS = (*VARIADOS, 'degrade')                 # degrade: só quando o editor escolhe
TITULOS_COMPOSTOS = (*TITULOS_VARIADOS, 'degrade')
ESTILOS = (*COMPOSTOS, 'pop', 'serifa', 'lettering')      # tudo que o app deixa escolher (um ou vários); 'nenhum' = só legenda
QPS = 30000 / 1001
def partes_destaque(d):
    """(palavras antes da principal, principal, palavras depois), a partir das linhas do plano."""
    ls = [(x['texto'].strip().translate(LIMPA), x['papel']) for x in d.get('linhas') or [] if x['texto'].strip().translate(LIMPA)]
    if not ls: return '', '', ''
    k = next((i for i, x in enumerate(ls) if x[1] == 'grande'), len(ls) - 1)
    return ' '.join(x[0] for x in ls[:k]), ls[k][0], ' '.join(x[0] for x in ls[k + 1:])
def serve(est, d):
    """A composição fica bonita com essa frase? (palavras de menos ou de mais desmontam o desenho)"""
    a, g, b = partes_destaque(d); na, ng, nb = len(a.split()), len(g.split()), len(b.split())
    if not g or len(g) > 18 or ng > 3: return False
    return {'cascata': 1 <= na + nb and na <= 3 and nb <= 3, 'empilhado': 2 <= na <= 5 and nb <= 2, 'manuscrito': 1 <= na + nb and na <= 4 and nb <= 4 and len(g) <= 14,
            'foco': na <= 3 and nb == 0, 'degrade': na <= 5 and nb <= 5}[est]
def variar(dests, modo='variado', semente=0):
    """Escolhe a composição de cada destaque sem repetir a anterior. modo: variado | classico (os três estilos antigos) | nome de uma composição | lista de ESTILOS (reveza só entre eles).
    Preço e selo de campanha nunca mudam. Roda uma vez, na criação do plano: a prévia e o 4K saem iguais."""
    out, ant, giro = [], None, semente
    for d in sorted(dests or [], key=lambda d: d['palavra_inicio']):
        e = d['estilo']
        if e not in ('preco', 'selo') and isinstance(modo, (list, tuple)):
            fila = [modo[(giro + j) % len(modo)] for j in range(len(modo))]; ops = [x for x in fila if x not in COMPOSTOS or serve(x, d)]
            novo = next((x for x in ops if x != ant), ops[0] if ops else next((x for x in VARIADOS if serve(x, d)), e))      # frase que não cabe em nenhum dos escolhidos
            d = {**d, 'estilo': novo}; giro += 1
        elif e not in ('preco', 'selo') and modo != 'classico':
            alvo = [modo] if modo in COMPOSTOS else [e] if e in COMPOSTOS and e != ant else []
            fila = alvo + [VARIADOS[(giro + j) % 4] for j in range(4)]
            novo = next((x for x in fila if serve(x, d) and (x != ant or x in alvo)), None)
            if novo: d = {**d, 'estilo': novo}; giro += 1
        elif e in COMPOSTOS and modo == 'classico': d = {**d, 'estilo': ('serifa', 'pop', 'lettering')[giro % 3]}; giro += 1
        out.append(d); ant = d['estilo']
    return out

def aplicar_estilo(pl, modo, semente=0):
    """Grava no plano os estilos dos destaques e do título. Fica no plano (e não no render) pra a versão aprovada sair igual no 4K."""
    if modo in ('nenhum', ['nenhum']):                      # só legenda: guarda os destaques no plano, pra voltarem se o editor mudar de ideia
        if pl.get('destaques'): pl['_destaques_guardados'] = pl['destaques']
        pl['destaques'] = []; pl.setdefault('_titulo_modelo', TITULOS_VARIADOS[semente % 2]); return pl
    if not pl.get('destaques') and pl.get('_destaques_guardados'): pl['destaques'] = pl.pop('_destaques_guardados')
    if isinstance(modo, (list, tuple)):
        esc = [x for x in modo if isinstance(x, str) and x in ESTILOS]; tits = [x for x in esc if x in TITULOS_COMPOSTOS]
        if esc:
            pl['destaques'] = variar(pl.get('destaques'), esc, semente)
            pl['_titulo_modelo'] = tits[semente % len(tits)] if tits else TITULOS_VARIADOS[semente % 2] if any(x in COMPOSTOS for x in esc) else 'premium'; return pl
    modo = modo if isinstance(modo, str) and modo in ('variado', 'classico', *COMPOSTOS) else 'variado'
    pl['destaques'] = variar(pl.get('destaques'), modo, semente)
    pl['_titulo_modelo'] = 'premium' if modo == 'classico' else modo if modo in TITULOS_COMPOSTOS else TITULOS_VARIADOS[semente % 2]
    return pl

def corrigir_destaques(pl, trocas):
    """Palavra corrigida na legenda também muda no destaque que a cobre. trocas: [(índice da palavra, de, para)]; para vazio = a palavra sai."""
    n_ = lambda w: w.casefold().strip('.,?!:;…"“”')
    for d in pl.get('destaques') or []:
        for g, de, para in trocas:
            if not d['palavra_inicio'] <= g <= d['palavra_fim']: continue
            for ln in d.get('linhas') or []:
                ps = ln['texto'].split(); k = next((j for j, w in enumerate(ps) if n_(w) == n_(de)), None)
                if k is None: continue
                novo = para.strip('.,;:…'); ps[k:k + 1] = [novo.upper() if ps[k].isupper() and len(ps[k]) > 1 else novo] if novo else []; ln['texto'] = ' '.join(ps); break
        d['linhas'] = [ln for ln in d.get('linhas') or [] if ln['texto'].strip()]
    pl['destaques'] = [d for d in pl.get('destaques') or [] if any(ln['papel'] == 'grande' for ln in d['linhas']) or d['estilo'] in ('preco', 'selo')]
    return pl

class Roteiro:
    def __init__(self, tokens, fim, cor_leg='#FFFFFF', cor_dest='#FFFFFF', formato='vertical'):
        self.tela = TELAS.get(formato or 'vertical', TELAS['vertical']); self.cx = self.tela['W'] // 2
        self.tokens, self.fim, self.ev = tokens, fim, []
        self.BR, self.DEST = cor_ass(cor_leg), cor_ass(cor_dest, '#FFFFFF')
        self.blocos = self._blocos()
        self.desfoque = []; self.selos = []                             # janelas (t0, t1) em que o vídeo atrás fica escuro e desfocado (selo de oferta)
        self.outros = []                               # palavra inicial de todos os destaques do vídeo (um não pode entrar por cima do outro)
        self.na_tela = []                              # (início, fim) de cada destaque e do título na tela
        self.t_destaques = []                          # quando cada destaque entra (usado pelos efeitos sonoros)
        self.tics = []                                 # (segundo, é a palavra principal): cada palavra que ENTRA nos destaques e no título (som de tic)

    animas, anima = (), None                           # animações escolhidas no app (revezam: título, 1º destaque, 2º...) e a da vez; vazio = cada estilo com a entrada dele
    _desloca = 0.0                                     # o título inteiro entra mais tarde quando o vídeo abre com uma cena sem fala
    def dlg(self, layer, t0, t1, st, txt): self.ev.append(f"Dialogue: {layer},{ts_ass(t0 + self._desloca)},{ts_ass(t1 + self._desloca)},{st},,0,0,0,,{txt}")

    def tic(self, t, forte=False): self.tics.append((round(t + self._desloca, 3), bool(forte)))

    def _tics(self, p, t, t1):
        """Um tic por palavra da linha, no quadro em que ela começa a aparecer (as animações de letra em letra têm cada uma o seu ritmo)."""
        m, n = p['modo'], max(1, len(p['txt'])); ini = [0] + [k + 1 for k, c in enumerate(p['txt']) if c == ' ']
        if m in ('chega', 'sobe'): ts = [t + 0.08]                                            # a linha inteira chega junta
        elif m == 'manifestar': ts = [t + k * 0.65 / QPS for k in ini]
        elif m == 'brota' or m in ANIMACOES: ts = [t + 0.04]
        elif m == 'onda': ts = [t + k * min(1.0, 11 / n) / QPS for k in ini]
        elif m == 'pena': ts = [t + p['dura'] * k / n for k in ini]
        elif m == 'escreve': ts = [t + min(0.75, max(0.3, 0.055 * n)) * k / n for k in ini]
        elif m == 'varre': ts = [t + k * max(14, min(32, 420 // n)) / 1000 for k in ini]
        else: ts = [max(t, q) for q in p['tempos']]
        for q in ts:
            if q < t1 - 0.1: self.tic(q, p['cor'] is self.DEST)      # 'is': com destaque e legenda da mesma cor, só a principal carrega este objeto

    def _blocos(self):
        """Legenda de 2 a 4 palavras (até ~22 letras), quebrando em pontuação e pausas."""
        bl, cur = [], []
        for k, t in enumerate(self.tokens):
            cur.append(t)
            txt = ' '.join(x['tok'] for x in cur)
            prox = self.tokens[k + 1] if k + 1 < len(self.tokens) else None
            quebra = (prox is None or t['tok'][-1:] in '.?!,;:' or (prox['s'] - t['e']) > 0.35
                      or len(cur) >= 4 or len(txt) >= 22 or (prox and len(txt) + 1 + len(prox['tok']) > 26))
            if quebra and (len(cur) >= 2 or prox is None or t['tok'][-1:] in '.?!' or (prox and prox['s'] - t['e'] > 0.35)):
                bl.append({'txt': txt, 's': cur[0]['s'], 'e': cur[-1]['e'], 'i0': cur[0]['i'], 'i1': cur[-1].get('i2', cur[-1]['i'])}); cur = []
        if cur: bl.append({'txt': ' '.join(x['tok'] for x in cur), 's': cur[0]['s'], 'e': cur[-1]['e'], 'i0': cur[0]['i'], 'i1': cur[-1].get('i2', cur[-1]['i'])})
        for i, b in enumerate(bl):
            nxt = bl[i + 1]['s'] if i + 1 < len(bl) else b['e'] + 0.6
            b['e'] = min(max(b['e'], b['s'] + 0.35), nxt if nxt - b['e'] < 0.5 else b['e'] + 0.3)
        return bl

    def inicio_palavra(self, i):
        t = next((t for t in self.tokens if t['i'] >= i), None)
        return t['s'] if t else 0.0

    def sombra_solta(self, t0, t1, txt, fonte_tag, fs, sp, an, x, y, forca=1.0, entra=180, sai=140, corpo=None, camadas=None):
        """Nuvem da linha inteira, sempre por baixo de todos os textos (camada 0). `txt` pode ser uma função do alfa: a sombra de cada palavra entra junto com ela."""
        op = min(0.95, SOLTA['op'] * forca); n = camadas or SOLTA['camadas']; op = 1 - (1 - op) ** (SOLTA['camadas'] / n)      # menos camadas, mesma força (cada camada borrada custa tempo de render)
        a = int(round(255 * (1 - op))); c = corpo or fs; b = min(100.0, c * SOLTA['blur']); dy = c * SOLTA['dy']      # corpo: tamanho real da letra, quando a fonte é miúda dentro do fs (manuscrita)
        for _ in range(n):
            self.dlg(0, t0, t1, 'K', f"{{\\an{an}\\pos({x:.0f},{y + dy:.0f})\\fad({entra},{sai}){fonte_tag}\\fs{fs}\\fsp{sp}\\1c&H000000&\\1a&H{a:02X}&\\bord0\\shad0\\blur{b:.1f}}}{txt(a) if callable(txt) else txt}")

    def linha(self, t0, t1, txt, fonte, fs, cor, x, base_y, alinh='l', sp=0, entrada='slide', tempos=None):
        w = largura(txt, fonte, fs, sp); topo = base_y - FONTES[fonte][3] * fs
        fn = TAG.get(fonte, f'\\fn{fonte}\\b0')
        an = {'l': 7, 'r': 9, 'c': 8}[alinh]; suave = entrada == 'suave'; pw = txt.split()
        quando = [max(0, int((t - t0) * 1000)) for t in (tempos or [t0] * len(pw))]                        # ms de cada palavra, contados do começo da linha
        # alfa final alternado (00/01, igual a olho nu): se as palavras ficassem idênticas, o libass juntaria os pedaços e a linha daria um tranco de fração de pixel
        abre = lambda a: ' '.join(f"{{\\1a&HFF&\\t({q},{q + SUAVE},\\1a&H{a + j % 2:02X}&)}}{w_}" for j, (q, w_) in enumerate(zip(quando, pw)))
        self.sombra_solta(t0, t1, abre if suave else txt, fn, fs, sp, an, x, topo, entra=0 if suave else 180, sai=SUAVE_SAI if suave else 140)
        if suave:                                      # uma linha só, com a transparência de cada palavra abrindo na vez dela: a posição nunca muda
            self.dlg(3, t0, t1, 'K', f"{{\\an{an}\\pos({x:.0f},{topo:.0f})\\fad(0,{SUAVE_SAI}){fn}\\fs{fs}\\fsp{sp}\\c{cor}\\bord0\\shad0}}{abre(0)}"); return
        if entrada == 'pop':
            cx = {'l': x + w / 2, 'r': x - w / 2, 'c': x}[alinh]; cy = topo + fs / 2
            anim = f"\\an5\\pos({cx:.0f},{cy:.0f})\\fscx72\\fscy72\\t(0,150,\\fscx106\\fscy106)\\t(150,240,\\fscx100\\fscy100)"
        else:
            anim = f"\\an{an}\\move({x:.0f},{topo + 24:.0f},{x:.0f},{topo:.0f},0,180)"
        self.dlg(3, t0, t1, 'K', f"{{{anim}\\fad(110,140){fn}\\fs{fs}\\fsp{sp}\\c{cor}\\bord0\\shad0}}{txt}")

    def tempos_palavras(self, txt, i0, i1, t0, t1):
        """Quando cada palavra do destaque é falada (as que não batem com a fala entram logo depois da anterior), sem passar do fim da frase."""
        n_ = lambda w: w.lower().strip('.,?!:;'); fala = [t for t in self.tokens if i0 <= t['i'] <= i1 and t['s'] >= t0 - 0.1]; out, k = [], 0
        for j, w in enumerate(txt.split()):
            m = next((q for q in range(k, len(fala)) if n_(fala[q]['tok']) == n_(w)), None)
            t = t0 if j == 0 else fala[m]['s'] - 0.04 if m is not None else out[-1] + 0.12
            if m is not None: k = m + 1
            out.append(min(max(t, out[-1] if out else t0), max(t0, t1 - 0.5)))
        return out

    def destaque(self, d):
        """d (do plano): estilo pop|serifa|lettering|palavra_solta, palavra_inicio/fim (fala coberta), linhas [{texto, papel}]."""
        i0, i1 = d['palavra_inicio'], d['palavra_fim']
        cobre = [b for b in self.blocos if b['i1'] >= i0 and b['i0'] <= i1]
        if not cobre: return
        t0 = cobre[0]['s'] - 0.05
        self.t_destaques.append(round(t0, 3)); self.anima = self.animas[len(self.t_destaques) % len(self.animas)] if self.animas else None
        k = self.blocos.index(cobre[-1])
        t1 = min(self.blocos[k + 1]['s'], cobre[-1]['e'] + 1.2) if k + 1 < len(self.blocos) else self.fim
        for b in cobre: b['oculto'] = True
        self.na_tela.append((round(t0, 3), round(t1, 3))); est = d['estilo']
        if est == 'preco': return self.preco(d, cobre, t0, t1)
        if est == 'selo': return self.selo(d, t0, max(t1, t0 + 2.2))
        if est in COMPOSTOS and partes_destaque(d)[1]: return self.composto(d, t0, t1)
        linhas = d['linhas'] if est != 'palavra_solta' else [{'texto': d['linhas'][0]['texto'] if d['linhas'] else '', 'papel': 'grande'}]
        L = []
        for j, ln in enumerate(linhas):
            txt = ln['texto'].strip().translate(LIMPA)
            if not txt: continue
            grande = ln['papel'] == 'grande'
            if est in ('serifa', 'palavra_solta') and grande: f, sp, alvo, fsm = 'Merriweather Black Italic', -2, 770, 230
            elif est == 'lettering': f, sp, alvo, fsm = ('Inter Bold', -4, 860, 240) if grande else ('Inter', -3, 0, 96)
            else: f, sp, alvo, fsm = ('Poppins Black', -4, 720, 330) if grande else ('Poppins SemiBold', -1, 0, 118)
            fs = ajusta_fs(txt, f, alvo, sp, fsm) if grande else fsm
            if not grande and largura(txt, f, fs, sp) > 860: fs = ajusta_fs(txt, f, 860, sp, fs)
            cue = next((t for t in self.tokens if i0 <= t['i'] <= i1 and t['tok'].lower().strip('.,?!') == txt.split()[0].lower().strip('.,?!')), None)
            L.append({'txt': txt, 'f': f, 'fs': fs, 'sp': sp, 'grande': grande, 'cor': self.DEST if grande else self.BR,
                      'alinh': 'c' if (grande or est in ('lettering', 'palavra_solta')) else ('l' if j == 0 else 'r'),
                      'tc': (cue['s'] - 0.04) if cue else t0, 'w': largura(txt, f, fs, sp)})
        if not L: return
        for j, x in enumerate(L):
            alto = topo_glifo(x['txt'], x['fs'], x['f'])
            x['base'] = alto if j == 0 else L[j - 1]['base'] + desc_glifo(L[j - 1]['txt'], L[j - 1]['fs'], L[j - 1]['f']) * 0.6 + 6 + alto
        fundo = L[-1]['base'] + desc_glifo(L[-1]['txt'], L[-1]['fs'], L[-1]['f']); desloc = self.tela['fundo'] - fundo
        ref = max(L, key=lambda x: x['w']); esq, dir_ = self.cx - ref['w'] / 2, self.cx + ref['w'] / 2
        for x in L:
            px = {'l': esq + 8, 'r': dir_ - 6, 'c': self.cx}[x['alinh']]
            inteira = est == 'pop' and x['grande']; tp = self.tempos_palavras(x['txt'], i0, i1, x['tc'], t1)
            if self.anima:
                self._anima_linha({**x, 'x': px - x['w'] * {'l': 0, 'r': 1, 'c': 0.5}[x['alinh']], 'y': x['base'] + desloc, 'sob': x is not L[0]}, tp[:1] if inteira else tp, t1); continue
            for q in tp[:1] if inteira else tp: self.tic(q, x['grande'])
            self.linha(x['tc'], t1, x['txt'], x['f'], x['fs'], x['cor'], px, x['base'] + desloc, x['alinh'], x['sp'], 'pop' if inteira else 'suave', tp)

    # ---- composições ----
    def _peca(self, x, t0, t1, tag, corpo=None, layer=3, sai=SUAVE_SAI):
        """Uma linha da composição, posicionada pela linha de base. x = {txt, f, fs, sp, cor, x, y}."""
        topo = x['y'] - FONTES[x['f']][3] * x['fs']
        self.dlg(layer, t0, t1, 'K', f"{{\\an7\\pos({x['x']:.1f},{topo:.1f})\\fad(0,{sai}){TAG.get(x['f'], chr(92) + 'fn' + x['f'] + chr(92) + 'b0')}\\fs{x['fs']}\\fsp{x['sp']:.1f}\\c{x['cor']}\\bord0\\shad0{tag}}}{corpo or x['txt']}")

    def _nuvem(self, x, t0, t1, forca=1.0, entra=200):
        self.sombra_solta(t0, t1, x['txt'], TAG.get(x['f'], '\\fn' + x['f'] + '\\b0'), x['fs'], round(x['sp'], 1), 7, x['x'], x['y'] - FONTES[x['f']][3] * x['fs'], forca, entra, SUAVE_SAI, corpo=x['fs'] * {'MonteCarlo': 0.5, 'Great Vibes': 0.8}[x['f']] if x['f'] in ('MonteCarlo', 'Great Vibes') else None)

    def _entra(self, x, t0, t1, dy=0, q=9, blur=10, layer=3, some=None):
        """Entrada com freio: quadro a quadro a linha chega (de cima se dy < 0), saindo do desfoque. Um evento por quadro do vídeo, porque o \\move do ASS só anda em velocidade constante."""
        t = (round((t0 + self._desloca) * QPS) - 0.5) / QPS - self._desloca          # meio quadro antes: nenhum quadro repete a posição do anterior
        topo = lambda v: x['y'] - FONTES[x['f']][3] * x['fs'] + v
        tag = f"{TAG.get(x['f'], chr(92) + 'fn' + x['f'] + chr(92) + 'b0')}\\fs{x['fs']}\\fsp{x['sp']:.1f}\\c{x['cor']}\\bord0\\shad0"
        for k in range(q):
            r = 1 - (1 - (k + 1) / (q + 1)) ** 3; a = int(255 * (1 - min(1, (k + 1) / (q * 0.6))))
            self.dlg(layer, t + k / QPS, t + (k + 1) / QPS, 'K', f"{{\\an7\\pos({x['x']:.1f},{topo(dy * (1 - r)):.1f}){tag}\\1a&H{a:02X}&\\blur{blur * (1 - r):.1f}}}{x['txt']}")
        self._peca(x, t + q / QPS, t1, some or '', layer=layer)

    # as duas composições com encaixe ótico (empilhado e manuscrito): cada peça tem 'sps' (espaço de cada letra) em vez de 'sp'
    def _estilo(self, p):
        return f"{TAG.get(p['f'], chr(92) + 'fn' + p['f'] + chr(92) + 'b0')}\\fs{p['fs']}\\fscx{100 * p.get('ex', 1.0):.1f}\\c{p['cor']}\\bord0\\shad0"
    @staticmethod
    def _soltas(p):
        """Cada letra com o espaço dela na frente (quando a peça tem espaço por letra)."""
        q = FONTES[p['f']][1] * p['fs']; return [f"{{\\fsp{e * q:.2f}}}{c}" for c, e in zip(p['txt'], p['sps'])] if 'sps' in p else list(p['txt'])
    @staticmethod
    def _letras(p):
        q = FONTES[p['f']][1] * p['fs']; return ''.join(f"{{\\fsp{e * q:.2f}}}{c}" for c, e in zip(p['txt'], p['sps']))
    def _grade(self, t0): return (round((t0 + self._desloca) * QPS) - 0.5) / QPS - self._desloca      # meio quadro antes do quadro: nenhum repete a posição do anterior
    def _fixo(self, p, t0, t1, layer):
        self.dlg(layer, t0, t1, 'K', f"{{\\an7\\pos({p['x']:.1f},{p['y'] - FONTES[p['f']][3] * p['fs']:.1f})\\fad(0,{SUAVE_SAI}){self._estilo(p)}}}{self._letras(p)}")
    def _borrao(self, p, t, x0, y0, x1, y1, op, layer, corpo):
        """Um quadro em movimento: cópias entre a posição do quadro anterior e a de agora, como o borrão de uma câmera (sem ele, a 30 quadros por segundo, a letra anda aos trancos)."""
        passo = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5 * 0.6; n = max(1, min(6, int(passo / 4) + 1)); a = 1 - (1 - min(op, 0.985)) ** (1 / n)
        for j in range(n):
            u = 1 - 0.6 * (j / n); self.dlg(layer, t, t + 1 / QPS, 'K', f"{{\\an7\\pos({x0 + (x1 - x0) * u:.1f},{y0 + (y1 - y0) * u:.1f}){self._estilo(p)}\\1a&H{int(255 * (1 - a)):02X}&}}{corpo}")
    def _chega(self, p, t0, t1, dx=0, dy=-130, q=16, layer=3):
        """Palavra inteira deslizando até o lugar, devagar e freando, da transparência pro sólido (ritmo medido na referência: ~0,55 s)."""
        t = self._grade(t0); y = p['y'] - FONTES[p['f']][3] * p['fs']; falta = lambda k: (1 - min(1.0, max(0.0, k / q))) ** 2.4; corpo = self._letras(p)
        for k in range(1, q):
            a, b = falta(k - 1), falta(k); self._borrao(p, t + (k - 1) / QPS, p['x'] + dx * a, y + dy * a, p['x'] + dx * b, y + dy * b, min(1.0, (k / (q * 0.62)) ** 1.2), layer, corpo)
        self._fixo(p, t + (q - 1) / QPS, t1, layer)
    def _onda(self, p, t0, t1, dy=60, q=13, passo=0.75, layer=3):
        """Letra por letra subindo em onda, da esquerda pra direita: cada uma começa `passo` quadro depois da vizinha."""
        t = self._grade(t0); y = p['y'] - FONTES[p['f']][3] * p['fs']; falta = lambda k: (1 - min(1.0, max(0.0, k / q))) ** 2.6
        for j, (c, x) in enumerate(zip(p['txt'], canetas(p))):
            if c == ' ': continue
            l = {**p, 'txt': c, 'sps': [0.0], 'x': p['x'] + x}; ini = int(j * passo); fr = j * passo - ini; n = q + 1
            for k in range(1, n):
                a, b = falta(k - 1 - fr), falta(k - fr); op = min(1.0, max(0.0, (k - fr) / (q * 0.5)))
                if op > 0: self._borrao(l, t + (ini + k - 1) / QPS, l['x'], y + dy * a, l['x'], y + dy * b, op, layer, c)
            self._fixo(l, t + (ini + n - 1) / QPS, t1, layer)
    def _faixas(self, p, passo):
        """Faixas horizontais do degradê: [(do alto, até, cor)] em px contados da linha de base. O ASS não tem degradê: a palavra é desenhada uma vez por faixa, cada uma recortada na sua altura."""
        if not p.get('grad'): return [(None, None, p['cor'])]
        alto = 1.02 * capf(p['f']) * p['fs']; ys = list(range(-int(alto), int(0.32 * alto) + passo, passo)); ys[0] -= 400; ys[-1] += 200
        return [(a, b, degrade(p['cor'], 1 + (max(a, -alto) + min(b, 0.32 * alto)) / 2 / alto)) for a, b in zip(ys, ys[1:])]
    def _quadro(self, p, a, b, layer, dx=0.0, dy=0.0, op=1.0, blur=0.0, esc=1.0, gira=0.0, fina=False):
        """A peça desenhada de a até b segundos, fora do lugar por (dx, dy), com a opacidade, o desfoque, o tamanho e o giro pedidos. fina=True: parada no lugar (degradê sem degrau e saída suave)."""
        fn = TAG.get(p['f'], '\\fn' + p['f'] + '\\b0'); base = FONTES[p['f']][3] * p['fs'] * esc; x = p['x'] + dx; y = p['y'] + dy
        if esc != 1.0 or gira: larg = self._caixa(p)[2]; x += larg * (1 - esc) / 2
        tag = (f"\\1a&H{int(255 * (1 - min(1.0, op))):02X}&" if op < 1 else '') + (f"\\blur{blur:.1f}" if blur > 0.3 else '') + (f"\\fscy{100 * esc:.1f}" if esc != 1.0 else '') + (f"\\fad(0,{SUAVE_SAI})" if fina else '')
        if gira: tag += f"\\org({x + larg * esc / 2:.0f},{y - 0.35 * p['fs'] * FONTES[p['f']][1]:.0f})\\frz{gira:.1f}"
        if p.get('traco'): tag += f"\\bord{p['traco'] * p['fs']:.1f}\\3c{p['cor']}" + (f"\\3a&H{int(255 * (1 - min(1.0, op))):02X}&" if op < 1 else '')
        firme = fina or (op >= 1 and blur <= 0.3); sobe = 6 if firme else 0      # opaca: cada faixa começa uma faixa acima, senão a emenda em linha ímpar vira listrinha na prévia (a cor do vídeo tem metade das linhas)
        for f0, f1, cor in self._faixas(p, 6 if firme else 14):
            rec = f"\\clip(0,{round(y + f0 * esc) - sobe},{self.tela['W']},{round(y + f1 * esc)})" if f0 is not None else ''
            est = f"{fn}\\fs{p['fs']}\\fscx{100 * p.get('ex', 1.0) * esc:.1f}\\c{cor}\\bord0\\shad0" + ('' if 'sps' in p else f"\\fsp{p.get('sp', 0.0):.1f}")
            self.dlg(layer, a, b, 'K', f"{{\\an7\\pos({x:.1f},{y - base:.1f}){rec}{est}{tag}}}{self._letras(p) if 'sps' in p else p['txt']}")
    def _brota(self, p, t0, t1, q=20, layer=3):
        """Entrada medida na referência do degradê (60 qps): a palavra surge do desfoque subindo uns 20% da altura dela e freia no lugar."""
        t = self._grade(t0); alto = capf(p['f']) * p['fs']; q = max(6, min(q, int((t1 - t) * QPS * 0.6)))
        for k in range(1, q):
            r = 1 - k / q; self._quadro(p, t + (k - 1) / QPS, t + k / QPS, layer, dy=0.2 * alto * r ** 2.05, op=1 - r ** 3.2, blur=0.075 * alto * r ** 2.4)
        self._quadro(p, t + (q - 1) / QPS, t1, layer, fina=True)

    # ---- animações escolhidas no app: medidas quadro a quadro num vídeo com as do CapCut (distâncias em alturas de maiúscula) ----
    PISCA = (.37, .67, .87, .97, .74, .98, .27, .18, .95, .79, .04, .48, 1, .47, .05, .79, .92, .15, .26, .58, .67, .79, .92, .99)
    POSES = ((-2.2, 1.0, -.01), (2.6, .97, .02), (-1.2, 1.03, .015), (3.0, .98, -.02), (-3.0, 1.02, .0), (1.4, .97, -.015), (-.6, 1.03, .02))      # torção: giro, tamanho, altura
    def _pedacos(self, p, letra=True):
        """A peça partida em letras (ou em palavras; letra de mão emendada sempre em palavras), cada uma no lugar exato dela."""
        t = p['txt']; cort = [(j, j + 1) for j, c in enumerate(t) if c != ' '] if letra and p['f'] not in ('MonteCarlo', 'Great Vibes', 'Sacramento') else [m.span() for m in re.finditer(r'\S+', t)]
        xs = canetas(p) if p['f'] not in ('MonteCarlo', 'Great Vibes', 'Sacramento') else [largura(t[:a] + '|', p['f'], p['fs'], p.get('sp', 0.0)) - largura('|', p['f'], p['fs']) for a in range(len(t))]      # o traço segura o espaço do fim
        return [{**p, 'txt': t[a:b], 'x': p['x'] + float(xs[a]), **({'sps': p['sps'][a:b]} if 'sps' in p else {}), 'curto': bool(p.get('curto') or a)} for a, b in cort]
    def _animada(self, p, nome, t0, t1, layer=3):
        t = self._grade(t0); alto = capf(p['f']) * p['fs']; cabe_ = int((t1 - t) * QPS * 0.6); qd = lambda k: (t + (k - 1) / QPS, t + k / QPS)
        if nome == 'torcao':                              # cada letra numa pose, trocando a cada 4 quadros enquanto estiver na tela
            ls = self._pedacos(p); n = max(1, int((t1 - t) * QPS / 4 + 0.99))
            for j, l in enumerate(ls):
                for k in range(n):
                    g, e, h = self.POSES[(j * 3 + (k % 4) * 2) % 7]; a, b = t + 4 * k / QPS, min(t1, t + 4 * (k + 1) / QPS)
                    if b > a: self._quadro(l, a, b, layer, dy=h * alto, esc=e, gira=g)
            return
        if nome == 'manifestar':                          # letra por letra, crescendo de baixo pro lugar
            ls = self._pedacos(p); q = max(8, min(24, cabe_)); passo = min(0.65, 10 / max(1, len(ls)))
            for j, l in enumerate(ls):
                ini = int(j * passo); fr = j * passo - ini
                for k in range(1, q):
                    r = 1 - max(0.0, k - fr) / q; a, b = qd(ini + k); self._quadro(l, a, min(b, t1), layer, dy=0.95 * alto * r ** 5, op=min(1.0, (1 - r) * q / 5), blur=0.06 * alto * r ** 6, esc=1 - 0.5 * r ** 5)
                if t + (ini + q - 1) / QPS < t1: self._quadro(l, t + (ini + q - 1) / QPS, t1, layer, fina=True)
            return
        q = max(7, min({'desfoque': 18, 'desce': 24, 'flash': 25, 'desfoque2': 19, 'desliza': 27, 'revela': 20}[nome], cabe_))
        for k in range(1, q):
            u = k / q; r = 1 - u; dx = dy = blur = 0.0; op = 1.0
            if nome == 'desfoque': dy, op, blur = 1.65 * alto * r ** 2, 1 - r ** 3.5, 0.06 * alto * r ** 1.5
            elif nome == 'desce': dy, op = -(0.5 if p.get('sob') else 1.3) * alto * r ** 2, min(1.0, 0.5 + u) * min(1.0, k / 2)
            elif nome == 'flash': op = self.PISCA[min(23, int((k - 1) * 24 / (q - 1)))]; blur = 0.035 * alto * max(0.0, 1 - u / 0.8)
            elif nome == 'desfoque2': op, blur = u ** 1.5, 0.11 * alto * r ** 2
            elif nome == 'desliza': dx, op = -min(4.0 * alto, 520) * (0.12 if p.get('curto') else 1) * r ** 1.7, min(1.0, 1.3 * u)
            else: dy, op, blur = alto * float(np.interp(u, (0, .2, .38, .5, .62, .78, .9, 1), (.02, .06, .1, .05, -.04, -.1, -.06, 0))), min(1.0, 1.1 * u), 0.07 * alto * r ** 1.8      # revela
            self._quadro(p, *qd(k), layer, dx=dx, dy=dy, op=op, blur=blur)
        self._quadro(p, t + (q - 1) / QPS, t1, layer, fina=True)
    def _anima_peca(self, p, t, t1, forca=0.8, layer=3):
        """Som, sombra e entrada escolhida de uma peça. A sombra espera a palavra chegar perto do lugar."""
        p = {**p, 'modo': self.anima}; self._tics(p, t, t1); fn = TAG.get(p['f'], '\\fn' + p['f'] + '\\b0'); s0 = t + {'desliza': 0.35, 'desce': 0.2, 'desfoque': 0.15}.get(self.anima, 0.1)
        if p['f'] in ('MonteCarlo', 'Great Vibes'): self._nuvem({'sp': 0.0, **p}, s0, t1, 1.3, entra=420)
        else: self.sombra_solta(s0, t1, self._letras(p) if 'sps' in p else p['txt'], fn + f"\\fscx{100 * p.get('ex', 1.0):.1f}", p['fs'], 0 if 'sps' in p else p.get('sp', 0), 7, p['x'], p['y'] - FONTES[p['f']][3] * p['fs'], forca, 420, SUAVE_SAI, camadas=1 if forca < 0.5 else None)
        self._animada(p, self.anima, t, t1, layer)
    def _anima_linha(self, p, ts, t1, layer=3):
        """Linha dos estilos antigos: cada palavra entra na hora dela (ou a linha inteira, quando vem um tempo só)."""
        ps = self._pedacos(p, letra=False) if len(ts) > 1 else [p]
        for k, w in enumerate(ps): self._anima_peca(w, ts[min(k, len(ts) - 1)], t1, layer=layer)
    def _pena(self, x, t0, t1, dura, layer=4):
        """Letra de mão sendo escrita: a janela corre da esquerda pra direita com a borda esfumada (sem corte reto no meio da letra)."""
        topo = x['y'] - FONTES[x['f']][3] * x['fs']; bb = tinta(x['txt'], x['f'], x['fs'], x['sp']); H = self.tela['H']; t = self._grade(t0); q = max(6, round(dura * QPS))
        larg = 0.55 * FONTES[x['f']][1] * x['fs']; m = 7; e0, e1 = x['x'] + bb[0] - 20, x['x'] + bb[2] + 24; b = f"\\bord{x['traco'] * x['fs']:.1f}\\3c{x['cor']}" if x.get('traco') else '\\bord0'
        tag = f"\\an7\\pos({x['x']:.1f},{topo:.1f}){TAG.get(x['f'], chr(92) + 'fn' + x['f'] + chr(92) + 'b0')}\\fs{x['fs']}\\fsp{x['sp']:.1f}\\c{x['cor']}{b}\\shad0"
        for k in range(1, q):
            u = k / q; u = u * u * (3 - 2 * u) * 0.35 + u * 0.65; ponta = e0 + (e1 - e0 + larg) * u; cort = [round(ponta - larg * j / m) for j in range(m + 1)]       # cort[0] = ponta transparente
            faixas = [(cort[j + 1], cort[j], (j + 0.5) / m) for j in range(m)] + [(round(e0) - 60, cort[m], 1.0)]
            for a, c, op in faixas:
                if c > e0: self.dlg(layer, t + (k - 1) / QPS, t + k / QPS, 'K', f"{{{tag}\\clip({max(0, a)},0,{max(0, c)},{H})\\alpha&H{int(255 * (1 - op)):02X}&}}{x['txt']}")
        self.dlg(layer, t + (q - 1) / QPS, t1, 'K', f"{{{tag}\\fad(0,{SUAVE_SAI})}}{x['txt']}")

    def _varre(self, x, t0, t1, layer=3, extra='', passo=32):
        """Letra por letra, com a transparência correndo da esquerda pra direita. O alfa final alterna 00/01 pra o libass não juntar os pedaços (daria um tranco)."""
        corpo = ''.join(f"{{\\1a&HFF&\\t({j * passo},{j * passo + 230},\\1a&H{j % 2:02X}&)}}{c}" for j, c in enumerate(self._soltas(x)))
        self._peca(x, t0, t1, extra, corpo, layer)

    def composto(self, d, t0, t1):
        a, g, b = partes_destaque(d); i0, i1 = d['palavra_inicio'], d['palavra_fim']; est = d['estilo']; W = 860
        if not serve(est, d): est = next((e for e in VARIADOS if serve(e, d)), 'cascata')
        prox = min((self.inicio_palavra(k) for k in self.outros if k > i1), default=self.fim) - 0.1; ult = max((t['s'] for t in self.tokens if i0 <= t['i'] <= i1), default=t0)
        t1 = max(t1, t0 + 0.9, min(ult + 1.35, prox, self.fim))      # fala rápida: a última palavra fica pelo menos ~0,9 s parada na tela, já com a legenda seguinte rodando embaixo
        tp = self.tempos_palavras(' '.join(x for x in (a, g, b) if x), i0, i1, t0, t1); na, ng = len(a.split()), len(g.split())
        ta, tg, tb = tp[:na], tp[na], tp[na + ng:]
        self._pinta(self._monta(est, a, g, b, ta, tg, tb, t0, W), t0, t1, base=self.tela['fundo'], foco=(tg, a) if est == 'foco' and a else None)

    @staticmethod
    def _caixa(p):
        """Caixa da tinta da peça, contada de (x, y) dela."""
        if 'sps' not in p or p['f'] == 'Great Vibes': return tinta(p['txt'], p['f'], p['fs'], p.get('sp', 0.0))
        bb = tinta(p['txt'], p['f'], p['fs']); q = FONTES[p['f']][1] * p['fs'] * p.get('ex', 1.0) / 200
        return float(np.nanmin(_glifo(p['txt'][0], p['f'])[1]) * q), bb[1], float(canetas(p)[-1] + np.nanmax(_glifo(p['txt'][-1], p['f'])[2]) * q), bb[3]
    @staticmethod
    def _pousa(k, p):
        """Quanto a frase escrita à mão sobe pra pousar na palavra pesada: a linha de base encosta no desenho de baixo; as pernas do f, g, ç e p entram por cima dele."""
        A = desenho([{**p, 'y': 0.0}], -200, -700, 1500, 1500, so_acima=True); B = desenho([{**despida(k), 'y': 0.0}], -200, -700, 1500, 1500); n = A.shape[0]
        f = np.where(A.any(0), n - A[::-1].argmax(0), -9999.0); t = np.where(B.any(0), B.argmax(0), 9999.0); return float((f - t).max() * 2 - 0.08 * k['fs'])

    def _monta(self, est, a, g, b, ta, tg, tb, t0, W=860):
        """Linhas da composição, com a base da primeira em y=0. Quem chama centraliza e pinta."""
        P = []
        def linha(txt, f, fs, aperto, cor, x, y, t, modo, layer=3): P.append({'txt': txt, 'f': f, 'fs': fs, 'sp': aperto * fs, 'cor': cor, 'x': x, 'y': y, 't': t, 'modo': modo, 'layer': layer}); return P[-1]
        cx_ = self._caixa
        SANS, SERIFA, ITAL, MAO, PESO, PENA = 'Inter Bold', 'DM Serif Display', 'DM Serif Display Italic', 'MonteCarlo', 'Poppins Black', 'Great Vibes'
        def igual(p, alvo): p['sps'] = aperta(p['txt'], p['f'], 0.04, 0.26); p['fs'] = min(p['fs'], int(p['fs'] * alvo / self._caixa(p)[2])); return p      # vãos medidos pelo desenho das letras
        def corpo_em(p, cima, base, folga=6, dxs=None):
            """Encosta o CORPO de p (altura do x) na linha de base de cima; hastes, curvas e acentos sobem por cima da outra palavra, como nas referências. dxs: quanto pode andar pro lado
            procurando um vão pras hastes (sem isso, letra de mão, que é fina e cruza à vontade)."""
            p['y'] = base + folga - tinta('H' if p['txt'] == p['txt'].upper() else 'x', p['f'], p['fs'])[1]
            if dxs is not None: dx, p['y'] = cruza(cima, p, p['y'], dxs); p['x'] += dx
            return p
        if est == 'cascata':                              # sans pesada, serifa alta na cor e manuscrita, em escada
            y = 0; ult = None
            if a:
                fs = cabe(a, SANS, 150, 560, -0.05); ult = igual(linha(a, SANS, fs, -0.05, self.BR, 0, 0, ta[0], 'palavras'), 560); ult['tempos'] = ta
            fs = cabe(g, SERIFA, 330, 760, -0.025); x = min(130, largura(a, SANS, ult['fs']) * 0.3) if ult else 0
            k = linha(g, SERIFA, fs, -0.025, self.DEST, x, 0, tg, 'sobe', 4)
            if ult: corpo_em(k, [ult], 0, dxs=range(-60, 181, 12))
            if b:
                fs = cabe(b, MAO, 520, 620); w = cx_(k)[2]
                linha(b, MAO, fs, 0, self.BR, k['x'] + max(60, w - largura(b, MAO, fs) * 0.72), 0, tb[0], 'escreve', 5); corpo_em(P[-1], [k], k['y']); P[-1]['x'] += desvia(k, P[-1], range(-168, 121, 6))
        elif est == 'empilhado':                          # bloco de sans preta encaixado letra a letra, última palavrinha grande ao lado e a principal em itálica na cor
            pal = a.split(); q = list(ta); curto = len(a) <= 12; lado = pal.pop() if len(pal) >= 3 and len(pal[-1]) <= 3 and not curto else ''; tl = ta[-1]
            def bloco(txt, f, fs, cor, t, modo, layer, ex=1.0, vao=0.03, esp=0.29): return {'txt': txt, 'f': f, 'fs': fs, 'sps': aperta(txt, f, vao, esp), 'ex': ex, 'cor': cor, 'x': 0.0, 'y': 0.0, 't': t, 'modo': modo, 'layer': layer}
            def ate(p, alvo): p['fs'] = min(p['fs'], int(p['fs'] * alvo / self._caixa(p)[2])); return p
            opc = [pal] if len(pal) == 1 or curto else None
            lin = [' '.join(pal)] if opc else None
            if not lin:                                   # duas linhas: a quebra e o recuo que deixam o bloco mais fechado
                melhor = None
                for m in range(1, len(pal)):
                    p, u = bloco(' '.join(pal[:m]), PESO, 190, self.BR, 0, '', 3), bloco(' '.join(pal[m:]), PESO, 190, self.BR, 0, '', 3); alvo = 540 if lado else 760
                    p['fs'] = u['fs'] = min(ate(dict(p), alvo)['fs'], ate(dict(u), alvo)['fs']); sobra = self._caixa(p)[2] - self._caixa(u)[2]
                    for dx in sorted({0.0, sobra, *(sobra * z / 8 for z in range(9))}, key=abs) if sobra > 0 else (0.0, sobra):
                        a_, b_ = ({**p, 'x': -dx}, {**u, 'x': 0.0}) if dx < 0 else (p, {**u, 'x': dx}); y = desce_ate([a_], b_, 0.022 * p['fs'])
                        nota = y / p['fs'] + abs(sobra) / 900 + (0 if dx in (0.0, sobra) else 0.03) + (0.01 if dx else 0) + (0.3 if min(m, len(pal) - m) == 1 and min(len(a_['txt']), len(b_['txt'])) <= 2 else 0)      # sem "a" sozinho numa linha
                        if melhor is None or nota < melhor[0]: melhor = (nota, a_, {**b_, 'y': y})
                lin = melhor[1:]
            else: lin = [ate(bloco(lin[0], PESO, 210, self.BR, 0, '', 3), 560 if lado else 700)]
            for n_, l in enumerate(lin):                  # cada palavra é uma peça: entra sozinha, na hora em que é falada, por trás da linha de cima
                xs = canetas(l); c0 = 0
                for w in l['txt'].split(): k_ = l['txt'].index(w, c0); c0 = k_ + len(w); P.append({**l, 'txt': w, 'sps': l['sps'][k_:k_ + len(w)], 'x': l['x'] + xs[k_], 't': q.pop(0), 'modo': 'chega', 'layer': 3 - n_})
            bl = list(P)
            if lado:                                      # mesma altura do bloco, do alto da primeira linha até a base da última
                topo = min(p['y'] + self._caixa(p)[1] for p in bl); base = lin[-1]['y']; p = bloco(lado, PESO, 100, self.BR, tl, 'chega', 3); p['fs'] = int(min(100 * (base - topo) / -self._caixa(p)[1], 420)); p['y'] = base
                A = desenho(bl, -200, -700, 1500, 1500); B = desenho([{**p, 'x': 0.0}], -200, -700, 1500, 1500); L_ = np.where(A.any(1), 750 - A[:, ::-1].argmax(1), -9999); R_ = np.where(B.any(1), B.argmax(1), 9999)
                p['x'] = float((np.lib.stride_tricks.sliding_window_view(np.pad(L_, 8, constant_values=-9999), 17).max(1) - R_).max() * 2 + 0.05 * p['fs']); P.append(p); bl.append(p)
            e0 = min(p['x'] for p in bl); e1 = max(p['x'] + self._caixa(p)[2] for p in bl)
            k = ate(bloco(g, ITAL, 420, self.DEST, tg, 'chega', 5, ex=0.9, vao=0.02, esp=0.2), max(640, min(900, (e1 - e0) * 1.16))); c = self._caixa(k); k['x'] = (e0 + e1 - c[0] - c[2]) / 2; corpo_em(k, bl, lin[-1]['y'], VAO_LINHA - 5, dxs=range(-96, 97, 12)); P.append(k)
            if b:
                p = ate(bloco(b, PESO, 130, self.BR, tb[0], 'chega', 6), 560); c = self._caixa(k); d0, d1 = k['x'] + c[0], k['x'] + c[2]
                P += aninha(k, lambda z: [{**p, 'fs': round(p['fs'] * z, 1)}], d0, d1, lambda x0, x1: 0.9 * min(1.0, abs(d1 - x1) / 120), menor=0.7)      # de preferência na ponta direita
        elif est == 'manuscrito':                         # frase escrita à mão pousada em cima da palavra pesada na cor
            k = {'txt': g, 'f': SANS, 'fs': 340, 'sps': aperta(g, SANS, 0.045, 0.25), 'cor': self.DEST, 'x': 0.0, 'y': 0.0, 't': tg if not a else max(t0 + 0.25, tg - 0.08), 'modo': 'onda', 'layer': 3}
            k['fs'] = min(340, int(340 * W / self._caixa(k)[2])); P.append(k); w = self._caixa(k)[2]; corpo = FONTES[SANS][1] * k['fs']
            def mao(txt, alvo, t, dura): fm = cabe(txt, PENA, int(1.15 * corpo / FONTES[PENA][1]), alvo); return {'txt': txt, 'f': PENA, 'fs': fm, 'sp': 0.0, 'sps': [0.0] * len(txt), 'cor': self.BR, 'x': 0.0, 'y': 0.0, 't': t, 'modo': 'pena', 'layer': 5, 'dura': dura}
            if a:
                p = mao(a, max(430, w * 0.92), t0, min(1.1, max(0.5, ta[-1] + 0.22 - t0))); c = tinta(a, PENA, p['fs']); p['x'] = -c[0] + (w - (c[2] - c[0])) * 0.16
                p['y'] = -self._pousa(k, p); P.append(p)
            if b:
                p = mao(b, max(430, w * 0.8), tb[0], min(0.9, max(0.45, 0.06 * len(b)))); c = tinta(b, PENA, p['fs']); p['x'] = w - c[2] + 10; corpo_em(p, [k], 0); p['x'] += desvia(k, p, range(-168, 61, 6)); P.append(p)
        elif est == 'degrade':                            # palavra pesada inclinada em degradê e a frase fina em serifa branca, por cima do canto de baixo (e do de cima, quando vem antes)
            PI, FI = 'Inter Oblique ExtraBold', 'Instrument Serif Italic'
            def pesada(t): p = {'txt': t, 'f': PI, 'fs': 400, 'sps': aperta(t, PI, 0.014, 0.2), 'cor': self.DEST, 'grad': True, 'x': 0.0, 'y': 0.0, 't': tg, 'modo': 'brota', 'layer': 3}; p['fs'] = min(400, int(400 * W / self._caixa(p)[2])); return p
            K = [pesada(g)]; ws = g.split()
            if K[0]['fs'] < 240 and len(ws) > 1:          # principal comprida: duas linhas pesadas, a de baixo recuada, em vez de uma linha miúda
                K = max(([pesada(' '.join(ws[:m])), pesada(' '.join(ws[m:]))] for m in range(1, len(ws))), key=lambda x: (min(x[0]['fs'], x[1]['fs']), -abs(x[0]['fs'] - x[1]['fs']))); K[0]['fs'] = K[1]['fs'] = min(330, K[0]['fs'], K[1]['fs'])
                sobra = self._caixa(K[0])[2] - self._caixa(K[1])[2]; K[1].update(x=min(90.0, sobra) if sobra > 0 else 0.0, y=0.98 * capf(PI) * K[1]['fs'], t=tg + 0.14, layer=4)
            P += K; k = K[0]; cs = [self._caixa(p) for p in K]; c = (min(p['x'] + z[0] for p, z in zip(K, cs)), 0, max(p['x'] + z[2] for p, z in zip(K, cs))); alto = capf(PI) * k['fs']; xis = tinta('x', PI, k['fs'])[1]; pe = K[-1]['y']
            def fina(txt, ts, y_de, direita):             # uma ou duas linhas, cada palavra com a entrada dela
                fs = max(150, min(240, 0.44 * alto / capf(FI))); largo = max(600, 0.96 * (c[2] - c[0])); medida = lambda l: self._caixa({'txt': l, 'f': FI, 'fs': fs, 'sps': aperta(l, FI, 0.045, 0.24)})
                ls = [txt]
                while medida(txt)[2] > largo and fs > 150: fs -= 4
                if medida(txt)[2] > 880:                  # duas linhas; só diminui mais se nem assim couber
                    while fs > 104 and not self._equilibra(txt, FI, fs, 860, 2): fs -= 4
                    ls = self._equilibra(txt, FI, fs, 860, 2) or self._quebra(txt, FI, fs, 860)
                q = list(ts); y = y_de(-tinta('x', FI, fs)[1], fs, len(ls))
                for n_, l in enumerate(ls):
                    m = medida(l); x = (c[2] - 0.02 * (c[2] - c[0]) - m[2]) if direita else c[0] + 0.05 * (c[2] - c[0]); sps = aperta(l, FI, 0.045, 0.24); xs = canetas({'txt': l, 'f': FI, 'fs': fs, 'sps': sps}); c0 = 0
                    if direita and m[2] > c[2] - c[0]: x = (c[0] + c[2] - m[2]) / 2      # mais larga que a palavra: centraliza
                    for w in l.split(): k_ = l.index(w, c0); c0 = k_ + len(w); P.append({'txt': w, 'f': FI, 'fs': fs, 'sps': sps[k_:k_ + len(w)], 'cor': self.BR, 'x': x + xs[k_], 'y': y + n_ * fs * 0.62, 't': q.pop(0) if q else ts[-1], 'modo': 'brota', 'layer': 5})
            if a: fina(a, ta, lambda xf, fs, n: xis - 0.05 * alto - (n - 1) * fs * 0.62, False)       # pousa em cima do corpo da palavra
            if b: fina(b, tb, lambda xf, fs, n: pe + xf - 0.235 * alto, True)       # cobre sempre a mesma fatia de baixo da palavra
        else:                                             # foco: a frase varre letra a letra, a principal sobe na cor e a primeira perde o foco
            if a: fs = cabe(a, SANS, 190, W, -0.05); p = igual(linha(a, SANS, fs, -0.05, self.BR, 0, 0, ta[0], 'varre'), W)
            fk = cabe(g, ITAL if a else SANS, 330, W, -0.02 if a else -0.05); k = linha(g, ITAL if a else SANS, fk, -0.02 if a else -0.05, self.DEST, 0, 0, tg, 'sobe' if a else 'varre', 4)
            if a: w = max(cx_(p)[2], cx_(k)[2]); p['x'] = (w - cx_(p)[2]) / 2; k['x'] = (w - cx_(k)[2]) / 2; corpo_em(k, [p], 0, dxs=range(-72, 73, 12))
        return P

    def _contato(self, P, t0, t1):
        """Destaque e legenda da mesma cor (o padrão é tudo branco): onde uma linha cruza a outra as letras viravam um borrão só. Uma sombra curta da linha de cima cai em cima da de baixo e separa as duas."""
        if self.BR != self.DEST or any(p.get('grad') for p in P): return
        for p in P:
            baixo = [o for o in P if o is not p and (o['layer'], P.index(o)) < (p['layer'], P.index(p))]
            if not baixo: continue
            ox, oy = min(o['x'] for o in P) - 100, min(o['y'] for o in P) - 400
            if not (desenho([p], ox, oy, 1300, 1100) & desenho(baixo, ox, oy, 1300, 1100)).any(): continue            # não se cruzam: nada muda
            a = max([p['t'], *(p.get('tempos') or [])]) + (0.75 if self.anima else 0.5)      # só depois de assentada, senão a sombra chega antes da letra
            if a > t1 - 0.4: continue
            fn = TAG.get(p['f'], '\\fn' + p['f'] + '\\b0'); esp = '' if 'sps' in p else f"\\fsp{p.get('sp', 0.0):.1f}"
            self.dlg(p['layer'], max(t0, a), t1, 'K', f"{{\\an7\\pos({p['x']:.1f},{p['y'] - FONTES[p['f']][3] * p['fs']:.1f})\\fad(220,{SUAVE_SAI}){fn}\\fs{p['fs']}\\fscx{100 * p.get('ex', 1.0):.1f}{esp}\\1c&H000000&\\1a&H38&\\bord1.5\\3c&H000000&\\3a&H38&\\shad0\\blur4.5}}{self._letras(p) if 'sps' in p else p['txt']}")

    def _cedilhas(self, P, t0, t1):
        """A cedilha tapada por outra linha volta por cima dela, entrelaçada: sem ela à vista, "inchaço" vira "inchaco"."""
        for p in P:
            por_cima = [o for o in P if o is not p and o['f'] != 'Instrument Serif Italic' and (o['layer'], P.index(o)) > (p['layer'], P.index(p)) and o['y'] > p['y']]
            if not por_cima or not set('çÇ') & set(p['txt']): continue
            xs = canetas(p); q = FONTES[p['f']][1] * p['fs'] * p.get('ex', 1.0); ini = max(max([p['t'], *(p.get('tempos') or [])]) + (0.95 if self.anima else 0.6), t0 + 0.6, min(o['t'] for o in por_cima)); y = p['y'] + 0.03 * p['fs']
            corpo = (self._estilo({**p, 'cor': degrade(p['cor'], 1.1)} if p.get('grad') else p), self._letras(p)) if 'sps' in p else (f"{TAG.get(p['f'], chr(92) + 'fn' + p['f'] + chr(92) + 'b0')}\\fs{p['fs']}\\fsp{p['sp']:.1f}\\c{p['cor']}\\bord0\\shad0", p['txt'])
            ox, oy = p['x'] - 100, p['y'] - 100; T = desenho(por_cima, ox, oy, 1300, 500)
            for j, c in enumerate(p['txt']):
                if c not in 'çÇ' or ini >= t1: continue
                l = {**p, 'txt': c, 'sps': [0.0], 'x': p['x'] + xs[j]}; M = desenho([l], ox, oy, 1300, 500); M[:int((y - oy) / 2)] = False
                if not (M & T).any(): continue            # ninguém passa em cima dela
                x, txt = (l['x'], c) if p['modo'] == 'onda' else (p['x'], corpo[1]); a = l['x']      # na onda cada letra foi posta sozinha; nas outras, a linha inteira
                self.dlg(7, ini, t1, 'K', f"{{\\an7\\pos({x:.1f},{p['y'] - FONTES[p['f']][3] * p['fs']:.1f})\\clip({a:.0f},{y:.0f},{a + _glifo(c, p['f'])[0] / 200 * q:.0f},{y + 0.4 * p['fs']:.0f})\\fad(0,{SUAVE_SAI}){corpo[0]}}}{txt}")

    def _pinta(self, P, t0, t1, base=None, topo=None, foco=None):
        """Centraliza a composição, assenta (pela base ou pelo topo) e desenha cada linha com a entrada dela."""
        cxs = [self._caixa(p) for p in P]; e0 = min(p['x'] + c[0] for p, c in zip(P, cxs)); e1 = max(p['x'] + c[2] for p, c in zip(P, cxs)); f = max(p['y'] + c[3] for p, c in zip(P, cxs))
        z = min(1.0, 900 / max(1.0, e1 - e0)); c0 = min(p['y'] + c[1] for p, c in zip(P, cxs)); base = base if base is not None else topo + (f - c0) * z             # nunca encosta na borda: a composição inteira encolhe junto
        for p in P: p.update(fs=round(p['fs'] * z, 1), sp=p.get('sp', 0.0) * z, x=self.cx + (p['x'] - (e0 + e1) / 2) * z, y=base + (p['y'] - f) * z)
        if not foco and self.anima != 'torcao': self._cedilhas(P, t0, t1)
        self._contato(P, t0, t1)                          # antes das letras: na mesma camada, quem é escrito primeiro fica embaixo
        for p in P:
            if self.anima:
                p['curto'] = any(o is not p and abs(o['y'] - p['y']) < 2 and o['x'] < p['x'] for o in P); p['sob'] = any(o['y'] < p['y'] - 2 for o in P)      # linha de cima: desce de perto, sem passar por cima dela; tem palavra antes na linha: desliza pouco, pra não atravessar a vizinha
                forca = 0.8 if p['modo'] != 'brota' else 0.45 if p.get('grad') else 0.3; solta = {**p, 'traco': 0.0065} if p['modo'] == 'escreve' else p
                if p.get('tempos'):
                    for w, tw in zip(self._pedacos(solta, letra=False), p['tempos']): self._anima_peca(w, max(t0, tw), t1, forca, p['layer'])
                else: self._anima_peca(solta, max(t0, p['t']), t1, forca, p['layer'])
                continue
            m = p['modo']; t = max(t0, p['t'] - (0.1 if m == 'chega' else 0)); self._tics(p, t, t1); devagar = m in ('escreve', 'varre', 'pena', 'onda', 'chega', 'brota')
            if 'sps' in p and p['f'] != 'Great Vibes': self.sombra_solta(t + 0.1, t1, self._letras(p), TAG.get(p['f'], '\\fn' + p['f'] + '\\b0') + f"\\fscx{100 * p.get('ex', 1.0):.1f}", p['fs'], 0, 7, p['x'], p['y'] - FONTES[p['f']][3] * p['fs'], 0.8 if m != 'brota' else 0.45 if p.get('grad') else 0.3, 420, SUAVE_SAI, camadas=1 if m == 'brota' else None)
            else: self._nuvem(p, t + (0.12 if devagar else 0), t1, 1.3 if p['f'] in ('MonteCarlo', 'Great Vibes') else 1.0, entra=320 if m == 'pena' else 520 if devagar else 200)      # a sombra não pode chegar antes das letras
            if m == 'chega': self._chega(p, t, t1, dy=p.get('dy', -130), layer=p['layer'])
            elif m == 'onda': self._onda(p, t, t1, layer=p['layer'], passo=min(1.0, 11 / max(1, len(p['txt']))))
            elif m == 'pena': self._pena(p, t, t1, p['dura'], layer=p['layer'])
            elif m == 'brota': self._brota(p, t, t1, layer=p['layer'])
            elif m == 'sobe': self._entra(p, t, t1, dy=70, blur=12, layer=p['layer'])
            elif m == 'escreve': self._pena({**p, 'traco': 0.0065}, t, t1, min(0.75, max(0.3, 0.055 * len(p['txt']))), layer=p['layer'])
            elif m == 'varre':
                some = ''
                if foco and p['txt'] == foco[1] and t1 - foco[0] > 1.0: ini = int(max(0, foco[0] - t + 0.55) * 1000); some = f"\\t({ini},{ini + 260},\\blur9)"
                self._varre(p, t, t1, layer=p['layer'], extra=some, passo=max(14, min(32, 420 // max(1, len(p['txt'])))))
            else:                                         # 'palavras': cada uma aparece no lugar, na hora em que é falada
                q0 = [max(0, int((q - t) * 1000)) for q in p['tempos']]
                ls = self._soltas(p); pals = [[]]
                for c, l in zip(p['txt'], ls): pals[-1].append(l) if c != ' ' else pals.append([l])      # o espaço vai na frente da palavra seguinte
                self._peca(p, t, t1, '', ''.join(f"{{\\1a&HFF&\\t({q},{q + SUAVE},\\1a&H{j % 2:02X}&)}}{''.join(w)}" for j, (q, w) in enumerate(zip(q0, pals))), layer=p['layer'])

    def preco(self, d, cobre, t0, t1):
        """Oferta: 'De R$X' branco que leva um risco vermelho animado e, na hora do 'por', o preço novo num selo branco com barra na cor de destaque
        e o número na cor de destaque (pula com zoom). Juntos, na altura dos destaques."""
        ls = [x['texto'].strip().translate(LIMPA) for x in d['linhas'] if x['texto'].strip()]
        if not ls: return
        de, por = (ls[0], ls[1]) if len(ls) > 1 else ('', ls[0])
        i0, i1 = d['palavra_inicio'], d['palavra_fim']
        cue = next((t for t in self.tokens if i0 <= t['i'] <= i1 and t['tok'].lower().strip('.,') == 'por'), None)
        tp = max(t0 + 0.45, (cue['s'] - 0.04) if cue else t0 + 0.6); self.tic(t0); self.tic(tp, True)
        f = 'Poppins Black'; fg = ajusta_fs(por, f, 600, -2, 150); w = largura(por, f, fg, -2)
        cap = FONTES[f][3] * fg; padx, pady, barra = 34, 22, 26
        bw, bh = w + 2 * padx + barra, cap + 2 * pady; cy = self.tela['fundo'] - bh / 2; cx = self.cx
        pop = "\\fscx40\\fscy40\\t(0,140,\\fscx110\\fscy110)\\t(140,230,\\fscx100\\fscy100)\\fad(80,140)"
        caixa = f"m 0 0 l {bw:.0f} 0 l {bw:.0f} {bh:.0f} l 0 {bh:.0f}"
        self.dlg(5, tp, t1, 'K', f"{{\\an5\\pos({cx:.0f},{cy:.0f}){pop}\\c&HFFFFFF&\\bord0\\shad6\\4a&H70&\\p1}}{caixa}{{\\p0}}")
        self.dlg(6, tp, t1, 'K', f"{{\\an5\\pos({cx - bw / 2 + barra / 2:.0f},{cy:.0f}){pop}\\c{self.DEST}\\bord0\\shad0\\p1}}m 0 0 l {barra} 0 l {barra} {bh:.0f} l 0 {bh:.0f}{{\\p0}}")
        self.dlg(7, tp, t1, 'K', f"{{\\an5\\pos({cx + barra / 2:.0f},{cy + cap * 0.04:.0f}){pop}\\fnPoppins\\b1\\fs{fg}\\fsp-2\\c{self.DEST}\\bord3\\3c&H202020&\\shad0}}{por}")
        if de:
            fp = min(96, ajusta_fs(de, 'Poppins SemiBold', 560, -1, 96)); wd = largura(de, 'Poppins SemiBold', fp, -1)
            bp = cy - bh / 2 - 30 - desc_glifo(de, fp, 'Poppins SemiBold'); VERM = cor_ass('#E53935')
            self.linha(t0, t1, de, 'Poppins SemiBold', fp, self.BR, self.cx, bp, 'c', -1, 'slide')
            y = bp - FONTES['Poppins SemiBold'][3] * fp * 0.42; x0 = self.cx - wd / 2 - 10; x1 = self.cx + wd / 2 + 10; ts = max(120, int((tp - t0) * 1000) - 260)
            self.dlg(5, t0, t1, 'K', f"{{\\an7\\pos(0,0)\\c{VERM}\\bord0\\shad0\\clip({x0:.0f},0,{x0:.0f},{self.tela['H']})\\t({ts},{ts + 220},\\clip({x0:.0f},0,{x1:.0f},{self.tela['H']}))\\fad(0,140)\\p1}}"
                                 f"m {x0:.0f} {y - 6:.0f} l {x1:.0f} {y - 11:.0f} l {x1:.0f} {y + 3:.0f} l {x0:.0f} {y + 8:.0f}{{\\p0}}")

    def selo(self, d, t0, t1):
        """Selo de campanha no estilo 'BLACK FRIDAY Sale': as duas primeiras linhas em letra condensada pesada, inclinada, coladas e alinhadas à esquerda
        (a 2ª maior, na cor de destaque); a última em letra cursiva, inclinada, sobreposta embaixo à direita. Fundo escurece e desfoca; entra com zoom rápido."""
        ls = [x['texto'].strip().translate(LIMPA) for x in d['linhas'] if x['texto'].strip()]
        if not ls: return
        self.tic(t0, True); self.desfoque.append((t0, t1)); self.selos.append((t0, t1))      # fundo escuro e desfocado vem do render (desfocar), por baixo do logo e do texto
        topo_txt, meio, script = (ls[0], ls[1], ls[2] if len(ls) > 2 else '') if len(ls) > 1 else ('', ls[0], '')
        fM = ajusta_fs(meio, 'Anton', 720, 2, 330); wM = largura(meio, 'Anton', fM, 2)
        fT = ajusta_fs(topo_txt, 'Anton', wM * 0.86, 2, fM * 0.8) if topo_txt else 0
        esq = self.cx - wM / 2 - 20; cy = self.tela['selo']                                   # centro do bloco (meio da tela, acima das legendas)
        capT, capM = (FONTES['Anton'][2] and 0.49 * fT), 0.49 * fM          # altura das maiúsculas da Anton ~0,49 fs
        yT = cy - (capT + capM) / 2; yM = yT + capT + fM * 0.05             # topo de cada linha (coladas)
        zoom = "\\fscx25\\fscy25\\t(0,130,\\fscx112\\fscy112)\\t(130,220,\\fscx100\\fscy100)\\fad(60,200)"
        org = f"\\org({self.cx},{cy:.0f})"
        def linha(t, txt, fs, cor, x, ytopo, sp=2):
            self.dlg(3, t, t1, 'K', f"{{\\an7\\pos({x:.0f},{ytopo - FONTES['Anton'][2] * fs:.0f}){org}{zoom}\\fnAnton\\b0\\fs{fs:.0f}\\fsp{sp}\\fax-0.16\\c{cor}\\bord3\\3c&H101010&\\shad7\\4a&H60&}}{txt}")
        if topo_txt: linha(t0, topo_txt, fT, self.BR, esq + 8, yT)
        linha(t0 + 0.05, meio, fM, self.DEST, esq, yM)
        if script:
            fS = ajusta_fs(script, 'Sacramento', wM * 0.8, 0, 190)
            self.dlg(4, t0 + 0.12, t1, 'K', f"{{\\an5\\pos({self.cx + wM * 0.12:.0f},{yM + capM + fS * 0.12:.0f}){zoom}\\fnSacramento\\b0\\fs{fS:.0f}\\frz8\\c{self.BR}\\bord2\\3c&H101010&\\shad6\\4a&H60&}}{script}")

    @staticmethod
    def _quebra(txt, f, fs, W, sp=0):
        """Quebra a frase em linhas que cabem em W px."""
        linhas, atual = [], ''
        for w in txt.split():
            t = (atual + ' ' + w).strip()
            if atual and largura(t, f, fs, sp) > W: linhas.append(atual); atual = w
            else: atual = t
        return linhas + ([atual] if atual else [])

    @classmethod
    def _equilibra(cls, txt, f, fs, W, nmax):
        """Menor número de linhas (até nmax) com larguras parecidas, sem deixar palavra sozinha na última linha."""
        total = largura(txt, f, fs); maior = max(largura(w, f, fs) for w in txt.split())
        for n in range(1, nmax + 1):
            alvo = max(maior, total / n)
            while alvo <= W:                           # alarga aos poucos até caber em n linhas parecidas
                L = cls._quebra(txt, f, fs, alvo)
                if len(L) <= n: return L
                alvo *= 1.04
        return None

    def titulo(self, tit, t1, modelo='premium', cor_caixa=None, t0=0.0):
        """Título do gancho no template escolhido: premium (T1b), caixa (frase num retângulo sólido) ou impacto (frase grande). t0: segundo em que ele entra (t1 conta a partir dele)."""
        self._desloca = t0; self.na_tela.append((round(t0, 3), round(t0 + t1, 3))); self.anima = self.animas[0] if self.animas else None
        try: return self._titulo(tit, t1, modelo, cor_caixa)
        finally: self._desloca = 0.0

    def _titulo(self, tit, t1, modelo, cor_caixa):
        if modelo == 'caixa': return self._titulo_caixa(tit, t1, cor_caixa)
        if modelo == 'impacto': return self._titulo_impacto(tit, t1)
        if modelo in TITULOS_COMPOSTOS and tit.get('tema'): return self._titulo_composto(tit, t1, modelo)
        return self._titulo_premium(tit, t1)

    def _titulo_composto(self, tit, t1, modelo):
        """Gancho com as fontes misturadas: manuscrito (rótulo escrito à mão por cima do tema pesado), degrade (tema em degradê com as frases finas por cima) ou cascata (rótulo em sans, tema em serifa alta); a pergunta fecha embaixo."""
        a, g, b = [(tit.get(k) or '').strip().translate(LIMPA) for k in ('rotulo', 'tema', 'pergunta')]
        a = a.lower() if a.isupper() else a
        P = self._monta(modelo, a, g, b if modelo == 'degrade' else '', [0.0] + [0.12 * k for k in range(1, len(a.split()))], 0.3, [0.65 + 0.09 * k for k in range(len(b.split()))], 0.0)
        if b and modelo != 'degrade':
            f = 'Poppins SemiBold'; fs = 92; k = next(p for p in P if p['txt'] == g); c = self._caixa(k); d0, d1 = k['x'] + c[0], k['x'] + c[2]; largo = max(560, min(900, d1 - d0))
            while fs > 56 and not self._equilibra(b, f, fs, largo, 2): fs -= 4
            linhas = self._equilibra(b, f, fs, largo, 2) or self._quebra(b, f, fs, largo)
            def faz(z):
                out = [{'txt': l, 'f': f, 'fs': round(fs * z, 1), 'sps': aperta(l, f, 0.06, 0.3), 'cor': self.BR, 'x': 0.0, 'y': n * fs * z * 0.6, 't': 0.6 + 0.12 * n, 'modo': 'chega', 'dy': 55, 'layer': 6} for n, l in enumerate(linhas)]
                w = [self._caixa(p)[2] for p in out]; return [{**p, 'x': (max(w) - x) / 2} for p, x in zip(out, w)]
            def pena(x0, x1): return 0.12 * min(1.0, min(abs(x0 - d0), abs(d1 - x1), abs(x0 + x1 - d0 - d1) / 2) / 40)                              # encostada numa ponta ou no centro
            P += aninha(k, faz, d0, d1, pena, menor=0.8)
        self._pinta(P, 0.0, t1, topo=self.tela['premium'] - 90)

    def _titulo_caixa(self, tit, t1, cor_caixa):
        """Frase em caixa alta dentro de um retângulo sólido (cor da caixa); rótulo pequeno embaixo, na cor de destaque."""
        frase = (tit.get('frase') or tit.get('pergunta') or tit.get('tema') or '').upper().translate(LIMPA)
        if not frase: return
        f, W, fs = 'Poppins Bold', self.tela['caixa'][1], 112
        while fs > 50 and not self._equilibra(frase, f, fs, W, 3): fs -= 4
        L = (self._equilibra(frase, f, fs, W, 3) or self._quebra(frase, f, fs, W))[:3]
        lh = round(fs * 1.12); pad_x, pad_y = 34, round(fs * 0.34)
        wmax = max(largura(x, f, fs, 0) for x in L)
        topo = self.tela['caixa'][0]; x0, x1 = self.cx - wmax / 2 - pad_x, self.cx + wmax / 2 + pad_x
        y1 = topo + pad_y * 2 + lh * len(L) - round(fs * 0.12)
        cx = cor_ass(cor_caixa or '#1E2A47', '#1E2A47')
        self.dlg(0, 0, t1, 'Card', f"{{\\an7\\pos(0,0)\\1c{cx}\\1a&H00&\\bord0\\shad3\\4c&H000000&\\4a&H90&\\fad(250,250)\\p1}}m {x0:.0f} {topo} l {x1:.0f} {topo} l {x1:.0f} {y1} l {x0:.0f} {y1}")
        for k, x in enumerate(L):
            base = topo + pad_y + lh * k + round(fs * FONTES[f][3])
            self.tic(0.1 + 0.08 * k, k == 0); self.dlg(2, 0.1 + 0.08 * k, t1, 'Card', f"{{\\an2\\pos({self.cx},{base:.0f})\\fad(300,250)\\fn{f}\\fs{fs}\\c{self.BR}\\bord0\\shad0}}{x}")
        rot = (tit.get('rotulo') or '').upper()
        if rot:
            fr = 46; base = y1 + 22 + round(fr * FONTES['Poppins SemiBold'][3])
            self.dlg(2, 0.3, t1, 'Card', f"{{\\an2\\pos({self.cx},{base:.0f})\\fad(350,250)\\fnPoppins SemiBold\\fs{fr}\\fsp3\\c{self.DEST}{SOMBRA}}}{rot}")

    def _titulo_impacto(self, tit, t1):
        """Frase grande em caixa alta (Poppins Black), palavra-chave na cor de destaque, entrada com pop."""
        frase = (tit.get('frase') or tit.get('pergunta') or tit.get('tema') or '').upper().translate(LIMPA)
        if not frase: return
        chave = (tit.get('tema') or '').upper()
        palavras = frase.split()
        if not chave or chave not in frase: chave = max(palavras, key=len)
        f, W, fs = 'Poppins Black', self.tela['impacto'][1], 150
        while fs > 60 and not self._equilibra(frase, f, fs, W, 3): fs -= 6
        L = (self._equilibra(frase, f, fs, W, 3) or self._quebra(frase, f, fs, W))[:4]
        lh = round(fs * 1.02); topo = self.tela['impacto'][0]
        for k, x in enumerate(L):
            txt = ' '.join(f"{{\\c{self.DEST}}}{w}{{\\c{self.BR}}}" if w.strip('?!,') in chave.split() else w for w in x.split())
            base = topo + lh * k + round(fs * FONTES[f][3])
            if self.anima:
                xs = self.cx - largura(x, f, fs) / 2; ws = x.split()
                for i_, w in enumerate(ws): self._anima_peca({'txt': w, 'f': f, 'fs': fs, 'sp': 0.0, 'curto': i_ > 0, 'cor': self.DEST if w.strip('?!,') in chave.split() else self.BR, 'x': xs + (largura(' '.join(ws[:i_ + 1]), f, fs) - largura(w, f, fs)), 'y': base - fs * (1 - FONTES[f][3]), 'sob': k > 0}, 0.12 * k + 0.05 * i_, t1)
                continue
            t0 = 0.08 * k; self.tic(t0, k == 0)
            self.dlg(2, t0, t1, 'Card', f"{{\\an2\\pos({self.cx},{base:.0f})\\fn{f}\\fs{fs}\\c{self.BR}{SOMBRA}\\fscx70\\fscy70\\t(0,180,\\fscx104\\fscy104)\\t(180,260,\\fscx100\\fscy100)\\fad(120,250)}}{txt}")

    def _titulo_premium(self, tit, t1):
        """Título T1b: três linhas coladas com a mesma largura, entrada em cascata. Sombra só nas letras (regra geral: sem bloco/degradê atrás)."""
        lab, tema, sub = (tit.get('rotulo') or '').upper(), tit.get('tema') or '', tit.get('pergunta') or ''
        if not tema: return
        fl, spl, fsM, fsQ = 56, 9, 250, 80
        wt0 = largura(tema, 'Merriweather Black Italic', fsM, 0)
        if wt0 > 900: fsM = ajusta_fs(tema, 'Merriweather Black Italic', 900, 0, 250); wt0 = largura(tema, 'Merriweather Black Italic', fsM, 0)
        wl0 = largura(lab, 'Poppins Medium', fl, spl) if lab else 0
        W = max(wl0, wt0, largura(sub, 'Poppins SemiBold', fsQ, -1) if sub else 0)
        if W > 940: W = 940
        if lab: spl = spl + (W - wl0) / max(len(lab) - 1, 1)
        spM = (W - wt0) / max(len(tema) - 1, 1)
        if sub:
            while largura(sub, 'Poppins SemiBold', fsQ + 1, -1) <= W: fsQ += 1
            while largura(sub, 'Poppins SemiBold', fsQ, -1) > W and fsQ > 40: fsQ -= 1
        capf_ = lambda f, fs: capf(f) * fs
        def tit_(tt0, f, txt, fs, sp, base, cor):
            top = base - FONTES[f][3] * fs; w = largura(txt, f, fs, sp)
            if self.anima: return self._anima_peca({'txt': txt, 'f': f, 'fs': fs, 'sp': sp, 'cor': cor, 'x': self.cx - w / 2, 'y': base, 'sob': tt0 > 0}, tt0, t1)
            self.tic(tt0 + 0.05, f == 'Merriweather Black Italic')
            self.dlg(2, tt0, t1, 'Card', f"{{\\an7\\move({self.cx - w / 2:.0f},{top + 18:.0f},{self.cx - w / 2:.0f},{top:.0f},0,450)\\fad(350,300)\\fn{f}\\fs{fs}\\fsp{sp:.1f}\\c{cor}{SOMBRA}}}{txt}")
        b1 = self.tela['premium']
        if lab: tit_(0, 'Poppins Medium', lab, fl, spl, b1, self.DEST)
        b2 = b1 + 16 + capf_('Merriweather Black Italic', fsM); tit_(0.15, 'Merriweather Black Italic', tema, fsM, spM, b2, self.DEST)
        if sub: b3 = b2 + capf_('Poppins SemiBold', fsQ) * 0.78 + 26; tit_(0.3, 'Poppins SemiBold', sub, fsQ, -1, b3, self.BR)

    def gravar(self, base):
        for b in self.blocos:
            if not b.get('oculto'):
                self.dlg(2, b['s'], b['e'], 'Sub', f"{{\\bord0\\shad0\\c{self.BR}}}{b['txt'].translate(LIMPA)}")
                self.sombra_solta(b['s'], b['e'], b['txt'].translate(LIMPA), '\\fnPoppins SemiBold\\b0', 88, -0.3, 2, self.cx, self.tela['H'] - self.tela['mv'], forca=0.6, entra=0, sai=0)
        # LayoutRes: sem ele o libass conta o \\blur em pixels do vídeo e a sombra da prévia (480p) fica diferente da do 4K
        head = (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {self.tela['W']}\nPlayResY: {self.tela['H']}\nLayoutResX: {self.tela['W']}\nLayoutResY: {self.tela['H']}\nWrapStyle: 2\nScaledBorderAndShadow: yes\n\n[V4+ Styles]\n"
                "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
                f"Style: Sub,Poppins SemiBold,88,&H00FFFFFF,&H00FFFFFF,&HFF000000,&HA6000000,0,0,0,0,100,100,-0.3,0,1,1,3,2,110,110,{self.tela['mv']},1\n"
                "Style: K,Poppins SemiBold,118,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1\n"
                "Style: Card,Poppins,60,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,8,0,0,0,1\n\n"
                "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
        open(base + '.ass', 'w').write(head + '\n'.join(self.ev) + '\n')
        with open(base + '.srt', 'w') as f:
            for i, b in enumerate(self.blocos, 1):
                f.write(f"{i}\n{ts_srt(b['s'])} --> {ts_srt(b['e'])}\n{b['txt'].translate(LIMPA)}\n\n")
