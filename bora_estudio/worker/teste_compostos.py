"""Destaques e títulos compostos: cabem na tela, ficam acima da zona morta do Reels, não repetem estilo em seguida e a versão antiga não muda sozinha."""
import re, os, tempfile, subprocess, numpy as np
import textos
L = lambda *x: [{'texto': a, 'papel': b} for a, b in x]
D = tempfile.mkdtemp()
def roteiro(linhas, fmt='vertical'):
    ws = ' '.join(x['texto'] for x in linhas).split()
    return textos.Roteiro([{'tok': w, 's': 1 + .3 * i, 'e': 1.25 + .3 * i, 'i': i} for i, w in enumerate(ws)], 6, '#FFFFFF', '#8FB0D8', fmt), len(ws)
def tinta_na_tela(r, t, W, H):
    r.gravar(D + '/x')
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', f'color=0x606060:s={W // 4 * 2}x{H // 2}:r=30:d={t + .1}', '-vf', f'subtitles={D}/x.ass:fontsdir=fonts', '-ss', str(t), '-frames:v', '1', '-f', 'rawvideo', '-pix_fmt', 'gray', '-'], capture_output=True).stdout
    im = np.frombuffer(raw, np.uint8).reshape(H // 2, W // 4 * 2) > 140; y, x = np.where(im.any(1))[0] * 2, np.where(im.any(0))[0] * 2
    return x[0], x[-1], y[0], y[-1]
casos = [('cascata', L(('esse', 'pequena'), ('inchaço', 'grande'), ('depois da praia', 'pequena'))), ('empilhado', L(('a culpa não é da', 'pequena'), ('água de coco', 'grande'))),
         ('manuscrito', L(('o sal do', 'pequena'), ('hipertensão', 'grande'))), ('foco', L(('beba mais', 'pequena'), ('água', 'grande'))), ('cascata', L(('otorrinolaringol', 'grande'), ('todo santo dia', 'pequena')))]
for fmt, (W, H, chao) in {'vertical': (1080, 1920, 1470), 'horizontal': (2134, 1200, 1170)}.items():
    for est, ls in casos:
        r, n = roteiro(ls, fmt); r.destaque({'estilo': est, 'palavra_inicio': 0, 'palavra_fim': n - 1, 'linhas': ls})
        x0, x1, y0, y1 = tinta_na_tela(r, 3.0, W, H)
        assert 60 <= x0 and x1 <= W - 60 and y1 <= chao and y0 > H * 0.3, (fmt, est, x0, x1, y0, y1)
print('ok composições dentro da área segura')
r, n = roteiro(casos[0][1]); r.destaque({'estilo': 'cascata', 'palavra_inicio': 0, 'palavra_fim': n - 1, 'linhas': casos[0][1]})
ini = {}
for e in r.ev:
    if e.startswith(('Dialogue: 0', 'Dialogue: 7')): continue      # sombra e cedilha entrelaçada não contam como entrada
    c = e.split(',', 9); t = re.sub(r'\{[^}]*\}', '', c[9]); ini.setdefault(t, c[1])
assert ini['esse'] < ini['inchaço'] < ini['depois da praia'], ini            # cada parte entra quando é falada
print('ok entra junto com a fala')
for m in textos.TITULOS_COMPOSTOS:
    for ti in ({'rotulo': 'SAÚDE NA PRAIA', 'tema': 'Inchaço', 'pergunta': 'A culpa é da água de coco?'}, {'rotulo': '', 'tema': 'Rim e coração', 'pergunta': 'Você sabia que um cuida do outro todos os dias?'}, {'rotulo': 'DICA', 'tema': 'Pressão', 'pergunta': ''}):
        r = textos.Roteiro([], 6); r.titulo(ti, 4.0, m); x0, x1, y0, y1 = tinta_na_tela(r, 2.5, 1080, 1920); assert 60 <= x0 and x1 <= 1020 and 700 < y0 and y1 < 1470, (m, ti, x0, x1, y0, y1)
r = textos.Roteiro([], 9); r.titulo({'rotulo': 'A', 'tema': 'Inchaço', 'pergunta': 'B?'}, 3.0, 'manuscrito', t0=3.9); assert min(e.split(',')[1] for e in r.ev) >= '0:00:03.8' and max(e.split(',')[2] for e in r.ev) <= '0:00:06.95'
r = textos.Roteiro([], 6); r.titulo({'rotulo': 'A', 'tema': '', 'pergunta': 'B?'}, 3.0, 'cascata')                    # sem tema não quebra
print('ok títulos')
mk = lambda i, e, ls: {'estilo': e, 'palavra_inicio': i, 'palavra_fim': i + 2, 'linhas': ls}
ds = [mk(0, 'pop', casos[0][1]), mk(10, 'serifa', casos[1][1]), mk(20, 'lettering', casos[2][1]), mk(30, 'palavra_solta', L(('coração', 'grande'))), mk(40, 'palavra_solta', L(('rim', 'grande'))), mk(50, 'preco', L(('De 10', 'pequena'), ('por 5', 'grande')))]
for s in range(6):
    v = [d['estilo'] for d in textos.variar(ds, 'variado', s)]
    assert v == [d['estilo'] for d in textos.variar(ds, 'variado', s)] and v[-1] == 'preco' and len(set(v[:3])) == 3 and all(a != b for a, b in zip(v, v[1:])), v
    assert all(textos.serve(d['estilo'], d) for d in textos.variar(ds, 'variado', s) if d['estilo'] in textos.COMPOSTOS)
assert [d['estilo'] for d in textos.variar(ds, 'classico')] == [d['estilo'] for d in ds]
assert not set(d['estilo'] for d in textos.variar(textos.variar(ds), 'classico')) & set(textos.COMPOSTOS)
longo = [mk(0, 'serifa', L(('uma frase de apoio comprida demais mesmo', 'pequena'), ('paralelepípedos gigantes', 'grande')))]; assert textos.variar(longo)[0]['estilo'] == 'serifa'      # não cabe: fica no antigo
p = textos.aplicar_estilo({'destaques': ds}, 'manuscrito'); assert p['_titulo_modelo'] == 'manuscrito' and textos.aplicar_estilo({'destaques': ds}, 'classico')['_titulo_modelo'] == 'premium'
print('ok variação')

for f in ('Poppins Black', 'Inter Bold', 'DM Serif Display Italic'):      # espaço ótico: vãos parecidos, sem letra atropelando a outra
    for w in ('a culpa não é da', 'queijo coalho', 'hipertensão', 'INCHAÇO', 'água de coco'):
        e = textos.aperta(w, f); olho = [textos._vao(a, b, f)[1] + x for a, b, x in zip(w, w[1:], e) if ' ' not in (a, b)]; menor = [textos._vao(a, b, f)[0] + x for a, b, x in zip(w, w[1:], e) if ' ' not in (a, b)]
        assert min(menor) >= 0.0019 and max(olho) - min(olho) < 0.09, (f, w, olho)
r, n = roteiro(casos[1][1]); r.destaque({'estilo': 'empilhado', 'palavra_inicio': 0, 'palavra_fim': n - 1, 'linhas': casos[1][1]})
def fixas(r): return [(e.split(',')[1], re.sub(r'\{[^}]*\}', '', e.split(',', 9)[9]), float(re.search(r'pos\([\d.]+,([\d.]+)', e).group(1))) for e in r.ev if '\\fad(0,' in e and not e.startswith('Dialogue: 0')]
assert [x[1] for x in fixas(r)] == ['a', 'culpa', 'não', 'é', 'da', 'água de coco'], fixas(r)                      # palavra por palavra, na ordem da fala
P = [p for p in r._monta('empilhado', 'a culpa não é da', 'água de coco', '', [0] * 5, 0, [], 0)]; cima = textos.desenho([p for p in P if p['txt'] in ('a', 'culpa')], -200, -700, 1500, 1500); baixo = textos.desenho([p for p in P if p['txt'] in ('não', 'é')], -200, -700, 1500, 1500)
assert not (cima & baixo).any()                                              # o acento do é não some embaixo do p
ys = {}                                                                      # movimento sem tranco: o passo só diminui
for e in r.ev:
    if e.startswith('Dialogue: 0') or not re.sub(r'\{[^}]*\}', '', e.split(',', 9)[9]) == 'da': continue
    ys.setdefault(e.split(',')[1], float(re.search(r'pos\([\d.]+,([\d.]+)', e).group(1)))
v = [ys[k] for k in sorted(ys)]; d = [b - a for a, b in zip(v, v[1:])]; assert len(v) >= 14 and all(x >= -0.2 for x in d) and max(d) < 26 and all(a >= b - 0.3 for a, b in zip(d, d[1:])), d
print('ok encaixe das letras e movimento')

# linha de apoio: mesma distância da palavra principal, com ou sem cedilha/perna no caminho
def distancia(P, g, b):
    k = next(p for p in P if p['txt'] == g); P = [{**p, 'y': p['y'] - k['y']} for p in P]; k = {**k, 'y': 0.0}; L_ = [p for p in P if p['txt'] in b]; assert len(L_) == len(b), [p['txt'] for p in P]
    K = textos.desenho([k], -300, -900, 1700, 2100); M = textos.desenho([textos.despida(p) for p in L_], -300, -900, 1700, 2100); assert not (K & M).any(), (g, b)
    return (M.any(1).argmax() * 2 - 900) - k['y']
ds = [distancia(r._monta('empilhado', a, g, b, [0] * len(a.split()), 0, [0], 0), g, [b]) for a, g, b in (('cuide do', 'coração', 'todo dia'), ('beba mais', 'água', 'no verão'), ('isso não é', 'normal', 'de jeito nenhum'), ('corte o', 'queijo', 'do jantar'), ('meça a', 'pressão', 'hoje'))]
for m, tema, perg in (('manuscrito', 'Inchaço', 'A culpa é da água de coco?'), ('cascata', 'Inchaço', 'A culpa é da água de coco?'), ('manuscrito', 'Rim e coração', 'Um cuida do outro'), ('cascata', 'Pressão alta', 'O que muda nas festas?')):
    r2, _ = roteiro(casos[0][1]); pego = []; pinta = r2._pinta; r2._pinta = lambda P, *x, **y: (pego.append(P), pinta(P, *x, **y))[1]
    r2.titulo({'rotulo': 'SAÚDE', 'tema': tema, 'pergunta': perg}, 5, m); ds.append(distancia(pego[0], tema, [perg]))
assert all(8 <= x <= 24 for x in ds), ds
print('ok linha de apoio colada, distâncias:', [round(float(x)) for x in ds])

# o corpo da palavra principal encosta na linha de cima: acento, til e pingo não empurram, e nenhuma haste tapa demais uma letra (regra do editor)
def corpo(est, a, g):
    P = r._monta(est, a, g, '', [0] * len(a.split()), 0, [], 0); k = next(p for p in P if p['txt'] == g); cima = [p for p in P if p is not k]; base = max(p['y'] for p in cima)
    vao = k['y'] + textos.tinta('x', k['f'], k['fs'])[1] - base; U = textos.desenho(cima, -500, -900, 2100, 2000); K = textos.desenho([textos.despida(k)], -500, -900, 2100, 2000)
    return vao, (U & K).sum() / U.sum()
for est in ('empilhado', 'cascata', 'foco'):
    v = {g: corpo(est, 'cuide do', g) for g in ('coração', 'pressão', 'açúcar', 'nervosa')}; assert max(x[0] for x in v.values()) - min(x[0] for x in v.values()) <= 3 and all(0 <= x[0] <= 14 for x in v.values()), (est, v)
    for a, g in (('beba mais', 'líquido'), ('isso não faz', 'diferença'), ('a culpa não é da', 'água de coco'), ('esse', 'estilo'), ('cuide da', 'Hipertensão')): x = corpo(est, a, g); assert x[0] <= 75 and x[1] < 0.09, (est, a, g, x)
P = r._monta('empilhado', 'isso não faz', 'diferença', '', [0] * 3, 0, [], 0); assert len({(p['fs'], p['y']) for p in P[:3]}) == 1      # frase curta fica numa linha só, sem palavra grande do lado
for est in ('cascata', 'manuscrito'):                                         # a cedilha volta por cima da letra de mão que passa em cima dela, já no lugar final (sem pulo)
    L_ = [{'texto': 'esse', 'papel': 'pequena'}, {'texto': 'inchaço', 'papel': 'grande'}, {'texto': 'depois da praia', 'papel': 'pequena'}]; r3, n3 = roteiro(L_); r3.destaque({'estilo': est, 'palavra_inicio': 0, 'palavra_fim': n3 - 1, 'linhas': L_})
    c = [e for e in r3.ev if e.startswith('Dialogue: 7')]; assert len(c) == 1 and '\\clip(' in c[0] and re.sub(r'\{[^}]*\}', '', c[0].split(',', 9)[9]) == {'cascata': 'inchaço', 'manuscrito': 'ç'}[est], (est, c)
r3, _ = roteiro(L_); r3.titulo({'rotulo': 'SAÚDE', 'tema': 'Inchaço', 'pergunta': 'A culpa é da água de coco?'}, 5, 'manuscrito'); assert not [e for e in r3.ev if e.startswith('Dialogue: 7')]      # ninguém tapa a cedilha do título: não redesenha
print('ok corpo da palavra encosta, acento cruza')

# fala rápida: a última palavra do destaque não some assim que aparece, e um destaque não entra por cima do outro
fala = 'a ingesta de sal durante o dia acontece em alimentos doces'.split(); tk = [{'tok': w, 's': 1 + 0.2 * i, 'e': 1.18 + 0.2 * i, 'i': i} for i, w in enumerate(fala)]
for est in textos.COMPOSTOS:
    d = {'estilo': est, 'palavra_inicio': 0, 'palavra_fim': 3, 'linhas': [{'texto': 'a ingesta de', 'papel': 'pequena'}, {'texto': 'sal', 'papel': 'grande'}]}
    for outros, piso, teto in (([0], 1.6 + 1.2, 9), ([0, 7], 1.6, 2.35)):
        r4 = textos.Roteiro(tk, 9, '#FFFFFF', '#8FB0D8'); r4.outros = outros; r4.destaque(d); fim = max(sum(float(x) * k for x, k in zip(e.split(',')[2].split(':'), (3600, 60, 1))) for e in r4.ev); assert piso <= fim <= teto, (est, outros, fim)
print('ok última palavra segura na tela')
