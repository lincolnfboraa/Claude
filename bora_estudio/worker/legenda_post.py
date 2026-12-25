"""Legenda do POST (o texto que vai embaixo do Reels), escrita pela IA a partir do que ficou no vídeo final.
Sai sozinha quando o 4K fica pronto (motor.concluir) e pode ser refeita no app (POST /legenda). Fica em original_meta.legenda_post:
{n, texto, curta, hashtags, em, editada?, antes?, uso} ou {criando: hora} / {erro}. Nunca segura nem derruba a entrega do 4K.
BORA_LEGENDA=0 desliga a criação automática (o botão do app continua funcionando)."""
import datetime, json, os, re, threading, traceback, unicodedata

ESFORCO = os.environ.get('BORA_LEGENDA_ESFORCO', 'medium')
SISTEMA = """Você escreve a legenda do post (o texto embaixo do Reels no Instagram) para clientes de uma agência brasileira. O vídeo já está pronto: a legenda complementa, não repete a transcrição.

Regras:
- Use só o que foi dito no vídeo e o que está no DNA do cliente. Não invente dado, número, preço, promoção, prazo, endereço, telefone, estudo nem promessa de resultado. Se uma informação útil não está ali, deixe de fora.
- Saúde (gente ou animal): informe com calma, sem alarmar, sem prometer cura e sem indicar dose. Não acrescente recomendação médica que não esteja na fala.
- A transcrição é automática e erra nome próprio. Só escreva o nome de uma pessoa se ele estiver no DNA ou for o nome do cliente; senão, diga "nossa equipe", "nossa veterinária" ou reescreva sem o nome.
- A primeira linha é o gancho: até 90 caracteres, faz sentido sozinha (o resto fica atrás do "mais") e não entrega tudo.
- Português do Brasil, falado, no tom do DNA. Parágrafos de 1 a 3 linhas, separados por uma linha em branco.
- Nada de travessão. Nada de asterisco, título ou lista com marcador. Emoji só se combinar com o tom, no máximo 3.
- Feche com UM convite leve ligado ao assunto (salvar, mandar pra alguém, comentar, ou o convite que a própria pessoa fez no vídeo). Sem insistir em venda se o DNA pede isso.
- Não escreva frase de efeito vazia nem explique o óbvio. Se a frase serve pra qualquer vídeo, corte.

Campos: texto = a legenda completa (400 a 900 caracteres). curta = versão de até 220 caracteres, que funciona sozinha. hashtags = 3 a 5, específicas do assunto e do nicho, sem genéricas como #reels ou #viral, só a palavra, sem o #."""
ESQUEMA = {'type': 'object', 'additionalProperties': False, 'required': ['texto', 'curta', 'hashtags'],
           'properties': {'texto': {'type': 'string'}, 'curta': {'type': 'string'}, 'hashtags': {'type': 'array', 'items': {'type': 'string'}}}}
CAMPOS_DNA = ('tom', 'essencia', 'evitar', 'storytelling', 'ganchos', 'legenda_post')      # legenda_post: regras só da legenda, se um dia o cliente tiver
_TRAVA, _ATIVOS = threading.Lock(), set()

def _agora(): return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
def _meta(sb, pid): return sb('GET', f'/rest/v1/projetos?id=eq.{pid}&select=original_meta')[0]['original_meta'] or {}

def fala(telas):
    """O que a pessoa diz no vídeo pronto, com as correções da legenda e os nomes sensíveis já trocados."""
    return re.sub(r'\s+', ' ', ' '.join(str(w[3] or '') for l in telas.get('legendas') or [] for w in l[3])).strip()

def limpar(r, vocab=None):
    """Garante no código o que não pode depender da IA: sem travessão, sem markdown, sem nome sensível, hashtag limpa e no máximo 5 (limite do Instagram)."""
    import vocabulario
    def txt(t):
        t = re.sub(r'(?m)^[ \t]*[—–]+[ \t]*', '', (t or '').replace('\r', '').replace('**', '').replace('__', ''))
        t = re.sub(r'[ \t]*[—–]+[ \t]*', ', ', re.sub(r'(?<=\d)[ \t]*[—–][ \t]*(?=\d)', ' a ', t))
        t = re.sub(r'(?:\s*#\w+)+\s*$', '', t)                      # hashtag tem campo próprio
        t = '\n'.join(vocabulario.mascarar_texto(re.sub(r'[ \t]+', ' ', l).strip(), vocab) for l in t.split('\n'))      # linha por linha: a troca de nomes junta os espaços
        return re.sub(r'\n{3,}', '\n\n', re.sub(r',\s*,', ',', t)).strip()
    proib = {_chave(t) for t in ((vocab or {}).get('sensiveis') or {}).get('termos') or []}
    tags = [k for k in dict.fromkeys(_chave(h) for h in r.get('hashtags') or []) if k and k not in proib][:5]
    return {'texto': txt(r.get('texto')), 'curta': txt(r.get('curta')), 'hashtags': tags}

def _chave(h): return re.sub(r'[^a-z0-9_]', '', unicodedata.normalize('NFKD', str(h).lower()).encode('ascii', 'ignore').decode())

