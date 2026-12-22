"""Análise visual dos takes pelo Gemini (os 'olhos' do mapa).

O Gemini assiste a uma cópia 480p de cada take (com áudio) e diz: quem aparece, quem fala em cada trecho, o que se vê e o que atrapalha
(pessoa cortada, olhar fora, gente entrando). Isso entra no MAPA como PISTA; os cortes continuam vindo da transcrição e do som, e o roteiro continua com o Claude.

Desligado por padrão: BORA_GEMINI=1 e GEMINI_API_KEY no bora.env. Qualquer falha devolve None e o motor segue só com o Claude (nunca derruba a edição).
O vídeo original nunca sai do servidor: só a cópia 480p."""
import base64, json, os, re, subprocess, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor

BASE = 'https://generativelanguage.googleapis.com/v1beta'
MODELO = os.environ.get('BORA_GEMINI_MODELO', 'gemini-3.8-flash')
MAX_INLINE = 14 * 1024 * 1024            # a requisição aceita ~20 MB; o base64 incha 33%

def ligado():
    return os.environ.get('BORA_GEMINI', '0') == '1' and bool(os.environ.get('GEMINI_API_KEY'))

PROMPT = """Você é assistente de edição de vídeo. Assista ao take inteiro (imagem e áudio), gravado para Reels. Responda SOMENTE com JSON, neste formato:
{"tipo_take": "fala" | "ambiente" | "misto",
 "resumo": "uma frase sobre o que o take mostra",
 "pessoas": [{"id": "A", "descricao": "aparência e posição no quadro", "posicao": "esquerda" | "centro" | "direita"}],
 "trechos": [{"inicio_s": 0.0, "fim_s": 0.0, "quem_fala": "A" | "B" | "ninguem" | "varios", "imagem": "o que se vê", "problema": ""}]}
Regras:
- Tempos em segundos DESTE take, com 1 casa decimal. Trechos de 3 a 12 s, cobrindo o take todo, sem sobreposição.
- quem_fala: só diga uma pessoa quando vir a boca se mexendo junto com a voz. Na dúvida, "varios" ou "ninguem". Não chute pelo conteúdo da fala.
- imagem: quem aparece, enquadramento (aberto, médio, fechado), movimento de câmera, gente entrando ou saindo, produto sendo mostrado ou trocado.
- Quando ninguém fala mas acontece algo (troca de objeto na mão, gesto, reação, produto mostrado), faça um trecho só dessa ação, com o segundo em que ela começa e termina, e quem_fala "ninguem".
- problema (vazio se não houver): pessoa cortada pela borda, olhar fora da câmera, gesto fora do quadro, tremor, gente atravessando, boca fechada com voz de outro.
- Se for um take de ambiente (sem fala), descreva a progressão da cena e o que cada trecho mostra, para servir de B-roll."""


