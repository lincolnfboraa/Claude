"""Legenda do post: pedido montado com a fala do vídeo, limpeza do texto, criação depois do 4K e rota do app. A IA é trocada por uma de mentira (não gasta crédito)."""
import io, json, os, re, sys, tempfile, types
for k in ('SUPABASE_URL', 'SUPABASE_SECRET', 'BORA_TOKEN'): os.environ.setdefault(k, 'http://teste.invalid')
os.environ['BORA_TRABALHO'] = tempfile.mkdtemp(); os.environ.pop('ANTHROPIC_API_KEY', None)
import legenda_post as lp, motor, plano, servidor
R = []
def ok(n, c, d=''): R.append(bool(c)); print(('PASSOU ' if c else 'FALHOU ') + n + ('' if c else f' ({d})'), flush=True)
PID = '11111111-2222-3333-4444-555555555555'; W = lambda *ws: [[i, 0, w, w] for i, w in enumerate(ws)]
TELAS = {'cortes': [], 'titulo': {'rotulo': 'SAÚDE', 'tema': 'Inchaço', 'pergunta': 'Culpa da água de coco?'}, 'destaques': [{'texto': 'inchada'}],
         'legendas': [[0, 1, 0, [*W('Água', 'de', 'coco?'), [3, 0, 'errda', 'certa']]], [1, 2, 1, [[4, 0, 'apagada', ''], *W('não', 'te', 'deixou', 'inchada.')]]]}
META, PATCH, PEDIDOS = {}, [], []
def sb(met, url, corpo=None):
    if met == 'PATCH': PATCH.append(json.loads(json.dumps(corpo))); META.clear(); META.update(PATCH[-1]['original_meta']); return
    if 'legenda_post=not.is.null' in url: return [{'lp': {'texto': 'NÃO MEXIDA'}}, {'lp': {'texto': 'JEITO DO EDITOR', 'editada': True}}]
    if 'select=original_meta' in url: return [{'original_meta': json.loads(json.dumps(META))}]
    if '/versoes?' in url: return [{'numero': 3}]
    if '/clientes?' in url: return [{'nome': 'Fabiola', 'segmento': 'Nefrologista'}]
    if '/dna_ativo?' in url: return [{'dna': {'tom': 'calma', 'regras_confirmadas': ['REGRA DE EDIÇÃO'], 'vocabulario': {'termos': [], 'sensiveis': {'termos': ['Ozempic'], 'singular': 'caneta', 'plural': 'canetas', 'genero': 'f'}}}}]
    return [{'id': PID, 'titulo': 'T', 'cliente_id': 'cli', 'original_meta': json.loads(json.dumps(META))}]
RESP = {'texto': 'A água de coco — essa coitada — levou a culpa.\n\n**Olha só:** o Ozempic não entra aqui. De 5 – 8 dias.\n\n\n\nSalva pra lembrar 💙\n\n#rins #saude', 'curta': '— Não é só a água de coco.', 'hashtags': ['#Saúde dos Rins', 'nefrologia', 'nefrologia', 'Ozempic', 'a', 'b', 'c', 'd']}
def ia(sistema, conteudo, esquema=None, esforco='high'): PEDIDOS.append((sistema, conteudo, esquema, esforco)); return {**json.loads(json.dumps(RESP)), '_modelo': 'm', '_uso': {'entrada': 1, 'saida': 2}}
plano._chamar_claude = ia; plano.IA = 'claude'

ok('fala do vídeo: corrigida e sem a palavra apagada', lp.fala(TELAS) == 'Água de coco? certa não te deixou inchada.', lp.fala(TELAS))
META.update(telas_v3=TELAS, outra=1); r = lp.criar(PID, sb); s, c, e, f = PEDIDOS[-1]
ok('pedido leva fala, título, destaque e tom', all(x in c for x in ('certa não te deixou', 'Inchaço', 'inchada', 'calma', 'Nefrologista')), c)
ok('regra de edição não vai (só gastaria)', 'REGRA DE EDIÇÃO' not in c); ok('aprende só com a legenda que o editor mexeu', 'JEITO DO EDITOR' in c and 'NÃO MEXIDA' not in c)
ok('sem travessão, sem markdown, sem hashtag no meio', not re.search('[—–]|\\*\\*|#', r['texto'] + r['curta']), r); ok('parágrafos continuam', r['texto'].count('\n\n') == 2, repr(r['texto']))
ok('intervalo de número vira "a"', '5 a 8 dias' in r['texto'], r['texto']); ok('nome sensível trocado no texto e fora das hashtags', 'zempic' not in json.dumps(r).lower() and 'caneta' in r['texto'], r)
ok('hashtags limpas, sem repetir, até 5', r['hashtags'] == ['saudedosrins', 'nefrologia', 'a', 'b', 'c'], r['hashtags'])
ok('grava sem perder o resto do projeto', META['outra'] == 1 and META['legenda_post']['texto'] == r['texto'] and META['legenda_post']['n'] == 3 and 'antes' not in r)
r2 = lp.criar(PID, sb, 'mais direta'); ok('refazer: leva a atual e o pedido, e guarda a anterior', 'mais direta' in PEDIDOS[-1][1] and 'não quis' in PEDIDOS[-1][1] and r2['antes']['texto'] == r['texto'])

