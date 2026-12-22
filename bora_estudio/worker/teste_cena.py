"""Cena sem fala antes/depois de uma fala: entra inteira, não traz a fala vizinha, o título espera e o app consegue pedir sem IA."""
import os, tempfile, json, subprocess, copy
T = tempfile.mkdtemp(); os.environ['BORA_TRABALHO'] = T; os.environ.setdefault('BORA_APROVAR_ROTEIRO', '0')
import montagem, etapas, motor, textos, plano
vid = os.path.join(T, 'a.mov')      # 0-5 s mudo; fala 5-6; 7-8; mudo até 12
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'testsrc=s=216x384:r=30000/1001:d=12', '-f', 'lavfi', '-i', "aevalsrc='if(between(t,5,6)+between(t,7,8),0.4*sin(2*PI*220*t),0.00001*sin(100*t))':s=48000:d=12",
                '-c:v', 'libx264', '-preset', 'ultrafast', '-c:a', 'aac', '-shortest', vid], check=True)
pal = [[{'w': 'Água', 's': 5.0, 'e': 5.5}, {'w': 'de coco?', 's': 5.5, 'e': 6.0}, {'w': 'Isso', 's': 7.0, 'e': 7.5}, {'w': 'lembra.', 's': 7.5, 'e': 8.0}]]
def pl(**k): return {'segmentos': [{'palavra_inicio': 0, 'palavra_fim': 1, 'quadro': 'medio', **k}, {'palavra_inicio': 2, 'palavra_fim': 3, 'quadro': 'fechado'}]}
p0, t0, d0 = montagem.pecas(pl(), [vid], pal, T); p1, t1, d1 = montagem.pecas(pl(cena_antes_s=4), [vid], pal, T)
assert abs((d1 - d0) - 4) < 0.15 and abs(t1[0]['s'] - 4) < 0.05 and t1[0]['tok'] == 'Água', (d0, d1, t1[0])
assert abs(p1[0][1] / montagem.FPS - 1.0) < 0.05 and p1[0][3] == 'total' and len(p1) == len(p0) and p1[-1][3] == 'fechado', p1
assert [t['tok'] for t in t1] == [t['tok'] for t in t0]
assert montagem.pecas(pl(cena_antes_s=99), [vid], pal, T)[0][0][1] == 0                       # não passa do começo do arquivo
so2 = {'segmentos': [{'palavra_inicio': 2, 'palavra_fim': 3, 'quadro': 'medio', 'cena_antes_s': 5, 'cena_depois_s': 2}]}
p2, t2, d2 = montagem.pecas(so2, [vid], pal, T); assert p2[0][1] / montagem.FPS > 6.0 and abs(p2[-1][2] / montagem.FPS - 10) < 0.05 and len(t2) == 2, p2      # não traz 'coco?' de volta
print('ok corte da cena')
r = textos.Roteiro(t1, d1, '#FFFFFF', '#C8B9A7', 'vertical'); tit = {'rotulo': 'PRAIA', 'tema': 'Inchaço', 'pergunta': 'Água de coco?'}
for mod in ('premium', 'caixa', 'impacto'):
    n = len(r.ev); r.titulo(tit, 3.0, mod, '#1E2A47', t0=3.9); novos = r.ev[n:]
    assert novos and all(e.split(',')[1] >= '0:00:03.9' for e in novos) and max(e.split(',')[2] for e in novos) <= '0:00:06.95', novos[:2]
n = len(r.ev); r.titulo(tit, 3.0); assert r.ev[n].split(',')[1].startswith('0:00:00')
print('ok título espera a cena')
mapa = {'trechos': [{'papel': 'gancho', 'palavra_inicio': 0, 'palavra_fim': 1}, {'papel': 'contexto', 'palavra_inicio': 2, 'palavra_fim': 3}],
        'cenas_sem_fala': [{'arquivo_n': 1, 'inicio_s': 1.5, 'fim_s': 4.8, 'usar': True}, {'arquivo_n': 1, 'inicio_s': 8.3, 'fim_s': 10, 'usar': True}, {'arquivo_n': 1, 'inicio_s': 6.1, 'fim_s': 6.9, 'usar': False}]}
rot = etapas.so_limpar(mapa, pal, ['A.MOV']); a, b = rot['partes']
assert a['cena_antes_s'] == 3.5 and b['cena_depois_s'] == 2.0 and 'cena_antes_s' not in b, rot['partes']
s = etapas.segmentos_do_roteiro(rot, {'segmentos': []})['segmentos']; assert s[0]['cena_antes_s'] == 3.5 and s[1]['cena_depois_s'] == 2.0 and 'cena_antes_s' not in s[1]
assert '3.5 s de cena sem fala' in etapas.texto_roteiro_para_plano(rot)
assert 'cena_antes_s' not in etapas.so_limpar({k: v for k, v in mapa.items() if k != 'cenas_sem_fala'}, pal, ['A.MOV'])['partes'][0]      # mapa antigo segue igual
ap = motor.aplicar_aprovado(rot, [{'palavra_inicio': 0, 'palavra_fim': 1, 'cena_antes_s': 2}, {'palavra_inicio': 2, 'palavra_fim': 3}], mapa, pal, ['A.MOV'])['partes']
assert ap[0]['cena_antes_s'] == 2 and ap[1]['cena_depois_s'] == 2.0
print('ok mapa encaixa e o editor manda')
plano.IA = 'gpt'; plano._chamar_gpt = lambda *k: {'tipo': 'so_texto', 'trocas': [], 'cenas': [{'parte': 0, 'antes_s': 4, 'depois_s': 0, 'motivo': 'm'}], 'resumo': 'r'}
tipo, novo, _, _ = etapas.ajustar_roteiro(rot, mapa, pal, ['A.MOV'], ['fala'], {}, {}, {}, 'começa 4 s antes'); assert tipo == 'imagem' and novo['partes'][0]['cena_antes_s'] == 4 and rot['partes'][0]['cena_antes_s'] == 3.5
json.dump(rot, open(os.path.join(T, 'roteiro_v2.json'), 'w')); q = pl()
motor.copiar_roteiro(T, 3, q, [{'parte': 0, 'antes_s': 4.9, 'depois_s': 0}]); g = json.load(open(os.path.join(T, 'roteiro_v3.json')))
assert q['segmentos'][0]['cena_antes_s'] == 4.9 and g['partes'][0]['cena_antes_s'] == 4.9 and g['partes'][1]['cena_depois_s'] == 2.0
print('ok ajuste por texto e refazer sem IA')
