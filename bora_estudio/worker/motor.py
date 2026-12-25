"""Motor de edição do Bora Studio.
nova_edicao / ajuste: transcreve os originais, a IA monta o plano no DNA do cliente, ffmpeg monta a prévia 480p (HDR do original),
  os textos entram no padrão aprovado e a prévia vai pro app.
final: renderiza de novo a partir dos ORIGINAIS na resolução nativa (4K), com e sem legenda + .srt, num .zip (sem compressão)."""
import glob, json, os, re, shutil, subprocess, time, urllib.request, zlib
import insercoes, montagem, textos

TRAB = os.environ.get('BORA_TRABALHO', '/trabalho')

class Andamento:
    """Porcentagem que anda dentro das etapas longas + previsão do que falta, pela velocidade medida no próprio render.
    passes: [(rótulo, peso, pct_ini, pct_fim)]; peso = tempo relativo por quadro (textos 4K = 1)."""
    def __init__(s, etapa, passes):
        s.etapa, s.passes, s.taxa, s.total = etapa, passes, None, None
    def restante(s, i, feito):
        if not s.taxa or not s.total: return None
        return round(((s.total - feito) * s.passes[i][1] + sum(p[1] for p in s.passes[i + 1:]) * s.total) / s.taxa)
    def inicio(s, i, total):
        s.total = total; nome, _, a, _ = s.passes[i]
        prev = s.restante(i, 0)
        s.etapa(nome, a, **({'previsao_s': prev} if prev else {}))
        ref = []                                       # relógio começa no 1º quadro (não conta a preparação dos cards)
        def cb(frac, feito):
            if not ref: ref[:] = [time.time(), feito]
            el, q = time.time() - ref[0], feito - ref[1]
            if q >= 30 and el >= 8: s.taxa = q / el * s.passes[i][1]           # quadros/s de uma etapa de peso 1
            n, _, a2, b2 = s.passes[i]; prev = s.restante(i, feito)
            s.etapa(n, a2 + int((b2 - a2) * frac), detalhe=f'quadro {feito} de {total}', **({'previsao_s': prev} if prev else {}))
        return cb

def _arquivos(pid, meta):
    arqs = [a['caminho'] for a in (meta.get('arquivos') or []) if os.path.exists(a.get('caminho', ''))]
    return arqs or sorted(glob.glob(os.path.join(TRAB, pid, 'original_*.*')))

def nomes_originais(meta, arqs):
    """Nome que o editor enviou (IMG_1705.MOV) de cada original, na mesma ordem de arqs; o caminho no servidor é original_NN.mov."""
    por = {a.get('caminho'): a.get('nome') for a in (meta.get('arquivos') or []) if a.get('nome')}
    return [por.get(a) or os.path.basename(a) for a in arqs]

def _diagnostico_enquadramento(pid, cli_id, arqs, nomes, papeis, pasta, meta, sb):
    """Fase 1 do enquadramento: mede rostos por take (uma vez por projeto) e guarda o resumo no projeto e a folha de quadros no bucket. Não muda nenhum corte; nunca derruba a edição."""
    try:
        cache = os.path.join(pasta, 'enquadramento_diag2.json')      # v2: a 1ª versão não lia vídeo girado (iPhone) e gravou vazio
        if os.path.exists(cache) or os.environ.get('BORA_DIAG_ENQ', '1') == '0': return
        import enquadramento
        jpg = os.path.join(pasta, 'diag_enquadramento.jpg')
        res = enquadramento.diagnosticar(arqs, nomes, jpg, papeis)
        json.dump(res or [], open(cache, 'w'))
        if not res: return
        if os.path.exists(jpg): _subir(sb, f'{cli_id}/{pid}/diag_enquadramento.jpg', jpg, 'image/jpeg')
        m2 = sb('GET', f'/rest/v1/projetos?id=eq.{pid}&select=original_meta')[0]['original_meta'] or {}
        m2['enquadramento_diag'] = res; sb('PATCH', f'/rest/v1/projetos?id=eq.{pid}', {'original_meta': m2})
    except Exception as e:
        print('diagnóstico de enquadramento:', str(e)[:120], flush=True)

ESTADO_ROSTOS = {}

def medir_rostos(pl, pal, arqs, pasta, etapa=None):
    """Rostos nos takes de fala usados no plano (cache por arquivo): o render usa pra não cortar ninguém no zoom e deixar respiro em cima."""
    if os.environ.get('BORA_ENQUADRAMENTO', '1') == '0': return {}
    try:
        import enquadramento
        G = montagem.indice_global(pal); usados = sorted({G[int(sg['palavra_inicio'])][0] for sg in pl.get('segmentos') or []})
        if etapa: etapa('Olhando onde estão as pessoas em cada take', 34)
        out = {}
        for ai in usados:
            cache = os.path.join(pasta, f'rostos2_{ai + 1:02d}.json')
            if os.path.exists(cache): r = json.load(open(cache))
            else:
                r = enquadramento.rostos_no_tempo(arqs[ai])
                if r: json.dump(r, open(cache, 'w'))                      # vazio não fica guardado: tenta de novo no próximo
            ESTADO_ROSTOS[str(ai)] = {'quadros': len(r), 'com_rosto': sum(1 for _, cs in r if cs), 'erro': '' if r else enquadramento.ULTIMO_ERRO[0][:160]}
            if any(cs for _, cs in r): out[str(ai)] = r
        return out
    except Exception as e:
        print('medir rostos:', str(e)[:120], flush=True); return {}

def _subir(sb, caminho, arq, tipo):
    url = os.environ['SUPABASE_URL'].rstrip('/') + f'/storage/v1/object/previas/{caminho}'
    r = urllib.request.Request(url, data=open(arq, 'rb').read(), method='POST',
                               headers={'apikey': os.environ['SUPABASE_SECRET'], 'Content-Type': tipo, 'x-upsert': 'true'})
    urllib.request.urlopen(r, timeout=600).read()

def _transcricoes(pid, arqs, etapa, vocab=None):
    pal = []
    for i, a in enumerate(arqs, 1):
        etapa(f'Transcrevendo {"o vídeo" if len(arqs) == 1 else f"o vídeo {i} de {len(arqs)}"}', 8 + int(17 * (i - 1) / len(arqs)))
        pal.append(montagem.transcrever(a, os.path.join(TRAB, pid, f'transcricao_{i:02d}.json'), vocab))
    if not any(pal): raise RuntimeError('não encontrei fala nos vídeos enviados')
    return pal

def aplicar_grafia(pal, nomes, meta, pasta):
    """Palavras que o editor corrigiu na tela de aprovação (original_meta.grafia = [{palavra, arquivo, de, para, versao}]): troca só o texto na transcrição
    (os tempos e o áudio não mudam), então plano, legenda, destaques e as próximas versões já nascem certos. Devolve os índices globais trocados na última versão corrigida."""
    itens = (meta or {}).get('grafia') or []
    if not itens: return {}
    G = montagem.indice_global(pal); mudou, feitos = set(), {}
    for c in itens:
        g, de, para = int(c['palavra']), str(c['de']), str(c['para']).strip()
        if not para and not c.get('apagar'): continue                      # apagar: a palavra sai da legenda (a voz continua)
        ok = lambda k: nomes[G[k][0]].casefold() == str(c.get('arquivo', '')).casefold() and pal[G[k][0]][G[k][1]]['w'] in (de, para)
        if not (0 <= g < len(G) and ok(g)):                             # a ordem dos arquivos mudou: procura a mesma palavra no mesmo arquivo, só se for única
            achadas = [k for k in range(len(G)) if ok(k)]
            if len(achadas) != 1: print(f"grafia: não achei '{de}' pra trocar por '{para}'", flush=True); continue
            g = achadas[0]
        ai, k = G[g]
        if pal[ai][k]['w'] != para: pal[ai][k]['w'] = para; mudou.add(ai)
        feitos[g] = int(c.get('versao') or 1)
    for ai in mudou: json.dump(pal[ai], open(os.path.join(pasta, f'transcricao_{ai + 1:02d}.json'), 'w'), ensure_ascii=False)
    return feitos

def aplicar_pedido(pl, meta, n, semente=0, novo=True):
    """O que o editor aprovou nas etapas do app (original_meta.pedido_telas = {para: n, textos, titulo, cores}), sem IA. Vale tanto na versão que só refaz os textos
    quanto na que também passa pela IA (corte): entra por cima do plano pronto. novo=False: plano retomada, já tem tudo."""
    ped = (meta or {}).get('pedido_telas') or {}
    if novo and ped.get('para') == n:
        if ped.get('textos'): textos.aplicar_estilo(pl, ped['textos'], semente)
        t = {k: str(v).strip() for k, v in (ped.get('titulo') or {}).items() if k in ('rotulo', 'tema', 'pergunta')}
        if t:
            if not t.get('tema'): t.pop('tema', None)
            pl['titulo'] = {**(pl.get('titulo') or {}), **t}; pl['usar_titulo'] = bool(pl['titulo'].get('tema'))
        if ped.get('cores'): pl['cores'] = {}                  # a cor escolhida no app manda (a do plano veio de um pedido antigo)
    if novo:
        an = [x for x in (meta or {}).get('animacao') or [] if x in textos.ANIMACOES]
        if an or pl.get('_animacao'): pl['_animacao'] = an      # entradas escolhidas no app (vazio = a de cada estilo); no plano, pra o 4K sair igual
        suas = [c for c in (meta or {}).get('grafia') or [] if int(c.get('versao') or 1) == n]; idx = {int(c['palavra']) for c in suas}
        textos.corrigir_destaques(pl, [(int(c['palavra']), str(c.get('tela') or c['de']), str(c['para'])) for c in suas])
        if idx and pl.get('correcoes'): pl['correcoes'] = [c for c in pl['correcoes'] if str(c.get('palavra')) not in {str(k) for k in idx}]      # a palavra do editor vale mais que a correção da IA
        lista = (meta or {}).get('textos')
        if isinstance(lista, list) and not (ped.get('para') == n and ped.get('textos')): textos.aplicar_estilo(pl, lista, semente)      # destaque novo da IA também segue os estilos escolhidos
        tirados = [(int(a), int(b)) for a, b in (meta or {}).get('sem_destaque') or []]                # frases que o editor quis só na legenda: valem daqui pra frente, até se a IA escolher de novo
        fica = lambda d: not any(int(d['palavra_inicio']) <= b and int(d.get('palavra_fim', d['palavra_inicio'])) >= a for a, b in tirados)
        for k in ('destaques', '_destaques_guardados'):
            if tirados and pl.get(k): pl[k] = [d for d in pl[k] if fica(d)]
    if (meta or {}).get('textos') in ('nenhum', ['nenhum']) and pl.get('destaques'): textos.aplicar_estilo(pl, 'nenhum', semente)
    return pl

def telas_do_video(ro, pl, pal, tokens, tit=None):
    """O que está escrito na tela e quando, pro app mostrar por etapas: legendas [início, fim, coberta por destaque, [[índice, arquivo, palavra da transcrição, palavra na tela]]],
    destaques, título e os momentos dos sons."""
    G = montagem.indice_global(pal); leg = []
    for b in ro.blocos:
        ws = [t for t in tokens if b['i0'] <= t['i'] <= b['i1'] and b['s'] - 0.05 <= t['s'] <= b['e'] + 0.05]
        if ws: leg.append([round(b['s'], 2), round(b['e'], 2), int(bool(b.get('oculto'))), [[t['i'], G[t['i']][0], pal[G[t['i']][0]][G[t['i']][1]]['w'], t['tok']] for t in ws]])
    return {'legendas': leg, 'destaques': [{'i': d['palavra_inicio'], 'f': d.get('palavra_fim', d['palavra_inicio']), 'estilo': d['estilo'], 'texto': ' '.join(x['texto'] for x in d.get('linhas') or [])} for d in pl.get('destaques') or []],
            'titulo': {k: (tit or {}).get(k) or '' for k in ('rotulo', 'tema', 'pergunta')} if tit else None, 'tics': [[round(t, 2), int(f)] for t, f in montagem.escolher_tics(ro.tics, ro.fim)]}

