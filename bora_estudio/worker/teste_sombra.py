"""Sombra solta: uma por linha (nunca por letra) e sempre embaixo dos textos. E a palavra da emenda não some da legenda."""
import os, re, sys, tempfile, wave
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, montagem, textos
f = 0
def ok(n, c):
    global f; f += not c; print('ok ' if c else 'FALHOU', n)
T = [{'tok': w, 's': i * .4, 'e': i * .4 + .3, 'i': i} for i, w in enumerate('todo o amor deste mundo pra você e sua família'.split())]
for est in ('lettering', 'serifa', 'pop', 'palavra_solta'):
    r = textos.Roteiro(T, 5); r.destaque({'estilo': est, 'palavra_inicio': 0, 'palavra_fim': 3, 'linhas': [{'texto': 'todo o amor', 'papel': 'grande'}]})
    nuvem = [e for e in r.ev if e.startswith('Dialogue: 0,')]; resto = [e for e in r.ev if not e.startswith('Dialogue: 0,')]
    ok(f'{est}: uma nuvem da frase inteira', len(nuvem) == textos.SOLTA['camadas'] and all(e.endswith('}todo o amor') for e in nuvem))
    ok(f'{est}: letras sem sombra própria', resto and all('\\shad0' in e and '\\4a' not in e for e in resto))
d = tempfile.mkdtemp(); a = np.zeros(16000 * 5); a[4800:16000 * 4] = .3 * np.sin(np.arange(16000 * 4 - 4800) * .1)
w = wave.open(d + '/audio_01.wav', 'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes((a * 32767).astype(np.int16).tobytes()); w.close()
pal = [[{'w': f'p{i}', 's': .3 + i * .3, 'e': .58 + i * .3} for i in range(5)] + [{'w': 'que', 's': 1.8, 'e': 1.9}] + [{'w': f'q{i}', 's': 1.92 + i * .3, 'e': 2.2 + i * .3} for i in range(5)]]
_, tk, _ = montagem.pecas({'segmentos': [{'palavra_inicio': 0, 'palavra_fim': 4}, {'palavra_inicio': 5, 'palavra_fim': 10}]}, ['x'], pal, d)
ok('palavra curta na emenda entra na legenda, em ordem e uma vez só', [t['i'] for t in tk] == list(range(11)))
sys.exit(bool(f))
