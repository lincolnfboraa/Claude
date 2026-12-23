"""Direto pro 4K: a versão com as mudanças é aprovada sozinha quando a checagem passa, e para quando aparece problema novo."""
import json, os, sys, types
for k in ('SUPABASE_URL', 'SUPABASE_SECRET', 'BORA_TOKEN'): os.environ.setdefault(k, 'http://teste.invalid')
import servidor
R = []
def ok(nome, c, d=''): R.append(bool(c)); print(('PASSOU ' if c else 'FALHOU ') + nome + ('' if c else f' ({d})'))
META, FEITO, AVISOS = {}, [], []
def sb(met, url, corpo=None):
    if met == 'GET' and '/projetos?' in url: return [{'original_meta': json.loads(json.dumps(META)), 'titulo': 'T', 'cliente_id': 'c'}]
    if met == 'GET': return [{'nome': 'Cliente'}]
    FEITO.append((met, url, corpo))
    if met == 'PATCH' and 'original_meta' in corpo: META.clear(); META.update(json.loads(json.dumps(corpo['original_meta'])))
servidor.sb = sb; sys.modules['avisos'] = types.SimpleNamespace(enviar=lambda *a: AVISOS.append(a))
V = lambda **k: [{'item': i, 'ok': v} for i, v in k.items()]
def roda(meta, p=None, falha=None):
    """Passa pelo servidor.processar de verdade, com o motor trocado por um que só grava a checagem."""
    META.clear(); META.update(meta); FEITO.clear(); AVISOS.clear()
    def executar(p, etapa=None, sb=None):
        if falha: raise RuntimeError(falha)
    sys.modules['motor'] = types.SimpleNamespace(executar=executar); servidor.EXTERNO = False
    servidor.processar(p or {'tipo': 'ajuste', 'projeto_id': 'p', 'versao_id': 'x', 'versao': 8})
    return [f for f in FEITO if 'aprovar_projeto' in f[1]]
a = roda({'aprovar_direto': 8, 'validacao_v8': V(Duracao=True, Rosto=None), 'outra': 1})
ok('checagem limpa: aprova pela mesma função do app, uma vez só', len(a) == 1 and a[0][0] == 'POST' and a[0][2] == {'p_projeto': 'p'}, FEITO)
ok('aprova por último, depois de tudo gravado no projeto', 'aprovar_projeto' in FEITO[-1][1], FEITO)
ok('a marca some e o resto do projeto fica', 'aprovar_direto' not in META and META['outra'] == 1 and 'parou_4k' not in META); ok('sem aviso de "pra revisar": o próximo aviso é o do 4K', not AVISOS, AVISOS)
a = roda({'aprovar_direto': 8, 'validacao_v7': V(Duracao=True), 'validacao_v8': V(Duracao=False)})
ok('problema novo: não aprova, guarda o motivo e avisa', not a and META['parou_4k'] == {'versao': 8, 'motivos': ['Duracao']} and 'aprovar_direto' not in META and AVISOS and AVISOS[0][0] == 'Parei antes do 4K' and 'Duracao' in AVISOS[0][1], (META, AVISOS))
ok('problema que a versão anterior já tinha não segura', len(roda({'aprovar_direto': 8, 'validacao_v7': V(Takes=False), 'validacao_v8': V(Takes=False)})) == 1)
ok('sem checagem nenhuma, não arrisca o 4K', not roda({'aprovar_direto': 8}) and META['parou_4k']['versao'] == 8)
ok('versão normal continua esperando o editor', not roda({'validacao_v8': V(Duracao=True)}) and 'pra revisar' in AVISOS[0][1], AVISOS)
ok('marca de outra versão não vale', not roda({'aprovar_direto': 7, 'validacao_v8': V(Duracao=True)}))
a = roda({'aprovar_direto': 8, 'validacao_v8': V(Duracao=True)}, falha='quebrou'); ok('erro na edição: não aprova, e tentar de novo ainda segue direto', not a and META.get('aprovar_direto') == 8 and AVISOS[0][0] == 'Erro na edição', (META, AVISOS))
a = roda({'aprovar_direto': 8}, {'tipo': 'final', 'projeto_id': 'p', 'versao_id': 'x', 'versao': 8}); ok('o próprio 4K não aprova nada', not a and AVISOS[0][0] == '4K pronto pra baixar', AVISOS)
print(f'\n{sum(R)} de {len(R)} testes passaram'); sys.exit(0 if all(R) else 1)
