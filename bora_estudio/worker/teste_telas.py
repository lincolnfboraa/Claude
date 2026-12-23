"""Etapas do app (legenda, som, final) sem IA: vários estilos juntos, só legenda, título, correção por frase e os dados que o app recebe de volta."""
import json, os, subprocess, sys, tempfile
AQUI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, AQUI)
os.environ['BORA_TRABALHO'] = tempfile.mkdtemp()
import montagem, motor, textos
R = []
def ok(nome, cond, det=''): R.append(bool(cond)); print(('PASSOU ' if cond else 'FALHOU ') + nome + (f' ({det})' if det else ''), flush=True)
lin = lambda *k: [{'texto': t, 'papel': p} for t, p in k]
D = lambda i, a, g, b='', e='pop': {'estilo': e, 'palavra_inicio': i, 'palavra_fim': i + 3, 'linhas': lin(*[(t, p) for t, p in ((a, 'pequena'), (g, 'grande'), (b, 'pequena')) if t])}
base = lambda: {'destaques': [D(0, 'cuide do', 'coração', 'todo dia'), D(10, 'olha só o', 'detalhe'), D(20, 'isso não faz', 'diferença'), D(30, '', 'praia'), {**D(40, 'de', '99'), 'estilo': 'preco'}],
                'titulo': {'rotulo': 'R', 'tema': 'Inchaço', 'pergunta': 'P?'}, 'usar_titulo': True, 'cores': {'legenda': '#111111'}}
est = lambda pl: [d['estilo'] for d in pl['destaques']]

# estilos
p = textos.aplicar_estilo(base(), ['cascata', 'pop'], 1); ok('vários estilos: só usa os escolhidos', set(est(p)[:4]) <= {'cascata', 'pop'} and len(set(est(p)[:4])) == 2, str(est(p)))
ok('preço não muda de estilo', est(p)[4] == 'preco'); ok('título segue um dos escolhidos', p['_titulo_modelo'] == 'cascata')
p = textos.aplicar_estilo(base(), ['serifa']); ok('um estilo só: todos iguais', set(est(p)[:4]) == {'serifa'} and p['_titulo_modelo'] == 'premium')
p = textos.aplicar_estilo(base(), ['manuscrito']); ok('frase que não cabe no escolhido cai num que cabe, sem quebrar', est(p)[0] == 'manuscrito' and est(p)[3] == 'foco', str(est(p)))
p = textos.aplicar_estilo(base(), ['inventado']); ok('estilo desconhecido vira variado', set(est(p)[:4]) <= set(textos.COMPOSTOS))
p = textos.aplicar_estilo(base(), 'nenhum'); ok('só legenda: nenhum destaque', p['destaques'] == [] and len(p['_destaques_guardados']) == 5)
p = textos.aplicar_estilo(p, ['empilhado', 'foco']); ok('voltar atrás recupera os destaques', len(p['destaques']) == 5 and '_destaques_guardados' not in p)
ok('modos antigos continuam', set(est(textos.aplicar_estilo(base(), 'classico'))[:4]) <= {'pop', 'serifa', 'lettering'} and est(textos.aplicar_estilo(base(), 'cascata'))[0] == 'cascata')

# correção no destaque
p = textos.corrigir_destaques(base(), [(2, 'coração,', 'rim,'), (12, 'detalhe', ''), (99, 'praia', 'x')])
ok('palavra corrigida muda no destaque', p['destaques'][0]['linhas'][1]['texto'] == 'rim'); ok('destaque sem a palavra principal some', len(p['destaques']) == 4 and p['destaques'][2]['linhas'][0]['texto'] == 'praia')

# pedido das etapas
m = {'pedido_telas': {'para': 7, 'textos': ['foco', 'cascata'], 'titulo': {'rotulo': '', 'tema': 'Sal', 'pergunta': 'E agora?'}, 'cores': True}}
p = motor.aplicar_pedido(base(), m, 7); ok('pedido aplica estilo, título e cor', p['titulo'] == {'rotulo': '', 'tema': 'Sal', 'pergunta': 'E agora?'} and p['cores'] == {} and set(est(p)[:3]) <= {'foco', 'cascata'})
p = motor.aplicar_pedido({**base(), 'usar_titulo': False}, {'textos': ['cascata'], 'gancho': {'template': 'ia'}, 'pedido_telas': {'para': 1, 'textos': ['cascata'], 'titulo': {'pergunta': 'De quem é a culpa?'}}}, 1)
ok('escolhas feitas junto com o roteiro valem na v1; o que ficou vazio é da IA', p['titulo'] == {'rotulo': 'R', 'tema': 'Inchaço', 'pergunta': 'De quem é a culpa?'} and p['usar_titulo'] and p['_titulo_modelo'] == 'cascata' and est(p)[0] == 'cascata')
p = motor.aplicar_pedido(base(), {'sem_destaque': [[30, 30]], 'textos': ['foco']}, 7); ok('tirar um destaque só: os outros ficam', [d['palavra_inicio'] for d in p['destaques']] == [0, 10, 20, 40])
p = motor.aplicar_pedido({**base(), 'destaques': [D(28, 'pra', 'praia')]}, {'sem_destaque': [[30, 30]]}, 8); ok('destaque tirado não volta por outra escolha da IA', p['destaques'] == [])
ok('pedido de outra versão não mexe', motor.aplicar_pedido(base(), m, 8) == base()); ok('plano retomado não aplica de novo', motor.aplicar_pedido(base(), m, 7, novo=False) == base())
ok('projeto só legenda continua sem destaque depois da IA', motor.aplicar_pedido(base(), {'textos': 'nenhum'}, 9)['destaques'] == [])

