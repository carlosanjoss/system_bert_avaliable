# Radar Ódio

Aplicação de análise de CSV com React, Flask, SQLite, normalização C0 e quatro camadas de classificação. O código de inferência, o normalizador, as hipóteses e a configuração do checkpoint v15 estão neste repositório. Não é necessário clonar outro projeto.

**Para implantar na nuvem**, siga [GPU NVIDIA](#gpu-nvidia). Para levar uma análise em andamento, leia também [Migrar o histórico](#migrar-o-histórico) antes de iniciar o serviço no destino. O GitHub contém o código. A conta, os CSVs, o progresso e os pesos ficam fora do Git.

## Iniciar com Docker

Use Docker com contêineres Linux e Compose v2 ou mais recente. Na pasta com compose.yaml, execute

```sh
docker compose up -d --build
```

Acesse http://127.0.0.1:8765 e crie o usuário e a senha da instalação. A porta fica restrita à máquina local. O primeiro build precisa de internet para instalar as dependências. Para trocar a porta, copie .env.example para .env e ajuste RADAR_PORT.

Os volumes dados e modelos preservam a conta, as análises e os downloads entre reinicializações. A instalação nativa usa uma base local separada. Para parar, use `docker compose down`. A opção `-v` apagaria os volumes. Para conferir o serviço, use `docker compose ps` e `docker compose logs -f radar`.

## Instalar os modelos

- **Transferência com todos os modelos** — extraia Radar_modelos_v01.zip na raiz do projeto. Confira se existe checkpoint/model.pt e se as outras três pastas de revisão estão dentro de checkpoint/. O Docker monta essa pasta em modo de leitura. O pacote contém cerca de 7,1 GB de modelos e código de inferência. Só use cópias de procedência confiável.
- **Clone do GitHub** — as camadas 1, 2 e 4 são públicas. A camada 3 usa o modelo privado [Thraaxxxx/radarodio-v01-intensity-nli](https://huggingface.co/Thraaxxxx/radarodio-v01-intensity-nli/tree/46ac846fd679aafade65ea12bec851b9c82517ab). Todas usam revisões fixas. O sistema baixa apenas os modelos necessários para as camadas selecionadas com textos elegíveis.
- **Preparação antecipada** — use `docker compose run --rm radar python prepare_models.py 1 2 4` ou remova os números para preparar as quatro. Para bloquear downloads depois de preparar os modelos, defina HF_HUB_OFFLINE=1 no .env e rode `docker compose up -d`. Para iniciar uma imagem já construída sem atualizar dependências, use `docker compose up -d --no-build`.

O carregador prioriza os pesos em checkpoint/, depois o cache persistente e por último o download. O código personalizado dos ensembles é executado localmente. As entradas do CSV permanecem na máquina. O SHA-256 de model.pt é `1f6e6f75e3e38f8025e35ae9c6134b2fcf682c7107c8c58dedbd81ce291f1a8d`.

### Primeiro download da camada 3

1. Em uma conta com acesso ao modelo, crie um [token do Hugging Face](https://huggingface.co/settings/tokens) com permissão de leitura limitada a esse repositório.
2. Na pasta de compose.yaml, copie .env.example para .env se o arquivo ainda não existir. Preencha `HF_TOKEN`, mantenha `HF_HUB_OFFLINE=0` e deixe `RADAR_C3_URL` vazio.
3. Execute `docker compose up -d --build` e selecione a camada 3 na interface. Para antecipar o download de 1,11 GB, execute `docker compose run --rm radar python prepare_models.py 3`.

Depois da verificação de integridade, o modelo fica no volume modelos. Você pode remover o token do .env e executar `docker compose up -d` para recriar o serviço sem a credencial. Proteja o volume, pois o arquivo privado permanece disponível localmente. A autenticação do terminal do computador não é herdada pelo contêiner.

Para usar um servidor alternativo, configure `RADAR_C3_URL` com uma URL HTTPS direta do mesmo arquivo. Essa opção substitui o download do Hub quando os pesos ainda não estão disponíveis. O token do Hub não é enviado pela aplicação a esse endereço.

## GPU NVIDIA

A imagem padrão usa CPU. Para a nuvem, use uma máquina Linux com GPU NVIDIA, driver compatível com CUDA 13.2, Docker com acesso à GPU e Compose com suporte a `gpus: all`. Mantenha uma única instância da aplicação. Use armazenamento persistente para os volumes `dados` (conta, SQLite e progresso) e `modelos` (cache). Reserve espaço adicional para uploads temporários, resultados e backups.

### Preparar o servidor

Em uma instalação nova, execute em um terminal Linux com acesso ao repositório.

```sh
git clone https://github.com/carlosanjoss/system_bert_avaliable.git
cd system_bert_avaliable
cp -n .env.example .env
```

Edite o arquivo `.env` no servidor. Use `RADAR_DEVICE=cuda` para que a inferência falhe explicitamente se a GPU estiver indisponível. Mantenha `HF_HUB_OFFLINE=0` para baixar os modelos sob demanda. Para usar C3 sem uma cópia local do checkpoint, configure `HF_TOKEN` conforme [Primeiro download da camada 3](#primeiro-download-da-camada-3). Guarde o token fora do Git.

Valide a configuração, construa a imagem e teste uma operação na GPU antes de importar dados. O último comando deve imprimir o nome da placa e o valor 1.0.

```sh
docker compose -f compose.yaml -f compose.gpu.yaml config --quiet
docker compose -f compose.yaml -f compose.gpu.yaml build radar
docker compose -f compose.yaml -f compose.gpu.yaml run --rm -T radar python -c "import torch; print(torch.cuda.get_device_name(0), torch.ones(1, device='cuda').item())"
```

**Se for restaurar uma análise, faça a restauração agora**, antes de criar a conta ou iniciar o serviço. Em seguida, inicie a aplicação.

```sh
docker compose -f compose.yaml -f compose.gpu.yaml up -d --no-build
docker compose -f compose.yaml -f compose.gpu.yaml ps
```

Use os dois arquivos Compose em todas as operações na GPU. Após atualizar o código, repita o build. O estado `healthy` verifica a API. Para validar a inferência, execute C1 em um CSV pequeno e acompanhe `nvidia-smi` no servidor. A C0 roda na CPU. As camadas C1 a C4 carregam os modelos conforme a demanda. Para voltar à CPU, ajuste `RADAR_DEVICE=cpu` e reconstrua com o Compose padrão.

### Acesso remoto

A aplicação publica a porta apenas em `127.0.0.1` e aceita os hosts `localhost` e `127.0.0.1`. Para acessar pelo seu computador, substitua o usuário e o servidor no comando abaixo e mantenha o terminal aberto.

```sh
ssh -N -L 8766:127.0.0.1:8765 usuario@servidor
```

Abra http://127.0.0.1:8766 e crie a conta da instalação ou entre com a conta restaurada. Se alterar `RADAR_PORT`, substitua 8765 no túnel. Para publicar em um domínio, a equipe precisa configurar o proxy HTTPS, o host aceito pela aplicação e os limites e tempos de envio de arquivos grandes. Mantenha o primeiro cadastro restrito ao administrador.

### Migrar o histórico

1. Na origem, pause a análise e aguarde a confirmação da pausa. Anote a camada e o número de linhas processadas. Aguarde também o fim de uploads e downloads. Pare o serviço da origem para copiar o SQLite sem gravações simultâneas.
2. Na pasta do projeto de origem com Docker CPU, execute os comandos abaixo em **Bash ou Prompt de Comando do Windows (cmd.exe)**. A saída é binária. Escolha um nome de arquivo novo fora do repositório.

```sh
docker compose stop radar
docker compose run --rm -T --no-deps radar tar -C /data -cf - . > ../radar-dados.tar
```

3. Transfira o arquivo por um canal privado, por exemplo SCP, para a pasta acima do repositório no servidor. Compare o SHA-256 na origem e no destino com `Get-FileHash ..\radar-dados.tar` no PowerShell ou `sha256sum ../radar-dados.tar` no Linux. O arquivo contém textos originais e o hash da senha. Proteja-o como o banco de produção.
4. Na pasta do projeto no servidor GPU, após construir a imagem e com o serviço parado, restaure em um volume **vazio**. O comando interrompe a restauração se já houver arquivos no destino. Use somente um backup de origem confiável.

```sh
docker compose -f compose.yaml -f compose.gpu.yaml run --rm -T --no-deps radar sh -ec 'test -z "$(ls -A /data)" && tar -C /data -xf - --strip-components=1' < ../radar-dados.tar
```

5. Inicie o serviço conforme [Preparar o servidor](#preparar-o-servidor). Entre com a conta anterior, abra **Histórico** e confira a C0, a camada pausada e a contagem salva antes de retomar. O progresso é gravado por lote. Reenviar o CSV criaria outra análise. Mantenha a origem preservada até confirmar a retomada no servidor.

## Analisar um CSV

1. Envie um CSV com cabeçalhos únicos. Não há limite fixo de tamanho do arquivo na aplicação. Reserve espaço para os arquivos temporários, o SQLite e os resultados. Um proxy externo pode impor limites próprios. O percentual acompanha o envio. Mantenha a página aberta enquanto o sistema importa os registros. Use preferencialmente UTF-8. O importador também tenta Windows-1252 e detecta vírgula, ponto e vírgula, tabulação ou barra vertical no cabeçalho.
2. Na prévia, clique no cabeçalho da coluna que deseja analisar ou use o seletor de texto. A tabela mostra seis linhas por página e coloca a coluna escolhida em destaque. Clique em uma célula destacada para comparar o original com o texto normalizado antes da tokenização. Linhas vazias após a normalização são ignoradas. O modelo pode truncar textos longos. A escolha vale para o arquivo inteiro e fica bloqueada após o início da análise.
3. Se houver uma coluna chamada `texto`, ela vem pré-selecionada. Confira a origem na prévia. Use **Só normalizar** para exportar o CSV com `text_normalized` sem carregar modelos. Por padrão, C0 e C1 vêm ativadas. Use **Todas as camadas** ou escolha as etapas opcionais. A C0 fornece automaticamente a entrada das etapas seguintes, inclusive ao reabrir o histórico. C2, C3 e C4 incluem a C1 como pré-requisito e recebem apenas as linhas classificadas como hate.
4. Acompanhe as linhas por segundo e a estimativa da camada após o primeiro lote. A pausa ocorre entre lotes. Em caso de reinício, abra **Histórico**, selecione o arquivo e retome. Execute uma análise por vez.
5. Após as métricas, **Dados avaliados** mostra as colunas originais e as das camadas concluídas. Navegue em grupos de até 20 registros ou informe a linha original. Se estiver vazia, a tabela avança até a próxima com texto ou mostra a última página. Clique em uma linha para ler células longas. **Baixar CSV** exporta todas as páginas na ordem original das colunas, mesmo que a tela priorize as classificações. Para acrescentar outras camadas, volte ao mesmo arquivo pelo histórico. Um novo upload inicia uma análise independente.

A saída exclui apenas as linhas sem texto normalizado, incluindo aquelas com somente espaços ou marcas invisíveis de formatação. O histórico mantém essas linhas na contagem de entradas. O CSV conserva todas as colunas e a ordem dos registros restantes, com UTF-8 com BOM e o separador detectado. Se houver conflito de nomes, a nova coluna recebe o prefixo radar_. Listas e detalhes são JSON. O CSV contém o texto original, inclusive dados pessoais e eventuais fórmulas. Importe como texto em planilhas se a origem for desconhecida.

A C0 amplia a regra de menções do BERT v0.1. Reconhece nomes acentuados, hífens internos, arrobas repetidas e menções adjacentes, mesmo sem espaço antes da arroba. Por exemplo, `oi@João-123!` vira `oi<USER>!`. URLs e e-mails têm prioridade. Sem separador entre o nome e a palavra seguinte, a sequência inteira pode ser mascarada. Uma arroba isolada ou seguida de espaço é preservada. Apenas a coluna gerada passa por esse tratamento.

## Leitura dos resultados

- C0 usa `normalize_document` do BERT v0.1, preserva os espaços nas extremidades conforme a política e grava os resultados em lotes de mil registros. Cada linha é contada como vazia após normalização, modificada ou inalterada. Os totais de marcadores contam novas ocorrências de `<USER>`, `<URL>`, `<EMAIL>`, `<PHONE>` e `<ID>`, incluindo conversões de marcadores antigos. A regra não reconhece todas as formas de identificação e o CSV mantém os dados originais. Análises iniciadas na versão anterior à C0 preservam o processamento antigo, sem inventar métricas retroativas.
- C1 usa o ensemble binary do Radar Ódio v0.1. O percentual de hate exclui entradas sem texto após a normalização.
- C2 avalia dez categorias e preserva todos os rótulos que atingem seus respectivos limiares. Quando nenhum atinge o limiar, a aplicação atribui a categoria de maior pontuação (em empate, a primeira na ordem do modelo). Essa atribuição adicional aparece em `multilabel_labels` e nas métricas. A coluna `multilabel_below_threshold` vale `True` para essas atribuições e `False` para as previsões que atingiram os limiares. As dez pontuações originais permanecem disponíveis. Para reproduzir a saída original do modelo, considere a lista vazia quando o indicador for `True`. Linhas não avaliadas e resultados antigos sem o indicador ficam com a coluna em branco.
- C3 usa o checkpoint ordinal v15 do projeto NLI. PENDING requer revisão. CANDIDATE_AUTO é uma sugestão interna.
- C4 usa NLI zero-shot com hipóteses v2. Há 20 pares por texto. Resultados experimentais podem conter abstenções em algumas dimensões. Consulte layer4_details.
- Os percentuais de cada camada usam os textos avaliados nela. Os de C2 e C4 podem ultrapassar 100% quando somados. São distribuições das previsões. Medir acurácia ou F1 exige rótulos de referência.

## Desenvolvimento e testes

Com Python 3.11 e uv, o comando abaixo instala automaticamente as dependências no ambiente gerenciado e inicia a aplicação sem Docker. O frontend compilado está em static/. Para recompilá-lo, use Node.js 22 ou superior, `npm ci` e `npm run build`.

```sh
uv run --python 3.11 --with-requirements requirements.txt python app.py
```

Na execução nativa, exporte HF_TOKEN no terminal ou use `hf auth login` com uma conta autorizada. O arquivo .env é lido pelo Compose. Para materializar os quatro modelos em checkpoint/ a partir do cache ou dos downloads, execute `python export_models.py` em um ambiente com as dependências instaladas.

O teste `python test_flow.py` usa textos sintéticos, as quatro camadas e um banco temporário. O teste `node browser-test.cjs` requer Windows, Chrome, dependências Node e o ambiente Python em .venv.

## Arquivos privados

O Git ignora os pesos, caches, logs, bancos, CSVs, arquivos ZIP e .env. A pasta data ou o volume dados contém o hash da senha, os textos originais e os resultados sem criptografia adicional. Restrinja o acesso a esses dados. Preserve o .gitignore e não envie o ZIP de modelos para o repositório. Para transferir o sistema sem os dados de pesquisa, utilize o código e somente a pasta checkpoint/ com os artefatos dos modelos.
