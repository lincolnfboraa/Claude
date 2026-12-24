# Bora Soluções Digitais | Instruções do repositório

## Reels da Dra. Fabiola Pedron (nefrologista)
Siga sempre o padrão aprovado em `fabiola_reels_energeticos/PADRAO_PRODUCAO.md`. Pontos inegociáveis:
- **Imagem fiel ao gravado:** entregar em HDR original do iPhone (HEVC 10 bits, HLG), sem filtro, cor, nitidez ou suavização.
  Não converter para SDR na entrega (`render_hdr.py`).
- Cortar pausas, vícios e erros de fala sem nunca inventar ou montar falas.
  Pausas entre frases ~0,2 s e dentro do trecho ~0,24 s; o começo e o fim de cada trecho são achados pelo som (não só pela transcrição), pra nunca comer palavra.
  Ajuste fino no bora.env: BORA_PAUSA_MIN, BORA_PAUSA_MANTEM, BORA_PAUSA_BORDA, BORA_BORDA_SOM=0 volta ao corte antigo.
  As palavras são protegidas pelo SOM real (140 ms depois e 50 ms antes de cada quadro com voz), não pelo fim que o Whisper marca: ele costuma esticar a palavra por cima da pausa seguinte.
  BORA_PROTEGE_SOM=0 volta à proteção pelo tempo do Whisper.
- **Storytelling:** gancho, contexto (antes da prova), evidência e fechamento; briefing 'manter falas' SOMA ao contexto, não o substitui. Repetições marcadas com ⟲ na transcrição
  (a IA pula a primeira tentativa). Observação do editor no campo do gancho ('Gostei de...', 'tipo...') é ideia, nunca vai pra caixa; só título curto vai exato.
- **Termos sensíveis (nomes comerciais de remédios, por cliente em vocabulario.json):** o áudio fica como foi falado, mas na TELA (legenda, destaques, título) o nome vira termo genérico
  com o artigo concordando ('o Mounjaro e o Ozempic' = 'as canetas'). A IA é avisada pra não destacar produto nem usar tom de venda; a verificação da prévia acusa se algum nome sobrou na tela.
- **Capa final (CRM e RQE):** imagem anexada no ajuste ('Anexar capa final'), colada no fim do vídeo por 3,5 s (BORA_CAPA_FINAL_S). Cartão horizontal (proporção > 2:1) vira o cartão animado 9:16 (cartao_animado.py: logo se revela, nome sobe, linha cresce, redes em cascata, textos recortados da própria arte); imagem em pé entra com fade, em HDR com a mesma conversão de cor dos textos,
  áudio estendido em silêncio. Vale pras versões seguintes e pro 4K.
- **Zonas do Reels (1080x1920):** topo 220 px, base 450 px (y 1470), laterais 35 px. A legenda termina em y 1470 e os destaques em y 1450 (FUNDO_DESTAQUE 1390); margens laterais medidas:
  legenda 174 px, destaque 102 px.
- **Enquadramento automático:** o editor mede os rostos nos quadros-chave de cada take de fala usado (enquadramento.py, OpenCV, só no VPS) e grava no plano (_rostos).
  No render, o zoom do trecho cai até caber todo mundo com folga dos lados e respiro de 12% acima da cabeça (BORA_RESPIRO), e o recorte centra no grupo; sem rosto, o recorte de sempre.
  BORA_ENQUADRAMENTO=0 desliga. A IA também vê uma folha de quadros de cada take de fala e evita trecho com gente entrando, produto sendo trocado ou câmera mexendo.
