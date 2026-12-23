"""Biblioteca de assets do Bora Studio (Drive: Bora Claude / Biblioteca / SoundFX e Fontes).

Hoje: efeitos sonoros automáticos (tic e tecla nas palavras que entram nos destaques e no título, whoosh nos cortes de história, pop nos destaques). As fontes ficam catalogadas
(listar_fontes) pra entrar nos estilos de texto por cliente.

Só o VPS fala com o Drive. Cada som é aparado, normalizado (pico fixo) e tem o ponto de impacto medido; o resultado vai pra pasta
do projeto (sfx_whoosh.wav, sfx_pop.wav) e segue no pacote do render, então o Acer não precisa do Drive.

Troca de som: pela aba Biblioteca do app (grava em _biblioteca/config.json) ou por BORA_SFX_WHOOSH e BORA_SFX_POP no bora.env
(pedaço do nome do arquivo no Drive, ex. 'Pop 12'). Vale a escolha do app; sem ela, o env; sem ele, o padrão.
"""
import json, os, re, subprocess, time, urllib.request
import numpy as np
import drive

PASTA = os.environ.get('BORA_BIBLIOTECA_NOME', 'Biblioteca')
CACHE = os.path.join(os.environ.get('BORA_TRABALHO', '/trabalho'), '_biblioteca')
SR = 48000
PADRAO = {'whoosh': os.environ.get('BORA_SFX_WHOOSH', 'Classic, Airy'), 'pop': os.environ.get('BORA_SFX_POP', 'Pop 7'), 'tic': os.environ.get('BORA_SFX_TIC', 'Click 5'),
          'tecla': os.environ.get('BORA_SFX_TECLA', 'Typing 11')}
PALAVRAS = {'whoosh': ('whoosh', 'swoosh'), 'pop': ('pop',), 'tic': ('click', 'clique', 'tick'), 'tecla': ('typing', 'tecla', 'keyboard')}                 # plano B: qualquer arquivo com essas palavras no nome
PICO_DB = {'whoosh': float(os.environ.get('BORA_SFX_WHOOSH_DB', '-18')), 'pop': float(os.environ.get('BORA_SFX_POP_DB', '-15')), 'tic': float(os.environ.get('BORA_SFX_TIC_DB', '-26')),
           'tecla': float(os.environ.get('BORA_SFX_TECLA_DB', '-26'))}   # pico, em dBFS (no tic e na tecla, a força do estalo: ver _forca)
MAX_S = {'whoosh': 1.3, 'pop': 0.6, 'tic': 0.07, 'tecla': 0.07}                                # duração máxima (o resto é cortado, com fade). Tic: só a primeira batida (o clique do mouse faz duas, aperta e solta)
FADE_S = 0.12
# Sons da casa (gravados do CapCut pela equipe): ficam no bucket privado previas/_sons, fora do repositório, que é público. {arquivo: nome na Biblioteca}
CASA = {'camera_1.wav': 'Câmera DSLR.wav', 'camera_2.wav': 'Câmera curta.wav', 'camera_3.wav': 'Câmera Canon 50D.wav', 'clique.wav': 'Clique de botão.wav', 'virada.wav': 'Transição Virada (Remove the opponent).wav',
        'zoom.wav': 'Transição Zoom.wav', 'vento.wav': 'Transição Vento (Fuwa).wav', 'suspense.wav': 'Transição Suspense (Keen).wav'}
# Etapa Som: na palavra principal do título e dos destaques (as de apoio seguem com a tecla). Mais de um marcado: reveza. Câmera e transição ficam FORA daqui (pedido do editor: vira salada).
DESTAQUES = {'tic': ('tic',), 'clique': ('clique',), 'tecla': ('tecla',)}
# Etapa Transições: só nas emendas entre takes que o editor escolheu, uma por uma.
TROCAS = {'virada': ('virada',), 'zoom': ('zoom',), 'vento': ('vento',), 'suspense': ('suspense',), 'camera': ('camera_1', 'camera_2', 'camera_3'), 'ar': ('whoosh',)}
# volume alvo (dB) medido pelo que se ouve no celular, e duração máxima: (dB, corte em Hz, janela em s, máximo em s)
ALVO = {'destaque': (-25.0, 800, 0.01, 0.30), 'troca': (-23.0, 200, 0.05, 1.3)}
def quais(modo):
    """original_meta.sfx -> sons dos destaques. Aceita {destaques: [...]} e os modos antigos 'tic' e 'tic_whoosh'."""
    if isinstance(modo, dict): return [k for k in modo.get('destaques') or [] if k in DESTAQUES]
    return ['tic'] if modo in ('tic', 'tic_whoosh') else []

