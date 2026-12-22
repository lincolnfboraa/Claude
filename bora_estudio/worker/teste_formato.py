"""Formato horizontal: tamanho certo na prévia e no 4K, textos dentro da tela, cache separado, vertical intacto, e a palavra solta do Whisper no lugar."""
import json, os, re, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, montagem, textos, enquadramento, motor, validacao
N = [0, 0]
def ok(nome, c):
    N[0 if c else 1] += 1; print('ok ' if c else 'FALHOU', nome, flush=True)
ok('vertical: 480x854 e 2160x3840', montagem.tela(854) == (480, 854) and montagem.tela(3840, 'vertical') == (2160, 3840))
ok('horizontal: 854x480 e 3840x2160', montagem.tela(854, 'horizontal') == (854, 480) and montagem.tela(3840, 'horizontal') == (3840, 2160))
ok('horizontal sem zoom = quadro inteiro', enquadramento.recorte(3840, 2160, 1.0, 0.3, [], True) == (3840, 2160, 0, 0))
cw, ch, x, y = enquadramento.recorte(3840, 2160, 1.14, 0.29, [(0.4, 0.17, 0.2, 0.26)], True)
ok('horizontal com zoom: 16:9 e dentro do original', abs(cw / ch - 16 / 9) < 0.01 and x >= 0 and y >= 0 and x + cw <= 3840 and y + ch <= 2160)
ok('vertical continua 9:16', abs(np.divide(*enquadramento.recorte(3840, 2160, 1.0, 0.3, [])[:2]) - 9 / 16) < 0.01)
ok('cache separado por formato', montagem.pasta_trechos('p', 854) != montagem.pasta_trechos('p', 854, 'horizontal'))
env = np.full(700, -60.0, np.float32); env[400:640] = -20.0                       # voz de 8,0 a 12,8 s
pw = [{'w': 'Esse', 's': 0.2, 'e': 0.6}] + [{'w': f'p{i}', 's': 8.4 + i * .5, 'e': 8.8 + i * .5} for i in range(8)]
r = montagem.realinhar_soltas(pw, env)
ok('palavra solta vai pra perto da frase', 7.9 < r[0]['s'] < 8.4 and r[1:] == pw[1:] and pw[0]['s'] == 0.2)
env2 = env.copy(); env2[8:32] = -20.0
ok('palavra falada de verdade antes de uma pausa fica', montagem.realinhar_soltas(pw, env2) == pw)
T = tempfile.mkdtemp(); orig = os.environ.get('BORA_TESTE_ORIG') or os.path.join(T, 'original_01.mp4')
if not os.path.exists(orig):
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'testsrc2=s=1280x720:r=30000/1001:d=6', '-f', 'lavfi', '-i', 'sine=300:d=6', '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p', '-c:a', 'aac', orig], check=True)
os.path.dirname(orig) == T or subprocess.run(['cp', orig, os.path.join(T, 'original_01.mp4')])
pal = [[{'w': w, 's': .3 + i * .45, 'e': .3 + i * .45 + .4} for i, w in enumerate('Muito obrigada por esse ano maravilhoso de descobertas e desafios'.split())]]
json.dump(pal[0], open(T + '/t.json', 'w'))
L = lambda *a: [{'texto': t, 'papel': p} for t, p in a]
pl = {'segmentos': [{'palavra_inicio': 0, 'palavra_fim': 4, 'quadro': 'total'}, {'palavra_inicio': 5, 'palavra_fim': 9, 'quadro': 'fechado'}],
      'destaques': [{'estilo': 'serifa', 'palavra_inicio': 5, 'palavra_fim': 7, 'linhas': L(('ano', 'pequena'), ('maravilhoso', 'grande'))}],
      'usar_titulo': True, 'titulo': {'rotulo': 'Natal', 'tema': 'Gratidão', 'pergunta': 'por este ano'}, '_formato': 'horizontal'}
json.dump(pl, open(T + '/plano_v1.json', 'w'))
base, hdr, dur, tk = motor._renderizar('x', pl, [T + '/original_01.mp4'], pal, 854, {'leg': '#FFFFFF', 'dest': '#C8B9A7'}, T + '/txt', pasta=T)
sai = os.environ.get('BORA_TESTE_SAIDA') or T + '/previa.mp4'; montagem.aplicar_textos(base, T + '/txt.ass', sai, hdr, 24)
ok('prévia horizontal sai 854x480', montagem.sondar(sai)[:2] == (854, 480))
ok('legenda medida na faixa certa', validacao.legibilidade(base, tk, dur, formato='horizontal') is not None)
a = open(T + '/txt.ass').read(); pos = [(float(x), float(y)) for x, y in re.findall(r'\\(?:pos|move)\(([\d.-]+),([\d.-]+)', a)]
ok('textos dentro da tela larga', 'PlayResX: 2134' in a and pos and all(0 <= x <= 2134 and -60 <= y <= 1200 for x, y in pos))
tl = motor._timeline(sai, T, 1); ok('timeline horizontal', tl and (tl['w'], tl['h']) == (160, 90))
f = T + '/f.mp4'; subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'color=s=3840x2160:r=30:d=0.5', '-c:v', 'libx265', '-preset', 'ultrafast', '-x265-params', 'log-level=error', '-pix_fmt', 'yuv420p10le', f], check=True)
g = lambda fm: next(x for x in validacao.verificar_final(f, .5, 3840, False, 24, fm) if x['item'] == 'Resolução 4K')['ok']
ok('4K horizontal conferido como 3840x2160', g('horizontal') and not g(None))
print(f'{N[0]} ok, {N[1]} falha(s)'); sys.exit(bool(N[1]))
