#!/usr/bin/env python3
"""Aplica os textos (ASS) sobre o vídeo HDR original SEM alterar a imagem: o vídeo base é o HDR (HLG, BT.2020, 10 bits)
gerado por render_hdr.py; os textos são renderizados duas vezes (fundo preto e fundo branco) para obter a transparência real,
convertidos de SDR (BT.709) para HLG/BT.2020 no branco de referência (75% do sinal) e sobrepostos.
Uso: python3 render_hdr_texto.py <base_hdr.mp4> <legendas.ass|-> <saida.mp4> [crf=14]
Camadas de imagem: CAMADAS='pasta1:inicio1,pasta2:inicio2' (sequências l%04d.png RGBA); BRILHO_TEXTO ajusta o brilho"""
import sys, os, subprocess, json
import numpy as np

base, ass, out = sys.argv[1], sys.argv[2], sys.argv[3]
crf = sys.argv[4] if len(sys.argv) > 4 else '14'
# brilho dos textos em luz de cena HLG. Branco: 1,0 = 100% do sinal, branco puro (com 0,62 ~ 91% ele ficava cinza ao lado de parede e roupa clara; o editor reprovou em 24/12/2026).
# As outras cores seguem em 0,62, senão estouram. BRILHO_TEXTO manda nos dois (imagens inseridas usam 0,40)
BRILHO = float(os.environ.get('BRILHO_TEXTO', '0.62')); BRANCO = float(os.environ.get('BRILHO_TEXTO', '1.0'))
here = os.path.dirname(os.path.abspath(__file__))
pr = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                                'stream=width,height,r_frame_rate,nb_frames:format=duration', '-of', 'json', base],
                               capture_output=True, text=True).stdout)
st = pr['streams'][0]; W, H = st['width'], st['height']; FR = st['r_frame_rate']
dur = float(pr['format']['duration'])
fontes = os.path.join(here, 'fonts')
# Pedaço (render em paralelo): quadros INI .. INI+NQ-1. Sem as variáveis, processa o vídeo inteiro (como sempre).
INI = int(os.environ.get('BORA_INICIO_Q', '0')); NQ = int(os.environ.get('BORA_N_Q', '0')) or int(round(dur * eval(FR))) - INI
T0 = INI / eval(FR)

CAMADAS = [c.rsplit(':', 1) for c in os.environ.get('CAMADAS', '').split(',') if c]
def leitor(cor):
    args = ['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', f'color=c={cor}:s={W}x{H}:r={FR}:d={dur}']
    fc, ult = [], '0:v'
    for j, (pasta, ini) in enumerate(CAMADAS, 1):
        args += ['-framerate', FR, '-i', os.path.join(pasta, 'l%04d.png')]
        fc.append(f'[{j}:v]setpts=PTS+{float(ini)}/TB[c{j}];[{ult}][c{j}]overlay=eof_action=pass:format=rgb[o{j}]'); ult = f'o{j}'
    if ass not in ('-', ''):
        fc.append(f'[{ult}]subtitles={ass}:fontsdir={fontes}[o99]'); ult = 'o99'
    if not fc: fc.append(f'[{ult}]null[o99]'); ult = 'o99'
    if INI:      # pedaço: monta a linha do tempo inteira e corta no quadro exato (as legendas não aceitam relógio deslocado)
        fc.append(f'[{ult}]trim=start_frame={INI},setpts=PTS-STARTPTS[o100]'); ult = 'o100'
    args += ['-filter_complex', ';'.join(fc), '-map', f'[{ult}]', '-frames:v', str(NQ),
             '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-']
    return subprocess.Popen(args, stdout=subprocess.PIPE)
pb, pw = leitor('black'), leitor('white')
X265 = 'colorprim=bt2020:transfer=arib-std-b67:colormatrix=bt2020nc:range=limited:no-sao=1:no-strong-intra-smoothing=1'
PEDACO = bool(os.environ.get('BORA_N_Q'))
enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', *(['-ss', f'{(INI - 0.5) / eval(FR):.6f}'] if INI else []), '-i', base,
                        '-f', 'rawvideo', '-pix_fmt', 'rgba64le', '-s', f'{W}x{H}', '-r', FR, '-i', '-',
                        '-filter_complex', (__import__('montagem').limpa_croma('0:v', 'bl', ass, W, H, FR, fontes) if H < 1500 and not PEDACO and ass not in ('-', '') else '[0:v]null[bl];') +
                                           '[1:v]scale=out_color_matrix=bt2020:out_range=tv,format=yuva444p10le[o];'
                                           f"[bl][o]overlay=format=yuv420p10:eof_action={'repeat' if PEDACO else 'pass'}[v]",   # pedaço: o vídeo base continua depois do fim do pedaço
                        '-map', '[v]', *(['-an', '-frames:v', str(NQ)] if PEDACO else ['-map', '0:a', '-c:a', 'copy']),
                        *(__import__('codificadores').args_nvenc() if os.environ.get('BORA_HDR_CODEC') == 'nvenc' else    # só intermediários validados
                          ['-c:v', 'libx265', '-preset', os.environ.get('BORA_PRESET', 'medium'), '-crf', crf, '-pix_fmt', 'yuv420p10le', '-x265-params', X265]),
                        '-tag:v', 'hvc1', '-color_primaries', 'bt2020', '-color_trc', 'arib-std-b67', '-colorspace', 'bt2020nc',
                        '-movflags', '+faststart', out], stdin=subprocess.PIPE)