# render de verdade: palavra corrigida, palavra tirada e os dados pro app
P = os.environ['BORA_TRABALHO']; fala = 'Cuide do coracao todo dia. Isso é tipo muito importante mesmo.'.split()
pal = [[{'w': w, 's': 0.6 + 0.42 * i, 'e': 0.95 + 0.42 * i} for i, w in enumerate(fala)]]; json.dump(pal[0], open(P + '/transcricao_01.json', 'w'))
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'testsrc2=s=540x960:r=30000/1001:d=6', '-f', 'lavfi', '-i', 'sine=f=300:d=6', '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest', P + '/original_01.mp4'], check=True)
m = {'grafia': [{'palavra': 2, 'arquivo': 'A.mov', 'de': 'coracao', 'para': 'coração', 'versao': 2}, {'palavra': 7, 'arquivo': 'A.mov', 'de': 'tipo', 'para': '', 'apagar': True, 'versao': 2}]}
motor.aplicar_grafia(pal, ['A.mov'], m, P); ok('grafia: corrige e tira palavra', pal[0][2]['w'] == 'coração' and pal[0][7]['w'] == '')
motor.aplicar_grafia(pal, ['A.mov'], m, P); ok('grafia repetida não estraga nada', [x['w'] for x in pal[0]] == 'Cuide do coração todo dia. Isso é'.split() + [''] + 'muito importante mesmo.'.split())
pl = motor.aplicar_pedido({'segmentos': [{'palavra_inicio': 0, 'palavra_fim': 10, 'quadro': 'medio'}], 'destaques': [{**D(0, 'cuide do', 'coracao', 'todo dia', 'cascata'), 'palavra_fim': 4}], 'usar_titulo': True,
                           'titulo': {'rotulo': 'Saúde', 'tema': 'Coração', 'pergunta': 'Tudo bem?'}}, m, 2)
motor._renderizar('x', pl, [P + '/original_01.mp4'], pal, 854, {'leg': '#FFFFFF', 'dest': '#8FB0D8'}, P + '/txt', pasta=P)
T = dict(motor.ESTADO_TELAS); json.dumps(T); frases = [' '.join(w[3] for w in l[3]) for l in T['legendas']]; ass = open(P + '/txt.ass', encoding='utf-8').read()
ok('app recebe as legendas com tempo e índice', ' '.join(frases) == 'Cuide do coração todo dia. Isso é muito importante mesmo.' and all(l[1] > l[0] for l in T['legendas']) and T['legendas'][0][3][0][:3] == [0, 0, 'Cuide'], str(frases))
ok('frase coberta por destaque vem marcada', T['legendas'][0][2] == 1 and T['legendas'][-1][2] == 0); ok('app recebe título, destaques e sons', T['titulo']['tema'] == 'Coração' and T['destaques'][0]['texto'] == 'cuide do coração todo dia' and len(T['tics']) >= 4)
ok('palavra tirada não aparece na tela', 'tipo' not in ass)

# correção do editor vale mais que a da IA; lista de estilos segura destaque novo da IA
p = motor.aplicar_pedido({**base(), 'correcoes': [{'palavra': 2, 'texto': 'corassão'}, {'palavra': 9, 'texto': 'ok'}]}, {'grafia': [{'palavra': 2, 'de': 'coracao', 'tela': 'coração', 'para': 'rim', 'versao': 3}]}, 3)
ok('correção do editor vale mais que a da IA', p['correcoes'] == [{'palavra': 9, 'texto': 'ok'}] and p['destaques'][0]['linhas'][1]['texto'] == 'rim')
ok('destaque novo da IA segue os estilos escolhidos', set(est(motor.aplicar_pedido(base(), {'textos': ['empilhado', 'foco']}, 9))[:3]) <= {'empilhado', 'foco'})

# projeto feito antes das etapas: o servidor lista as frases sem renderizar e guarda
motor.TRAB = os.path.dirname(P); pid = os.path.basename(P); PJ = {'cliente_id': 'c', 'original_meta': {'arquivos': [{'nome': 'A.mov', 'caminho': P + '/original_01.mp4'}], 'telas_v3': {}, 'outra': 1}}; pat = []
json.dump({k: v for k, v in pl.items() if k != '_telas'}, open(P + '/plano_v5.json', 'w'))
def sb(met, url, corpo=None):
    if met == 'PATCH': pat.append(corpo); return
    return [{'numero': 5}] if '/versoes' in url else [{'dna': {}}] if 'dna_ativo' in url else [json.loads(json.dumps(PJ))]
