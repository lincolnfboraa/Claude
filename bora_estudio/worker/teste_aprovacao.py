import motor, etapas
pal=[[{'w':w,'s':i*0.5,'e':i*0.5+0.4} for i,w in enumerate('oi gente hoje falo de rim. isso importa muito. o coracao tambem. fim da conversa.'.split())]]
nomes=['A.MOV']
mapa={'tema':'rim','ideias_centrais':['x'],'trechos':[
 {'papel':'gancho','palavra_inicio':0,'palavra_fim':5,'arquivo':'A.MOV','inicio_s':0,'fim_s':3,'texto':'a'},
 {'papel':'desenvolvimento','palavra_inicio':6,'palavra_fim':8,'texto':'b'},
 {'papel':'desenvolvimento','palavra_inicio':9,'palavra_fim':11,'texto':'c'},
 {'papel':'repeticao','palavra_inicio':12,'palavra_fim':13,'texto':'d'}]}
rot={'partes':[{'papel':'gancho','palavra_inicio':0,'palavra_fim':5},{'papel':'fechamento','palavra_inicio':9,'palavra_fim':11}]}
fora=motor.fora_do_roteiro(mapa,rot)
assert [(f['palavra_inicio'],f['palavra_fim']) for f in fora]==[(6,8)], fora      # erro/repeticao nunca vem como opcao
apr=[{'palavra_inicio':0,'palavra_fim':5,'papel':'gancho'},{'palavra_inicio':6,'palavra_fim':8,'papel':'desenvolvimento'},{'palavra_inicio':9,'palavra_fim':11,'papel':'fechamento'}]
novo=motor.aplicar_aprovado(dict(rot),apr,mapa,pal,nomes)
assert [p['palavra_inicio'] for p in novo['partes']]==[0,6,9] and novo['aprovado_pelo_editor'] and novo['partes'][1]['texto'], novo
inv=motor.aplicar_aprovado(dict(rot),list(reversed(apr)),mapa,pal,nomes)
assert [p['palavra_inicio'] for p in inv['partes']]==[9,6,0]                          # a ordem do editor manda
try: motor.aplicar_aprovado(dict(rot),[],mapa,pal,nomes); assert 0
except RuntimeError: pass
assert not motor.aprovacao_necessaria({}, {'x':1}, None) and not motor.aprovacao_necessaria({'edicao_direta':1}, None, None) and not motor.aprovacao_necessaria({}, None, 'corrija') and motor.aprovacao_necessaria({}, None, None)
print('ok aprovacao')
# corte de início/fim feito pelo editor: a fala fica só até a palavra escolhida e o texto/tempo seguem o novo intervalo
cort=[{'palavra_inicio':0,'palavra_fim':3,'de_inicio':0,'de_fim':5,'papel':'gancho'},{'palavra_inicio':9,'palavra_fim':11,'papel':'fechamento'}]
c=motor.aplicar_aprovado(dict(rot),cort,mapa,pal,nomes)
assert c['partes'][0]['texto']=='oi gente hoje falo' and c['partes'][0]['editada_pelo_editor'] and 'corte ajustado' in c['partes'][0]['motivo'], c['partes'][0]
assert c['partes'][0]['fim_s']==pal[0][3]['e'] and not c['partes'][1].get('editada_pelo_editor')
try: motor.aplicar_aprovado(dict(rot),[{'palavra_inicio':5,'palavra_fim':2}],mapa,pal,nomes); assert 0
except RuntimeError: pass
# apagou no MEIO da fala: vira duas partes da mesma fala, sem sobra da palavra apagada nas bordas
r2={**rot,'partes':[{**rot['partes'][0],'cena_depois_s':2.0},rot['partes'][1]]}
c=motor.aplicar_aprovado(r2,[{'palavra_inicio':0,'palavra_fim':1,'de_inicio':0,'de_fim':5,'papel':'gancho','cena_antes_s':1},{'palavra_inicio':3,'palavra_fim':5,'de_inicio':0,'de_fim':5,'papel':'contexto','cena_antes_s':0}],mapa,pal,nomes)
assert [p['texto'] for p in c['partes']]==['oi gente','falo de rim.'] and c['partes'][0]['corte_fim'] and not c['partes'][0]['corte_inicio'] and c['partes'][1]['corte_inicio'] and 'cena_depois_s' not in c['partes'][0] and c['partes'][1]['cena_depois_s']==2.0, c['partes']
sg=etapas.segmentos_do_roteiro(c,{'segmentos':[]})['segmentos']; assert sg[0]['corte_fim'] and sg[1]['corte_inicio'] and 'corte_inicio' not in sg[0], sg
import montagem
co=[{'w':'a','s':0.0,'e':0.5},{'w':'b','s':0.5,'e':1.0},{'w':'c','s':1.0,'e':1.5}]      # fala corrida, sem silêncio entre as palavras
assert montagem.limite_do_corte(0,0.68,co,0,0,{'corte_fim':True})==(0,0.52) and montagem.limite_do_corte(0.94,1.6,co,2,2,{'corte_inicio':True})==(0.98,1.6) and montagem.limite_do_corte(0,0.68,co,0,0,{})==(0,0.68)
print('ok corte pelo editor')
# a pausa grava as palavras exatas de cada fala (o app corta por palavra com isso)
assert motor._palavras_do(pal,0,5)==['oi','gente','hoje','falo','de','rim.'], motor._palavras_do(pal,0,5)
assert motor._palavras_do(pal,9,11)==['o','coracao','tambem.'] or len(motor._palavras_do(pal,9,11))==3
T=motor._tempos_do(pal,0,5); assert len(T)==6 and T[3][1]==round(pal[0][3]['e'],2) and all(x<=y for x,y in T), T      # e o tempo de cada uma
print('ok palavras da fala')

# palavra corrigida pelo editor antes de aprovar: muda só o texto (tempo igual), grava na transcrição e não se perde
import tempfile, json, os, copy
d=tempfile.mkdtemp(); p1=copy.deepcopy(pal); antes=copy.deepcopy(p1[0][5])
mt={'grafia':[{'palavra':5,'arquivo':'a.mov','de':'rim.','para':'coalho.','versao':1}]}
assert motor.aplicar_grafia(p1,nomes,mt,d)=={5:1} and p1[0][5]=={**antes,'w':'coalho.'}, p1[0][5]
assert json.load(open(os.path.join(d,'transcricao_01.json')))[5]['w']=='coalho.'
assert motor.aplicar_grafia(p1,nomes,mt,d)=={5:1}                                       # rodar de novo (v2, 4K) não estraga
c=motor.aplicar_aprovado(dict(rot),[{'palavra_inicio':0,'palavra_fim':5}],mapa,p1,nomes); assert c['partes'][0]['texto'].endswith('de coalho.')
p2=[[{'w':'novo','s':0,'e':1}],copy.deepcopy(pal[0])]                                     # entrou outro arquivo na frente: acha a palavra pelo arquivo
assert motor.aplicar_grafia(p2,['B.MOV','A.MOV'],mt,d)=={6:1} and p2[1][5]['w']=='coalho.' and p2[0][0]['w']=='novo'
p3=copy.deepcopy(pal); assert motor.aplicar_grafia(p3,nomes,{'grafia':[{'palavra':5,'arquivo':'A.MOV','de':'outra','para':'x'}]},d)=={} and p3==pal
assert motor.aplicar_grafia(p3,nomes,{},d)=={}
print('ok grafia do editor')
