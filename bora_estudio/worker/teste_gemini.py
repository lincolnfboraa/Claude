import os, json, shutil, tempfile, subprocess, sys
os.environ['BORA_GEMINI'] = '1'; os.environ['GEMINI_API_KEY'] = 'x'; os.environ.setdefault('BORA_APROVAR_ROTEIRO', '0')
import gemini
ok = 0
def check(c, m):
    global ok
    assert c, m; ok += 1
pasta = tempfile.mkdtemp()
# 1) desligado: não faz nada
os.environ['BORA_GEMINI'] = '0'; check(gemini.analisar_projeto(['a'], ['A.MOV'], ['fala'], [[]], pasta) is None, 'desligado deve devolver None'); os.environ['BORA_GEMINI'] = '1'
# 2) resposta com lixo e tempos fora do take: limpa e prende ao take
bruto = {'tipo_take': 'xyz', 'resumo': 'casal na mesa', 'pessoas': [{'id': 'A', 'descricao': 'mulher à esquerda', 'posicao': 'esquerda'}, {'descricao': 'sem id'}],
         'trechos': [{'inicio_s': -2, 'fim_s': 7.26, 'quem_fala': 'A', 'imagem': 'plano aberto'}, {'inicio_s': 9, 'fim_s': 3, 'quem_fala': 'B'}, {'inicio_s': 8, 'fim_s': 99, 'quem_fala': 'B', 'problema': 'pessoa cortada'}, 'lixo']}
l = gemini._limpar(bruto, 12.0)
check(l['tipo_take'] == 'misto' and len(l['pessoas']) == 1, 'tipo inválido vira misto e pessoa sem id sai')
check([(t['inicio_s'], t['fim_s']) for t in l['trechos']] == [(0.0, 7.3), (8.0, 12.0)], l['trechos'])
# 3) análise completa com cópia e chamada simuladas + cache
gemini._copia_480 = lambda o, d, altura=480, fps=8: (open(d, 'wb').write(b'x' * 5000), d)[1]
chamadas = []
def falsa(partes, timeout=300):
    chamadas.append(1)
    return {'candidates': [{'content': {'parts': [{'text': '```json\n' + json.dumps(bruto) + '\n```'}]}}], 'usageMetadata': {'promptTokenCount': 41000, 'candidatesTokenCount': 600, 'thoughtsTokenCount': 400}}
gemini._chamar = falsa
pal = [[{'w': 'Oi', 's': 0.5, 'e': 0.9}, {'w': 'gente.', 's': 0.9, 'e': 1.4}]]
v = gemini.analisar_projeto(['orig.mov'], ['IMG_1.MOV'], ['fala'], pal, pasta)
check(v and 'IMG_1.MOV' in v['takes'] and v['usos'][0]['entrada'] == 41000 and v['usos'][0]['saida'] == 1000, v)
v2 = gemini.analisar_projeto(['orig.mov'], ['IMG_1.MOV'], ['fala'], pal, pasta)
check(len(chamadas) == 1 and v2 and not v2['usos'], 'segunda rodada usa o cache e não chama o Gemini')
t = gemini.texto_para_mapa(v)
check('PISTA' in t and 'IMG_1.MOV' in t and 'mulher à esquerda' in t and 'ATENÇÃO: pessoa cortada' in t, t)
# 4) falha do Gemini: devolve None, nunca levanta
def quebra(partes, timeout=300): raise RuntimeError('HTTP 403: key blocked')
gemini._chamar = quebra; shutil.rmtree(pasta); pasta = tempfile.mkdtemp()
check(gemini.analisar_projeto(['orig.mov'], ['IMG_1.MOV'], ['fala'], pal, pasta) is None, 'falha vira None')
# 5) cópia 480p real com um vídeo HDR de teste (se existir)
src = '/tmp/claude-0/s/292573689530/scratchpad/trecho/hlg.mov'
if os.path.exists(src):
    import importlib; importlib.reload(gemini)
    dst = os.path.join(pasta, 'c.mp4'); r = gemini._copia_480(src, dst)
    check(r and os.path.getsize(dst) < 3_000_000, 'cópia 480p real')
    h = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=height,pix_fmt', '-of', 'csv=p=0', dst], capture_output=True, text=True).stdout
    check('480' in h and 'yuv420p' in h, h)
print(f'{ok} verificações ok (gemini)')