n, T2 = motor.telas_prontas(pid, sb); gm = pat[0]['original_meta']
ok('projeto antigo também ganha a lista de emendas, e quem já tem telas sem ela é refeito', isinstance(T2.get('cortes'), list) and all(set(e) == {'t', 'a', 's', 'f', 'som', 'sug'} for e in T2['cortes']))
ok('frases de projeto antigo saem iguais às do render', n == 5 and T2['legendas'] == T['legendas'] and T2['arquivos'] == ['A.mov'] and gm['outra'] == 1 and 'telas_v5' in gm and 'telas_v3' not in gm)

PJ['original_meta']['telas_v5'] = {'legendas': []}; _s, _e = montagem.sondar, montagem.emendas
montagem.sondar = lambda a: 1 / 0; n, T3 = motor.telas_prontas(pid, sb); ok('original fora da pasta: frases e emendas continuam saindo', T3['legendas'] == T['legendas'] and len(T3['cortes']) == len(T2['cortes']))
montagem.emendas = lambda *a, **k: 1 / 0; n, T3 = motor.telas_prontas(pid, sb); ok('emendas com erro não derrubam as frases', T3['legendas'] == T['legendas'] and 'cortes' not in T3)
montagem.sondar, montagem.emendas = _s, _e; del PJ['original_meta']['telas_v5']

# pela rota de verdade, como o app chama (um nome faltando no servidor só aparece aqui)
for k_ in ('SUPABASE_URL', 'SUPABASE_SECRET', 'BORA_TOKEN'): os.environ.setdefault(k_, 'http://teste.invalid')
import threading, urllib.error, urllib.parse, urllib.request, servidor
servidor.TRAB = motor.TRAB; servidor.sb = sb; servidor.usuario_da_equipe = lambda auth: 'u' if auth == 'Bearer x' else None
srv = servidor.ThreadingHTTPServer(('127.0.0.1', 0), servidor.H); threading.Thread(target=srv.serve_forever, daemon=True).start()
def pede(rota, auth='Bearer x'):
    try: r = urllib.request.build_opener(urllib.request.ProxyHandler({})).open(urllib.request.Request(f'http://127.0.0.1:{srv.server_address[1]}{rota}', headers={'Authorization': auth}), timeout=60); return r.status, r.read()
    except urllib.error.HTTPError as e: return e.code, e.read()
c, b = pede(f'/telas?p={pid}'); ok('rota das frases responde', c == 200 and json.loads(b)['telas']['legendas'] == json.loads(json.dumps(T['legendas'])), f'{c} {b[:150]}'); ok('rota das frases exige login', pede(f'/telas?p={pid}', '')[0] == 401)
c, b = pede(f'/trecho?p={pid}&a=A.mov&i=0.4&f=1.6'); open(P + '/tr.mp4', 'wb').write(b); du = montagem.duracao(P + '/tr.mp4') if c == 200 else 0
ok('rota do trecho (Ouvir tudo) devolve o pedaço certo', c == 200 and 1.0 < float(du) < 1.5, f'{c} {du} {b[:120] if c != 200 else ""}'); srv.shutdown()

# só legenda com som ligado: não quebra e não toca nada
sn = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'sine=f=3000:d=0.05', P + '/tic.wav'], check=True)
pl2 = textos.aplicar_estilo(json.loads(json.dumps(pl)), 'nenhum'); pl2['_gancho'] = {'template': 'nenhum'}
b2, _, d2, _ = motor._renderizar('x', pl2, [P + '/original_01.mp4'], pal, 854, {'leg': '#FFFFFF', 'dest': '#8FB0D8'}, P + '/txt2', pasta=P, sfx={'tic': {'arquivo': 'tic.wav', 'pico_s': 0.01}, 'tecla': {'arquivo': 'tic.wav', 'pico_s': 0.01}})
ok('só legenda com som ligado renderiza e não toca tic', os.path.exists(b2) and motor.ESTADO_TELAS['tics'] == [] and motor.ESTADO_TELAS['titulo'] is None and all(l[2] == 0 for l in motor.ESTADO_TELAS['legendas']))

# volume
import biblioteca, numpy as np
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'sine=f=3000:d=0.05', P + '/s.wav'], check=True); f = {}
for v, extra in biblioteca.VOLUMES.items(): biblioteca.processar(P + '/s.wav', P + '/o.wav', 'tic', extra); f[v] = 20 * np.log10(biblioteca._forca(biblioteca._decodificar(P + '/o.wav')))
ok('volume baixo, médio e alto', abs(f['medio'] - f['baixo'] - 6) < 0.5 and abs(f['alto'] - f['medio'] - 5) < 0.5, str({k: round(float(v), 1) for k, v in f.items()}))
print(f'\n{sum(R)} de {len(R)} testes passaram'); sys.exit(0 if all(R) else 1)
