"""Um 4K no Acer não segura os outros vídeos: transcrição e prévia vão pro VPS; Acer livre continua fazendo tudo."""
import datetime, json, os, sys, types
for k in ('SUPABASE_URL', 'SUPABASE_SECRET', 'BORA_TOKEN', 'BORA_WORKER_TOKEN'): os.environ.setdefault(k, 'http://teste.invalid')
os.environ['BORA_RENDER_EXTERNO'] = '1'
import servidor as S
R = []
def ok(nome, c, d=''): R.append(bool(c)); print(('PASSOU ' if c else 'FALHOU ') + nome + ('' if c else f' ({d})'))
T, FEITO, TXT, REL, ACAO = [], [], [], [0.0], {}
iso = lambda: datetime.datetime.fromtimestamp(S.time.time(), datetime.timezone.utc).isoformat()
S.time = types.SimpleNamespace(time=lambda: 1e9 + REL[0], sleep=lambda s: passa(s), strftime=__import__('time').strftime)
def passa(s):
    """O relógio anda e o Acer (um trabalho por vez, o mais antigo primeiro) trabalha."""
    REL[0] += s; S.VISTO['acer'] = S.time.time()
    if REL[0] > 9000: raise SystemExit('FALHOU ficou preso esperando')
    for t, f in list(ACAO.items()):
        if REL[0] >= t: ACAO.pop(t); f()
    if any(j['status'] == 'renderizando' and j['tipo'] == 'final' for j in T): return
    for j in T:
        if j['status'] == 'pendente':
            if j['tipo'] == 'final': j.update(status='renderizando', batida=iso()); return
            j.update(status='concluido', worker='acer', resultado={'dur': 1}); FEITO.append('Acer:' + (j['pacote'].get('etapa') or 'previa')); return
def sb(met, url, corpo=None):
    if '/render_trabalhos' not in url: return [{'original_meta': {}}]
    if met == 'POST':
        j = {'id': str(len(T)), 'status': 'pendente', 'etapas': [], 'tentativas': 0, 'batida': None, **corpo}; T.append(j); return [j]
    st = url.split('status=')[1].split('&')[0]; return [j for j in T if j['tipo'] == 'final' and j['status'] in st]
S.sb = sb; S.fila_get = lambda i: T[int(i)]; S.registrar_motor = lambda pid, k, d: REG.update(d)
def patch(i, d, cond=''):
    if cond and T[int(i)]['status'] not in cond: return None
    T[int(i)].update(d); return [T[int(i)]]
S.fila_patch = patch; REG = {}
def roda(finais=(), transcrito=False, acoes=None):
    T.clear(); FEITO.clear(); TXT.clear(); REG.clear(); ACAO.clear(); REL[0] = 0; S.VISTO['acer'] = S.time.time(); ACAO.update(acoes or {}); tem = [transcrito]
    for st, pct in finais: T.append({'id': str(len(T)), 'tipo': 'final', 'status': st, 'etapas': [{'pct': pct}] if pct else [], 'batida': iso(), 'pacote': {}})
    def preparar(p, et, sb):
        if not tem[0] and 'Acer:transcricao' not in FEITO: FEITO.append('VPS:transcricao')
        passa(60); return {'n': 1, 'projeto_id': 'p', 'versao_id': 'v', 'altura': 854, 'tipo': 'previa'}
    sys.modules['motor'] = types.SimpleNamespace(preparar=preparar, renderizar=lambda pc, et: FEITO.append('VPS:previa') or {'dur': 1}, revisar_e_concluir=lambda *a: None,
        pacote_transcricao=lambda p, sb: None if transcrito else {'projeto_id': 'p', 'versao_id': 'v', 'altura': 854, 'etapa': 'transcricao'})
    return S.previa_externa({'projeto_id': 'p'}, lambda t, n, **k: TXT.append(t))
livre = lambda: T[0].update(status='entregue')
ok('Acer livre: ele transcreve e monta a prévia, como sempre', roda() and FEITO == ['Acer:transcricao', 'Acer:previa'] and REG['transcricao'] == REG['previa'] == 'Acer', (FEITO, REG))
ok('a tela diz que está na fila, não que já está transcrevendo', TXT == ['Na fila do Acer pra transcrever', 'Na fila do Acer pra montar a prévia'], TXT)
ok('Acer num 4K: transcrição e prévia vão pro VPS, sem esperar', roda([('renderizando', 40)]) and FEITO == ['VPS:transcricao', 'VPS:previa'] and len(T) == 1 and REL[0] < 70, (FEITO, REL, T))
ok('registra que foi no VPS e explica na tela', REG['transcricao'] == REG['previa'] == 'VPS' and 'O Acer está num 4K: transcrevendo no VPS' in TXT and TXT[-1] == 'O Acer está num 4K: montando a prévia no VPS', (REG, TXT))
ok('4K acabou no meio: a prévia volta pro Acer, que é mais rápido', roda([('renderizando', 40)], acoes={50: livre}) and FEITO == ['VPS:transcricao', 'Acer:previa'], FEITO)
ok('4K aprovado e ainda na vez também conta', roda([('pendente', 0)]) and FEITO[0] == 'VPS:transcricao', FEITO)
ok('4K já enviando: espera o Acer, que libera logo', roda([('renderizando', 96)], transcrito=True, acoes={90: livre}) and FEITO == ['Acer:previa'], FEITO)
def entra(): T.insert(0, {'id': 'x', 'tipo': 'final', 'status': 'renderizando', 'etapas': [], 'batida': iso(), 'pacote': {}})
S.fila_get = lambda i: next(j for j in T if j['id'] == i); S.fila_patch = lambda i, d, c='': None if c and S.fila_get(i)['status'] not in c else S.fila_get(i).update(d) or [1]
ok('4K passou na frente com o vídeo já na fila: não fica preso', roda(transcrito=True, acoes={62: entra}) and FEITO == ['VPS:previa'] and any(j['status'] == 'cancelado' for j in T), (FEITO, T))
S.sb = lambda *a: 1 / 0; ok('erro na consulta não derruba o vídeo', S.acer_no_4k() is False)
print(f'\n{sum(R)} de {len(R)} testes passaram'); sys.exit(0 if all(R) else 1)
