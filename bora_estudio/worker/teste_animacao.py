"""Estilo Degradê e animações escolhidas no app: só entram quando o editor pede, não mudam o lugar do texto, não saem da tela e o 4K sai igual à prévia."""
import re, os, tempfile, subprocess, warnings, numpy as np
from concurrent.futures import ThreadPoolExecutor
warnings.simplefilter('ignore')
import textos, motor
L = lambda *x: [{'texto': a, 'papel': b} for a, b in x]
D = tempfile.mkdtemp(); FR = L(('cuide do', 'pequena'), ('coração', 'grande'), ('todo dia', 'pequena'))
def quadros(r, nome, ts, W=1080, H=1920):
    r.gravar(f'{D}/{nome}'); sel = '+'.join(f'eq(n\\,{round(t * 29.97)})' for t in ts)
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', f'color=0x606060:s={W // 4 * 2}x{H // 2}:r=30000/1001:d={max(ts) + .2}', '-vf', f"subtitles={D}/{nome}.ass:fontsdir=fonts,select='{sel}'", '-vsync', '0', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(len(ts), H // 2, W // 4 * 2, 3).astype(int)
def destaque(est, ls=FR, anima=None, fmt='vertical', fim=5):
    ws = ' '.join(x['texto'] for x in ls).split(); r = textos.Roteiro([{'tok': w, 's': .5 + .2 * i, 'e': .65 + .2 * i, 'i': i} for i, w in enumerate(ws)], fim, '#FFFFFF', '#0E7CD6', fmt)
    r.animas = [anima] if anima else []; r.destaque({'estilo': est, 'palavra_inicio': 0, 'palavra_fim': len(ws) - 1, 'linhas': ls}); return r
def aceso(f): m = f.max(2) > 150; return m

# --- o Degradê é só opção
mk = lambda i: {'estilo': 'pop', 'palavra_inicio': i, 'palavra_fim': i + 4, 'linhas': FR}
ds = [mk(10 * k) for k in range(8)]
for s in range(12):
    p = textos.aplicar_estilo({'destaques': ds}, 'variado', s); assert 'degrade' not in [d['estilo'] for d in p['destaques']] and p['_titulo_modelo'] != 'degrade'
p = textos.aplicar_estilo({'destaques': ds}, ['degrade'], 1); assert {d['estilo'] for d in p['destaques']} == {'degrade'} and p['_titulo_modelo'] == 'degrade'
assert not textos.Roteiro([], 5).animas
print('ok degradê e animação só quando o editor escolhe')

# --- cor: clara em cima, escura embaixo; no 4K e na prévia a palavra não tem faixa faltando
im = quadros(destaque('degrade', L(('IIIII', 'grande'))), 'cor', [2.0])[0]; ys, xs = np.where((im[..., 2] - im[..., 0]) > 60); col = [im[y, xs[ys == y], 2].max() for y in range(ys.min() + 3, ys.max() - 3)]
assert col[0] > 190 and col[-1] < 135 and max(b - a for a, b in zip(col, col[1:])) <= 6, (col[0], col[-1])      # cai sempre, sem listra
print('ok degradê')

# --- cabe na tela, nos dois formatos, com frase curta, comprida e título
casos = [('sal', L(('a ingesta de', 'pequena'), ('sal', 'grande'))), ('verme', L(('protege contra o', 'pequena'), ('verme do coração', 'grande'), ('do seu cachorro', 'pequena'))), ('otorrino', L(('otorrinolaringol', 'grande'), ('todo santo dia', 'pequena')))]
def cabe(j):
    fmt, (nome, ls) = j; W, H, chao = (1080, 1920, 1470) if fmt == 'vertical' else (2134, 1200, 1170); m = aceso(quadros(destaque('degrade', ls, fmt=fmt), nome + fmt, [3.0], W, H)[0]); y, x = np.where(m.any(1))[0] * 2, np.where(m.any(0))[0] * 2
    assert 60 <= x[0] and x[-1] <= W - 60 and y[-1] <= chao and y[0] > H * .28, (fmt, nome, x[0], x[-1], y[0], y[-1])
def titulo(j):
    k, ti = j; r = textos.Roteiro([], 6, '#FFFFFF', '#0E7CD6'); r.titulo(ti, 4.0, 'degrade'); m = aceso(quadros(r, f'tit{k}', [2.5])[0]); y, x = np.where(m.any(1))[0] * 2, np.where(m.any(0))[0] * 2
    assert 60 <= x[0] and x[-1] <= 1020 and 640 < y[0] and y[-1] < 1470, (ti, x[0], x[-1], y[0], y[-1])
with ThreadPoolExecutor(4) as e:
    list(e.map(cabe, [(f, c) for f in ('vertical', 'horizontal') for c in casos]))
    list(e.map(titulo, enumerate([{'rotulo': 'SAÚDE NA PRAIA', 'tema': 'Inchaço', 'pergunta': 'A culpa é da água de coco?'}, {'rotulo': '', 'tema': 'Rim e coração', 'pergunta': 'Você sabia que um cuida do outro todos os dias?'}, {'rotulo': 'DICA', 'tema': 'Sal', 'pergunta': ''}])))
print('ok cabe na tela')

# --- animações: terminam exatamente onde o texto ficaria sem elas e começam fora do lugar ou apagadas
def anima(j):
    est, a = j; base, q = quadros(destaque(est), f'b{est}{a}', [.62, 3.0]), quadros(destaque(est, anima=a), f'{est}{a}', [.53, 3.0]); A, B = aceso(base[1]), aceso(q[1])
    perto = lambda m, n: np.any([np.roll(m, (dy, dx), (0, 1)) for dy in range(-n, n + 1) for dx in range(-n, n + 1)], 0); n = 6 if a == 'torcao' else 3
    longe = ((A & ~perto(B, n)).sum() + (B & ~perto(A, n)).sum()) / A.sum(); assert longe < .004, (est, a, round(longe, 4))      # nenhum pedaço de letra a mais de 3 px de onde o estilo põe
    r = destaque(est, anima=a); assert 4 <= len(r.tics) <= 5 and all(e.split(',')[1] >= '0:00:00.3' for e in r.ev), (est, a, len(r.tics)); return a
with ThreadPoolExecutor(4) as e: list(e.map(anima, [(x, a) for x in ('degrade', 'cascata', 'serifa') for a in textos.ANIMACOES]))
print('ok animações param no lugar certo')
r = textos.Roteiro([], 6); r.animas = ['flash', 'desce']; r.titulo({'rotulo': 'a', 'tema': 'Sal', 'pergunta': 'b'}, 3.0, 'degrade'); assert r.anima == 'flash'
r2 = textos.Roteiro([{'tok': w, 's': .5 + .2 * i, 'e': .65 + .2 * i, 'i': i} for i, w in enumerate('cuide do coração. todo dia sim.'.split())], 6); r2.animas = ['flash', 'desce']; vistas = []
for a, b, g in ((0, 2, 'coração'), (3, 5, 'sim')): r2.destaque({'estilo': 'pop', 'palavra_inicio': a, 'palavra_fim': b, 'linhas': L((g, 'grande'))}); vistas.append(r2.anima)
assert vistas == ['desce', 'flash'], vistas; print('ok reveza entre as escolhidas')

# --- a escolha fica no plano: o 4K usa a da versão aprovada, e lixo no meta não quebra
pl = motor.aplicar_pedido({'destaques': ds}, {'animacao': ['flash', 'xx']}, 2); assert pl['_animacao'] == ['flash']
assert motor.aplicar_pedido(pl, {'animacao': ['desce']}, 2, novo=False)['_animacao'] == ['flash'] and motor.aplicar_pedido(pl, {}, 3)['_animacao'] == []
print('ok guardado no plano')
app = open('../app/index.html').read(); assert [k for k in re.findall(r"\['(\w+)','", re.search(r"const ANIMS=\[(.*?)\]\]", app).group(1) + ']')] == list(textos.ANIMACOES)
assert set(re.findall(r"\['(\w+)','", re.search(r"const ESTILOS=\[(.*?)\]\];", app).group(1) + ']')) == set(textos.ESTILOS) and all(os.path.exists(f'../app/estilos/{e}.jpg') for e in (*textos.ESTILOS, 't_degrade'))
assert all(os.path.exists(f"../app/estilos/anim/{e}_{a or 'estilo'}.gif") for e in textos.ESTILOS for a in ('', *textos.ANIMACOES)) and all(os.path.exists(f'../app/estilos/anim/carta_{a}.gif') for a in textos.ANIMACOES)      # estilo ou animação nova: python3 gerar_amostras.py
print('ok app e motor com a mesma lista')