- **Aprendizados dos ajustes** ficam no DNA Global (regras_globais.aprendizados, no Supabase) e valem pra todos os clientes: a IA lê em todo plano.
- **Nota da IA DESLIGADA (economia):** só a nota do editor fica no app. BORA_NOTA_IA=1 liga de novo a nota automática e a revisão interna descritas abaixo.
- **Corrigir legenda na aprovação do roteiro:** o editor toca na palavra errada e escreve a certa; vai pra original_meta.grafia e motor.aplicar_grafia troca só o texto na transcrição (áudio e tempos iguais), valendo pra legenda, destaques, próximas versões e 4K.
- **Destaques e títulos compostos (`textos.COMPOSTOS`: cascata, empilhado, manuscrito, foco, degrade):** copiados de três Reels que o editor mandou (22/12/2026): fontes misturadas (Inter, Poppins Black, DM Serif Display, MonteCarlo), linhas encostadas pela tinta da letra e cada palavra entrando quando é falada. `textos.aplicar_estilo` grava os estilos NO PLANO na primeira versão (sem repetir em seguida) e o título em `_titulo_modelo`; versão já feita só muda se o editor pedir (`so_formato.textos`, sem IA). Movimento sempre quadro a quadro com freio e borrão de câmera (`_borrao`), nunca `\move`; na referência cada palavra leva uns 0,55 s pra assentar e passa por trás da linha anterior. Empilhado e manuscrito usam encaixe ótico (`aperta`, `desce_ate`): o vão é medido entre os desenhos das letras, porque o `\fsp` fixo deixa espaço irregular (o editor reprovou), e entre linhas da MESMA cor o acento não pode encostar na linha de cima (vira borrão). A linha de apoio embaixo da palavra principal fica sempre a `VAO_LINHA` px dela (`aninha`): se há cedilha ou perna no caminho, a linha vai pro lado, não desce (pedido do editor). Entre a palavra principal e a linha de cima quem encosta é o CORPO (altura do x): hastes, curvas, til, acento e pingo sobem por cima da outra linha (`corpo_em`, `cruza`, `nua`), porque o editor acha bonito e a referência faz assim; o limite é nenhuma haste tapar demais uma letra. Cedilha tapada pela letra de mão volta por cima dela (`_cedilhas`), senão "inchaço" vira "inchaco". A última palavra do destaque fica no mínimo ~0,9 s na tela depois de entrar (sem invadir o próximo destaque, `Roteiro.outros`): na v4 da Fabiola o "sal" sumia assim que aparecia. Letra de mão: Great Vibes no manuscrito, revelada com borda esfumada (`_pena`), nunca com corte reto. Teste: `teste_compostos.py`.
- **Degradê (`degrade`, 24/12/2026):** copiado de um anúncio de legendas que o editor mandou: palavra pesada inclinada em degradê (da cor de destaque até ela mais escura) e a frase fina em serifa branca por cima do canto de baixo. É SÓ OPÇÃO (frase e título): não entra no Variado (`VARIADOS`/`TITULOS_VARIADOS`), porque o editor pediu assim. O ASS não tem degradê: a palavra é desenhada uma vez por faixa de 6 px com `\clip`, e cada faixa começa uma acima (sem isso a emenda vira listrinha na prévia). Principal comprida quebra em duas linhas. `InterOblique-ExtraBold.ttf` é a Inter reta inclinada 11,5° (a itálica da Inter tem o "a" redondo; a referência não) com as medidas de linha iguais nas duas tabelas.
- **Animações escolhidas no app (`textos.ANIMACOES`, `original_meta.animacao` = lista, `_animacao` no plano):** oito entradas do CapCut medidas quadro a quadro num vídeo do editor (Desfoque, Manifestar, Descendo, Flash, Torção, Desfoque 2, Deslizando, Revelação). Vazio = cada estilo com a entrada dele (padrão, não mudar). Valem pra todos os estilos de destaque e títulos, menos o título Caixa e os selos de preço/campanha; com várias, revezam (título, 1º destaque, 2º...). Toda animação para exatamente onde o estilo poria o texto. Tudo passa por `_anima_peca`/`_quadro`. A lista do app (`ANIMS`) tem que ser igual à do motor. A aba tem um teste (`tocaTeste`) com GIFs desenhados pelo motor em `app/estilos/anim` (estilo x animação): refazer com `python3 gerar_amostras.py` sempre que mudar o desenho de um estilo ou de uma animação. Teste: `teste_animacao.py`.
- **Cena sem fala (cena_antes_s / cena_depois_s):** segundos de imagem antes ou depois de uma fala (gancho visual). O mapa marca em cenas_sem_fala, etapas.encaixar_cenas cola na fala vizinha, montagem.pecas mantém a cena inteira (sem corte de pausa, quadro total) e o título espera a fala. O editor muda na aprovação, pelo texto do ajuste ou no botão da tela de ajuste (so_formato.cenas, sem gastar IA).
- **Custo por chamada:** original_meta.custo_vN guarda entrada, saída, cache_escrita, cache_leitura e esforço de cada etapa, somando o que veio antes da aprovação do roteiro. BORA_ESFORCO_MAPA (high, medium, low) controla só o mapa.
- **Notas (assertividade):** cada prévia ganha uma nota da IA de 0 a 10 (avaliacao.py: quadros a cada 2 s + falas + pedido do editor; critérios gancho, storytelling, cortes, enquadramento e complemento, cada um com o motivo; contexto do cliente e do DNA)
  em original_meta.nota_ia_vN. O editor dá a dele no app (nota_editor_vN); o app mostra a diferença e a média.