# SDR (BT.709) -> HLG (BT.2020); o branco SDR vai para BRILHO (luz de cena)
M = np.array([[0.6274, 0.3293, 0.0433], [0.0691, 0.9195, 0.0114], [0.0164, 0.0880, 0.8956]], np.float32)
A_, B_, C_ = 0.17883277, 0.28466892, 0.55991073
def hlg(E):
    E = np.clip(E, 0, 1)
    return np.where(E <= 1/12, np.sqrt(3*E), A_*np.log(np.maximum(12*E - B_, 1e-6)) + C_)
LUT = None
n = W * H * 3
vazio = np.zeros((H, W, 4), np.uint16).tobytes()
quadro = np.zeros((H, W, 4), np.uint16)     # reaproveitado: só a área com texto/arte é calculada (fora dela é transparente)
def converte(B, Wt):
    Bf = B.astype(np.float32) / 255; Wf = Wt.astype(np.float32) / 255
    a = np.clip(1 - (Wf - Bf).mean(2), 0, 1)
    cor = np.clip(Bf / np.maximum(a, 1e-4)[..., None], 0, 1)
    lin = cor ** 2.4                                   # BT.1886
    l2020 = lin @ M.T
    if BRANCO != BRILHO: l2020 = l2020 * (BRILHO + (BRANCO - BRILHO) * (lin.min(2) / np.maximum(lin.max(2), 1e-4)) ** 4)[..., None]      # quanto mais neutra a cor, mais perto do branco puro
    else: l2020 = l2020 * BRILHO
    sig = hlg(l2020)
    o = np.empty(B.shape[:2] + (4,), np.uint16)
    o[..., :3] = (sig * 65535).astype(np.uint16); o[..., 3] = (a * 65535).astype(np.uint16)
    return o
PROG = os.environ.get('BORA_PROGRESSO'); feitos = 0     # quadro atual pro app mostrar o avanço
while True:
    b = pb.stdout.read(n); w = pw.stdout.read(n)
    if len(b) < n or len(w) < n: break
    feitos += 1
    if PROG and feitos % 15 == 0:
        with open(PROG, 'w') as fp: fp.write(f'{feitos}\n')
    B = np.frombuffer(b, np.uint8).reshape(H, W, 3); Wt = np.frombuffer(w, np.uint8).reshape(H, W, 3)
    # área com texto ou arte (mesmo escura): linhas e colunas onde o fundo preto não é preto ou o branco não é branco
    lin_ok = (B.reshape(H, -1).max(1) > 0) | (Wt.reshape(H, -1).min(1) < 255)
    if not lin_ok.any():                               # quadro sem texto: overlay totalmente transparente
        enc.stdin.write(vazio); continue
    y0, y1 = np.argmax(lin_ok), H - np.argmax(lin_ok[::-1])
    col_ok = (B[y0:y1].max((0, 2)) > 0) | (Wt[y0:y1].min((0, 2)) < 255)
    x0, x1 = np.argmax(col_ok), W - np.argmax(col_ok[::-1])
    quadro[y0:y1, x0:x1] = converte(B[y0:y1, x0:x1], Wt[y0:y1, x0:x1])
    enc.stdin.write(memoryview(quadro))
    quadro[y0:y1, x0:x1] = 0
enc.stdin.close(); enc.wait(); pb.wait(); pw.wait()
ruins = [(nome, p.returncode) for nome, p in (('codificador', enc), ('camada preta', pb), ('camada branca', pw)) if p.returncode]
if ruins:                                   # nunca entrega vídeo cortado: um processo morto (ex.: falta de memória, código -9) é erro
    sys.exit('processo morto: ' + ', '.join(f'{n} (código {c})' for n, c in ruins))
print('ok', out)