def _pasta_biblioteca(sub):
    raiz = drive.achar_pasta(PASTA)
    if not raiz: raise RuntimeError(f"a pasta '{PASTA}' não existe dentro de Bora Claude no Drive")
    fid = drive.achar_pasta(sub, raiz)
    if not fid: raise RuntimeError(f"a pasta '{sub}' não existe dentro de '{PASTA}'")
    return fid

def listar(sub):
    """Arquivos de Biblioteca/<sub> no Drive (na SoundFX, mais os sons da casa)."""
    itens = drive.listar_arquivos(_pasta_biblioteca(sub))
    return itens + [{'id': 'casa:' + a, 'nome': n, 'tamanho': 0} for a, n in CASA.items()] if sub == 'SoundFX' else itens

CONFIG = os.path.join(CACHE, 'config.json')

def ler_config():
    try: return json.load(open(CONFIG))
    except Exception: return {}

def gravar_escolha(tipo, fid, nome):
    """Guarda qual arquivo do Drive é o whoosh ou o pop (vale a partir do próximo vídeo)."""
    if tipo not in PADRAO: raise ValueError('tipo de efeito inválido')
    os.makedirs(CACHE, exist_ok=True)
    c = ler_config(); c[tipo] = {'id': fid, 'nome': nome}
    tmp = CONFIG + '.tmp'; json.dump(c, open(tmp, 'w'), ensure_ascii=False); os.replace(tmp, CONFIG)

def escolher(tipo, itens):
    """Arquivo do tipo (whoosh ou pop): o escolhido no app (se ainda existe no Drive); senão o que tem o padrão no nome;
    senão o primeiro com a palavra do tipo (preferindo os mais curtos)."""
    nome = lambda f: f['nome'].lower()
    dele = (ler_config().get(tipo) or {}).get('id')
    achou = [f for f in itens if f['id'] == dele] if dele else []
    if achou: return achou[0]
    itens = [f for f in itens if not f['id'].startswith('casa:')]      # som da casa só entra no lugar do tic, da tecla ou do whoosh se você escolher
    dado = [f for f in itens if PADRAO[tipo].lower() in nome(f)]
    if dado: return dado[0]
    alt = sorted([f for f in itens if any(p in nome(f) for p in PALAVRAS[tipo])], key=lambda f: (f['tamanho'], f['nome']))
    if alt: return alt[0]
    raise RuntimeError(f"não achei um efeito de {tipo} na pasta SoundFX (padrão '{PADRAO[tipo]}')")

def _seguro(nome): return re.sub(r'[^A-Za-z0-9._-]+', '_', nome)

def _cru(f, sub):
    """Baixa (com cache) o arquivo da biblioteca e devolve o caminho local."""
    pasta = os.path.join(CACHE, sub); os.makedirs(pasta, exist_ok=True)
    if f['id'].startswith('casa:'): return _da_casa(f['id'][5:], pasta)
    cru = os.path.join(pasta, f"{f['id'][:8]}_{_seguro(f['nome'])}")
    drive.baixar(f['id'], cru)
    return cru

def _da_casa(arquivo, pasta):
    if arquivo not in CASA: raise PermissionError('esse som não é da casa')
    cru = os.path.join(pasta, 'casa_' + arquivo)
    if not os.path.exists(cru):
        r = urllib.request.Request(os.environ['SUPABASE_URL'].rstrip('/') + '/storage/v1/object/previas/_sons/' + arquivo, headers={'apikey': os.environ['SUPABASE_SECRET']})
        dados = urllib.request.urlopen(r, timeout=60).read(); open(cru + '.tmp', 'wb').write(dados); os.replace(cru + '.tmp', cru)
    return cru

