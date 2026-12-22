"""Textos do vídeo (ASS 1080x1920 + SRT), no padrão aprovado na Fabiola:
legenda minimal branca sem pontos, título T1b (rótulo + tema em serifa itálica + pergunta, mesma largura),
frases de destaque empilhadas (Poppins pop, serifa itálica, lettering na sans pesada) e palavra solta.
Entrada: tokens já no tempo do vídeo montado [{'tok','s','e','i'}] (i = índice da palavra no plano) e o plano da IA."""
import os
from PIL import ImageFont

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
}
_pil = {}
def largura(txt, fonte, fs, sp=0):
    arq, k = FONTES[fonte][0], FONTES[fonte][1]
    f = _pil.setdefault(arq, ImageFont.truetype(os.path.join(FD, arq), 100))
    bb = f.getbbox(txt)
    return (bb[2] - bb[0]) * k * fs / 100 + sp * (len(txt) - 1)

def cor_ass(hexa, padrao='#FFFFFF'):
    h = (hexa or padrao).lstrip('#')
    return f'&H{h[4:6]}{h[2:4]}{h[0:2]}&'.upper()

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

class Roteiro:
    def __init__(self, tokens, fim, cor_leg='#FFFFFF', cor_dest='#FFFFFF', formato='vertical'):
        self.tela = TELAS.get(formato or 'vertical', TELAS['vertical']); self.cx = self.tela['W'] // 2
        self.tokens, self.fim, self.ev = tokens, fim, []
        self.BR, self.DEST = cor_ass(cor_leg), cor_ass(cor_dest, '#FFFFFF')
        self.blocos = self._blocos()
        self.desfoque = []; self.selos = []                             # janelas (t0, t1) em que o vídeo atrás fica escuro e desfocado (selo de oferta)
        self.t_destaques = []                          # quando cada destaque entra (usado pelos efeitos sonoros)

    _desloca = 0.0                                     # o título inteiro entra mais tarde quando o vídeo abre com uma cena sem fala
    def dlg(self, layer, t0, t1, st, txt): self.ev.append(f"Dialogue: {layer},{ts_ass(t0 + self._desloca)},{ts_ass(t1 + self._desloca)},{st},,0,0,0,,{txt}")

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

    def sombra_solta(self, t0, t1, txt, fonte_tag, fs, sp, an, x, y, forca=1.0, entra=180, sai=140):
        """Nuvem da linha inteira, sempre por baixo de todos os textos (camada 0). `txt` pode ser uma função do alfa: a sombra de cada palavra entra junto com ela."""
        a = int(round(255 * (1 - SOLTA['op'] * forca))); b = min(100.0, fs * SOLTA['blur']); dy = fs * SOLTA['dy']
        for _ in range(SOLTA['camadas']):
            self.dlg(0, t0, t1, 'K', f"{{\\an{an}\\pos({x:.0f},{y + dy:.0f})\\fad({entra},{sai}){fonte_tag}\\fs{fs}\\fsp{sp}\\1c&H000000&\\1a&H{a:02X}&\\bord0\\shad0\\blur{b:.1f}}}{txt(a) if callable(txt) else txt}")

    def linha(self, t0, t1, txt, fonte, fs, cor, x, base_y, alinh='l', sp=0, entrada='slide', tempos=None):
        w = largura(txt, fonte, fs, sp); topo = base_y - FONTES[fonte][3] * fs
        fn = {'Poppins Bold': '\\fnPoppins\\b1', 'Inter Bold': '\\fnInter\\b1'}.get(fonte, f'\\fn{fonte}\\b0')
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
        self.t_destaques.append(round(t0, 3))
        k = self.blocos.index(cobre[-1])
        t1 = min(self.blocos[k + 1]['s'], cobre[-1]['e'] + 1.2) if k + 1 < len(self.blocos) else self.fim
        for b in cobre: b['oculto'] = True
        est = d['estilo']
        if est == 'preco': return self.preco(d, cobre, t0, t1)
        if est == 'selo': return self.selo(d, t0, max(t1, t0 + 2.2))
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
            self.linha(x['tc'], t1, x['txt'], x['f'], x['fs'], x['cor'], px, x['base'] + desloc, x['alinh'], x['sp'], 'pop' if est == 'pop' and x['grande'] else 'suave', self.tempos_palavras(x['txt'], i0, i1, x['tc'], t1))

    def preco(self, d, cobre, t0, t1):
        """Oferta: 'De R$X' branco que leva um risco vermelho animado e, na hora do 'por', o preço novo num selo branco com barra na cor de destaque
        e o número na cor de destaque (pula com zoom). Juntos, na altura dos destaques."""
        ls = [x['texto'].strip().translate(LIMPA) for x in d['linhas'] if x['texto'].strip()]
        if not ls: return
        de, por = (ls[0], ls[1]) if len(ls) > 1 else ('', ls[0])
        i0, i1 = d['palavra_inicio'], d['palavra_fim']
        cue = next((t for t in self.tokens if i0 <= t['i'] <= i1 and t['tok'].lower().strip('.,') == 'por'), None)
        tp = max(t0 + 0.45, (cue['s'] - 0.04) if cue else t0 + 0.6)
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
        self.desfoque.append((t0, t1)); self.selos.append((t0, t1))      # fundo escuro e desfocado vem do render (desfocar), por baixo do logo e do texto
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
        self._desloca = t0
        try: return self._titulo(tit, t1, modelo, cor_caixa)
        finally: self._desloca = 0.0

    def _titulo(self, tit, t1, modelo, cor_caixa):
        if modelo == 'caixa': return self._titulo_caixa(tit, t1, cor_caixa)
        if modelo == 'impacto': return self._titulo_impacto(tit, t1)
        return self._titulo_premium(tit, t1)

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
            self.dlg(2, 0.1 + 0.08 * k, t1, 'Card', f"{{\\an2\\pos({self.cx},{base:.0f})\\fad(300,250)\\fn{f}\\fs{fs}\\c{self.BR}\\bord0\\shad0}}{x}")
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
            t0 = 0.08 * k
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