PREFIXOS_IDEIA = re.compile(r'^\s*(gostei|gosto|tipo|algo como|algo assim|ex\.?\s*:|exemplo|sugest|ideia|pode ser|que tal|quero|manter|mantenha|usar|use|comece|come[çc]ar|abrir com|abra com|inspir)', re.I)
def gancho_texto(frase):
    """O que o editor escreveu no campo do gancho: (título EXATO, ideia). Observação ('Gostei do gancho de...', 'tipo...', 'exemplo...') ou texto
    longo é IDEIA (a IA cria o título a partir dela); só o que parece título de verdade (curto, ou inteiro entre aspas) vai pra caixa sem mudar."""
    f = (frase or '').strip()
    if not f: return '', ''
    if PREFIXOS_IDEIA.match(f) or len(f) > 90: return '', f
    m = re.fullmatch(r'[“"«](.+)[”"»]', f)
    return (m.group(1).strip() if m else f), ''

CRF_4K = {'leve': 24, 'alta': 16, 'maxima': 10}          # qualidade do 4K escolhida na aprovação (CRF menor = mais bits = mais fiel)
def crf_4k(meta):
    """CRF do final 4K: o escolhido no app ('qualidade_4k'); sem escolha, BORA_Q4K do bora.env; sem ele, 'alta' (CRF 16)."""
    q = (meta or {}).get('qualidade_4k') or os.environ.get('BORA_Q4K', 'alta')
    return CRF_4K.get(q, CRF_4K['alta'])

CRF_INTER = {24: 14, 16: 11, 10: 8}                       # etapas intermediárias do 4K (trechos, B-roll, cards): quase sem perda quando o final pede qualidade
CAPA_FINAL_S = float(os.environ.get('BORA_CAPA_FINAL_S', '3.5'))               # segundos da capa final (CRM e RQE)
def montar_textos(pl, tokens, dur, cores, pal, vocab=None):
    """Legendas, destaques e título com os tempos da montagem, sem desenhar nada: (Roteiro, plano com os termos trocados, telas pro app). Barato: o servidor usa pra listar as frases."""
    if (vocab or {}).get('sensiveis'):                         # nomes comerciais: na tela viram 'a caneta', 'as canetas' (o áudio não muda)
        import vocabulario
        tokens = vocabulario.mascarar_tokens(tokens, vocab)
        pl = {**pl, 'destaques': [{**d, 'linhas': [{**l, 'texto': vocabulario.mascarar_texto(l.get('texto', ''), vocab)} for l in d.get('linhas', [])]} for d in pl.get('destaques', [])]}
        if pl.get('titulo'): pl['titulo'] = {k: (vocabulario.mascarar_texto(v, vocab) if isinstance(v, str) else v) for k, v in pl['titulo'].items()}
        if (pl.get('_gancho') or {}).get('frase'): pl['_gancho'] = {**pl['_gancho'], 'frase': vocabulario.mascarar_texto(pl['_gancho']['frase'], vocab)}
    ro = textos.Roteiro(tokens, dur, cores.get('leg'), cores.get('dest'), pl.get('_formato') or 'vertical')
    ro.animas = [x for x in pl.get('_animacao') or [] if x in textos.ANIMACOES]
    ro.outros = [d['palavra_inicio'] for d in pl.get('destaques', [])]
    for d in pl.get('destaques', []): ro.destaque(d)           # antes da montagem (e o título também): os efeitos sonoros precisam saber quando cada palavra entra
    g = pl.get('_gancho') or {}; modelo = g.get('template') or 'ia'
    tit = dict(pl.get('titulo') or {})
    if g.get('frase'): tit['frase'] = g['frase']; tit['pergunta'] = g['frase'] if modelo in ('premium', 'ia', *textos.TITULOS_COMPOSTOS) else tit.get('pergunta', '')
    mostrar = modelo != 'nenhum' and (pl.get('usar_titulo') or (modelo != 'ia' and (g.get('frase') or tit.get('tema'))))
    if mostrar and (tit.get('tema') or tit.get('frase') or tit.get('pergunta')):
        s0 = pl['segmentos'][0]; fim1 = [t['e'] for t in tokens if int(s0['palavra_inicio']) <= t['i'] <= int(s0['palavra_fim'])]
        seg1 = max(fim1) if fim1 else 3.0
        ini = max(0.0, min(t['s'] for t in tokens) - 0.1) if montagem.cenas_do(s0)[0] and tokens else 0.0      # abriu com cena sem fala: o título espera a fala, pra não tampar a cena
        ro.titulo(tit, min(max(seg1 - ini + 1.0, 3.0), 5.5), (pl.get('_titulo_modelo') or 'premium') if modelo == 'ia' else modelo, cores.get('caixa'), t0=ini)
    return ro, pl, telas_do_video(ro, pl, pal, tokens, tit if mostrar else None)

def _emendas(telas, pcs, arqs, pl, ro):
    """Põe em telas['cortes'] as emendas entre os takes. Nunca derruba o vídeo nem a lista de frases: se a conta falhar, fica sem a chave (o app pede de novo)."""
    def medida(a):
        try: return montagem.sondar(a)
        except Exception: return 2160, 3840, '', ''              # original fora da pasta: supõe o do iPhone em pé, só pra estimar a força
    try: telas['cortes'] = montagem.emendas(pcs, {i: medida(a) for i, a in enumerate(arqs)}, pl.get('_rostos'), pl.get('_formato') == 'horizontal', ro.na_tela, pl.get('_transicoes'))
    except Exception as e: print('emendas fora:', str(e)[:150], flush=True)
    return telas

ESTADO_TELAS = {}                                         # telas do último render (vai no resultado da prévia)
def _renderizar(pid, pl, arqs, pal, altura, cores, saida_base, etapa=None, faixa=(45, 80), crf_final=24, pasta=None, anda=None, sfx=None, crf_i=14, vocab=None):
    pasta = pasta or os.path.join(TRAB, pid)
    pcs, tokens, dur = montagem.pecas(pl, arqs, pal, pasta)
    if not pcs: raise RuntimeError('o plano não gerou nenhum trecho')
    base = os.path.join(pasta, f'_base_{altura}.mp4'); fmt = pl.get('_formato') or 'vertical'
    a, b = faixa
    prog = (lambda f, txt='Montando o vídeo a partir dos originais': etapa(txt, a + int((b - a) * f))) if etapa else None
    tokens_orig = tokens                                       # a verificação compara com o que foi FALADO; a tela usa os termos trocados
    ro, pl, telas = montar_textos(pl, tokens, dur, cores, pal, vocab)
    ESTADO_TELAS.clear(); ESTADO_TELAS.update(telas)
    lista_sfx = None
    ESTADO_TELAS.update(_emendas(telas, pcs, arqs, pl, ro))
    if sfx:                                                    # efeitos sonoros (opcional por projeto): batidas no título e nos destaques, transição só nas emendas que o editor escolheu
        lista_sfx = []; sons = {}; antigo = {'tic': 'destaque:tic', 'whoosh': 'corte', 'pop': 'pop'}
        sfx = {k: {**e, 'arquivo': os.path.join(pasta, e['arquivo']), 'pico_s': float(e.get('pico_s') or 0)} for k, e in sfx.items() if e and os.path.exists(os.path.join(pasta, e['arquivo']))}
        for k, e in sfx.items(): sons.setdefault(e.get('uso') or antigo.get(k, ''), []).append(k)
        poe = lambda t, k: lista_sfx.append((max(0.0, t - sfx[k]['pico_s']), sfx[k]['arquivo']))
        for t, tipo in montagem.eventos_sfx(pcs, ro.t_destaques, dur):                      # modo antigo (sfx = true)
            for k in sons.get({'whoosh': 'corte'}.get(tipo, tipo), [])[:1]: poe(t, k)
        evs = montagem.batidas(ro.tics, dur, sons)
        if evs:
            fx = os.path.join(pasta, f'_tics_{altura}.wav'); montagem.faixa_batidas(evs, {k: (sfx[k]['arquivo'], sfx[k]['pico_s']) for k in {e[1] for e in evs}}, dur, fx); lista_sfx.append((0.0, fx))
        vez = {}; ts = []
        for e in telas.get('cortes') or []:
            ks = sons.get('troca:' + e['som']) or (sons.get('corte') if e['som'] == 'ar' else None)
            if ks: vez[e['som']] = vez.get(e['som'], -1) + 1; poe(e['t'], ks[vez[e['som']] % len(ks)]); ts.append((e['t'], e['som']))
        print(f'efeitos sonoros: {len(evs)} batidas nos textos, transições: {ts}', flush=True)
    capa = next((x for x in reversed(pl.get('_anexos') or []) if x.get('capa_final') and os.path.exists(x.get('caminho', ''))), None)      # capa final anexada no app
    hdr = montagem.render_base(pcs, arqs, base, altura, crf_i, prog, sfx=lista_sfx or None, capa={'imagem': capa['caminho'], 'dur': CAPA_FINAL_S} if capa else None,
                               rostos=pl.get('_rostos'), formato=fmt)
    if pl.get('broll') and pl.get('_broll_arquivos'):
        if etapa: etapa('Encaixando as cenas de ambiente (B-roll)', a + int((b - a) * 0.9))
        base = montagem.aplicar_broll(base, os.path.join(pasta, f'_broll_{altura}.mp4'), pl, tokens, dur, arqs, altura, pasta, hdr, crf=crf_i, formato=fmt)
    anexos = [x for x in pl.get('_anexos', []) if os.path.exists(x.get('caminho', '')) and not x.get('capa_final')]     # a capa final não entra nas inserções da IA
    if pl.get('insercoes') and anexos:
        cb = anda.inicio(0, montagem.quadros(base)) if anda else (etapa('Encaixando imagens e vídeos anexados', b) if etapa else None)
        base = insercoes.aplicar(base, os.path.join(pasta, f'_ins_{altura}.mp4'), pl, tokens, dur, anexos, pasta, hdr, prog=cb, crf=crf_i)
    if ro.desfoque: base = montagem.desfocar(base, os.path.join(pasta, f'_selo_{altura}.mp4'), ro.desfoque, crf_i)
    logo = os.path.join(pasta, pl.get('_logo_selo') or 'logo_cliente.png')    # logo do cliente embaixo do selo de campanha (se existir na pasta do projeto)
    if ro.selos and os.path.exists(logo):
        t0s, t1s = ro.selos[0]; base = montagem.sobrepor_imagem(base, os.path.join(pasta, f'_logo_{altura}.mp4'), logo, t0s + 0.15, t1s, 0.5, *((0.78, 0.26) if fmt == 'horizontal' else (0.635, 0.6)), hdr, crf_i)
    ro.gravar(saida_base)
    return base, hdr, dur + (CAPA_FINAL_S if capa else 0), tokens_orig

def _final_nome(cliente_nome, titulo):
    return ''.join(c for c in f"{cliente_nome}_{titulo}".replace(' ', '_') if c.isalnum() or c in '_-')[:60]

def pacote_transcricao(p, sb):
    """Pacote só de transcrição (pro computador de render), ou None se as transcrições já existem."""
    pid = p['projeto_id']
    proj = (sb('GET', f'/rest/v1/projetos?id=eq.{pid}&select=cliente_id,original_meta') or [{}])[0]
    meta = proj.get('original_meta') or {}
    arqs = _arquivos(pid, meta); pasta = os.path.join(TRAB, pid)
    if not arqs: return None
    falta = [i for i in range(1, len(arqs) + 1) if not os.path.exists(os.path.join(pasta, f'transcricao_{i:02d}.json'))]
    if not falta: return None
    v = (sb('GET', f"/rest/v1/versoes?id=eq.{p.get('versao_id')}&select=numero") or [{'numero': p.get('versao', 1)}])[0]
    return {'projeto_id': pid, 'tipo': 'previa', 'etapa': 'transcricao', 'versao_id': p.get('versao_id'), 'n': v['numero'], 'altura': 854,
            'arquivos': [os.path.basename(a) for a in arqs], 'transcricoes': [], 'plano': None, 'anexos': [],
            'vocabulario': __import__('vocabulario').carregar(proj.get('cliente_id'), (sb('GET', f"/rest/v1/dna_ativo?cliente_id=eq.{proj.get('cliente_id')}&select=dna") or [{}])[0].get('dna'))}