def _decodificar(arq):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', arq, '-vn', '-ac', '2', '-ar', str(SR), '-f', 'f32le', '-'], capture_output=True).stdout
    x = np.frombuffer(raw, np.float32)
    return x[: len(x) // 2 * 2].reshape(-1, 2).copy()

def _forca(x, corte=800, janela=0.01):
    """Volume do trecho de 10 ms mais forte, só de 800 Hz pra cima (é onde o tic se destaca da voz)."""
    m = x.mean(axis=1); m = np.pad(m, (0, max(0, int(janela * SR) - len(m)))); F = np.fft.rfft(m); F[np.fft.rfftfreq(len(m), 1 / SR) < corte] = 0; w = int(janela * SR)
    return float(np.sqrt(np.convolve(np.fft.irfft(F, len(m)) ** 2, np.ones(w) / w).max())) + 1e-9

VOLUMES = {'baixo': -6.0, 'medio': 0.0, 'alto': 5.0}                         # dB em cima do volume padrão (escolha do app, original_meta.sfx_vol)
def processar_casa(origem, destino, uso, extra_db=0.0):
    """Som da casa: iguala pelo que se ouve no celular (não pelo pico), alivia o grave que só empurraria o limitador contra a voz, e grava. Devolve o segundo do impacto (no suspense, o fim da subida: ela termina no corte)."""
    x = _decodificar(origem); alvo, corte, janela, maximo = ALVO[uso]
    if not len(x): raise RuntimeError('efeito sonoro vazio ou ilegível: ' + os.path.basename(origem))
    x = x[:int(maximo * SR)]; F = np.fft.rfft(x, axis=0); fr = np.fft.rfftfreq(len(x), 1 / SR); F *= np.clip((fr / 120.0) ** 2, 0.1, 1.0)[:, None]; x = np.fft.irfft(F, len(x), axis=0)
    x = x * min(10 ** ((alvo + extra_db) / 20) / _forca(x, corte, janela), 10 ** (-6 / 20) / max(1e-6, float(np.abs(x).max())))
    n = len(x); fo, fi = min(int(0.03 * SR), n // 3), min(int(0.003 * SR), n // 3); x[n - fo:] *= np.linspace(1, 0, fo)[:, None]; x[:fi] *= np.linspace(0, 1, fi)[:, None]
    m = x.mean(axis=1); G = np.fft.rfft(m); G[np.fft.rfftfreq(n, 1 / SR) < corte] = 0; suave = np.convolve(np.abs(np.fft.irfft(G, n)), np.ones(480) / 480, mode='same')
    r = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(SR), '-ac', '2', '-i', '-', '-c:a', 'pcm_s24le', destino], input=x.astype(np.float32).tobytes(), capture_output=True)
    if r.returncode: raise RuntimeError('não consegui gravar o efeito sonoro: ' + r.stderr.decode()[-120:])
    return round(float(np.argmax(suave)) / SR, 3)

