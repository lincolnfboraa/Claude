import os,sys,time
os.environ.setdefault('SUPABASE_URL','http://x'); os.environ.setdefault('SUPABASE_SECRET','x'); os.environ.setdefault('BORA_TOKEN','x')
import types
av=types.ModuleType('avisos'); av=sys.modules.setdefault('avisos',av)
for m in ('py_vapid','pywebpush'):
    sys.modules.setdefault(m,types.SimpleNamespace(Vapid=object,webpush=lambda *a,**k:None,WebPushException=Exception))
import servidor as S
avisos=sys.modules['avisos']
env=[]; avisos.enviar=lambda t,c,u=None: env.append(t)
seq={'v':('ok','ok')}
S.SISTEMAS=[('x','Sistema X',lambda: seq['v'])]
def rod(n,v,lento=False):
    seq['v']=v
    for _ in range(n):
        if lento:
            t=time.time; S.LENTO_MS=0   # força 'lento' por latência
        else: S.LENTO_MS=10**9
        S.checar_sistemas(True)
S._ESTADO.clear(); S._PEND.clear(); S._ULTIMO_DET.clear()
rod(1,('ok','ok'))
# 1) oscilação curta de atenção (1 a 2 checagens) não avisa
rod(2,('atencao','x')); rod(1,('ok','ok')); assert env==[],env
# 2) lentidão sozinha, mesmo contínua, não avisa
rod(5,('ok','ok'),lento=True); rod(5,('ok','ok')); assert env==[],env
# 3) problema real por 3 checagens avisa uma vez, e a volta ao normal também (após 3)
rod(5,('erro','caiu')); assert env==['Sistema X: fora do ar'],env
rod(5,('ok','ok')); assert env==['Sistema X: fora do ar','Sistema X: voltou ao normal'],env
print('ok avisos de saúde')