def exigir_takes(arqs, papeis, anexos, textos):
    """Takes de fala que o editor pediu pra entrar no storytelling: o anexo tem o mesmo nome de um original (IMG_1705.mov = IMG_1705.MOV)
    ou o pedido (briefing, último feedback) cita o take. Devolve (índices dos originais, anexos que eram só o mesmo take de novo)."""
    import re
    stems = {i: os.path.splitext(os.path.basename(a))[0].casefold() for i, a in enumerate(arqs) if papeis[i] == 'fala'}      # arqs: nomes dos originais (nomes_originais)
    exig, casados = set(), []
    for x in anexos:
        if x.get('capa_final'): continue
        st = os.path.splitext(str(x.get('nome', '')))[0].casefold()
        for i, s_ in stems.items():
            if st == s_: exig.add(i); casados.append(x)
    txt = ' '.join(t for t in textos if t).casefold()
    for i, s_ in stems.items():
        num = re.sub(r'\D', '', s_)
        if re.search(r'(?<![a-z0-9])' + re.escape(s_) + r'(?![a-z0-9])', txt) or (len(num) >= 3 and re.search(r'(?<!\d)' + num + r'(?!\d)', txt)): exig.add(i)
    return exig, casados

def preparar(p, etapa, sb, correcao=None):
    """Parte leve (fica no VPS): lê o pedido, transcreve (com cache), a IA monta o plano e grava o PACOTE de render.
    O pacote só tem nomes de arquivo relativos à pasta do projeto, então qualquer máquina com os mesmos arquivos renderiza igual."""
    pid, tipo = p['projeto_id'], p['tipo']
    proj = sb('GET', f'/rest/v1/projetos?id=eq.{pid}&select=*')[0]
    meta, cli_id = proj.get('original_meta') or {}, proj['cliente_id']
    cliente = sb('GET', f'/rest/v1/clientes?id=eq.{cli_id}&select=*')[0]
    dna = (sb('GET', f'/rest/v1/dna_ativo?cliente_id=eq.{cli_id}&select=dna') or [{}])[0].get('dna') or {}
    regras = (sb('GET', '/rest/v1/regras_globais?id=eq.1&select=regras') or [{}])[0].get('regras') or {}
    versoes = sb('GET', f'/rest/v1/versoes?projeto_id=eq.{pid}&select=*&order=numero')
    v = next((x for x in versoes if x['id'] == p.get('versao_id')), versoes[-1])
    arqs = _arquivos(pid, meta)
    if not arqs: raise RuntimeError('os vídeos originais não estão no servidor; envie de novo pelo app')
    tx = (dna.get('texto') or {})
    cores = {'leg': (proj.get('cores_texto') or {}).get('leg') or tx.get('legenda') or '#FFFFFF',
             'dest': (proj.get('cores_texto') or {}).get('dest') or tx.get('destaque') or '#FFFFFF',      # sem cor escolhida: branco puro, igual ao app
             'caixa': (proj.get('cores_texto') or {}).get('caixa') or tx.get('caixa') or '#1E2A47'}
    pasta = os.path.join(TRAB, pid); os.makedirs(pasta, exist_ok=True)
    etapa('Lendo o pedido', 5)
    import plano as _pl; _pl.VOZES.update(f0=None, limiar=None)           # vozes medidas são deste projeto (zera as do anterior)
    import vocabulario
    vocab = vocabulario.carregar(cli_id, dna)                 # termos do cliente (nomes de remédios, estudos...) pro Whisper
    pal = _transcricoes(pid, arqs, etapa, vocab)
    grafia = aplicar_grafia(pal, nomes_originais(meta, arqs), meta, pasta)      # palavras que o editor corrigiu ao aprovar o roteiro
    montagem.liberar_modelo()                         # memória livre pro render
    pac = {'projeto_id': pid, 'tipo': 'final' if tipo == 'final' else 'previa', 'versao_id': v['id'], 'n': v['numero'], 'cliente_id': cli_id,
           'cores': cores, 'vocabulario': vocab, 'arquivos': [os.path.basename(a) for a in arqs], 'transcricoes': [f'transcricao_{i:02d}.json' for i in range(1, len(arqs) + 1)]}

    if tipo in ('nova_edicao', 'ajuste'):
        # fala x ambiente: escolha do app (papel_usuario) ou pela quantidade de fala; ambiente vira B-roll pra IA (com um quadro de cada)
        info = meta.get('arquivos') or []
        papeis = [montagem.classificar(pal[i], arqs[i], (info[i] if i < len(info) else {}).get('papel_usuario')) for i in range(len(arqs))]
        if all(p == 'ambiente' for p in papeis): papeis = ['fala'] * len(arqs)       # sem nenhuma locução: trata tudo como fala
        brolls = []
        for i, a in enumerate(arqs):
            if papeis[i] == 'ambiente':
                etapa('Separando quadros das cenas de ambiente', 26)
                jpg, tempos = montagem.folha_take(a, os.path.join(pasta, f'broll_{i + 1:02d}_folha.jpg'))
                cache_t = os.path.join(pasta, f'broll_{i + 1:02d}_tremor.json')      # tremor só se já foi medido (medição é feita depois, só nos escolhidos)
                trem = json.load(open(cache_t)) if os.path.exists(cache_t) else None
                if jpg: brolls.append({'n': len(brolls) + 1, 'ai': i, 'nome': (info[i] if i < len(info) else {}).get('nome') or os.path.basename(a),
                                       'dur': montagem.duracao(a), 'jpg': jpg, 'tempos': tempos, 'tremor': trem})
        if info and any((x.get('papel') != papeis[i]) for i, x in enumerate(info[:len(papeis)])):
            m2 = sb('GET', f'/rest/v1/projetos?id=eq.{pid}&select=original_meta')[0]['original_meta'] or {}
            for i, x in enumerate((m2.get('arquivos') or [])[:len(papeis)]): x['papel'] = papeis[i]
            sb('PATCH', f'/rest/v1/projetos?id=eq.{pid}', {'original_meta': m2})
        n = v['numero']
        anterior = None
        ant_arq = os.path.join(pasta, f'plano_v{n - 1}.json')
        if n > 1 and os.path.exists(ant_arq): anterior = json.load(open(ant_arq))
        feedbacks = [(x['numero'], x['feedback']) for x in versoes if x.get('feedback') and x['numero'] < n]
        if correcao:                                      # revisão interna: refaz o plano desta versão com os problemas que a avaliação achou
            atual = os.path.join(pasta, f'plano_v{n}.json')
            if os.path.exists(atual): anterior = json.load(open(atual)); os.replace(atual, os.path.join(pasta, f'plano_v{n}_revisado_{int(time.time())}.json'))
            feedbacks = feedbacks + [(n, correcao)]
        nomes = nomes_originais(meta, arqs)
        _diagnostico_enquadramento(pid, cli_id, arqs, nomes, papeis, pasta, meta, sb)
        exigidos, casados = exigir_takes(nomes, papeis, meta.get('anexos') or [], [meta.get('briefing', '')] + [t for nn, t in feedbacks if nn < n][-1:])
        etapa('A IA está montando o storytelling no DNA do cliente' if not anterior else 'A IA está aplicando o seu ajuste', 28)
        pronto = os.path.join(pasta, f'plano_v{n}.json')
        if os.path.exists(pronto):                     # retomada: reaproveita o plano já pago desta versão
            pl = json.load(open(pronto))
        elif anterior and not correcao and (meta.get('so_formato') or {}).get('para') == n:      # só trocar o formato (ou renderizar de novo com o motor novo): mesma edição, sem chamar a IA
            pl = json.loads(json.dumps(anterior)); pl['nao_feito'] = ''
            copiar_roteiro(pasta, n, pl, (meta.get('so_formato') or {}).get('cenas'))
            capas = [a for a in meta.get('anexos') or [] if a.get('capa_final')]                          # capa final anexada depois: entra sem IA
            if capas: pl['_anexos'] = [a for a in pl.get('_anexos') or [] if not a.get('capa_final')] + capas
            if (meta.get('so_formato') or {}).get('textos'): textos.aplicar_estilo(pl, meta['so_formato']['textos'], zlib.crc32(str(pid).encode()))
            pl['resumo'] = (meta.get('so_formato') or {}).get('resumo') or f"Mesma edição da v{n - 1}, agora em {'horizontal (16:9)' if meta.get('formato') == 'horizontal' else 'vertical (9:16)'}."
        else:
            import plano as plano_ia                   # só o VPS precisa da IA; o render externo não
            g = meta.get('gancho') or {}; exata, ideia = gancho_texto(g.get('frase'))
            tpl = g.get('template')
            pedido_gancho = ''
            if tpl == 'nenhum': pedido_gancho = 'Gancho definido pelo editor: SEM título no gancho (usar_titulo = false).'
            else:
                if tpl in ('premium', 'caixa', 'impacto', 'manuscrito', 'cascata', 'degrade'): pedido_gancho = f'Gancho definido pelo editor: título no template {tpl} (o motor desenha).'
                if exata: pedido_gancho += f' Texto do título EXATO, não altere: "{exata}". Preencha titulo.tema com a palavra-chave dessa frase e escolha a fala de abertura que combina com ela.'
                if ideia: pedido_gancho += (f' Ideia do editor para o gancho (inspiração, NÃO é o texto final do título): "{ideia}". Crie um título curto (até 8 palavras), natural e no tom do cliente a partir dela;'
                                            ' se ela citar uma fala do vídeo, abra com essa fala.')
            sens = (vocab or {}).get('sensiveis') or {}; pedido_sens = ''
            if sens.get('termos'):
                pedido_sens = ('Termos sensíveis (nomes comerciais de medicamentos: ' + ', '.join(sens['termos'][:8]) + '): NÃO use em título, destaque nem palavra solta, e prefira não escolher trechos que só '
                               'citem marca; a legenda troca por termos genéricos. Prefira trechos que falem das medicações como classe e do cuidado com o rim, sem promessa de efeito nem tom de venda.')
            anexos_ia = [a for a in (meta.get('anexos') or []) if not a.get('capa_final') and a not in casados]       # o mesmo take de novo não é inserção: é pedido de uso
            if meta.get('formato') == 'horizontal': pedido_sens += ' FORMATO: este vídeo sai em HORIZONTAL 16:9 (não é Reels em pé). A imagem gravada aparece quase inteira; prefira os quadros total, aberto e medio, e poucos destaques.'
            pedido_sens += (' ' + avaliacao_anterior(meta, n)) if n > 1 and not correcao else ''
            mt = marcas_texto(meta, nomes, pal)
            if mt: pedido_sens += '\n' + mt
            if exigidos: pedido_sens += ' O editor pediu que ' + ', '.join(f'o Arquivo {i + 1} ({nomes[i]})' for i in sorted(exigidos)) + ' ENTRE no storytelling, com falas dele (não como inserção em tela cheia).'
            if any(a.get('capa_final') for a in (meta.get('anexos') or [])): pedido_sens += ' Uma capa final (CRM e RQE) será acrescentada depois do último trecho: o fechamento da fala não precisa citar o CRM.'
            falas = []                                  # quadros dos takes de fala: a IA evita trecho com gente entrando, produto sendo trocado etc.
            for i, a in enumerate(arqs):
                if papeis[i] != 'fala': continue
                try:
                    d_ = montagem.duracao(a); jpg, tempos = montagem.folha_take(a, os.path.join(pasta, f'fala_{i + 1:02d}_folha.jpg'), largura=200, k=min(16, max(6, int(d_ / 2))))
                    if jpg: falas.append({'n': i + 1, 'nome': nomes[i], 'dur': d_, 'jpg': jpg, 'tempos': tempos})
                except Exception as e: print('folha da fala:', str(e)[:100], flush=True)
            pl = None
            if os.environ.get('BORA_TRES_ETAPAS', '1') != '0':      # mapa dos originais -> roteiro validado -> plano de edição (cada um salvo)
                try:
                    pl = tres_etapas(meta, n, pasta, pal, nomes, papeis, arqs, cliente, dna, regras, feedbacks, brolls, falas, exigidos, anexos_ia,
                                     '\n'.join(x for x in (pedido_gancho, pedido_sens.strip()) if x), correcao, etapa, sb, pid, anterior)
                except AguardaAprovacao: raise
                except Exception as e:
                    import traceback; traceback.print_exc(); print('três etapas falhou, usando o plano direto:', str(e)[:150], flush=True); pl = None
            if pl is None and anterior and os.environ.get('BORA_AJUSTE_PONTUAL', '1') != '0' and not any(a.get('versao') == n - 1 for a in anexos_ia):      # ajuste PONTUAL: só muda o que o pedido cita, o resto fica travado
                pedido_aj = correcao or (feedbacks[-1][1] if feedbacks else '')
                sel = selecoes_texto(meta, n, anterior, pal, arqs, pasta)
                if sel: pedido_aj = (pedido_aj + '\n' if pedido_aj else '') + sel
                if pedido_aj.strip():
                    etapa('A IA está ajustando só os trechos pedidos', 28)
                    try:
                        pl = plano_ia.ajustar(pal, nomes, cliente, dna, regras, anterior, pedido_aj, brolls, falas, papeis,
                                              '\n'.join(x for x in (pedido_gancho, pedido_sens.strip()) if x))
                    except Exception as e:
                        print('ajuste pontual falhou, refazendo o plano:', str(e)[:150], flush=True); pl = None
                    if pl is not None and exigidos:
                        G_ = montagem.indice_global(pal)
                        if set(exigidos) - {G_[int(sg['palavra_inicio'])][0] for sg in pl['segmentos']}: pl = None
            if pl is None:
                pl = plano_ia.gerar(pal, nomes, cliente, dna, regras, '\n'.join(x for x in (meta.get('briefing', ''), pedido_gancho, pedido_sens.strip()) if x), anterior, feedbacks, anexos_ia, papeis, brolls, exigidos=exigidos, falas=falas)
        pl['_marcas'] = onde_entraram({**pl, '_broll_arquivos': [b['ai'] for b in brolls]}, meta, nomes, pal, arqs, pasta)
        pl['_anexos'] = [a for a in (meta.get('anexos') or []) if a not in casados]; pl['_exigidos'] = [nomes[i] for i in sorted(exigidos)]; pl['_exigidos_i'] = sorted(exigidos)
        if not os.path.exists(pronto) and '_titulo_modelo' not in pl:      # plano novo ganha as composições variadas; ajuste segue o estilo da versão anterior (projeto antigo continua no antigo até o editor trocar)
            if (anterior or {}).get('_titulo_modelo'): pl['_titulo_modelo'] = anterior['_titulo_modelo']
            elif not anterior: textos.aplicar_estilo(pl, meta.get('textos'), zlib.crc32(str(pid).encode()))
        aplicar_pedido(pl, meta, n, zlib.crc32(str(pid).encode()), novo=not os.path.exists(pronto))
        pl['_gancho'] = {**(meta.get('gancho') or {}), 'frase': gancho_texto((meta.get('gancho') or {}).get('frase'))[0]}   # template e título EXATO (observação do editor não vira título)
        pl['correcoes'] = [c for c in pl.get('correcoes') or [] if grafia.get(int(c['palavra']) if str(c.get('palavra', '')).isdigit() else -1) != n]      # a palavra do editor manda sobre a grafia da IA
        pl['_transicoes'] = meta.get('transicoes') or []        # escolhidas na etapa Transições; ficam no plano: o 4K sai com as mesmas da prévia aprovada
        pl['_broll_arquivos'] = [b['ai'] for b in brolls]
        pl['_formato'] = 'horizontal' if meta.get('formato') == 'horizontal' else 'vertical'      # fica no plano: o 4K sai no mesmo formato da prévia aprovada
        escolhidos = {int(b['video']) for b in pl.get('broll') or []}
        if escolhidos: etapa('Medindo a estabilidade das cenas escolhidas', 30)
        for b in brolls:                               # mede o tremor só dos takes que a IA escolheu (cache pros ajustes)
            if b['n'] in escolhidos and b['tremor'] is None:
                b['tremor'] = montagem.tremor_por_segundo(arqs[b['ai']], os.path.join(pasta, f"broll_{b['ai'] + 1:02d}_tremor.json"))
        pl['_broll_tremor'] = [b['tremor'] for b in brolls]
        ESTADO_ROSTOS.clear(); pl['_rostos'] = medir_rostos(pl, pal, arqs, pasta, etapa)
        try:                                              # o que o enquadramento conseguiu medir (aparece no projeto, pra conferir)
            m3 = sb('GET', f'/rest/v1/projetos?id=eq.{pid}&select=original_meta')[0]['original_meta'] or {}
            m3[f'enquadramento_v{n}'] = {nomes[int(k)] if int(k) < len(nomes) else k: v for k, v in ESTADO_ROSTOS.items()}; sb('PATCH', f'/rest/v1/projetos?id=eq.{pid}', {'original_meta': m3})
        except Exception as e: print('estado do enquadramento:', str(e)[:100], flush=True)
        json.dump(pl, open(os.path.join(pasta, f'plano_v{n}.json'), 'w'), ensure_ascii=False, indent=1)
        novas = {k: v for k, v in {'leg': (pl.get('cores') or {}).get('legenda', ''), 'dest': (pl.get('cores') or {}).get('destaque', '')}.items()
                 if re.fullmatch(r'#[0-9A-Fa-f]{6}', (v or '').strip())}
        if novas:                                       # cor pedida no feedback vale desta versão em diante
            cores.update(novas)
            sb('PATCH', f'/rest/v1/projetos?id=eq.{pid}', {'cores_texto': {**(proj.get('cores_texto') or {}), **novas}})
        pac.update({'plano': f'plano_v{n}.json', 'altura': 854})
    elif tipo == 'final':
        planos = sorted((x for x in glob.glob(os.path.join(pasta, 'plano_v*.json')) if re.fullmatch(r'plano_v\d+\.json', os.path.basename(x))), key=lambda x: int(re.search(r'_v(\d+)\.json$', x).group(1)))   # ignora as cópias plano_vN_rodadaK.json
        if not planos: raise RuntimeError('não encontrei o plano aprovado deste projeto')
        pl = json.load(open(planos[-1]))
        if not pl.get('_anexos') and meta.get('anexos'):
            pl['_anexos'] = meta['anexos']; json.dump(pl, open(planos[-1], 'w'), ensure_ascii=False, indent=1)
        w, h = montagem.sondar(arqs[0])[:2]
        altura = min(max(w, h), 3840); altura -= altura % 2
        pac.update({'plano': os.path.basename(planos[-1]), 'altura': altura, 'nome': _final_nome(cliente['nome'], proj['titulo'])})
        pac['crf_final'] = crf_4k(meta)                  # o Acer só obedece: quem decide a qualidade é o servidor
    else:
        raise RuntimeError('tipo de pedido desconhecido: ' + tipo)
    pac['anexos'] = [os.path.basename(a['caminho']) for a in (pl.get('_anexos') or []) if os.path.exists(a.get('caminho', '')) or
                     os.path.exists(os.path.join(pasta, os.path.basename(a.get('caminho', ''))))]
    pac['cores'] = cores
    trocas = {t[2] for t in pl.get('_transicoes') or [] if t[2]}
    if meta.get('sfx') or trocas:                         # sons nos destaques e transições nas emendas
        try:
            import biblioteca
            pac['sfx'] = biblioteca.preparar_sfx(pasta, meta.get('sfx') or {}, meta.get('sfx_vol'), trocas)
        except Exception as e:                            # sem Drive ou sem a pasta: o vídeo sai igual, sem os sons
            print('efeitos sonoros indisponíveis, segue sem eles:', e, flush=True); pac['sfx'] = None; pac['sfx_aviso'] = str(e)[:150]
    json.dump(pac, open(os.path.join(pasta, f"pacote_{pac['tipo']}_v{pac['n']}.json"), 'w'), ensure_ascii=False, indent=1)
    return pac

