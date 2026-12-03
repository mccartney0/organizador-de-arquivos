# Organizador HD Local

Aplicação desktop local para analisar e limpar acervos grandes de arquivos, com foco em milhares de vídeos. Ela foi construída para o Windows 11 detectado no computador conectado, usando Python 3.14.3 e Tkinter, sem dependências externas obrigatórias.

## Como abrir

Dê duplo clique em `iniciar_organizador_hd.bat`. A janela da aplicação será aberta diretamente no computador. O arquivo `organizador_hd.py` é o código principal e `ARQUITETURA.md` descreve as decisões de segurança.

## Fluxo recomendado para um HD cheio

Escolha a pasta raiz do acervo e clique em **Analisar HD**. A primeira etapa percorre subpastas em modo somente leitura e cria um índice SQLite local. Enquanto a análise estiver em andamento, nenhum arquivo é movido, apagado, renomeado ou aberto.

Depois de concluída a análise, use **Relatório** para ver categorias, extensões mais frequentes e os maiores arquivos. Para trabalhar só com vídeos, marque **Somente vídeos** e ordene a tabela pela coluna **Tamanho**. A busca procura em nome, extensão e caminho.

A aba **Uso por pasta** serve para descobrir rapidamente onde o espaço do disco está sendo consumido. Clique em **Medir raiz analisada** para somar o tamanho real dos arquivos e subpastas do nível atual, sem gravar cada item no índice principal. A lista é ordenada do maior para o menor; dê duplo clique em uma pasta para aprofundar e use **Subir um nível** para voltar. Arquivos de sistema como `pagefile.sys`, `hiberfil.sys` e `swapfile.sys` são identificados na própria tabela. Pastas de dependências e caches de desenvolvimento, como `node_modules`, `vendor`, `.venv`, `.gradle` e `target`, são ignoradas pela indexação normal, mas continuam podendo ser medidas nessa aba quando você quiser investigar uso de espaço.

Para descobrir duplicados exatos, abra a aba **Duplicados exatos** e clique em **Calcular hashes SHA-256**. Esta aba **não usa o nome como critério**: um grupo só é confirmado quando os arquivos têm o mesmo conteúdo completo, comprovado pelo mesmo SHA-256, depois da etapa de candidatos com o mesmo tamanho. O programa evita recalcular hashes que continuam válidos e detecta mudanças feitas fora dele por tamanho e data. Use **Recalcular todos** quando quiser repetir a leitura completa mesmo sem mudança aparente.

Para nomes parecidos, abra **Nomes similares** e clique em **Encontrar nomes similares**. Essa aba é propositalmente separada: o agrupamento usa nome normalizado e similaridade textual, portanto é apenas uma sugestão e **não prova que o conteúdo seja igual**. Use **Comparar grupo selecionado** para examinar tamanho, data, hash e caminho antes de agir.

Para renomear, selecione arquivos na aba **Arquivos** e clique em **Renomear selecionados**. A prévia detecta colisões, preserva extensões e permite substituir texto, aplicar prefixo, sufixo e numeração. A confirmação final é necessária.

Para liberar espaço com possibilidade de desfazer, selecione os arquivos e use **Enviar para quarentena**. A aplicação cria `_Organizador_HD_Quarentena` dentro da pasta analisada, move os arquivos mantendo a estrutura relativa e grava `manifest.jsonl`. Na aba **Quarentena / restauração**, é possível restaurar os itens aos caminhos originais, desde que o destino não esteja ocupado.

## Pastas mais pesadas

Abra a aba **Pastas mais pesadas** e use **Medir pastas da seleção** (o caminho
informado no topo) ou escolha uma unidade e clique em **Medir unidade**. Esta
medição é independente da análise de arquivos: inclui pastas ocultas, `.git` e
caches, sem ler o conteúdo dos arquivos nem seguir links/junctions. A pasta do
Windows e dependências (`node_modules`, `vendor`, `bower_components`, `.venv`,
`venv`, `__pycache__`, `Pods`, `.next` e `.nuxt`) são ignoradas, inclusive nos totais.
O espaço usado da unidade continua mostrando o consumo completo do disco.
Refaça medições antigas para aplicar essas exclusões.

A tabela começa pelas subpastas imediatas, ordenadas por tamanho, e mostra caminho,
tamanho acumulado, percentual da raiz, quantidade de arquivos e observações para
ajudar na decisão. Dê duplo clique para detalhar uma pasta ou marque **Ranking de
todas as subpastas** para localizar os maiores itens em qualquer profundidade.
Há busca por caminho, ordenação pelas colunas, abertura no Explorer e cópia do caminho.
O tamanho de uma pasta já inclui seus descendentes: não some pais e filhos.
Arquivos diretamente na raiz aparecem no resumo, fora da lista de subpastas.