- **Revisão interna antes de entregar:** a prévia só chega ao editor com nota da IA >= 7,5 e nenhum critério abaixo de 6 (BORA_NOTA_MIN). Abaixo disso o plano é refeito com os problemas
  apontados e a prévia renderizada de novo, até 2 vezes (BORA_REVISOES); entrega a melhor rodada (plano e vídeo dela). Pessoa cortada na borda: o plano usa o quadro 'total' (sem zoom).
  O que o enquadramento mediu fica em original_meta.enquadramento_vN (quadros lidos, com rosto e o erro, se houver).
- **Ajuste usa a nota:** ao pedir ajuste, o plano novo recebe a avaliação da versão anterior (nota e motivo por categoria, problemas, nota do editor) e melhora o que ficou abaixo de 8, sem contrariar o pedido do editor.
- **Ajuste pontual:** com plano anterior, a IA devolve só MUDANÇAS (plano.ajustar: trocar/remover/adicionar segmento, B-roll, destaque, correção, título) e o resto fica travado;
  'refazer_tudo' só quando o pedido muda a história inteira (aí plano.gerar). Vale pro ajuste do editor e pra revisão interna. Anexo novo na versão: refaz o plano. BORA_AJUSTE_PONTUAL=0 desliga.
  O render reaproveita os trechos prontos (cache por recorte), então só o que mudou é recodificado.
- **Timeline no app:** cada prévia ganha uma faixa com 1 quadro por segundo (original_meta.timeline_vN). No ajuste o editor marca vários trechos (toque no começo e no fim) com um pedido em cada;
  vai em original_meta.selecoes_vN e o motor liga cada trecho às palavras, segmentos, B-rolls e destaques daquele tempo.
- **Recursos de venda:** destaque 'preco' (De R$X branco riscado de vermelho + por R$Y num selo branco com barra e número na cor de destaque), 'selo' de campanha
  (BLACK/FRIDAY/até 50% em Anton inclinada e Sacramento; fundo escuro e desfocado no vídeo; logo_cliente.png da pasta do projeto entra embaixo), B-roll com 'velocidade' (câmera lenta) e até o corte.
- **Revisor com mudança esperada:** cada problema traz trecho (início e fim), motivo, a mudança que precisa aparecer e as opções; a rodada seguinte confere uma a uma (conferencia).
  Nenhuma rodada resolveu: nota_ia_vN.decisao_editorial (o app mostra "Precisa de decisão editorial" e marca os trechos na timeline). Confere também se a última fala fecha a ideia.
- **Marcações nos brutos:** ao pedir o vídeo, o editor marca trechos de cada vídeo do celular como fala principal, bastidor ou considerar (original_meta.marcas);
  a IA responde cada uma (plano.marcas) e o motor grava onde entrou na prévia ou por que ficou de fora (marcas_vN).
- **Legibilidade medida:** a verificação mede o fundo real (vídeo sem texto) atrás da legenda nos momentos de fala e acusa fundo claro demais.
- **Storytelling em três etapas (etapas.py, BORA_TRES_ETAPAS=0 volta ao plano direto):** 1) MAPA dos originais (mapa.json, uma vez por projeto: trechos com papel, qualidade e
  observação de imagem, cada um com arquivo e intervalo); 2) ROTEIRO com as falas literais em sequência (roteiro_vN.json), validado ANTES do render: abertura respondida,
  falas ligadas, fechamento que conclui (refaz uma vez com a crítica; o que sobrar vai pro editor decidir); 3) PLANO de edição com os segmentos travados no roteiro.
  Tudo vai pro projeto (original_meta.mapa, roteiro_vN, custo_vN com tempo e tokens por etapa). Ajuste parte da versão escolhida (base_ajuste): só texto mantém áudio e cortes;
  outro fechamento troca só a parte citada e registra o que entrou no lugar (roteiro_vN.trocas). No app: abrir o roteiro, corrigir uma parte, escolher a versão base.