def renderizar(pac, etapa, pasta=None):
    """Parte pesada (VPS ou render externo): só ffmpeg, a partir dos arquivos da pasta. Não fala com o banco.
    Devolve o resultado: arquivos gerados (nomes na pasta), duração e a verificação da prévia."""
    pid = pac['projeto_id']; pasta = pasta or os.path.join(TRAB, pid)
    arqs = [os.path.join(pasta, a) for a in pac['arquivos']]
    pal = [json.load(open(os.path.join(pasta, t))) for t in pac['transcricoes']]
    pl = json.load(open(os.path.join(pasta, pac['plano'])))
    pl['_anexos'] = [{**a, 'caminho': os.path.join(pasta, os.path.basename(a.get('caminho', '')))} for a in (pl.get('_anexos') or [])]
    cores, n = pac['cores'], pac['n']
    if pac['tipo'] == 'previa':
        etapa('Cortando pausas e montando', 40)
        saida_txt = os.path.join(pasta, f'textos_v{n}')
        base, hdr, dur, tokens_v = _renderizar(pid, pl, arqs, pal, 854, cores, saida_txt, etapa, (42, 72), pasta=pasta, sfx=pac.get('sfx'), vocab=pac.get('vocabulario'))
        etapa('Textos, título e destaques', 76)
        previa = os.path.join(pasta, f'previa_v{n}.mp4')
        montagem.aplicar_textos(base, saida_txt + '.ass', previa, hdr, 24)
        etapa('Conferindo a prévia (áudio, palavras, resolução, anexos)', 88)
        import validacao
        n_dest = len(pl.get('destaques') or []) if any(',K,' in l for l in open(saida_txt + '.ass')) else 0
        verif = validacao.verificar(previa, pl, tokens_v, dur, 854, hdr, insercoes.APLICADAS if pl.get('insercoes') else 0, n_dest, vocab=pac.get('vocabulario'), base=base, formato=pl.get('_formato'))
        if pl.get('_exigidos'):
            G = montagem.indice_global(pal); usados = {G[int(sg['palavra_inicio'])][0] for sg in pl['segmentos']}
            faltou = [nm for nm, i in zip(pl['_exigidos'], pl.get('_exigidos_i') or []) if i not in usados]
            verif.insert(-2, {'item': 'Takes pedidos entraram', 'ok': not faltou, 'detalhe': ('todos usados: ' + ', '.join(pl['_exigidos'])) if not faltou else 'ficou de fora: ' + ', '.join(faltou)})
        if (pac.get('vocabulario') or {}).get('sensiveis'):
            sobra = validacao.termos_na_tela(open(saida_txt + '.ass', encoding='utf-8').read(), pac['vocabulario'])
            verif.insert(-2, {'item': 'Sem nome de produto no texto', 'ok': not sobra, 'detalhe': 'legendas, destaques e título com termos genéricos' if not sobra else 'sobrou na tela: ' + ', '.join(sobra)})
        return {'arquivos': [os.path.basename(previa)], 'dur': dur, 'verif': verif, 'telas': dict(ESTADO_TELAS)}
    altura, nome = pac['altura'], pac['nome']
    etapa('Renderizando o final a partir dos originais', 8)
    fim = os.path.join(pasta, 'final'); os.makedirs(fim, exist_ok=True)
    saida_txt = os.path.join(fim, nome + '_legendas')
    com_ins = bool(pl.get('insercoes') and pl.get('_anexos'))
    # pesos medidos (4K): cards e textos levam tempo parecido por quadro
    passes = ([('Encaixando os cards no 4K', 1.0, 40, 70)] if com_ins else []) + [('Aplicando os textos no 4K', 1.0, 70 if com_ins else 40, 99)]
    anda = Andamento(etapa, passes)
    base, hdr, dur, _ = _renderizar(pid, pl, arqs, pal, altura, cores, saida_txt, etapa, (10, 40), pasta=pasta, anda=anda if com_ins else None, sfx=pac.get('sfx'), vocab=pac.get('vocabulario'), crf_i=CRF_INTER.get(int(pac.get('crf_final') or 24), 14))
    k = 1 if com_ins else 0
    leg = os.path.join(fim, nome + f'_{altura}p_legendado.mp4')    # entrega só a versão legendada (economiza um render 4K)
    montagem.aplicar_textos(base, saida_txt + '.ass', leg, hdr, int(pac.get('crf_final') or 24), prog=anda.inicio(k, montagem.quadros(base)))
    if os.path.exists(saida_txt + '.srt'): os.remove(saida_txt + '.srt')
    etapa('Conferindo o 4K (resolução, HDR e taxa de bits)', 99)
    try:
        import validacao
        verif = validacao.verificar_final(leg, dur, altura, hdr, int(pac.get('crf_final') or 24), pl.get('_formato'))
    except Exception as e:
        verif = [{'item': 'Verificação do 4K', 'ok': None, 'detalhe': 'não verificado: ' + str(e)[:80]}]
    zipf = os.path.join(fim, nome + '_final.zip')
    if os.path.exists(zipf): os.remove(zipf)
    import zipfile                                     # sem compressão (zip -0), funciona igual no Windows
    with zipfile.ZipFile(zipf, 'w', zipfile.ZIP_STORED, allowZip64=True) as z:
        z.write(leg, os.path.basename(leg))
    for x in (base, saida_txt + '.ass'):
        if os.path.exists(x): os.remove(x)
    return {'arquivos': [os.path.relpath(zipf, pasta)], 'dur': dur, 'verif': verif}

