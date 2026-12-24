"""GIFs da aba Animação do app (app/estilos/anim): cada estilo com cada entrada, desenhados pelo motor de verdade. Rodar de novo quando mudar o desenho de um estilo ou de uma animação.
Uso: python3 gerar_amostras.py [filtro]"""
import os, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
import textos
AQUI = os.path.dirname(os.path.abspath(__file__)); SAI = os.path.join(AQUI, '..', 'app', 'estilos', 'anim'); DUR = 2.6; TMP = tempfile.mkdtemp()
L = lambda *x: [{'texto': a, 'papel': b} for a, b in x]
def um(j):
    est, an = j; carta = est == 'carta'      # carta: a miniatura de cada animação, uma palavra só
    ls = L(('texto', 'grande')) if carta else L(('olha só o', 'pequena'), ('detalhe', 'grande')) if est == 'foco' else L(('cuide do', 'pequena'), ('coração', 'grande')) if est == 'empilhado' else L(('cuide do', 'pequena'), ('coração', 'grande'), ('todo dia', 'pequena'))
    ws = ' '.join(x['texto'] for x in ls).split(); r = textos.Roteiro([{'tok': w, 's': .15 + .16 * i, 'e': .3 + .16 * i, 'i': i} for i, w in enumerate(ws)], DUR - .1, '#FFFFFF', '#0E7CD6' if est == 'degrade' else '#FF8A4C')
    r.animas = [an] if an else []; r.destaque({'estilo': 'lettering' if carta else est, 'palavra_inicio': 0, 'palavra_fim': len(ws) - 1, 'linhas': ls}); n = f"{est}_{an or 'estilo'}"; r.gravar(os.path.join(TMP, n))
    corte, w = ('1080:720:0:950', 216) if carta else ('1080:669:0:850', 360)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', f'color=0x25303f:s=1080x1920:r=20:d={DUR}', '-filter_complex',
                    f"subtitles={TMP}/{n}.ass:fontsdir={AQUI}/fonts,crop={corte},scale={w}:-2:flags=lanczos,split[a][b];[a]palettegen=max_colors=48:stats_mode=full[p];[b][p]paletteuse=dither=none:diff_mode=rectangle", '-loop', '0', os.path.join(SAI, n + '.gif')], check=True)
    return n, os.path.getsize(os.path.join(SAI, n + '.gif')) // 1024
if __name__ == '__main__':
    os.makedirs(SAI, exist_ok=True); f = sys.argv[1] if len(sys.argv) > 1 else ''
    J = [(e, a) for e in ('carta', *textos.ESTILOS) for a in ((*textos.ANIMACOES,) if e == 'carta' else ('', *textos.ANIMACOES)) if f in f"{e}_{a or 'estilo'}"]
    with ThreadPoolExecutor(4) as ex: R = list(ex.map(um, J))
    print(len(R), 'gifs,', sum(k for _, k in R), 'KB;', *(f'{n} {k}' for n, k in R))