- **Modos do pedido (original_meta.modo):** história completa (padrão, sem duração fixa), só limpar pausas (todas as falas na ordem gravada, sem erro, repetição e bastidor,
  sem IA no roteiro) ou resumir para X s (limite validado no roteiro).
- **Rastreio por versão (rastreio_vN):** cada trecho do mapa diz se entrou na prévia (e em que segundo) ou em que etapa saiu (roteiro, plano, montagem) e por quê;
  mais o tempo: fala gravada, escolhida, prévia, tirado pela história e pelas pausas. O app mostra em "O que entrou e o que saiu".
- **Livro de regras único (etapas.livro):** mapa, roteiro, plano e a NOTA leem o mesmo texto (regras do motor + DNA Global + DNA do cliente); a régua da nota vem por cima dele.
- **Gancho e desfecho em par:** o roteiro escolhe primeiro a fala que abre a pergunta e o trecho que a responde (roteiro.par) e monta o resto entre os dois; pergunta e resposta
  de pessoas diferentes ficam juntas. O código confere se abre no gancho e fecha no desfecho.
- **Bastidor como cobertura:** trechos de bastidor dos takes de fala entram na lista de B-roll (só a imagem, a voz continua) pra cobrir fala boa com imagem fraca.
- **Restaurar fala:** em "O que entrou e o que saiu", cada trecho que saiu tem "Restaurar fala"; vai no ajuste como pedido de roteiro com arquivo, intervalo e palavras.
- **Quem fala, pelo som (vozes.py):** altura da voz (F0) de cada palavra, separada em voz grave e aguda; a transcrição numerada marca [voz grave]/[voz aguda] por frase
  e o mapa corrige 'quem' pela voz (o GPT chutava pelo texto e errava). Cache em vozes.json na pasta do projeto.
- **Vocabulário por cliente** (vocabulario.json ou campo 'vocabulario' do DNA): termos entram como dica pro Whisper e grafias erradas conhecidas são corrigidas (Mounjaro, Ozempic...).
- Legenda minimal branca com sombra de ~35%, acima da interface do Reels, **sem pontos**.
- Nunca cortar pedaço de palavra (ex.: "diabetes" virando "diabé"): finais fracos como "s" precisam ficar; conferir re-transcrevendo.
- No máximo 3 ou 4 frases de destaque, com linhas coladas e a palavra principal em creme #C8B9A7.
- **Dinamismo:** variar o estilo dos destaques no mesmo vídeo (Poppins pop, serifa itálica creme Merriweather Black Italic, lettering letra a letra)
  e, de vez em quando (2 a 3 por vídeo), uma **palavra solta**: só a palavra-chave, grande, em serifa itálica creme, na posição dos letterings
  (não dentro da legenda).
- Título (aprovado no diabetes, "T1b"): sem caixa e sem degradê ou bloco escuro atrás (regra geral: sombra só nas letras), na altura do peito. Três linhas coladas e com a MESMA largura:
  rótulo espaçado em Poppins Medium creme (ex.: DIA MUNDIAL DO DIABETES) + TEMA em Merriweather Black Italic creme (espaçado até a largura do rótulo)
  + pergunta curta em Poppins SemiBold branco. Sem filetes. Entrada suave (sobe 18 px + fade, em cascata).
- **NUNCA converter HDR para SDR, nem nos previews.** Todo render (inclusive 480p) sai do .MOV original em HDR (HLG/BT.2020/10 bits):
  `render_hdr.py <pasta> base.mp4 <altura>` + `render_hdr_texto.py base.mp4 legendas.ass saida.mp4` (textos convertidos para HLG
  com branco forte, ~91% do sinal, pra não parecer cinza; imagem intocada; nada de "cara de suavizado"). `render.py` com intermediários SDR NÃO deve mais ser usado para entregas.