def gravar_telas(m, pid, n, telas):
    """Legendas e sons com o tempo, pras etapas do app; só as duas últimas versões, pra não engordar o projeto."""
    m[f'telas_v{n}'] = {**telas, 'arquivos': nomes_originais(m, _arquivos(pid, m))}
    for k in [k for k in m if re.fullmatch(r'telas_v\d+', k) and int(k[7:]) < n - 1]: del m[k]

def telas_prontas(pid, sb):
    """Lista as frases da última prévia de um projeto feito antes das etapas do app: refaz só a conta dos tempos (sem vídeo e sem IA) e guarda."""
    import vocabulario
    proj = sb('GET', f'/rest/v1/projetos?id=eq.{pid}&select=*')[0]; m = proj.get('original_meta') or {}
    n = sb('GET', f'/rest/v1/versoes?projeto_id=eq.{pid}&previa_path=not.is.null&select=numero&order=numero.desc&limit=1')[0]['numero']
    if 'cortes' in (m.get(f'telas_v{n}') or {}): return n, m[f'telas_v{n}']
    pasta = os.path.join(TRAB, pid); arqs = _arquivos(pid, m)
    pl = json.load(open(os.path.join(pasta, f'plano_v{n}.json'))); pal = [json.load(open(os.path.join(pasta, f'transcricao_{i:02d}.json'))) for i in range(1, len(arqs) + 1)]
    dna = (sb('GET', f"/rest/v1/dna_ativo?cliente_id=eq.{proj['cliente_id']}&select=dna") or [{}])[0].get('dna') or {}
    pcs, tokens, dur = montagem.pecas(pl, arqs, pal, pasta); vocab = vocabulario.carregar(proj['cliente_id'], dna)
    ro, pl, telas = montar_textos(pl, tokens, dur, {}, pal, vocab); _emendas(telas, pcs, arqs, pl, ro)
    m = sb('GET', f'/rest/v1/projetos?id=eq.{pid}&select=original_meta')[0]['original_meta'] or {}        # relê: o app pode ter gravado algo nesse meio tempo
    gravar_telas(m, pid, n, telas); sb('PATCH', f'/rest/v1/projetos?id=eq.{pid}', {'original_meta': m})
    return n, m[f'telas_v{n}']

def concluir(pac, res, sb, pasta=None, nota=None):
    """Grava o resultado no banco e no Storage (sempre no VPS). Mesmo efeito de antes da separação."""
    pid, n, cli_id = pac['projeto_id'], pac['n'], pac['cliente_id']; pasta = pasta or os.path.join(TRAB, pid)
    if pac['tipo'] == 'previa':
        pl = json.load(open(os.path.join(pasta, pac['plano'])))
        previa = os.path.join(pasta, res['arquivos'][0])
        caminho = f'{cli_id}/{pid}/v{n}.mp4'; _subir(sb, caminho, previa, 'video/mp4')
        tl = _timeline(previa, pasta, n)                    # faixa com 1 quadro por segundo (timeline do app, pra marcar trechos no ajuste)
        if tl:
            try: _subir(sb, f'{cli_id}/{pid}/v{n}_timeline.jpg', tl['arq'], 'image/jpeg'); tl = {'path': f'{cli_id}/{pid}/v{n}_timeline.jpg', 'n': tl['n'], 'w': tl['w'], 'h': tl['h']}
            except Exception as e: print('timeline:', str(e)[:100], flush=True); tl = None
        sb('PATCH', f"/rest/v1/versoes?id=eq.{pac['versao_id']}", {'status': 'revisao', 'previa_path': caminho, 'resumo': (pl.get('resumo') or f'Versão {n}') + (f" Ainda não aplicado (o motor não faz ainda): {pl['nao_feito']}" if (pl.get('nao_feito') or '').strip() else '')})
        sb('PATCH', f'/rest/v1/projetos?id=eq.{pid}', {'status': 'revisao'})
        m = sb('GET', f'/rest/v1/projetos?id=eq.{pid}&select=original_meta')[0]['original_meta'] or {}
        m.update({'andamento': None, 'progresso': None, 'dur': f"{round(res['dur'])} s", f'validacao_v{n}': res.get('verif')})
        if tl: m[f'timeline_v{n}'] = tl
        if res.get('telas'): gravar_telas(m, pid, n, res['telas'])
        if pl.get('_marcas'): m[f'marcas_v{n}'] = pl['_marcas']
        if pl.get('usar_titulo'): m.update({'rotulo': pl['titulo'].get('rotulo'), 'pergunta': pl['titulo'].get('pergunta')})
        sb('PATCH', f'/rest/v1/projetos?id=eq.{pid}', {'original_meta': m})
        if nota:                                          # nota da revisão interna (a que foi entregue)
            m[f'nota_ia_v{n}'] = nota; sb('PATCH', f'/rest/v1/projetos?id=eq.{pid}', {'original_meta': m})
        return
    zipf = os.path.join(pasta, res['arquivos'][0])
    m = sb('GET', f'/rest/v1/projetos?id=eq.{pid}&select=original_meta')[0]['original_meta'] or {}
    m.update({'andamento': None, 'progresso': None, 'final_pronto': True, 'final_zip': zipf, 'final_nome': os.path.basename(zipf),
              'final_mb': round(os.path.getsize(zipf) / 1048576),
              'final_crf': pac.get('crf_final'), 'validacao_final': res.get('verif')})
    try: import legenda_post; escreve = legenda_post.marcar(m, n)
    except Exception as e: print('legenda do post:', str(e)[:100], flush=True); escreve = False
    sb('PATCH', f'/rest/v1/projetos?id=eq.{pid}', {'original_meta': m})
    if escreve: legenda_post.em_segundo_plano(pid, sb)          # o 4K já está entregue: a legenda chega uns segundos depois, sem segurar nada

NOTA_MIN = float(os.environ.get('BORA_NOTA_MIN', '7.5'))     # abaixo disso (ou algum critério abaixo de 6) a prévia volta pra correção antes de chegar ao editor
NOTA_IA = os.environ.get('BORA_NOTA_IA', '0') == '1'            # nota automática da IA: desligada pra economizar (não muda a edição); BORA_NOTA_IA=1 liga de novo
REVISOES = int(os.environ.get('BORA_REVISOES', '0'))           # rodadas de correção automática por versão

def avaliar_previa(pac, res, sb, pasta=None, esperado=()):
    """A nota é só apoio: nunca segura a entrega. Passou de BORA_NOTA_MAX_S (padrão 240 s) sem resposta, a prévia segue sem nota."""
    if not NOTA_IA: return None
    import threading
    box = {}
    def _roda():
        try: box['r'] = _avaliar_previa(pac, res, sb, pasta, esperado)
        except Exception as e: print('nota da IA falhou:', str(e)[:200], flush=True); box['falha'] = str(e)[:200]
    t = threading.Thread(target=_roda, daemon=True); t.start(); t.join(float(os.environ.get('BORA_NOTA_MAX_S', '240')))
    if t.is_alive(): print('nota da IA demorou demais: entregando a prévia sem nota', flush=True); box = {'falha': 'demorou demais'}
    if box.get('falha') and sb:                       # nota paga e perdida não pode passar em silêncio: fica no projeto
        try:
            pid = pac['projeto_id']; m = sb('GET', f'/rest/v1/projetos?id=eq.{pid}&select=original_meta')[0]['original_meta'] or {}
            m[f"nota_falha_v{pac['n']}"] = box['falha']; sb('PATCH', f'/rest/v1/projetos?id=eq.{pid}', {'original_meta': m})
        except Exception as e: print('nota da IA (falha):', str(e)[:100], flush=True)
    return box.get('r')

def _avaliar_previa(pac, res, sb, pasta=None, esperado=()):
    """Nota de 0 a 10 da IA pra prévia (critérios com motivo e problemas com o segundo), ou None se não der pra avaliar."""
    import avaliacao
    pid, n = pac['projeto_id'], pac['n']; pasta = pasta or os.path.join(TRAB, pid)
    previa = os.path.join(pasta, res['arquivos'][0]); pl = json.load(open(os.path.join(pasta, pac['plano'])))
    pal = [json.load(open(os.path.join(pasta, t))) for t in pac['transcricoes']]
    ant = sb('GET', f'/rest/v1/versoes?projeto_id=eq.{pid}&numero=eq.{n - 1}&select=feedback') if n > 1 else []
    meta0 = sb('GET', f'/rest/v1/projetos?id=eq.{pid}&select=original_meta')[0]['original_meta'] or {}
    pedido = ' '.join(x for x in ((ant[0].get('feedback') if ant else '') or '', meta0.get('briefing') or '') if x).strip()
    cli = (sb('GET', f"/rest/v1/clientes?id=eq.{pac['cliente_id']}&select=nome,segmento") or [{}])[0]
    dna = (sb('GET', f"/rest/v1/dna_ativo?cliente_id=eq.{pac['cliente_id']}&select=dna") or [{}])[0].get('dna') or {}
    formato_ = 'FORMATO: horizontal 16:9 pedido pelo editor (não cobre enquadramento vertical). ' if pl.get('_formato') == 'horizontal' else ''
    contexto = formato_ + f"cliente {cli.get('nome')} ({cli.get('segmento') or 'segmento não informado'}). DNA do cliente: " + json.dumps(dna, ensure_ascii=False)[:1800]
    import etapas
    regras = (sb('GET', '/rest/v1/regras_globais?id=eq.1&select=regras') or [{}])[0].get('regras') or {}
    cli2 = (sb('GET', f"/rest/v1/clientes?id=eq.{pac['cliente_id']}&select=*") or [{}])[0]
    return avaliacao.avaliar(previa, pl, pal, pedido, res.get('verif'), pasta, contexto, esperado, livro=etapas.livro(cli2, dna, regras))

def _timeline(previa, pasta, n, w=96):
    """Uma imagem com 1 quadro por segundo lado a lado (SDR só pra mostrar no app)."""
    try:
        dur = montagem.duracao(previa); k = max(1, min(120, int(dur))); W_, H_ = montagem.sondar(previa)[:2]; w = 160 if W_ > H_ else w; h = round(w * H_ / W_ / 2) * 2 if W_ > H_ else round(w * 16 / 9 / 2) * 2
        arq = os.path.join(pasta, f'timeline_v{n}.jpg')
        tm = 'zscale=t=linear:npl=1000,format=gbrpf32le,zscale=p=bt709,tonemap=hable,zscale=t=bt709:m=bt709:r=tv,format=yuv420p,'
        for t_ in (tm, ''):
            r = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', previa, '-vf', f'fps=1,{t_}scale={w}:{h},tile={k}x1', '-frames:v', '1', '-q:v', '5', arq], capture_output=True)
            if r.returncode == 0 and os.path.exists(arq): return {'arq': arq, 'n': k, 'w': w, 'h': h}
    except Exception as e: print('timeline:', str(e)[:100], flush=True)
    return None

TIPOS_MARCA = {'principal': 'FALA PRINCIPAL (tem que entrar)', 'bastidor': 'USAR COMO BASTIDOR (cena de apoio/B-roll ou bastidor no vídeo)', 'considerar': 'CONSIDERAR SE ENCAIXAR (use se melhorar a história)'}

def marcas_texto(meta, nomes, pal):
    """Trechos que o editor marcou nos brutos ao pedir o vídeo ([{arquivo, t0, t1, tipo}] em original_meta.marcas), ligados às palavras."""
    out = []
    G0 = 0; inicio = []
    for pw in pal: inicio.append(G0); G0 += len(pw)
    for k, m in enumerate((meta or {}).get('marcas') or [], 1):
        try: ai = [x.casefold() for x in nomes].index(str(m.get('arquivo', '')).casefold())
        except ValueError: continue
        ws = [inicio[ai] + j for j, w in enumerate(pal[ai]) if w['e'] > float(m['t0']) and w['s'] < float(m['t1'])]
        fala = f"palavras {ws[0]}-{ws[-1]}" if ws else 'sem fala (use a imagem)'
        out.append(f"Marca {k}: Arquivo {ai + 1} ({nomes[ai]}) de {float(m['t0']):.1f} a {float(m['t1']):.1f} s, {fala}: {TIPOS_MARCA.get(m.get('tipo'), m.get('tipo'))}")
    return ('Trechos marcados pelo editor nos brutos (responda cada um no campo marcas; fala principal TEM que entrar; bastidor sem fala vira cena de apoio):\n' + '\n'.join(out)) if out else ''