A medição ocorre em segundo plano, mostra o caminho atual e pode ser interrompida.
Resultados interrompidos e falhas de acesso são identificados como parciais.
Pastas inacessíveis não são consideradas vazias com sucesso: a falha aparece no
relatório. Vínculos ignorados também são contabilizados. Tamanhos são lógicos e
podem diferir do uso físico por compressão, hardlinks e arquivos somente na nuvem.

O último resultado fica em `%LOCALAPPDATA%\OrganizadorHD\pastas.json` e pode ser
reaberto por **Último relatório**. A tabela exibe até 1.000 linhas por vez; **Exportar
pastas CSV** inclui todas as pastas do filtro atual, com data e indicação de resultado
parcial. Refaça a medição após mover ou apagar arquivos. Esta aba não executa limpezas.

## Proteções de arquivos

A aplicação não apaga permanentemente arquivos durante o fluxo normal. Ela não escolhe sozinha o que deve ser removido. A recomendação de manter o maior arquivo é apenas um auxílio para comparação; confira resolução, duração e conteúdo em seu player antes de colocar algo em quarentena.

## Análise opcional de vídeos

O computador conectado possui `ffprobe` e `ffmpeg` disponíveis. Na aba **Arquivos**, selecione vídeos e clique em **Analisar vídeos selecionados** ou clique em **Analisar todos os vídeos**. A operação ocorre em segundo plano e exibe resolução, duração, codec de vídeo/áudio, FPS, bitrate e contêiner na tabela. A análise não move, renomeia, exclui nem regrava o vídeo.

Nas telas de comparação, as mesmas informações aparecem para cada arquivo. O botão **Analisar vídeo** força uma nova leitura do item selecionado. O botão **Miniatura** gera uma imagem PNG somente quando solicitado; se já existir uma versão em cache, ela é reutilizada. O cache fica em `%LOCALAPPDATA%\\OrganizadorHD\\thumbnails`, separado do acervo original. Essas tabelas agora aceitam seleção múltipla, **Selecionar tudo**, **Limpar seleção**, renomeação em massa, quarentena em massa e exclusão em massa.

Na aba **Duplicados exatos**, selecione vários grupos ou use **Selecionar tudo**. As ações **Quarentena dos duplicados** e **Excluir duplicados** mantêm automaticamente o maior arquivo de cada grupo e agem apenas nos demais. Na aba **Nomes similares**, as ações em massa afetam todos os arquivos dos grupos escolhidos, com aviso explícito, pois nome semelhante não prova conteúdo igual.

Se `ffprobe` ou `ffmpeg` não forem encontrados, a aplicação continua funcionando com classificação, hashes, comparação, renomeação e quarentena; apenas os controles de vídeo ficam indisponíveis até que o FFmpeg seja instalado e o programa seja reiniciado. Arquivos corrompidos ou incompatíveis aparecem com erro de análise, sem interromper os demais vídeos.

## Arquivos de dados

O índice fica em `%LOCALAPPDATA%\OrganizadorHD\index.sqlite3`. A tabela principal contém os metadados dos arquivos; a tabela `video_metadata` guarda a análise de vídeos e a referência do cache de miniaturas. O índice contém metadados e hashes calculados, não cópias dos arquivos. O CSV exportado inclui também resolução, duração, codecs, FPS, bitrate, contêiner e erros de análise.

## Observações

A varredura básica continua sem depender do FFmpeg/ffprobe e não abre nem decodifica vídeos. A análise avançada é opcional, usa os executáveis somente nos vídeos solicitados e ocorre em worker separado. A comparação por tamanho, data, nome, SHA-256 e metadados de vídeo cobre os cenários de limpeza sem alterar o conteúdo.

## Teste rápido

Os testes automatizados da medição de pastas podem ser executados com
`py -3 -m unittest discover -s tests -v`. Eles cobrem totais, diretórios ocultos,
cancelamento, falhas de acesso, junctions/ciclos e observações de segurança.

Para validar a instalação sem tocar em seu acervo, crie uma pasta de teste com alguns arquivos pequenos, analise essa pasta, renomeie uma cópia e envie outra para quarentena. Confirme a restauração pela aba correspondente antes de usar em seu HD principal.