- Primeiras versões e validações em 480p (altura 854), de preferência por trechos curtos; qualidade cheia só na final aprovada.
- Roteiro e ganchos: seguir `fabiola_reels_energeticos/ANALISE_REFERENCIAS.md` e `GUIA_ROTEIRO_GRAVACAO.md`.
- **Entrega de vídeo:** validações (480p) vão como .mp4 normal no chat (`display: render`), pra reproduzir direto.
  Só a **versão final 4K** vai dentro de um .zip (zip -0), com `display: attach`, pra baixar no celular.
  Final 4K: HEVC (libx265, tag hvc1) com a qualidade escolhida na aprovação no app: leve (crf 24, ~4 Mbps), alta (crf 16, padrão) ou máxima (crf 10). Trechos, B-roll e cards intermediários sobem junto (crf 14, 11 e 8).
  O crf 24 em 4K era fraco demais (3,9 Mbps, perdia detalhe e manchava os degradês); BORA_Q4K no bora.env muda o padrão.
- **Áudio fiel ao gravado** (microfone Hollyland já cancela ruído): sem redução de ruído, EQ ou compressor; só passa-alta 60 Hz e volume em -14 LUFS com ganho fixo (limitador só em picos).
- **Acer (render externo) se atualiza sozinho:** ele roda o MESMO código do editor (VPS), baixa o pacote em /worker/codigo (1,8 MB), confere hash, caminhos e sintaxe e só então troca a pasta;
  qualquer falha mantém o código antigo. Só o editor (VPS) é atualizado pelo cron do GitHub; o Acer acompanha em até 5 min (ou na hora, ao ser recusado).
  Só biblioteca do sistema nova pede reinstalar pelo zip: sobe BORA_IMAGEM no Dockerfile e IMAGEM_MIN no servidor.py. BORA_AUTOATUALIZAR=0 desliga.
- **Efeitos sonoros (dois papéis que NÃO se misturam, pedido do editor em 23/12/2026: "virou uma salada"):** *Destaques* (`original_meta.sfx = {destaques: [...]}`, `biblioteca.DESTAQUES`, no app `SDEST`, etapa Som): só `tic`, `clique` e `tecla` (só typing),
  em CADA palavra que entra no título e nos destaques, no ritmo da animação (`montagem.batidas`), nunca na legenda corrida nem na saída do destaque. Um som só por destaque já foi reprovado pelo editor ("tique, tique, tique"): não voltar.
  A principal bate cheia e as de apoio 4 dB abaixo; mais de um marcado, alterna palavra por palavra. A tecla tem 7 dB a mais que o tic (`BORA_SFX_TECLA_DB`): os médios dela somem embaixo da voz. Vídeo novo nasce com o tic; vazio = sem som.
  *Transições* (`original_meta.transicoes = [[arquivo, segundo do original, som]]`, `biblioteca.TROCAS`, no app `STROCA`, etapa Transições, só depois da v1): NADA automático, toca só na emenda que o editor escolheu. A emenda é achada pelo ponto do original
  (tolerância 0,6 s), então a escolha sobrevive a mudança de corte e de ordem, e vai no plano (`_transicoes`) pro 4K sair igual. `montagem.emendas` lista em `telas_vN.cortes` só os cortes que o olho percebe (outro take, outro enquadramento, salto > 2 s ou rosto que muda);
  corte de pausa não vira take. O botão "Sugerir pra mim" usa `sug` (`montagem.sugerir_trocas`: força >= 0,9, 8 s entre elas, longe de destaque e título). O app toca a transição nova por cima da prévia na hora (`rodaTr`), sem gerar versão.
  O impacto do som cai em cima do corte (no `suspense`, o fim da subida). Formatos antigos ainda valem: `'tic'`, `'tic_whoosh'` e `true` (whoosh e pop).
  Faixa separada, somada DEPOIS do ganho da voz, que continua sem EQ nem compressor. Volume igualado pelo que se ouve no celular (`_forca`), não pelo pico. O título é montado ANTES do render_base por causa disso.
  Tic, tecla e whoosh vêm do Drive (Bora Claude/Biblioteca/SoundFX; troca na aba Biblioteca ou por BORA_SFX_*). Trocar o som não chama a IA (`so_formato`). Os **sons da casa** (`biblioteca.CASA`, gravados do CapCut) ficam no bucket privado `previas/_sons/`: NUNCA no repositório, que é público.