def processar(origem, destino, tipo, extra_db=0.0):
    """Apara o silêncio do começo, limita a duração (fade no fim), leva o pico a PICO_DB e grava WAV 24 bits estéreo.
    Devolve o segundo (dentro do arquivo gravado) em que o som tem o impacto: é nele que o corte ou destaque acontece."""
    x = _decodificar(origem)
    if not len(x): raise RuntimeError('efeito sonoro vazio ou ilegível: ' + os.path.basename(origem))
    env = np.abs(x).max(axis=1)
    audivel = np.where(env > 10 ** (-55 / 20))[0]
    ini = max(0, int(audivel[0]) - int(0.01 * SR)) if len(audivel) else 0
    if tipo in ('tic', 'tecla'): ini = max(0, int(np.argmax(env > 0.35 * env.max())) - int(0.004 * SR))      # começa na batida, sem o ar da gravação antes
    x = x[ini: ini + int(MAX_S[tipo] * SR)]
    pico = float(np.abs(x).max())
    if pico <= 1e-6: raise RuntimeError('efeito sonoro sem sinal: ' + os.path.basename(origem))
    if tipo in ('tic', 'tecla'):                           # estalo curto: o pico engana (uma tecla some, um bipe grita), então o volume é igualado pelo que se ouve
        x = x * min(10 ** ((PICO_DB[tipo] + extra_db) / 20) / _forca(x), 10 ** (-3 / 20) / pico)
    else: x = x * (10 ** ((PICO_DB[tipo] + extra_db) / 20) / pico)
    n = len(x); fo, fi = min(int((0.025 if tipo in ('tic', 'tecla') else FADE_S) * SR), n // 2), min(int(0.003 * SR), n // 2)
    if fo: x[n - fo:] *= np.cos(np.linspace(0, np.pi / 2, fo))[:, None] ** 2
    if fi: x[:fi] *= np.linspace(0, 1, fi)[:, None]
    suave = np.convolve(np.abs(x).max(axis=1), np.ones(int(0.01 * SR)) / int(0.01 * SR), mode='same')
    pico_s = float(np.argmax(suave)) / SR
    r = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(SR), '-ac', '2', '-i', '-', '-c:a', 'pcm_s24le', destino],
                       input=x.astype(np.float32).tobytes(), capture_output=True)
    if r.returncode: raise RuntimeError('não consegui gravar o efeito sonoro: ' + r.stderr.decode()[-120:])
    return round(pico_s, 3)

def preparar_sfx(pasta_projeto, modo=True, volume=None, trocas=()):
    """Baixa (com cache) e prepara os sons escolhidos; grava na pasta do projeto. trocas: transições usadas nas emendas (chaves de TROCAS). Devolve {nome: {arquivo, pico_s, origem, uso}},
    uso = 'apoio' (tecla), 'destaque:<escolha>', 'troca:<escolha>' ou, nos modos antigos, 'corte' e 'pop'. Um som que falha não derruba os outros; se nenhum der certo, levanta o erro."""
    dest = quais(modo); trocas = [k for k in TROCAS if k in set(trocas)]; extra = VOLUMES.get(volume, 0.0); saida, erro = {}, None
    for uso, escolhas, tabela in (('destaque', dest, DESTAQUES), ('troca', trocas, TROCAS)):
        for k in escolhas:
            for som in tabela[k]:
                if som + '.wav' not in CASA: continue        # tic, tecla e whoosh vêm do Drive, logo abaixo
                try:
                    nome = f'{uso}_{som}'; arq = os.path.join(pasta_projeto, f'sfx_{nome}.wav'); os.makedirs(os.path.join(CACHE, 'sfx'), exist_ok=True)
                    saida[nome] = {'arquivo': os.path.basename(arq), 'pico_s': processar_casa(_da_casa(som + '.wav', os.path.join(CACHE, 'sfx')), arq, uso, extra), 'origem': CASA[som + '.wav'], 'uso': f'{uso}:{k}'}
                except Exception as e: erro = e; print('efeito', som, 'fora:', str(e)[:120], flush=True)
    tipos = {'whoosh': 'corte', 'pop': 'pop'} if modo is True else {**({'tic': 'destaque:tic'} if 'tic' in dest else {}), **({'tecla': 'apoio'} if dest else {}), **({'whoosh': 'corte'} if modo == 'tic_whoosh' else {})}
    if 'ar' in trocas and 'whoosh' not in tipos: tipos['whoosh'] = 'troca:ar'
    try: itens = listar('SoundFX') if tipos else []
    except Exception as e:
        if not saida: raise
        print('Drive fora, sigo com os sons da casa:', str(e)[:120], flush=True); tipos = {}
    for tipo, uso in tipos.items():
        try: f = escolher(tipo, itens)
        except RuntimeError as e:
            if tipo != 'tecla': erro = e                     # sem som de tecla na pasta: o tic faz as duas vezes
            continue
        cru = _cru(f, 'sfx')
        arq = os.path.join(pasta_projeto, f'sfx_{tipo}.wav')
        saida[tipo] = {'arquivo': os.path.basename(arq), 'pico_s': processar(cru, arq, tipo, extra), 'origem': f['nome'], 'uso': uso}
    if 'tecla' in dest and 'tecla' in saida: saida['so_tecla'] = {**saida['tecla'], 'uso': 'destaque:tecla'}      # só typing: a principal leva a mesma tecla das outras
    if erro and not saida: raise erro
    return saida