def _copia_480(origem, destino, altura=480, fps=8):
    """Cópia leve pra análise: 480p, poucos quadros por segundo, áudio mono 16 kHz. Tira o HDR (tonemap) só pra o Gemini enxergar cor normal."""
    base = ['ffmpeg', '-v', 'error', '-y', '-i', origem]
    saida = ['-r', str(fps), '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '30', '-c:a', 'aac', '-b:a', '48k', '-ac', '1', '-ar', '16000', '-movflags', '+faststart', destino]
    tone = f'scale=-2:{altura}:flags=fast_bilinear,zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable,zscale=t=bt709:m=bt709:r=tv,format=yuv420p'
    simples = f'scale=-2:{altura}:flags=fast_bilinear,format=yuv420p'
    for vf in (tone, simples):
        r = subprocess.run(base + ['-vf', vf] + saida, capture_output=True, timeout=600)
        if r.returncode == 0 and os.path.exists(destino) and os.path.getsize(destino) > 1000: return destino
    return None


def _transcricao_curta(palavras, limite=6000):
    """Falas com o tempo de cada grupo de palavras, pro Gemini ligar cada fala à pessoa que está falando."""
    linhas, grupo = [], []
    for w in palavras or []:
        grupo.append(w)
        if len(grupo) >= 9 or str(w.get('w', '')).rstrip().endswith(('.', '?', '!')):
            linhas.append(f"[{grupo[0]['s']:.1f}-{grupo[-1]['e']:.1f}] " + ' '.join(x['w'] for x in grupo)); grupo = []
    if grupo: linhas.append(f"[{grupo[0]['s']:.1f}-{grupo[-1]['e']:.1f}] " + ' '.join(x['w'] for x in grupo))
    return '\n'.join(linhas)[:limite]


def _chamar(partes, timeout=300):
    corpo = {'contents': [{'parts': partes}], 'generationConfig': {'responseMimeType': 'application/json', 'temperature': 0.2}}
    req = urllib.request.Request(f'{BASE}/models/{MODELO}:generateContent', data=json.dumps(corpo).encode(),
                                 headers={'Content-Type': 'application/json', 'x-goog-api-key': os.environ['GEMINI_API_KEY']})
    ult = None
    for tentativa in range(2):
        try:
            return json.loads(urllib.request.urlopen(req, timeout=timeout).read())
        except urllib.error.HTTPError as e:
            ult = f'HTTP {e.code}: ' + e.read().decode('utf-8', 'ignore')[:300]
            if e.code not in (429, 500, 502, 503, 504): break
        except Exception as e:
            ult = str(e)[:300]
        time.sleep(4)
    raise RuntimeError(ult or 'sem resposta')


def _json_da_resposta(r):
    txt = ''.join(p.get('text', '') for c in (r.get('candidates') or [])[:1] for p in (c.get('content') or {}).get('parts') or [])
    txt = re.sub(r'^```(?:json)?|```$', '', txt.strip(), flags=re.M).strip()
    return json.loads(txt)


def _limpar(a, duracao):
    """Aceita só o que tem forma de análise; tempos dentro do take; texto curto."""
    out = {'tipo_take': a.get('tipo_take') if a.get('tipo_take') in ('fala', 'ambiente', 'misto') else 'misto', 'resumo': str(a.get('resumo') or '')[:300],
           'pessoas': [], 'trechos': []}
    for p in (a.get('pessoas') or [])[:6]:
        if isinstance(p, dict) and p.get('id'): out['pessoas'].append({'id': str(p['id'])[:4], 'descricao': str(p.get('descricao') or '')[:160], 'posicao': str(p.get('posicao') or '')[:10]})
    for t in (a.get('trechos') or [])[:60]:
        try: i, f = round(float(t['inicio_s']), 1), round(float(t['fim_s']), 1)
        except Exception: continue
        if duracao: i, f = max(0.0, min(i, duracao)), max(0.0, min(f, duracao))
        if f <= i: continue
        out['trechos'].append({'inicio_s': i, 'fim_s': f, 'quem_fala': str(t.get('quem_fala') or 'ninguem')[:12], 'imagem': str(t.get('imagem') or '')[:240], 'problema': str(t.get('problema') or '')[:200]})
    return out


def analisar_take(origem, nome, palavras, pasta, indice):
    """Analisa UM take (com cache em disco: a análise roda uma vez por projeto). Devolve (analise, uso) ou (None, None) se falhar."""
    cache = os.path.join(pasta, f'gemini_{indice}_{MODELO}.json')
    if os.path.exists(cache):
        try: return json.load(open(cache)), None
        except Exception: pass
    t0 = time.time(); prox = os.path.join(pasta, f'gemini_copia_{indice}.mp4')
    try:
        if not _copia_480(origem, prox): raise RuntimeError('não consegui gerar a cópia 480p')
        if os.path.getsize(prox) > MAX_INLINE and not _copia_480(origem, prox, altura=360, fps=5): raise RuntimeError('cópia grande demais')
        if os.path.getsize(prox) > MAX_INLINE: raise RuntimeError('cópia grande demais mesmo em 360p')
        dur = 0.0
        try: dur = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', prox], capture_output=True, text=True, timeout=30).stdout.strip() or 0)
        except Exception: pass
        trans = _transcricao_curta(palavras)
        texto = PROMPT + (f"\n\nTranscrição do áudio deste take (tempos em segundos), pra você ligar cada fala à pessoa que está falando:\n{trans}" if trans else '\n\nEste take não tem fala transcrita.')
        resp = _chamar([{'inline_data': {'mime_type': 'video/mp4', 'data': base64.b64encode(open(prox, 'rb').read()).decode()}}, {'text': texto}])
        analise = _limpar(_json_da_resposta(resp), dur)
        u = resp.get('usageMetadata') or {}
        uso = {'etapa': f'análise visual: {nome}', 'segundos': round(time.time() - t0, 1), 'entrada': u.get('promptTokenCount'),
               'saida': (u.get('candidatesTokenCount') or 0) + (u.get('thoughtsTokenCount') or 0), 'modelo': MODELO}
        json.dump(analise, open(cache, 'w'), ensure_ascii=False, indent=1)
        return analise, uso
    except Exception as e:
        print(f'gemini: falhou em {nome}: {str(e)[:300]}', flush=True)
        return None, None
    finally:
        try: os.remove(prox)
        except OSError: pass


def analisar_projeto(arqs, nomes, papeis, palavras, pasta):
    """Todos os takes (até 3 ao mesmo tempo). Devolve {'takes': {nome: analise}, 'usos': [...]} ou None se nada deu certo ou o Gemini está desligado."""
    if not ligado(): return None
    def um(i):
        a, u = analisar_take(arqs[i], nomes[i], palavras[i] if i < len(palavras) else [], pasta, i)
        return nomes[i], a, u
    with ThreadPoolExecutor(max_workers=3) as ex: res = list(ex.map(um, range(len(arqs))))
    takes = {n: a for n, a, _ in res if a}
    if not takes: return None
    return {'takes': takes, 'usos': [u for _, _, u in res if u], 'modelo': MODELO}


def texto_para_mapa(visao, papeis_por_nome=None):
    """Resumo legível pra entrar no prompt do mapa. Deixa claro que é pista, não ordem de corte."""
    if not visao: return ''
    L = ['ANÁLISE VISUAL (outra IA assistiu ao vídeo; é uma PISTA de quem aparece, quem fala e o que se vê. A transcrição, a voz medida e os tempos do mapa mandam; '
         'use isto pra preencher quem fala, obs_imagem e pra marcar o que atrapalha a imagem. Tempos em segundos de cada take):']
    for nome, a in visao['takes'].items():
        L.append(f"\n[{nome}] {a['tipo_take']}: {a['resumo']}")
        if a['pessoas']: L.append('  Pessoas: ' + '; '.join(f"{p['id']} = {p['descricao']}" + (f" ({p['posicao']})" if p['posicao'] else '') for p in a['pessoas']))
        for t in a['trechos']:
            L.append(f"  {t['inicio_s']:g}-{t['fim_s']:g} s · fala: {t['quem_fala']} · {t['imagem']}" + (f" · ATENÇÃO: {t['problema']}" if t['problema'] else ''))
    return '\n'.join(L)