- **Revisão por etapas (app, pedido do editor em 23/12/2026):** versão pra revisar abre um PAINEL (`painel`) com Corte, Legenda, Som, Transições e Final; cada etapa é uma tela (`telaEtapa`) com o vídeo em cima e "Aprovar". Tudo que muda fica num rascunho
  no aparelho (`RASC`, localStorage) e vira UMA versão no fim (`gerarVersao`). Legenda junta tudo que é texto: Estilo (galeria com miniatura real em `app/estilos`, um ou VÁRIOS ao mesmo tempo, ou "Só legenda"), Animação (aba própria: uma, várias ou "Misturar todas"), Título, Frases e Cores.
  Sem IA (`so_formato` + `pedido_telas {para, textos, titulo, cores}`, `grafia`, `sfx`, `sfx_vol`, `formato`, capa final); só o pedido nas falas (etapa Corte) usa a IA, e aí `motor.aplicar_pedido` põe os textos por cima do plano dela.
  `original_meta.textos` aceita lista de `textos.ESTILOS` ou `"nenhum"` (só legenda: os destaques ficam guardados em `_destaques_guardados` e voltam se o editor escolher um estilo). Frases: `telas_vN` (motor.telas_do_video) sai em todo render, guardado só
  nas duas últimas versões; projeto antigo pede em `GET /telas?p=` (refaz só a conta dos tempos). Correção com `para` vazio e `apagar` tira a palavra da legenda. Miniaturas: refazer quando mudar o desenho de um estilo. Teste: `teste_telas.py`.
  As mesmas etapas vêm ANTES da v1 (`pre(id)`, roteiro aguardando aprovação): Roteiro, Legenda, Som e Final. `gerarV1` aprova o roteiro e grava as escolhas de uma vez (`pedido_telas.para` = versão 1; campo de título vazio = a IA cria), então a v1
  já nasce pronta. Sem aprovar o roteiro não gera; mexeu nele depois de aprovar, pede o ok de novo. No novo projeto, título, sons e cores ficam recolhidos (opcional).
  A etapa Roteiro só mexe na HISTÓRIA (`cliqueRoteiro`, botões `data-rt`): tirar, ordem, gancho, cena antes, desfazer. O lápis edita o texto corrido da fala ou de todas (`salvaTextos`/`casaTexto`): apagou, sai do vídeo (no meio, a fala vira duas partes com `corte_fim`/`corte_inicio`); trocou, só a legenda. A legenda frase a frase fica na etapa Legenda, aba Frases (`telasPre` antes da v1). Tirar um destaque só: na mesma aba, toca na frase (`meta.sem_destaque` = [[início, fim]] em índice de palavra, vale pra todas as versões seguintes).
  "Ouvir tudo" toca os trechos do original em sequência por `/trecho` (player `RP`, um <video> só). `partes[].tempos` = começo e fim de cada palavra, gravado na pausa do roteiro, pra cortar e ouvir na hora certa.
  O app se atualiza sozinho (`versaoNova`): a cada minuto compara o index.html do servidor com o que está aberto; nas listas recarrega, no meio de um projeto mostra o botão "Tem versão nova do app" (uma recarga por versão).
  Player da prévia: um <video> só (`VD`) que muda de casa (`casaVd`): quadro da etapa ou tela cheia (`abreTela`, camada própria porque o iPhone não dá tela cheia com os nossos botões). Toda busca passa por `vaiPra` (barra, −5/−1/+1/+5 s, setas).
- Respostas em português, linguagem natural, sem travessões.
- **Acer ocupado com um 4K (pedido do editor em 23/12/2026):** o Acer faz UM trabalho por vez (4 núcleos, 16 GB; dois 4K juntos não valem). Com ele num 4K, ou com um 4K já na vez, transcrição e prévia dos outros vídeos vão pro VPS (`servidor.acer_no_4k`);
  na hora da prévia olha de novo, e se o 4K acabou ela vai pro Acer, que é mais rápido. 4K conferindo ou enviando (96% ou mais) não conta. Se o Acer está numa prévia ou transcrição (minutos), o próximo espera a vez; o segundo 4K também espera. Teste: `teste_fila_acer.py`.