def listar_fontes():
    """Fontes da biblioteca: [{familia, arquivo, id, tamanho}] (a família sai do nome do arquivo: 'ChamberiText-Bold.otf' -> ChamberiText)."""
    out = []
    for f in listar('Fontes'):
        if not f['nome'].lower().endswith(('.ttf', '.otf')): continue
        out.append({'familia': re.sub(r'(-[^-]*)?\.(ttf|otf)$', '', f['nome'], flags=re.I), 'arquivo': f['nome'], 'id': f['id'], 'tamanho': f['tamanho'],
                    'variavel': 'VariableFont' in f['nome']})
    return out

# ---------- aba Biblioteca do app ----------
_cat = {'quando': 0, 'dados': None}

def catalogo():
    """Lista pro app: sons (com o grupo pelo nome), os escolhidos e as fontes por família. Cache de 60 s."""
    if _cat['dados'] and time.time() - _cat['quando'] < 60: return _cat['dados']
    sons = [{'id': f['id'], 'nome': f['nome'], 'tamanho': f['tamanho']} for f in listar('SoundFX') if f['nome'].lower().endswith(('.mp3', '.wav', '.m4a', '.ogg', '.aac', '.flac'))]
    fontes = {}
    for f in listar_fontes():
        g = fontes.setdefault(f['familia'], {'familia': f['familia'], 'arquivos': 0, 'variavel': False, 'id': f['id'], 'exemplo': f['arquivo']})
        g['arquivos'] += 1; g['variavel'] = g['variavel'] or f['variavel']
        if re.search(r'-regular\.', f['arquivo'], re.I) or not re.search(r'-', f['arquivo']): g['id'], g['exemplo'] = f['id'], f['arquivo']     # prévia com a Regular
    cfg = ler_config()
    ativos = {}
    for tipo in PADRAO:
        try: ativos[tipo] = escolher(tipo, [{'id': x['id'], 'nome': x['nome'], 'tamanho': x['tamanho']} for x in sons])['id']
        except Exception: ativos[tipo] = None
    _cat['dados'] = {'sons': sons, 'escolhidos': ativos, 'fontes': sorted(fontes.values(), key=lambda g: g['familia'].lower())}
    _cat['quando'] = time.time()
    return _cat['dados']

def _achar(fid, itens):
    f = next((x for x in itens if x['id'] == fid), None)
    if not f: raise PermissionError('esse arquivo não está na biblioteca')
    return f

def som_bytes(fid):
    """(bytes, mime) de um som da pasta SoundFX, pra tocar no app."""
    f = _achar(fid, listar('SoundFX'))
    mime = {'mp3': 'audio/mpeg', 'wav': 'audio/wav', 'm4a': 'audio/mp4', 'aac': 'audio/aac', 'ogg': 'audio/ogg', 'flac': 'audio/flac'}.get(f['nome'].rsplit('.', 1)[-1].lower(), 'application/octet-stream')
    return open(_cru(f, 'sfx'), 'rb').read(), mime

def fonte_png(fid, texto='Precisa fazer força pra fazer xixi?'):
    """Imagem PNG com a frase na fonte (creme sobre azul escuro), pra escolher no app."""
    from PIL import Image, ImageDraw, ImageFont
    import io
    f = _achar(fid, [x for x in listar_fontes()])
    arq = _cru({'id': f['id'], 'nome': f['arquivo']}, 'fontes')
    fonte = ImageFont.truetype(arq, 56)
    bb = fonte.getbbox(texto); w, h = bb[2] - bb[0] + 48, bb[3] - bb[1] + 48
    im = Image.new('RGB', (max(w, 200), max(h, 90)), (20, 32, 46)); d = ImageDraw.Draw(im)
    d.text((24 - bb[0], 24 - bb[1]), texto, font=fonte, fill=(236, 226, 211))
    buf = io.BytesIO(); im.save(buf, 'PNG'); return buf.getvalue()