# depois do 4K
zipf = os.path.join(motor.TRAB, PID, 'final', 'x.zip'); os.makedirs(os.path.dirname(zipf), exist_ok=True); open(zipf, 'w').write('z')
PAC = {'projeto_id': PID, 'n': 3, 'cliente_id': 'cli', 'tipo': 'final'}; RES = {'arquivos': [os.path.join('final', 'x.zip')], 'verif': []}
roda = lp.em_segundo_plano; T = []; lp.em_segundo_plano = lambda *a: T.append(roda(*a))
def final(meta, chave=True):
    META.clear(); META.update({'telas_v3': TELAS, **meta}); PATCH.clear(); PEDIDOS.clear(); T.clear()
    if chave: os.environ['ANTHROPIC_API_KEY'] = 'x'
    else: os.environ.pop('ANTHROPIC_API_KEY', None)
    motor.concluir(PAC, RES, sb); [t.join(5) for t in T]; return PATCH[0]['original_meta'], json.loads(json.dumps(META))
a, b = final({}); ok('4K pronto é gravado antes, com o aviso de que está escrevendo', a['final_pronto'] and a['legenda_post']['criando'] and 'texto' not in a['legenda_post'])
ok('e a legenda chega sozinha', b['legenda_post']['texto'] and 'criando' not in b['legenda_post'] and b['final_pronto'])
a, b = final({'legenda_post': {'texto': 'minha', 'editada': True, 'n': 2}}); ok('não passa por cima da que o editor mexeu', not PEDIDOS and b['legenda_post']['texto'] == 'minha')
a, b = final({'legenda_post': {'texto': 'ok', 'n': 3}}); ok('4K de novo da mesma versão não paga outra', not PEDIDOS and 'criando' not in b['legenda_post'])
a, b = final({'legenda_post': {'texto': 'velha', 'n': 2}}); ok('versão nova: refaz', len(PEDIDOS) == 1 and b['legenda_post']['n'] == 3)
a, b = final({}, chave=False); ok('sem chave da IA: 4K normal, nada de legenda', b['final_pronto'] and 'legenda_post' not in b and not PEDIDOS)
os.environ['BORA_LEGENDA'] = '0'; a, b = final({}); ok('BORA_LEGENDA=0 desliga', b['final_pronto'] and not PEDIDOS); del os.environ['BORA_LEGENDA']
def quebra(*a, **k): raise RuntimeError('sem crédito')
plano._chamar_claude = quebra; a, b = final({}); ok('IA fora do ar: o 4K fica pronto e o app mostra o motivo', b['final_pronto'] and b['legenda_post'] == {'erro': 'sem crédito'}, b.get('legenda_post')); plano._chamar_claude = ia

# rota do app
servidor.sb = sb
def post(corpo, logado=True):
    servidor.usuario_da_equipe = lambda h: 'u' if logado else None; h = object.__new__(servidor.H); d = json.dumps(corpo).encode(); S = []
    h.path, h.headers, h.rfile, h._r = '/legenda', {'Content-Length': str(len(d))}, io.BytesIO(d), lambda c, o: S.append((c, o)); h.do_POST(); return S[0]
ok('rota: sem login não entra', post({'p': PID}, False)[0] == 401); ok('rota: projeto inválido', post({'p': "x' or 1"})[0] == 400)
c, o = post({'p': PID, 'pedido': 'curta'}); ok('rota: devolve a legenda', c == 200 and o['texto'] and 'curta' in PEDIDOS[-1][1], (c, o))
META.pop('legenda_post', None); META['telas_v3'] = {**TELAS, 'legendas': []}; c, o = post({'p': PID}); ok('rota: vídeo sem fala avisa', c == 502 and 'não tem fala' in o['erro'], (c, o))
print(f'{sum(R)} de {len(R)}'); sys.exit(0 if all(R) else 1)