def onde_entraram(pl, meta, nomes, pal, arqs, pasta):
    """Pra cada trecho marcado: se entrou na prévia e em que segundo, ou o motivo de ter ficado de fora."""
    marcas = (meta or {}).get('marcas') or []
    if not marcas: return []
    try: _, tokens, _ = montagem.pecas(pl, arqs, pal, pasta)
    except Exception as e: print('marcas:', str(e)[:100], flush=True); tokens = []
    G = montagem.indice_global(pal); resp = {int(r.get('marca', 0)): r for r in pl.get('marcas') or []}; out = []
    amb = pl.get('_broll_arquivos') or []
    for k, m in enumerate(marcas, 1):
        try: ai = [x.casefold() for x in nomes].index(str(m.get('arquivo', '')).casefold())
        except ValueError: out.append({**m, 'entrou': False, 'motivo': 'arquivo não encontrado no projeto'}); continue
        t0, t1 = float(m['t0']), float(m['t1'])
        tem = [t for t in tokens if G[t['i']][0] == ai and t0 - 0.2 <= pal[ai][G[t['i']][1]]['s'] <= t1 + 0.2]
        onde = min(t['s'] for t in tem) if tem else None
        if onde is None and ai in amb:                     # vídeo sem fala usado como B-roll: entrou se a cena começa dentro do trecho
            vb = amb.index(ai) + 1
            for b in pl.get('broll') or []:
                if int(b.get('video', 0)) == vb and t0 - 0.5 <= float(b.get('inicio_s') or 0) <= t1:
                    sel = [t for t in tokens if int(b['palavra_inicio']) <= t['i'] <= int(b['palavra_fim'])]
                    if sel: onde = min(t['s'] for t in sel); break
        r = resp.get(k) or {}
        out.append({**m, 'entrou': onde is not None, 'tempo_previa': round(onde, 1) if onde is not None else None,
                    'motivo': '' if onde is not None else (r.get('motivo') or 'a IA não explicou')})
    return out

class AguardaAprovacao(Exception):
    """O roteiro foi montado e espera a aprovação do editor: o fluxo para aqui (sem erro) e continua quando ele aprovar."""

def aprovacao_necessaria(meta, anterior, correcao):
    """Aprovação do roteiro obrigatória na primeira versão (padrão); 'edicao_direta' no projeto, ou BORA_APROVAR_ROTEIRO=0, pula."""
    return os.environ.get('BORA_APROVAR_ROTEIRO', '1') != '0' and not (meta or {}).get('edicao_direta') and anterior is None and not correcao

def diagnostico(nomes, papeis, pal, arqs, mapa, rot, limiar, meta):
    """Resumo do que foi REALMENTE medido e identificado no material (sem exemplo fixo): arquivos, tema, estrutura, pontos de atenção."""
    from collections import Counter
    tr = (mapa or {}).get('trechos') or []; por_papel = Counter(t.get('papel') for t in tr); quem = Counter(t.get('quem') for t in tr if t.get('quem'))
    arquivos = []
    for i, a in enumerate(arqs):
        try: d = round(montagem.duracao(a), 1)
        except Exception: d = None
        arquivos.append({'nome': nomes[i], 'papel': papeis[i], 'duracao_s': d, 'palavras': len(pal[i]), 'cor': (meta.get('arquivos') or [{}] * (i + 1))[i].get('cor') if i < len(meta.get('arquivos') or []) else None})
    avisos = []
    if any(x.get('cor') and 'SDR' in x['cor'] for x in arquivos): avisos.append('Os vídeos chegaram em SDR (sem HDR). No iPhone, envie o original: Opções > Atual.')
    if limiar and len(quem) > 1: avisos.append('Parece haver mais de uma pessoa falando (pela altura da voz). Confirme quem é quem: ' + ', '.join(sorted(quem)) + '.')
    deit = pe = 0
    for a in arqs:
        try: w_, h_ = montagem.sondar(a)[:2]
        except Exception: continue
        if w_ > h_: deit += 1
        else: pe += 1
    if deit and meta.get('formato') != 'horizontal': avisos.append('Vídeo gravado em horizontal, mas o formato escolhido é vertical: as laterais serão cortadas. Dá pra trocar o formato depois da prévia.')
    if pe and meta.get('formato') == 'horizontal': avisos.append('Tem vídeo gravado em pé num projeto horizontal: ele será bem cortado em cima e embaixo.')
    n_ruim = sum(1 for t in tr if t.get('qualidade') == 'ruim')
    if n_ruim: avisos.append(f'{n_ruim} trecho(s) com fala pouco limpa (hesitação, frase cortada ou erro). Veja se algum precisa ficar.')
    if por_papel.get('bastidor'): avisos.append(f"{por_papel['bastidor']} trecho(s) parecem bastidor (conversa fora do assunto). Ficam de fora, a menos que você restaure.")
    fim = (rot.get('partes') or [{}])[-1].get('texto', '')
    if fim and fim.rstrip()[-1:] not in '.?!': avisos.append('A última fala do roteiro não termina em frase completa.')
    for pr in rot.get('problemas') or []: avisos.append(pr)
    return {'tema': (mapa or {}).get('tema'), 'ideias_centrais': (mapa or {}).get('ideias_centrais') or [], 'arquivos': arquivos,
            'trechos_por_papel': dict(por_papel), 'quem_pistas': dict(quem), 'vozes_distintas': bool(limiar), 'avisos': avisos,
            'aviso_identidade': 'Quem fala é estimado pela voz e pelo conteúdo; confirme antes de aprovar.' if len(quem) > 1 else ''}

def fora_do_roteiro(mapa, rot):
    """Trechos de fala boa do mapa que NÃO entraram no roteiro (pra restaurar na aprovação)."""
    usados = [(int(p['palavra_inicio']), int(p['palavra_fim'])) for p in rot.get('partes') or []]
    out = []
    for t in (mapa or {}).get('trechos') or []:
        a, b = int(t['palavra_inicio']), int(t['palavra_fim'])
        if t.get('papel') in ('erro', 'repeticao'): continue
        if any(x <= b and a <= y for x, y in usados): continue
        out.append({'palavra_inicio': a, 'palavra_fim': b, 'arquivo': t.get('arquivo'), 'inicio_s': t.get('inicio_s'), 'fim_s': t.get('fim_s'), 'texto': t.get('texto', ''),
                    'papel': t.get('papel'), 'quem': t.get('quem'), 'qualidade': t.get('qualidade')})
    return out

def copiar_roteiro(pasta, n, pl, cenas=None):
    """Versão refeita sem IA (outro formato, ou mais/menos cena sem fala): leva o roteiro junto, pro próximo ajuste partir dele em vez de montar outra história.
    cenas = [{parte, antes_s, depois_s}] pedidas no app: entram no plano e no roteiro."""
    arq = os.path.join(pasta, f'roteiro_v{n - 1}.json'); rot = json.load(open(arq)) if os.path.exists(arq) else None
    for c in cenas or []:
        k = int(c['parte']); novo = {'cena_antes_s': float(c.get('antes_s') or 0), 'cena_depois_s': float(c.get('depois_s') or 0)}
        if 0 <= k < len(pl['segmentos']): pl['segmentos'][k].update(novo)
        if rot and 0 <= k < len(rot.get('partes') or []): rot['partes'][k].update(novo)
    if rot: json.dump(rot, open(os.path.join(pasta, f'roteiro_v{n}.json'), 'w'), ensure_ascii=False, indent=1)

def aplicar_aprovado(rot, aprovado, mapa, palavras, nomes):
    """O roteiro que o editor aprovou (partes na ordem final, com remoções, restaurações e cortes de início/fim) vira o roteiro oficial. Nada é refeito pela IA.
    Cada item traz palavra_inicio/palavra_fim finais; 'de_inicio'/'de_fim' dizem de qual parte original ela veio (pra manter papel e motivo)."""
    atuais = {(int(p['palavra_inicio']), int(p['palavra_fim'])): p for p in rot.get('partes') or []}
    novas = []
    for a in aprovado or []:
        ini, fim = int(a['palavra_inicio']), int(a['palavra_fim'])
        if fim < ini: raise RuntimeError('uma fala aprovada ficou com o fim antes do começo')
        orig = (int(a.get('de_inicio', ini)), int(a.get('de_fim', fim)))
        base = atuais.get(orig) or atuais.get((ini, fim))
        p = dict(base) if base else {'papel': a.get('papel') or 'desenvolvimento', 'motivo': 'restaurada pelo editor'}
        editada = (ini, fim) != orig and base is not None
        p['palavra_inicio'], p['palavra_fim'] = ini, fim
        if a.get('papel'): p['papel'] = a['papel']
        if a.get('cena_antes_s') is not None: p['cena_antes_s'] = float(a['cena_antes_s'])      # segundos de cena sem fala que o editor deixou antes desta fala
        if editada:
            p['editada_pelo_editor'] = True; p['motivo'] = ((p.get('motivo') or '') + ' (corte ajustado pelo editor)').strip()
            p.update(corte_inicio=ini > orig[0], corte_fim=fim < orig[1])      # vizinha de palavra apagada: a folga do corte para nela (montagem.limite_do_corte)
            if fim < orig[1]: p.pop('cena_depois_s', None)
            p.pop('obs_imagem', None)                                     # as observações de imagem eram do intervalo antigo; completar() recalcula
        novas.append(p)
    if not novas: raise RuntimeError('o roteiro aprovado ficou sem nenhuma fala')
    rot = {**rot, 'partes': novas, 'aprovado_pelo_editor': True}
    return etapas_completar(rot, palavras, nomes, mapa)

def etapas_completar(rot, palavras, nomes, mapa):
    import etapas; return etapas.completar(rot, palavras, nomes, mapa)

def _tempos_do(pal, a, b):
    """Começo e fim (s, no original) de cada palavra da fala: o app corta e toca o trecho certo antes de renderizar."""
    try:
        G = montagem.indice_global(pal); a, b = max(0, int(a)), min(len(G) - 1, int(b))
        return [[round(float(pal[G[i][0]][G[i][1]][k]), 2) for k in ('s', 'e')] for i in range(a, b + 1)]
    except Exception: return None

def _palavras_do(pal, a, b):
    """As palavras exatas (índices globais a..b) de uma fala: o app corta por palavra com isso, sem adivinhar pela contagem do texto."""
    try:
        G = montagem.indice_global(pal); a, b = max(0, int(a)), min(len(G) - 1, int(b))
        return [pal[G[i][0]][G[i][1]]['w'] for i in range(a, b + 1)]
    except Exception: return None

