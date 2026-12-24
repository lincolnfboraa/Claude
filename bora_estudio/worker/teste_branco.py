"""Branco puro de verdade: mede o miolo da letra depois do vídeo pronto, em SDR e HDR, sobre um fundo laranja (o pior caso: a cor do fundo vazava na legenda). Uso: python3 teste_branco.py"""
import os, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import montagem, textos
AQUI = os.path.dirname(os.path.abspath(__file__)); T = tempfile.mkdtemp(); os.chdir(T); Q = 8
def faz(n, ws, dest, d=None):
    r = textos.Roteiro([{'tok': w, 's': 0.0 + .01 * i, 'e': .3 + .01 * i, 'i': i} for i, w in enumerate(ws.split())], 3, '#FFFFFF', dest)
    if d: r.destaque(d)
    r.gravar(n); return n + '.ass'
def le(arq, w, h, vf, pix): return np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', *arq, '-vf', vf, '-frames:v', '1', '-f', 'rawvideo', '-pix_fmt', pix, '-'], capture_output=True, check=True).stdout, np.uint16 if '10' in pix else np.uint8)
def mede(hdr, h, ass, cor=(255, 255, 255)):
    w = round(h * 9 / 16 / 2) * 2; b = f'b{hdr}{h}{ass}.mp4'; o = 'o' + b; c = (670, 397, 563) if hdr else (600, 300, 650)
    fr = np.concatenate([np.full(w * h, c[0], '<u2'), np.full(w * h // 4, c[1], '<u2'), np.full(w * h // 4, c[2], '<u2')]).tobytes() * Q
    t = ['bt2020', 'arib-std-b67', 'bt2020nc'] if hdr else ['bt709'] * 3
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'yuv420p10le', '-s', f'{w}x{h}', '-r', '30', '-i', '-', '-f', 'lavfi', '-t', '0.26', '-i', 'anullsrc=r=48000', '-c:v', 'libx265', '-preset', 'ultrafast', '-crf', '8',
                    '-x265-params', 'log-level=error', '-pix_fmt', 'yuv420p10le', '-color_primaries', t[0], '-color_trc', t[1], '-colorspace', t[2], '-c:a', 'aac', b], input=fr, check=True)
    montagem.aplicar_textos(b, ass, o, hdr, 24 if h < 1500 else 18, here=AQUI); assert montagem.quadros(o) == Q, montagem.quadros(o)
    assert subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'a', '-show_entries', 'stream=codec_type', '-of', 'csv=p=0', o], capture_output=True, text=True).stdout.strip() == 'audio'
    y = le(['-i', o], w, h, 'select=eq(n\\,5)', 'yuv444p10le').reshape(3, h, w).astype(float)
    m = le(['-f', 'lavfi', '-i', f'color=black:s={w}x{h}:r=30:d=0.3'], w, h, f'subtitles={ass}:fontsdir={AQUI}/fonts,select=eq(n\\,5),format=gray', 'gray').reshape(h, w) >= 250
    longe = y[:, :h // 3]; assert abs(np.median(longe[1]) - c[1]) < 4 and abs(np.median(longe[2]) - c[2]) < 4, 'mexeu na cor fora do texto'
    return (y[0][m].mean() - 64) / 8.76, y[1][m].mean() - 512, y[2][m].mean() - 512
leg = faz('leg', 'segura e com estratégia', '#FFFFFF'); casos = [(False, 854), (True, 854), (False, 1920), (True, 1920), (True, 3840)]
with ThreadPoolExecutor(3) as ex: R = list(ex.map(lambda c: mede(*c, leg), casos))
for (hdr, h), (y, u, v) in zip(casos, R):
    print(f"{'HDR' if hdr else 'SDR'} {h}: branco {y:.1f}% do sinal, desvio de cor {u:.1f} / {v:.1f}"); lim = 3 if h < 1500 else 10; assert y > 98.5 and abs(u) < lim and abs(v) < lim      # em 10 bits: 10 é 1% da escala, invisível; a prévia tem a limpeza de cor
print('ok legenda branca pura em SDR e HDR')
fonte = open(os.path.join(AQUI, 'hdr_texto.py')).read(); i, j = fonte.index('M = np.array'), fonte.index("PROG = os.environ")
g = {'np': np, 'BRILHO': .62, 'BRANCO': 1.0, 'W': 4, 'H': 4, 'hdr': 1}; exec(fonte[i:j], g); a = lambda c, br: (g.update(BRANCO=br), g['converte'](np.full((1, 1, 3), c, np.uint8), np.full((1, 1, 3), c, np.uint8))[0, 0, :3] / 65535)[1]
assert (a((255, 255, 255), 1.0) > .995).all(); assert all(np.abs(a(c, 1.0) - a(c, .62)).max() < .012 for c in ((47, 174, 59), (225, 37, 27), (14, 124, 214))); print('ok cores de cliente não mudam em HDR')
D = lambda e: {'estilo': e, 'palavra_inicio': 0, 'palavra_fim': 4, 'linhas': [{'texto': 'ajuda', 'papel': 'pequena'}, {'texto': 'segura', 'papel': 'grande'}, {'texto': 'e com estratégia', 'papel': 'pequena'}]}
cont = lambda dest, e: open(faz('c', 'ajuda segura e com estratégia', dest, D(e))).read().count('\\blur4.5}')
assert cont('#FFFFFF', 'cascata') and cont('#FFFFFF', 'manuscrito') and not cont('#2FAE3B', 'cascata') and not cont('#2FAE3B', 'manuscrito'); print('ok linhas da mesma cor não se misturam')
s = open(os.path.join(AQUI, 'motor.py')).read(); assert "tx.get('destaque') or '#FFFFFF'" in s and "tx.get('legenda') or '#FFFFFF'" in s; assert "dest:c.texto.destaque||'#FFFFFF'" in open(os.path.join(AQUI, '../app/index.html')).read(); print('ok padrão branco no motor e no app')
