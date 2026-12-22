import os,time; os.environ['BORA_NOTA_MAX_S']='1'; os.environ.setdefault("BORA_APROVAR_ROTEIRO","0")
import motor
chamou=[]; motor._avaliar_previa=lambda *a,**k: chamou.append(1)
assert motor.avaliar_previa({},{},None) is None and not chamou      # desligada por padrão: não chama (nem paga) a IA
motor.NOTA_IA=True
motor._avaliar_previa=lambda *a,**k: time.sleep(5) or {'nota':9}
t=time.time(); r=motor.avaliar_previa({},{},None); assert r is None and time.time()-t<3, (r,time.time()-t)
def boom(*a,**k): raise RuntimeError('credit balance is too low')
motor._avaliar_previa=boom; assert motor.avaliar_previa({},{},None) is None
motor._avaliar_previa=lambda *a,**k:{'nota':8}; assert motor.avaliar_previa({},{},None)['nota']==8
print('ok nota travada')