def salvar_pausa(pid, n, pasta, meta, nomes, papeis, pal, arqs, mapa, rot, limiar, sb):
    """Guarda diagnóstico, roteiro e trechos de fora no projeto e marca 'aguardando aprovação' (o app mostra a tela de aprovação)."""
    json.dump(rot, open(os.path.join(pasta, f'roteiro_v{n}.json'), 'w'), ensure_ascii=False, indent=1)
    m2 = sb('GET', f'/rest/v1/projetos?id=eq.{pid}&select=original_meta')[0]['original_meta'] or {}
    m2['mapa'] = {'tema': mapa.get('tema'), 'ideias_centrais': mapa.get('ideias_centrais'), 'cenas_sem_fala': mapa.get('cenas_sem_fala') or [],
                  'trechos': [{k: t.get(k) for k in ('papel', 'quem', 'emocao', 'arquivo', 'inicio_s', 'fim_s', 'texto', 'qualidade', 'obs_imagem', 'resumo')} for t in mapa.get('trechos') or []]}
    m2[f'roteiro_v{n}'] = {'ideia_central': rot.get('ideia_central'), 'promessa': rot.get('promessa_da_abertura'), 'par': rot.get('par'), 'validacao': rot.get('validacao'),
                           'problemas': rot.get('problemas') or [], 'bastidores': rot.get('bastidores_considerados') or [], 'melhores': rot.get('melhores_falas') or [],
                           'partes': [{**{k: p.get(k) for k in ('papel', 'palavra_inicio', 'palavra_fim', 'arquivo', 'inicio_s', 'fim_s', 'texto', 'motivo', 'obs_imagem', 'cena_antes_s', 'cena_depois_s')}, 'palavras': _palavras_do(pal, p['palavra_inicio'], p['palavra_fim']), 'tempos': _tempos_do(pal, p['palavra_inicio'], p['palavra_fim'])} for p in rot['partes']],
                           'segundos_estimados': rot.get('segundos')}
    m2[f'diagnostico_v{n}'] = diagnostico(nomes, papeis, pal, arqs, mapa, rot, limiar, meta)
    m2[f'fora_v{n}'] = [{**f, 'palavras': _palavras_do(pal, f['palavra_inicio'], f['palavra_fim']), 'tempos': _tempos_do(pal, f['palavra_inicio'], f['palavra_fim'])} for f in fora_do_roteiro(mapa, rot)]
    try:                                                              # registra se o mapa teve a análise visual do Gemini (pra comparar pré e pós)
        vg = os.path.join(pasta, 'visao_gemini.json')
        if os.path.exists(vg): v_ = json.load(open(vg)); m2['visao_gemini'] = {'modelo': v_.get('modelo'), 'takes': len(v_.get('takes') or {})}
    except Exception: pass
    import etapas
    m2[f'custo_v{n}'] = {'etapas': list(etapas.CUSTO), 'segundos': round(sum(e.get('segundos') or 0 for e in etapas.CUSTO), 1), 'tipo_ajuste': 'novo', 'base': None, 'parcial': True}
    m2['aprovacao'] = {'versao': n, 'estado': 'aguardando', 'desde': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
    m2['andamento'] = 'Aguardando a sua aprovação do roteiro'; m2['progresso'] = None
    sb('PATCH', f'/rest/v1/projetos?id=eq.{pid}', {'original_meta': m2})

def tres_etapas(meta, n, pasta, pal, nomes, papeis, arqs, cliente, dna, regras, feedbacks, brolls, falas, exigidos, anexos_ia, extra, correcao, etapa, sb, pid, anterior=None):
    """Mapa dos originais (uma vez por projeto) -> roteiro com falas literais (validado antes do render) -> plano de edição.
    Ajuste parte da versão escolhida (original_meta.base_ajuste = {para: n, base: k}; padrão a anterior): só texto preserva áudio e cortes;
    outro fechamento ou fala troca só a parte citada e registra o que entrou no lugar."""
    import etapas, plano as plano_ia
    etapas.CUSTO.clear(); t_ini = time.time()
    briefing = meta.get('briefing', '') or ''
    import vozes                                       # quem fala, pelo som (a IA só via o texto e chutava)
    arq_vozes = os.path.join(pasta, 'vozes.json')
    if os.path.exists(arq_vozes): f0 = json.load(open(arq_vozes))
    else:
        f0 = vozes.alturas(arqs, pal) if any(p_ == 'fala' for p_ in papeis) else [[None] * len(pw) for pw in pal]
        json.dump(f0, open(arq_vozes, 'w'))
    plano_ia.VOZES.update(f0=f0, limiar=vozes.separar(f0))
    arq_mapa = os.path.join(pasta, 'mapa.json')
    if os.path.exists(arq_mapa):
        mapa = json.load(open(arq_mapa))
        if meta.get('grafia'):                                # o mapa foi escrito antes da correção: os textos seguem a grafia do editor
            for t in mapa.get('trechos') or []: t['texto'] = etapas.origem(pal, nomes, t['palavra_inicio'], t['palavra_fim'])[3]
    else:
        visao = None
        try:                                                  # os 'olhos': o Gemini assiste a cópias 480p dos takes (desligado por padrão; falhou, segue só com o Claude)
            import gemini
            if gemini.ligado():
                etapa('Etapa 1: assistindo aos vídeos (Gemini)', 24)
                visao = gemini.analisar_projeto(arqs, nomes, papeis, pal, pasta)
                if visao:
                    etapas.CUSTO.extend(visao['usos']); json.dump(visao, open(os.path.join(pasta, 'visao_gemini.json'), 'w'), ensure_ascii=False, indent=1)
        except Exception as e:
            print('gemini: análise visual ignorada:', str(e)[:200], flush=True)
        etapa('Etapa 1: estudando os originais (mapa)', 26)
        mapa = etapas.mapear(pal, nomes, papeis, cliente, dna, regras, briefing, falas, brolls,
                             marcas_texto(meta, nomes, pal) + (('\n\n' + gemini.texto_para_mapa(visao)) if visao else ''))
        etapas.quem_pelo_som(mapa, pal, f0, plano_ia.VOZES['limiar'])
        json.dump(mapa, open(arq_mapa, 'w'), ensure_ascii=False, indent=1)
    # bastidores dos takes de fala viram COBERTURA possível: a imagem cobre um trecho fraco (tremido, mal enquadrado) e a voz continua por baixo
    por_arq = {}
    for t in mapa.get('trechos') or []:
        if t.get('papel') == 'bastidor' and t.get('arquivo') in nomes: por_arq.setdefault(nomes.index(t['arquivo']), []).append(t)
    cobertura = []
    for ai, ts in por_arq.items():
        f = next((x for x in falas if x['n'] == ai + 1), None)
        if not f or any(b.get('ai') == ai for b in brolls): continue
        brolls.append({'n': len(brolls) + 1, 'ai': ai, 'nome': f"{nomes[ai]} (bastidor, só a imagem)", 'dur': f['dur'], 'jpg': f['jpg'], 'tempos': f['tempos'], 'tremor': None})
        cobertura.append(f"B-roll {len(brolls)} = bastidores de {nomes[ai]}, use só estes intervalos como imagem (o som some): " + ', '.join(f"{t['inicio_s']}-{t['fim_s']} s ({t.get('obs_imagem') or t.get('resumo', '')})" for t in ts))
    if cobertura: extra = (extra + '\n' if extra else '') + 'BASTIDOR COMO COBERTURA: quando uma fala boa tem imagem fraca (tremida, mal enquadrada, alguém cortado), cubra só a imagem com um bastidor que combine:\n' + '\n'.join(cobertura)
    ba = meta.get('base_ajuste') or {}
    base = int(ba['base']) if ba.get('para') == n and ba.get('base') else n - 1
    rot_b = os.path.join(pasta, f'roteiro_v{base}.json'); pl_b = os.path.join(pasta, f'plano_v{base}.json')
    if correcao and anterior and os.path.exists(os.path.join(pasta, f'roteiro_v{n}.json')):     # revisão interna: corrige a própria versão
        base, rot_b = n, os.path.join(pasta, f'roteiro_v{n}.json')
    trocas, tipo, resumo_aj = [], 'novo', ''
    if (base == n or n > 1) and os.path.exists(rot_b) and (base == n or os.path.exists(pl_b)) and not any(a.get('versao') == n - 1 for a in anexos_ia):
        rot0, ant = json.load(open(rot_b)), (anterior if base == n else json.load(open(pl_b)))
        pedido = correcao or (feedbacks[-1][1] if feedbacks else '')
        corr = meta.get(f'roteiro_corrigir_v{base}') or []
        if corr: pedido += '\nCorreções no roteiro (índice [k] da lista): ' + '; '.join(f"parte [{c['parte']}]: {c['texto']}" for c in corr)
        sel = selecoes_texto(meta, n, ant, pal, arqs, pasta)
        if sel: pedido += '\n' + sel
        etapa(f'Etapa 2: ajustando o roteiro a partir da v{base}', 28)
        tipo, rot, trocas, resumo_aj = etapas.ajustar_roteiro(rot0, mapa, pal, nomes, papeis, cliente, dna, regras, pedido, interno=bool(correcao))
        etapa('Etapa 3: plano de edição (só o que mudou)', 32)
        extra2 = extra + ('\n' + etapas.texto_roteiro_para_plano(rot) if tipo == 'roteiro' else '')
        pl = plano_ia.ajustar(pal, nomes, cliente, dna, regras, ant, pedido, brolls, falas, papeis, extra2) or plano_ia.gerar(
            pal, nomes, cliente, dna, regras, '\n'.join(x for x in (briefing, extra2) if x), ant, feedbacks, anexos_ia, papeis, brolls, exigidos=exigidos, falas=falas)
        if tipo == 'so_texto':                         # só texto: áudio e cortes exatamente iguais aos da versão escolhida
            pl['segmentos'] = ant['segmentos']; pl['broll'] = ant.get('broll') or []
        elif tipo == 'imagem':                          # imagem: mesmas falas, muda enquadramento/B-roll
            pl = etapas.segmentos_do_roteiro(rot, {**pl, 'segmentos': pl['segmentos']})
        else:
            pl = etapas.segmentos_do_roteiro(rot, pl)
    else:
        precisa = aprovacao_necessaria(meta, anterior, correcao); apr = meta.get('aprovacao') or {}
        rot_arq = os.path.join(pasta, f'roteiro_v{n}.json')
        if precisa and apr.get('versao') == n and os.path.exists(rot_arq):          # já montado antes: não chama a IA de novo
            rot = json.load(open(rot_arq))
            if apr.get('estado') != 'aprovado':
                etapa('Aguardando a sua aprovação do roteiro', None); raise AguardaAprovacao()      # o editor reiniciou no meio da espera: o aviso volta a dizer a verdade
            rot = aplicar_aprovado(rot, meta.get(f'roteiro_aprovado_v{n}'), mapa, pal, nomes)
        else:
            etapa('Etapa 2: roteiro com as falas em sequência', 28)
            pedido = '\n'.join(x for x in (extra, correcao or '') if x)
            rot = etapas.roteirizar(mapa, pal, nomes, papeis, cliente, dna, regras, briefing, pedido, sorted(exigidos), meta.get('modo'))
            if precisa:                                                              # PARA aqui: o editor revisa o diagnóstico e o roteiro antes de qualquer render
                salvar_pausa(pid, n, pasta, meta, nomes, papeis, pal, arqs, mapa, rot, plano_ia.VOZES.get('limiar'), sb)
                raise AguardaAprovacao()
        etapa('Etapa 3: plano de edição', 32)
        pl = plano_ia.gerar(pal, nomes, cliente, dna, regras, '\n'.join(x for x in (briefing, extra, etapas.texto_roteiro_para_plano(rot)) if x),
                            None, feedbacks, anexos_ia, papeis, brolls, exigidos=exigidos, falas=falas)
        pl = etapas.segmentos_do_roteiro(rot, pl)
    u = pl.get('_uso') or {}
    etapas.CUSTO.append({'etapa': 'plano de edição', 'segundos': None, **u, 'entrada': u.get('entrada'), 'saida': u.get('saida'), 'modelo': pl.get('_modelo')})
    rot = etapas.completar(rot, pal, nomes, mapa)
    json.dump(rot, open(os.path.join(pasta, f'roteiro_v{n}.json'), 'w'), ensure_ascii=False, indent=1)
    try:
        rastreio, tempos = rastrear(mapa, rot, pl, pal, arqs, pasta)
        json.dump({'trechos': rastreio, 'tempos': tempos}, open(os.path.join(pasta, f'rastreio_v{n}.json'), 'w'), ensure_ascii=False, indent=1)
    except Exception as e: print('rastreio:', str(e)[:120], flush=True); rastreio, tempos = [], {}
    custo = {'etapas': list(etapas.CUSTO), 'segundos': round(time.time() - t_ini, 1), 'tipo_ajuste': tipo, 'base': base if n > 1 else None}
    pl['_roteiro'] = {'tipo': tipo, 'trocas': trocas, 'resumo_ajuste': resumo_aj}
    try:                                                # as três entregas ficam no projeto (o app mostra e deixa corrigir o roteiro)
        m2 = sb('GET', f'/rest/v1/projetos?id=eq.{pid}&select=original_meta')[0]['original_meta'] or {}
        m2['mapa'] = {'tema': mapa.get('tema'), 'ideias_centrais': mapa.get('ideias_centrais'), 'cenas_sem_fala': mapa.get('cenas_sem_fala') or [],
                      'trechos': [{k: t.get(k) for k in ('papel', 'quem', 'emocao', 'arquivo', 'inicio_s', 'fim_s', 'texto', 'qualidade', 'obs_imagem', 'resumo')} for t in mapa.get('trechos') or []]}
        m2[f'roteiro_v{n}'] = {'ideia_central': rot.get('ideia_central'), 'promessa': rot.get('promessa_da_abertura'), 'validacao': rot.get('validacao'), 'problemas': rot.get('problemas') or [],
                               'bastidores': rot.get('bastidores_considerados') or [], 'melhores': [{**x, 'texto': next((t.get('texto') for t in mapa.get('trechos') or [] if int(t['palavra_inicio']) == int(x['palavra_inicio'])), '')} for x in rot.get('melhores_falas') or []], 'tipo_ajuste': tipo, 'base': custo['base'], 'trocas': trocas,
                               'partes': [{k: p.get(k) for k in ('papel', 'arquivo', 'inicio_s', 'fim_s', 'texto', 'motivo', 'obs_imagem', 'cena_antes_s', 'cena_depois_s')} for p in rot['partes']]}
        if (correcao or (m2.get(f'custo_v{n}') or {}).get('parcial')) and m2.get(f'custo_v{n}'):      # o que veio antes da aprovação (mapa, roteiro, Gemini) e as rodadas da revisão interna somam ao custo da versão
            ant_c = m2[f'custo_v{n}']; custo = {**custo, 'etapas': (ant_c.get('etapas') or []) + custo['etapas'], 'segundos': round((ant_c.get('segundos') or 0) + custo['segundos'], 1)}
        m2[f'custo_v{n}'] = custo
        m2[f'rastreio_v{n}'] = {'trechos': rastreio, 'tempos': tempos}
        sb('PATCH', f'/rest/v1/projetos?id=eq.{pid}', {'original_meta': m2})
    except Exception as e: print('salvar roteiro:', str(e)[:120], flush=True)
    return pl

def rastrear(mapa, rot, pl, pal, arqs, pasta):
    """Caminho de cada trecho do mapa nesta versão: entrou no roteiro? no plano? em que segundo da prévia? Se saiu, em que etapa e por quê.
    Também o tempo retirado (material, escolhido no roteiro, pausas cortadas no render)."""
    import montagem
    def cruza(a, b, lst): return [k for k, x in enumerate(lst) if int(x['palavra_inicio']) <= b and int(x['palavra_fim']) >= a]
    try: _, tokens, dur = montagem.pecas(pl, arqs, pal, pasta)
    except Exception as e: print('rastreio:', str(e)[:100], flush=True); tokens, dur = [], 0
    motivos = {int(x['palavra_inicio']): x.get('motivo', '') for x in (rot.get('melhores_falas') or []) + (rot.get('bastidores_considerados') or []) if not x.get('usou')}
    G = montagem.indice_global(pal); out = []
    for t in (mapa or {}).get('trechos') or []:
        a, b = int(t['palavra_inicio']), int(t['palavra_fim'])
        rp, ps = cruza(a, b, rot.get('partes') or []), cruza(a, b, pl.get('segmentos') or [])
        tk = [x for x in tokens if a <= x['i'] <= b]
        if tk: etapa_, motivo = 'prévia', ''
        elif ps: etapa_, motivo = 'render', 'cortado na montagem (pausa, borda ou palavra fora do trecho)'
        elif rp: etapa_, motivo = 'plano', 'o plano de edição não usou este trecho do roteiro'
        else: etapa_, motivo = 'roteiro', motivos.get(a) or ('erro/repetição' if t.get('papel') in ('erro', 'repeticao') else 'não escolhido pra história')
        out.append({'palavras': [a, b], 'arquivo': t.get('arquivo'), 'inicio_s': t.get('inicio_s'), 'fim_s': t.get('fim_s'), 'texto': t.get('texto', ''), 'papel': t.get('papel'), 'quem': t.get('quem'),
                    'emocao': t.get('emocao'), 'roteiro': [k + 1 for k in rp], 'plano': [k + 1 for k in ps], 'na_previa': round(min(x['s'] for x in tk), 1) if tk else None,
                    'saiu_em': None if tk else etapa_, 'motivo': motivo})
    falado = lambda ws: sum(w['e'] - w['s'] for w in ws)
    material = sum(falado(pw) for pw in pal)
    escolhido = sum(pal[G[b][0]][G[b][1]]['e'] - pal[G[a][0]][G[a][1]]['s'] for a, b in ((int(s['palavra_inicio']), int(s['palavra_fim'])) for s in pl.get('segmentos') or []))
    tempos = {'material_s': round(material, 1), 'escolhido_s': round(escolhido, 1), 'previa_s': round(dur, 1),
              'tirado_roteiro_s': round(max(0, material - escolhido), 1), 'tirado_pausas_s': round(max(0, escolhido - dur), 1)}
    return out, tempos

def selecoes_texto(meta, n, anterior, pal, arqs, pasta):
    """Trechos que o editor marcou na timeline da versão anterior ([{t0, t1, texto}] em original_meta.selecoes_v{n-1}), já ligados às palavras e itens do plano."""
    sels = (meta or {}).get(f'selecoes_v{n - 1}') or []
    if not sels or not anterior: return ''
    try:
        _, tokens, _ = montagem.pecas(anterior, arqs, pal, pasta)
    except Exception as e:
        print('seleções:', str(e)[:100], flush=True); tokens = []
    out = []
    for k, x in enumerate(sels, 1):
        t0, t1 = float(x.get('t0', 0)), float(x.get('t1', 0)); dentro = [t for t in tokens if t['e'] > t0 and t['s'] < t1]
        if dentro:
            a, b = min(t['i'] for t in dentro), max(t['i'] for t in dentro)
            segs = [i for i, sg in enumerate(anterior.get('segmentos') or []) if int(sg['palavra_inicio']) <= b and int(sg['palavra_fim']) >= a]
            brs = [i for i, br in enumerate(anterior.get('broll') or []) if int(br['palavra_inicio']) <= b and int(br['palavra_fim']) >= a]
            dst = [i for i, d in enumerate(anterior.get('destaques') or []) if int(d['palavra_inicio']) <= b and int(d['palavra_fim']) >= a]
            onde = f"palavras {a}-{b} (\"{' '.join(t['tok'] for t in dentro)}\"); segmento(s) {segs}" + (f'; B-roll {brs}' if brs else '') + (f'; destaque(s) {dst}' if dst else '')
        else: onde = 'sem fala nesse intervalo'
        out.append(f"Trecho marcado {k} ({t0:.1f} s a {t1:.1f} s do vídeo): {onde}. Pedido: {x.get('texto', '').strip() or '(ver pedido geral)'}")
    return 'Trechos que o editor marcou na timeline (mexa só nesses):\n' + '\n'.join(out)

def avaliacao_anterior(meta, n):
    """Avaliação da versão anterior (nota da IA por categoria, com motivo e problemas, e a nota do editor) como pedido de melhoria pro ajuste."""
    ia, ed = (meta or {}).get(f'nota_ia_v{n - 1}'), (meta or {}).get(f'nota_editor_v{n - 1}')
    if not ia: return ''
    cats = ' | '.join(f"{k} {c['nota']}: {c['motivo']}" for k, c in (ia.get('criterios') or {}).items() if isinstance(c, dict))
    probs = ' | '.join(f"{round(p['segundo'])} s: {p['problema']}" for p in ia.get('problemas') or [])
    return (f"Avaliação da v{n - 1} por um editor sênior (nota {ia['nota']} de 10" + (f"; o editor deu {ed['nota']}" if ed else '') + f"): {ia.get('motivo', '')} "
            f"Por categoria: {cats}. Problemas: {probs or 'nenhum'}. Neste ajuste, além do pedido do editor (que manda), melhore cada categoria que ficou abaixo de 8, "
            "sem desfazer o que estava bom. Pessoa cortada na borda: quadro 'total'.")

def passou(nota):
    return nota is None or (nota['nota'] >= NOTA_MIN and all(c['nota'] >= 6 for c in nota['criterios'].values()))

def texto_correcao(nota):
    """Pedido de correção pra IA a partir da avaliação interna."""
    fracos = [f"{k}: {c['motivo']}" for k, c in nota['criterios'].items() if c['nota'] < 8]
    dica = ''
    if nota['criterios'].get('enquadramento', {}).get('nota', 10) < 7:
        dica = " Pessoas cortadas na borda: nesses trechos use quadro 'total' (sem zoom), principalmente com duas pessoas no quadro."
    return (f"Revisão interna antes de entregar (nota {nota['nota']}): faça estas mudanças e mantenha todo o resto igual. "
            + ' | '.join(f"{round(p['segundo'])} a {round(p.get('fim', p['segundo']))} s: {p['problema']} -> MUDANÇA: {p.get('mudanca_esperada', '')}" for p in nota['problemas'])
            + ' | ' + ' | '.join(fracos) + dica)

def revisar_e_concluir(p, pac, res, etapa, sb, render):
    """Antes de entregar: a IA dá nota e diz, por trecho, o que falhou e a MUDANÇA esperada. Abaixo do mínimo, corrige só esses trechos (ajuste pontual)
    e a rodada seguinte confere uma a uma se as mudanças aconteceram. Entrega a melhor rodada; se nenhuma resolveu, marca 'Precisa de decisão editorial'
    com os trechos e as opções. render(pac) -> res."""
    pasta = os.path.join(TRAB, pac['projeto_id']); n = pac['n']; rodadas = []; esperado = []
    for k in range(REVISOES + 1):
        if NOTA_IA: etapa('Revisão interna: um editor sênior está conferindo a prévia', 92 if k == 0 else 93)
        nota = avaliar_previa(pac, res, sb, esperado=[f"{round(x['segundo'])} a {round(x.get('fim', x['segundo']))} s: {x.get('mudanca_esperada', '')}" for x in esperado])
        copia_p, copia_v = os.path.join(pasta, f'plano_v{n}_rodada{k}.json'), os.path.join(pasta, f'previa_v{n}_rodada{k}.mp4')
        shutil.copyfile(os.path.join(pasta, pac['plano']), copia_p); shutil.copyfile(os.path.join(pasta, res['arquivos'][0]), copia_v)
        rot_atual = os.path.join(pasta, f'roteiro_v{n}.json')        # o roteiro desta rodada (o app mostra o da rodada entregue)
        if os.path.exists(rot_atual): shutil.copyfile(rot_atual, os.path.join(pasta, f'roteiro_v{n}_rodada{k}.json'))
        try: snap = (sb('GET', f"/rest/v1/projetos?id=eq.{pac['projeto_id']}&select=original_meta")[0]['original_meta'] or {}).get(f'roteiro_v{n}')
        except Exception: snap = None
        rodadas.append((nota['nota'] if nota else -1, k, nota, dict(res), copia_p, copia_v, snap))
        if passou(nota) or k == REVISOES: break
        esperado = [x for x in nota.get('problemas') or [] if x.get('mudanca_esperada')]
        etapa(f"Revisão interna: nota {str(nota['nota']).replace('.', ',')}, corrigindo antes de te enviar ({k + 1}/{REVISOES})", 30)
        pac = preparar(p, etapa, sb, correcao=texto_correcao(nota))
        res = render(pac)
    _, k, nota, res, copia_p, copia_v, snap = max(rodadas, key=lambda r: (r[0], -r[1]))      # empate: a rodada mais antiga (a correção não melhorou)
    shutil.copyfile(copia_p, os.path.join(pasta, pac['plano'])); shutil.copyfile(copia_v, os.path.join(pasta, res['arquivos'][0]))
    rot_k = os.path.join(pasta, f'roteiro_v{n}_rodada{k}.json')
    if os.path.exists(rot_k): shutil.copyfile(rot_k, os.path.join(pasta, f'roteiro_v{n}.json'))
    if snap:                                                      # o roteiro no app é o da rodada que foi entregue
        try:
            m3 = sb('GET', f"/rest/v1/projetos?id=eq.{pac['projeto_id']}&select=original_meta")[0]['original_meta'] or {}
            m3[f'roteiro_v{n}'] = snap; sb('PATCH', f"/rest/v1/projetos?id=eq.{pac['projeto_id']}", {'original_meta': m3})
        except Exception as e: print('roteiro da rodada entregue:', str(e)[:100], flush=True)
    if nota:
        nota = {**nota, 'rodadas': [{'nota': r[0], 'rodada': r[1], 'conferencia': (r[2] or {}).get('conferencia') or []} for r in rodadas], 'entregue': k}
        if not passou(nota):                                   # nenhuma rodada resolveu: o editor decide, com o trecho marcado e as opções
            ult = rodadas[-1][2] or {}
            nao = [c['mudanca'] for c in ult.get('conferencia') or [] if not c.get('aconteceu')]
            nota['decisao_editorial'] = {'trechos': [{'inicio': x['segundo'], 'fim': x.get('fim', x['segundo']), 'problema': x['problema'],
                                                      'mudanca_esperada': x.get('mudanca_esperada', ''), 'opcoes': x.get('opcoes') or []} for x in nota.get('problemas') or []],
                                         'nao_resolvido': nao}
    concluir(pac, res, sb, nota=nota if nota else False)

def executar(p, etapa, sb):
    """Tudo no próprio VPS (o caminho de sempre)."""
    pac = preparar(p, etapa, sb)
    if pac['tipo'] == 'previa': revisar_e_concluir(p, pac, renderizar(pac, etapa), etapa, sb, lambda pc: renderizar(pc, etapa))
    else: concluir(pac, renderizar(pac, etapa), sb)