def exemplos(sb, cliente_id, pid):
    """As últimas legendas que o editor ajustou na mão pra este cliente: a IA aprende o jeito dele."""
    try: L = sb('GET', f'/rest/v1/projetos?cliente_id=eq.{cliente_id}&id=neq.{pid}&original_meta->legenda_post=not.is.null&select=lp:original_meta->legenda_post&order=criado_em.desc&limit=10')
    except Exception as e: print('legenda do post (exemplos):', str(e)[:100], flush=True); return []
    return [x['lp']['texto'] for x in L if (x.get('lp') or {}).get('editada') and x['lp'].get('texto')][:2]

def pedir(proj, cliente, dna, telas, pedido='', atual=None, ex=()):
    """Monta o pedido e chama a IA. Devolve a resposta crua."""
    import plano
    t = telas.get('titulo') or {}
    partes = ['Cliente: ' + ', '.join(x for x in (cliente.get('nome'), cliente.get('segmento')) if x),
              'DNA do cliente:\n' + json.dumps({k: dna[k] for k in CAMPOS_DNA if dna.get(k)}, ensure_ascii=False),
              'Fala do vídeo pronto:\n' + fala(telas)]
    tela = [x for x in (' / '.join(t[k] for k in ('rotulo', 'tema', 'pergunta') if t.get(k)), *(d.get('texto') for d in telas.get('destaques') or [])) if x]
    if tela: partes.append('Escrito na tela: ' + ' | '.join(tela))
    if ex: partes.append('Legendas que o editor aprovou pra este cliente (siga o jeito, não copie o assunto):\n' + '\n---\n'.join(ex))
    if atual: partes.append('Legenda atual, que o editor não quis:\n' + atual)
    if pedido: partes.append('Pedido do editor (vale mais que o estilo acima, mas não autoriza inventar informação): ' + pedido)
    elif atual: partes.append('Faça outra opção, com outro gancho e outro caminho.')
    c = '\n\n'.join(partes)
    return plano._chamar_gpt([SISTEMA], c, ESQUEMA) if plano.IA == 'gpt' else plano._chamar_claude([SISTEMA], c, ESQUEMA, ESFORCO)

def criar(pid, sb, pedido=''):
    """Cria (ou refaz) a legenda e grava no projeto. Devolve o que ficou gravado."""
    import motor, vocabulario
    with _TRAVA:
        if pid in _ATIVOS: raise RuntimeError('a legenda já está sendo criada')
        _ATIVOS.add(pid)
    try:
        n, telas = motor.telas_prontas(pid, sb)
        if len(fala(telas)) < 20: raise RuntimeError('este vídeo não tem fala pra virar legenda')
        proj = sb('GET', f'/rest/v1/projetos?id=eq.{pid}&select=id,titulo,cliente_id')[0]; cid = proj['cliente_id']
        cliente = (sb('GET', f'/rest/v1/clientes?id=eq.{cid}&select=nome,segmento') or [{}])[0]
        dna = (sb('GET', f'/rest/v1/dna_ativo?cliente_id=eq.{cid}&select=dna') or [{}])[0].get('dna') or {}
        velha = _meta(sb, pid).get('legenda_post') or {}
        r = pedir(proj, cliente, dna, telas, pedido.strip()[:500], velha.get('texto'), exemplos(sb, cid, pid))
        nova = {'n': n, **limpar(r, vocabulario.carregar(cid, dna)), 'em': _agora(), 'modelo': r.get('_modelo'), 'uso': r.get('_uso')}
        if not nova['texto']: raise RuntimeError('a IA devolveu a legenda vazia')
        if velha.get('texto'): nova['antes'] = {k: velha[k] for k in ('texto', 'curta', 'hashtags', 'editada') if k in velha}      # dá pra voltar
        m = _meta(sb, pid); m['legenda_post'] = nova; sb('PATCH', f'/rest/v1/projetos?id=eq.{pid}', {'original_meta': m})      # relê: a IA demora e o projeto pode ter mudado
        return nova
    finally:
        with _TRAVA: _ATIVOS.discard(pid)

def marcar(m, n):
    """Chamado antes de gravar o 4K pronto: diz se é pra criar a legenda e já deixa o aviso 'criando' pro app. Não refaz a que já existe pra esta versão nem a que o editor mexeu."""
    import plano
    chave = 'OPENAI_API_KEY' if plano.IA == 'gpt' else 'ANTHROPIC_API_KEY'
    if os.environ.get('BORA_LEGENDA', '1') == '0' or not os.environ.get(chave): return False
    v = m.get('legenda_post') or {}
    if v.get('texto') and (v.get('editada') or v.get('n') == n): return False
    m['legenda_post'] = {**{k: x for k, x in v.items() if k != 'erro'}, 'criando': _agora()}; return True

def em_segundo_plano(pid, sb):
    def roda():
        try: criar(pid, sb)
        except Exception as e:
            traceback.print_exc()
            try:
                m = _meta(sb, pid); v = {k: x for k, x in (m.get('legenda_post') or {}).items() if k != 'criando'}
                m['legenda_post'] = {**v, 'erro': str(e)[:160]}; sb('PATCH', f'/rest/v1/projetos?id=eq.{pid}', {'original_meta': m})
            except Exception as e2: print('legenda do post:', str(e2)[:100], flush=True)
    t = threading.Thread(target=roda, daemon=True); t.start(); return t