- **Direto pro 4K (pedido do editor em 23/12/2026):** na etapa Final, com mudança sem IA e no mesmo formato, dá pra escolher "Direto pro 4K". O app grava `original_meta.aprovar_direto` = número da versão (+ `qualidade_4k`) e gera a versão normal;
  `servidor.seguir_pro_4k` aprova sozinho (rpc `aprovar_projeto`, a mesma do botão) quando a prévia termina e a checagem não tem problema NOVO em relação à versão anterior. Com problema: fica em revisão, `parou_4k {versao, motivos}` e aviso no celular.
  Pedido nas falas (IA) ou troca de formato nunca vão direto: precisam ser vistos. Roda por último em `processar`, porque quem regravar o original_meta depois dele faria o 4K entrar duas vezes. Teste: `teste_direto.py`.
- **Testes antes de subir:** ajustes de layout, visual ou texto do app sobem direto, sem teste. Teste completo do motor (testes_regras.py, teste_completo.py e, se mexer no Acer, teste_render_externo.py) só quando a mudança pode comprometer uma entrega: montagem do vídeo, imagem, áudio, 4K, fila ou envio de arquivos.
- **Aprovação do roteiro obrigatória (Diretor Bora, fase A):** na primeira versão (sem ajuste), depois de mapa e roteiro o motor PARA (`motor.AguardaAprovacao`, não é erro) e grava
  `diagnostico_vN`, `roteiro_vN` (com palavra_inicio/fim), `fora_vN` (falas boas que ficaram de fora) e `aprovacao={versao, estado:'aguardando'}`. Nada de plano nem render antes.
  No app o editor vê o diagnóstico, cada fala (arquivo, intervalo, motivo), assiste ao trecho do original (rota `/trecho`, 480p, cacheada), remove, restaura e reordena (exceto "só limpar pausas"), e aprova.
  A aprovação grava `roteiro_aprovado_vN` e libera a fila; o motor aplica exatamente essa lista (sem refazer pela IA) e segue pro plano. Reinício do servidor não repete a IA (lê roteiro_vN.json).
  `BORA_APROVAR_ROTEIRO=0` ou `original_meta.edicao_direta` pulam a pausa. Ajustes de versões seguintes não pausam.

- **Formato do vídeo (`original_meta.formato`: 'vertical' padrão | 'horizontal'):** o formato fica gravado no plano (`_formato`), então o 4K sai igual à prévia aprovada. `altura` é sempre o LADO MAIOR
  (`montagem.tela`): horizontal 854x480 na prévia e 3840x2160 no 4K, zoom bem leve (`ENQ_H`), textos na tela virtual de `textos.TELAS`, cache `_trechos_{altura}h`. Briefing não muda o formato.
  "Refazer em horizontal/vertical" no app grava `so_formato={para: n}`: a versão n reaproveita o plano anterior sem chamar a IA. Teste: `teste_formato.py`.
- **Palavra solta do Whisper** (`montagem.realinhar_soltas`): 1ª palavra marcada segundos antes da frase, num ponto sem voz, volta pra perto dela (o vídeo abria com a pessoa se posicionando).
- **Sombra dos textos (combinado com o editor, medida no Captions):** nuvem preta difusa, solta da letra, UMA por linha (`textos.sombra_solta`, camada 0; `BORA_SOMBRA_DY/BLUR/OP/CAMADAS`). Vale pra destaques e legenda.
  Nunca sombra por letra (no lettering uma manchava a vizinha). O título do gancho ainda usa a sombra antiga (`SOMBRA`). O cabeçalho do ASS precisa de `LayoutResX/Y`: sem ele o `\blur` é contado em pixels do vídeo e a prévia sai diferente do 4K. Teste: `teste_sombra.py`.
- **Animação dos destaques (medida no Captions):** nada se move. Cada palavra, com a sombra dela, abre no lugar com fade curto na hora em que é falada (`textos.linha` com `entrada='suave'`, `tempos_palavras`, `SUAVE`). O editor reprovou a subida letra a letra, que tremia. Só o estilo `pop` tem salto.
