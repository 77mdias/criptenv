# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### API, web e CLI: auto-rotação ao expirar — 2027-01-02

- **"Auto-rotacionar ao expirar" agora rotaciona.** A opção existia e só avisava. Quem troca é o comando novo `criptenv ci rotate --env <ambiente>`, agendado uma vez por dia no GitHub Actions ou num cron: o servidor nunca tem a senha do cofre, então não pode gerar o valor.
- **O que ele faz:** troca por um valor aleatório os segredos vencidos com a política auto, recomeça o prazo com os mesmos dias, guarda a versão anterior no histórico e envia à hospedagem com auto-sync. Valor hexadecimal de 32 caracteres ou mais continua hexadecimal. URL e texto de várias linhas são recusados.
- **Só para valores que você mesmo cria.** Chave emitida por outro serviço, senha de banco e chave que cifra dados guardados parariam de funcionar. A tela e o guia avisam.
- **Se a hospedagem não receber** o valor novo, a execução do dia seguinte envia de novo.
- **Permissão:** usa um token de CI com `read:secrets` e `write:secrets`, limitado ao ambiente, mais a senha do cofre. O token sozinho não troca nada, e com a senha só troca o que está vencido e com a política auto. A auditoria registra qual token rotacionou.
- **Avisos:** com a política auto, o de vencido só chega se a troca não acontecer em 2 dias.
- **Quem já tinha escolhido auto** não perde nada: sem a tarefa agendada, o valor não muda.
- **`criptenv rotate`** passa a registrar no histórico e a encerrar o prazo do segredo. Antes, o aviso de vencido continuava.
- **A tela de validade** abre com o que está salvo. Antes voltava sempre para "Notificar" e 30 dias, e salvar trocava a política sem avisar.
- **Banco:** colunas novas `secret_expirations.rotation_days` e `integrations.target_synced_at` (migração `20270102_0025`). Um segredo auto que já tinha sido rotacionado à mão recomeça o prazo a partir daquela rotação.

### API: nomes digitados por usuários não viram link nos e-mails — 2027-01-02

- **Corrigido:** o nome do projeto e o de quem convida entravam como HTML no e-mail de convite. Dava para mandar um link falso, com a cara do CriptEnv, para qualquer endereço. O mesmo valia para o nome nos e-mails de boas-vindas e de agradecimento por contribuição.
- Nesses três e no de transferência de projeto, o nome sai como texto, numa linha só, com até 60 caracteres, e um endereço digitado nele não vira link.

### API e web: avisos de validade de segredos voltam a chegar — 2027-01-02

- **Corrigido:** desde 2026-09-20, nenhum aviso de validade chegava, nem no painel, nem por e-mail, nem por webhook. A busca de quem avisar falhava com o banco de verdade, e os testes usavam um simulado.
- **Quem recebe:** o dono do projeto e os administradores que aceitaram um convite. Uma vez quando o prazo se aproxima e outra quando vence.
- **Data nova depois de rotacionar** volta a avisar. Antes, um segredo só podia ser avisado uma vez na vida.
- **Segredo excluído ou ambiente arquivado** não gera aviso, nem aparece no cartão de atenção do painel.
- **O link** abre o segredo certo. Antes levava a uma página que não existe.
- **No painel**, o texto sai no idioma da pessoa.
- **O verificador roda ao ligar** e depois a cada 24 horas. Antes esperava 24 horas para a primeira vez, e cada atualização da API recomeçava a contagem.
- Uma falha num segredo, ou num destinatário, não impede mais os outros avisos. E-mail e webhook que falham são tentados de novo em outro dia, até três vezes, e a falha vai para o log.
- **Definir validade** pede um segredo que exista no ambiente. Um nome errado, ou um valor herdado, era aceito e nunca avisava. A tela agora diz quando não conseguiu salvar.
- **Excluir um segredo** apaga a validade dele. Um novo com o mesmo nome herdava a data antiga.

### CLI 0.4.0 (PyPI) — 2027-01-02

- **Atenção em scripts:** `ci tokens create` e `api-keys create` sem prazo passam a criar credenciais de 90 dias. Para uma que não vence, `--no-expiry`.
- **Senha do cofre:** `projects create` e `projects rekey` exigem 12 caracteres e recusam senhas comuns. Os projetos que existem continuam abrindo.
- **2FA:** `projects delete`, `profile delete`, `profile update --email` e `2fa setup` pedem o código quando a conta tem 2FA. A 0.3.0 é recusada nesses comandos.
- **`ci deploy`, `import` e `set`** não recifram mais o que não mudou: deploys repetidos deixam de encher o histórico de versões.
- **`profile delete`** avisa que os projetos saem junto, e não termina mais com erro depois de excluir.
- As recusas da API aparecem como texto. A 0.3.0 e a 0.4.0 leem os cofres uma da outra.

### Política de Privacidade 2.2 — 2027-01-02

- **Exclusão da conta (8.1 e 8.2):** o texto passa a dizer o que acontece com projetos que têm outros membros, a transferência de titularidade e o código do 2FA. Novos cadastros registram a versão `2.2`. Os Termos de Uso não mudam.

### API e web: passar um projeto para outra pessoa — 2027-01-02

- **Em Equipe, no projeto, o dono passa o projeto** para quem já é membro. Essa pessoa vira dona, e quem passou continua como administrador. Com 2FA ativo, pede o código.
- **O projeto segue o plano do novo dono** e ocupa um dos projetos dele. Se o plano estiver cheio, a transferência é recusada (402). O que passar dos outros limites continua lá, como já acontece ao descer de plano.
- **Os dois recebem um e-mail**, e a ação fica na auditoria (`project.transferred`).
- **Excluir a conta** ganha essa saída para quem é dono de projeto com outros membros.
- **Só para quem aceitou um convite.** `POST /members` adiciona alguém sem perguntar; essa pessoa não pode receber o projeto até aceitar um convite. A migração `20270102_0024` preenche `accepted_at` de quem já tinha aceitado.
- **Mudar papel, remover membro, excluir e transferir** esperam um pelo outro. Ao mesmo tempo, podiam deixar o projeto sem dono.
- **Configurações:** "Deletar projeto" só aparece para o dono. Um administrador via a opção e recebia erro.
- API: `POST /api/v1/projects/{id}/transfer`.
- **Corrigido no celular:** em Equipe, os botões no fim da linha de cada membro ficavam fora do cartão.

### API, web e CLI: trocar o 2FA ou o e-mail pede o código atual — 2027-01-02

- **Segurança:** com o 2FA ligado, configurar de novo entregava um segredo e códigos de backup novos a quem tivesse só a sessão. Com eles dava para passar por qualquer confirmação por código. Agora pede o código atual. Ativar pela primeira vez não muda.
- **Trocar o e-mail da conta** também pede o código de quem tem 2FA: o e-mail redefine a senha, e a senha desliga o 2FA. Mudar só o nome não pede nada.
- **Confirmar o código do 2FA** aceita 5 tentativas em 15 minutos, como as outras confirmações. Antes dava para tentar sem limite por conta.
- **Corrigido:** salvar só o nome no perfil marcava o e-mail como não verificado.
- **CLI:** `profile delete` terminava com erro depois de excluir a conta e deixava a sessão local. Corrigido.

### API, web e CLI: excluir conta e projeto pede o código do 2FA — 2027-01-02

- **Quem tem 2FA ativo** confirma com o código do autenticador, ou um código de backup, para excluir a conta ou um projeto. Já era assim ao excluir um segredo no painel. Quem não tem 2FA não vê diferença.
- **CLI:** `profile delete` e `projects delete` pedem o código quando o servidor exige. **A CLI até a 0.3.0 não sabe pedir** e recebe uma recusa: nesse caso, use o painel.

### API e web: excluir projeto, conta e token de CI — 2027-01-02

- **Corrigido:** um projeto que já teve rotação, data de validade ou sessão de CI não podia ser excluído; uma conta dona de qualquer projeto também não; nem um token de CI já usado. O banco recusava, porque sobravam linhas apontando para o que saía.
- **Conta dona de projeto com outros membros:** a exclusão é recusada (409) e a tela lista os projetos, com link. Remova os membros ou exclua o projeto antes. Sem outros membros, os projetos saem junto com a conta.
- **Assinatura:** só é cancelada no Mercado Pago depois que o banco aceitou toda a exclusão. Antes, uma falha deixava a conta sem o plano.
- **A foto de perfil** também é apagada, como a Política de Privacidade promete. Se o e-mail de aviso ou a foto falharem, a exclusão continua valendo.
- **CLI:** `profile delete` avisa que os projetos saem junto, e as recusas da API aparecem como texto.

### Web: versões anteriores no painel do segredo — 2027-01-02

- **Versões anteriores** aparecem no painel de cada segredo: número, quando foi substituída e por quem. O valor só aparece a pedido, com o cofre aberto, e some em 30 segundos.
- **Abrir uma versão fica na auditoria**, gravado pelo servidor. Em produção, pede a senha do cofre como os valores atuais.
- Num valor herdado, o painel diz em qual ambiente está o histórico.

### Web: nome do segredo fora do endereço que vai ao servidor — 2027-01-02

- **Links para um segredo** usam `#key=NOME` no lugar de `?key=NOME`. O que vem depois do `#` o navegador não envia ao abrir a página. O nome ainda aparece no histórico do próprio navegador e nas chamadas da API sobre aquele segredo.
- **Um link não muda mais a rota chamada:** um nome forjado, com `../`, podia levar "Definir validade" a outro endereço da API.
- **Links antigos continuam funcionando** e são reescritos ao abrir.

### Web: produção pede a senha do cofre de novo — 2027-01-02

- **Revelar, copiar e exportar valores de produção** pedem a senha do cofre quando ela foi digitada há mais de 5 minutos. Desbloquear o cofre já conta.
- **Vale para valores herdados:** um ambiente filho que mostra um valor de produção também pede.
- **Senha errada não libera nada** e fica na auditoria, sem a senha.
- Protege uma tela esquecida aberta. Os limites estão em `docs/security/access-audit.md`.

### Web e CLI: tokens e chaves expiram em 90 dias por padrão — 2027-01-02

- **Tokens de CI e chaves de API novos** nascem com prazo de 90 dias. Não expirar passa a ser uma escolha: "Nunca expira" na tela, `--no-expiry` na CLI.
- **Atenção em scripts:** `criptenv ci tokens create` e `criptenv api-keys create` sem prazo criavam credenciais eternas; agora criam de 90 dias e dizem a data.
- **Campo vazio** na tela não vira "nunca": pede um número de 1 a 365.
- Credenciais já criadas não mudam. Na API, omitir o prazo continua criando uma sem expiração.

### Web e CLI: senha do cofre com 12 caracteres e sem senha comum — 2027-01-02

- **Projeto novo e troca de senha** exigem 12 caracteres e recusam senhas feitas de palavras comuns, anos, repetições ou sequências (`VaultPassw0rd!`, `iloveyou2026`). Uma frase comum com várias palavras passa.
- **Projetos existentes não mudam:** a senha atual continua abrindo, seja qual for. A regra só entra quando a senha for trocada.
- **Mesma regra no dashboard e na CLI**, com a mesma lista e os mesmos casos de teste. O servidor não participa: ele nunca vê a senha. Uma CLI antiga ainda aceita 8 caracteres.
- **A tela de troca de senha** avisa que as versões anteriores dos segredos são apagadas.

### API e web: últimas 10 versões de cada segredo, cifradas — 2027-01-02

- **O servidor guarda os 10 últimos valores** de cada segredo, com a mesma criptografia dos atuais, e continua sem poder lê-los. Vale para salvar, importar, rotacionar, CLI e CI, a partir desta versão.
- **Some junto:** excluir o segredo, o projeto ou um ambiente filho apaga o histórico. Um ambiente raiz é arquivado, com tudo dentro. Abrir ao time um ambiente restrito também apaga o histórico dele. Trocar a senha do cofre apaga o do projeto inteiro, porque a senha nova não abriria os valores antigos.
- **Só entra o que mudou.** Ao salvar, o dashboard devolve os valores intactos como estavam. Por isso a auditoria também passa a apontar só os segredos realmente alterados.
- **API:** `GET .../secrets/{chave}/versions` lista quando e por quem; `GET .../versions/{id}` entrega um valor cifrado e registra `secret.version_read`.
- **CLI:** `ci deploy`, `import` e `set` também devolvem intacto o que não mudou, a partir da 0.4.0. Até a 0.3.0, dez deploys do mesmo arquivo enchem o histórico com o mesmo valor.
- **Corrigido no dashboard:** a resposta atrasada de um ambiente não cai mais na tela de outro, e não dá para salvar um ambiente cujos segredos não carregaram, o que apagaria os demais.
- **Checksum calculado pela API** em todo envio. A primeira CLI mandava ali o hash do próprio valor, o que ajudaria quem tivesse o banco a adivinhar valores curtos.
- **Nomes de segredos ocultos nos logs da API**, no caminho das rotas e nos erros de banco.
- **Corrigido na API:** duas rotações quase simultâneas podiam gravar por cima uma da outra sem aviso. Agora a segunda recebe um conflito.
- Tabela nova `secret_versions`. A migração não altera as tabelas existentes.

### Web: rotacionar mostra o valor novo — 2027-01-02

- **Rotacionar um segredo** dava erro (`[object Object]`) e a tela continuava mostrando e copiando o valor antigo, embora o novo já estivesse salvo. A tela reenviava o cofre com a versão anterior. Agora ela relê o cofre, e o envio automático para a hospedagem leva o valor novo.
- **Mensagens de erro da API** em formato de objeto aparecem com o texto certo.

### Web e API: busca, histórico e idioma nos segredos — 2027-01-02

- **Busca por nome** na lista de segredos do ambiente. Selecionar todas e excluir valem só para o que a busca mostra.
- **Histórico de rotações** com botão próprio em cada linha, e agora com quem rotacionou. Os valores antigos não são guardados, e a tela diz isso.
- **Tokens de CI e chaves de API:** aviso de que aparecem uma única vez, dica de permissão mínima e alerta quando ficam sem prazo. O campo de expiração da chave mostrava "30" sem aplicar nada. A opção padrão continua sem expiração.
- **Textos no idioma escolhido:** título Projetos, abas de ambiente, botões do topo, permissões de token, papéis e datas. "1 membros" virou "1 membro".

### Web e API: filtros e idioma na auditoria do projeto — 2027-01-02

- **Filtros por autor e por período**, além do tipo de evento e do recurso. Autor inclui CI e chave de API.
- **Tipos de evento, recursos e papéis no idioma da tela**, também em Atividade. O nome técnico fica na dica do texto e na exportação.
- **Leituras aparecem com nome:** baixar segredos cifrados e excluir ou vencer um ambiente eram mostrados como ação desconhecida.
- **CSV do projeto** usa o mesmo formato de Atividade, protegido contra fórmula de planilha, com a coluna `details`. Antes a coluna de metadados saía `undefined`.
- **API:** `GET /api/v1/projects/{id}/audit` aceita `auth_type`, `actor_id`, `from` e `to`.

### Web e API: sessões reais na Conta e selo de segurança explicado — 2027-01-02

- **"Nenhuma sessão ativa" não aparece mais por engano.** A tela mostrava isso enquanto a lista carregava e também quando a chamada falhava. Agora diz que está carregando ou que falhou, com "Tentar de novo".
- **Cadastro não cria mais uma sessão fantasma.** Um único login aparecia como dois dispositivos. As sessões fantasmas antigas somem por inatividade (20 dias) ou em "Encerrar outras".
- **Sair apaga a chave do cofre da memória.** Antes, outra pessoa do projeto que entrasse na mesma aba encontrava o cofre aberto.
- **Lista de sessões:** a atual vem primeiro, com navegador, início e última atividade. Sessões da CLI são identificadas como tal.
- **Sair que falha não finge que saiu:** a tela avisa que a sessão continua ativa.
- **Problemas graves de segurança** (2FA desligado, segredo vencido) aparecem na Conta e na Visão geral do projeto, com link direto para resolver. O contador do menu usa a mesma regra e se atualiza ao ligar o 2FA.
- **ID do projeto:** a Visão geral explica que ele não é segredo.

### Web: integrações sem escolha automática — 2027-01-02

- **Nada vem preenchido:** o projeto, o nome e o ambiente de destino são escolhidos por quem conecta. Antes a página abria no primeiro projeto, o nome era "Vercel Production" e a sincronização caía em production quando o ambiente não existia na Vercel.
- **Produção pede confirmação** também para ligar o envio automático e para importar do provedor dentro de um ambiente de produção.
- **Token** com mostrar/ocultar. Some do formulário depois de salvo e ao trocar de projeto, e a API não o devolve.
- **Avisos de integração com erro** abrem a página já no projeto certo.

### Web e API: trilha de quem revelou, copiou e desbloqueou — 2027-01-02

- **Auditoria registra** revelar, copiar e exportar segredos, desbloquear e bloquear o cofre e senha do cofre errada, com autor, ambiente, nome da chave, IP e navegador. Nunca o valor nem a senha: a API recusa qualquer outro campo.
- **Sem registro, sem valor:** revelar, copiar e exportar só acontecem depois que o evento foi gravado.
- **O valor revelado se oculta em 30 segundos**, e também ao trocar de ambiente ou de projeto e ao bloquear o cofre.
- **Limites da trilha** em `docs/security/access-audit.md`. A doc da API de auditoria dizia que leituras não eram registradas; eram (`vault.pulled`).

### Web: ambiente, tipo e produção seguros por padrão — 2027-01-02

- **Segredos abre em Development** num projeto novo. Um ambiente padrão definido pelo projeto é respeitado, desde que não seja produção. Vale também para o comando pronto da Visão geral e da busca rápida.
- **Produção tem sinal próprio** (aba e aviso em vermelho) e pede confirmação para criar, editar ou importar segredos.
- **Variável nova nasce como Secret.** Escolher Config mostra que o valor fica legível na hospedagem. No `.env` importado, chaves novas também entram como Secret; as que já existem mantêm o tipo.
- **Sincronizar com o ambiente no ar** pede confirmação, dizendo de qual ambiente para qual conexão. Render e Cloudflare só têm esse destino.
- **Campo da chave** sem exemplo que pareça preenchido.
- **Links com `?env=`** continuam no ambiente pedido quando a lista de ambientes recarrega. Antes voltavam para o primeiro.

### Web: senha do cofre explicada antes de criar o projeto — 2027-01-02

- **Criar projeto:** texto curto sobre o que a senha do cofre faz, aviso de que ela não tem recuperação e uma caixa de confirmação. Os requisitos aparecem antes do erro, há medidor de força (só orienta, não bloqueia), mostrar/ocultar nos dois campos e marca nos obrigatórios. O mínimo continua em 8 caracteres.
- **Desbloqueio e troca da senha** (configurações do projeto) usam os mesmos campos e o mesmo aviso.
- **Um nome só:** "senha do cofre" em português, "vault password" em inglês e "contraseña de la bóveda" em espanhol, no dashboard e em `/docs`. Antes, o desbloqueio dizia "senha mestra", que é a senha do cofre pessoal.

### Web: textos de segurança da landing fiéis ao código — 2026-12-29

- **"Plaintext nunca cruza a rede" saiu.** Na sincronização com Vercel, Render e Cloudflare os valores passam pela API até o provedor, sem ser gravados. A seção de zero-knowledge agora declara essa exceção, e os outros trechos dizem o que o servidor **guarda** (só ciphertext), em vez do que ele "vê".
- **"Audit hash: chained" saiu.** A auditoria é um registro por projeto, sem encadeamento de hash.
- Mesma correção em português, inglês e espanhol.

### Documentação: o que o servidor guarda e a exceção da sincronização — 2026-12-29

- **`/docs`, login, ajuda e READMEs** deixam de dizer que o servidor "nunca vê" ou "nunca recebe" os valores em claro. Dizem que ele guarda só ciphertext e nunca recebe a chave.
- **Exceção declarada:** a página de zero-knowledge ganhou um aviso, e o modelo de ameaças explica o risco: na sincronização com Vercel, Render e Cloudflare, os valores passam em texto claro pela memória da API.
- **Imagem de compartilhamento** (`og-cover.png`) com a frase corrigida.

### Servidor: ensaio de restauração com o backup real — 2026-12-29

- **`deploy/vps/drill-restore.sh`:** restaura um backup de verdade na sua máquina, compara uma leitura com o servidor no ar e apaga tudo no fim. Não mostra nomes nem valores, e nenhum segredo de produção vai para o disco.
- **README da VPS:** configuração do `rclone` para o Cloudflare R2, como guardar e provar a chave privada, e o cuidado com um `backup.sh` que já exista na pasta.

### CLI 0.3.0 (PyPI): exportação de emergência — 2026-12-29

- **`emergency export`** grava um ambiente num arquivo cifrado no formato aberto `age`, com senha ou chave pública, depois de uma confirmação. Substitui o `.env` em texto claro guardado para emergências. Exige o programa `age`.
- **`emergency run`** sobe um comando com esse arquivo, sem falar com o servidor. O arquivo também abre só com `age -d`.
- **`import`, `push` e `diff`:** um valor com retorno de carro (`\r`) entre aspas deixa de ser cortado na leitura do `.env`.
- Procedimento, inclusive com Docker: `docs/features/emergency-export.md`.

### Servidor: backup cifrado, restauração testada e health confiável — 2026-12-29

- **`deploy/vps/backup.sh`:** banco e configuração cifrados com chave pública (`age`), sem texto claro em disco, com retenção, envio para outro provedor (`rclone`) e ping de sucesso ou falha.
- **`deploy/vps/restore.sh`:** recria a instância numa máquina nova. Recusa banco com dados e deixa túnel e agendador desligados até a conferência.
- **`deploy/vps/test-restore.sh`:** ensaio com dados fictícios, da instância original até ler um segredo na restaurada.
- **`/api/v1/health/ready` responde `503` com o banco fora.** Antes devolvia `200`, com o texto da exceção no corpo.
- **Compose da VPS:** o contêiner do Postgres não monta mais `./backups`.
- **Proposta de réplica de leitura** em `docs/superpowers/specs/2026-12-29-read-replica-proposal.md`; nada foi provisionado.

### CLI 0.3.0 (PyPI): subir com o servidor fora do ar (cache cifrado) — 2026-12-29

- **Cache cifrado, desligado por padrão:** com `CRIPTENV_CACHE_DIR`, cada leitura bem-sucedida grava uma cópia cifrada do ambiente. Se o servidor não responder ou devolver `5xx`, `criptenv run` sobe o app com ela e avisa no stderr. Se o servidor recusar a credencial, o cache não é usado; se a chave foi revogada ou expirou, é apagado.
- **Precisa da senha do cofre e da credencial:** a chave do cache nasce das duas e não é gravada. Mexer em qualquer byte, inclusive na data, invalida o arquivo.
- **Idade máxima de 72 h, falha fechada:** `CRIPTENV_CACHE_MAX_AGE` e `CRIPTENV_CACHE_STALE=warn` mudam a regra.
- **Comandos:** `cache status`, `cache refresh` e `cache clear`; `run --offline` e `run --online`; `export --offline` e `pull --offline`.
- **Queda mais rápida de perceber:** `run`, `export`, `pull` e `diff` fazem uma nova tentativa e param em 30 s no total (10 s se houver cache). O limite para conectar caiu de 15 para 5 s em todos os comandos. Página HTML de proxy não é mais despejada no terminal.
- **API:** quando a chave não pode ser verificada (banco fora, por exemplo), a resposta passa de `401 Invalid API key` para `503`. A CLI dizia que uma chave boa tinha sido revogada.
- Guia: `docs/features/offline-cache.md`.

### Cofre pessoal: pastas dentro de pastas — 2026-12-28

- **Subpastas:** "Nova pasta" ganhou o campo "Dentro de", que já vem com a pasta selecionada. Não há limite de níveis, e cada subpasta conta no limite de pastas do plano.
- **Mover pasta:** o lápis da pasta agora renomeia e move, junto com tudo o que há dentro dela. Uma pasta não pode ir para dentro dela mesma nem de uma subpasta sua.
- **Na lista:** as subpastas aparecem recuadas sob a pasta-mãe; no celular, no título e nos campos de pasta, com o caminho ("Trabalho / Clientes"). Cada pasta mostra só os próprios itens.
- **Apagar** uma pasta não apaga o que está dentro: os itens vão para "Sem pasta" e as subpastas, para o nível principal.
- **O servidor continua sem saber a organização:** a pasta-mãe vai cifrada junto com o nome. Sem migração e sem mudança na API.

### Cofre pessoal: layout em largura total e pastas reorganizadas — 2026-12-22

- **Largura total:** com o cofre aberto, a página deixa a largura de leitura do dashboard e vira um painel com a coluna de pastas à esquerda e a lista à direita. Configuração, desbloqueio e recuperação continuam na largura de antes.
- **Pastas organizadas:** "Todas" e "Sem pasta" ficam no topo, as pastas do usuário vêm abaixo sob o título "Pastas", cada uma com ícone e contagem, e "Nova pasta" fecha a lista. Na vista "Todas", cada item mostra a pasta em que está (telas largas).
- **Busca e filtros:** busca com ícone e filtros de tipo num controle segmentado, com o total de itens da vista ao lado do título.
- **Celular:** copiar e revelar ficam sempre visíveis em cada item, ao lado do menu de três pontos, que continua com todas as ações.

### Cofre pessoal: ver a senha enquanto edita — 2026-12-11

- **Botão de mostrar/ocultar** nos campos secretos do formulário de item (senha, número do cartão, CVV e frase secreta), ao criar e ao editar. Cada campo começa oculto e tem o próprio botão; fechar o diálogo oculta tudo de novo.

### Cofre pessoal: novos tipos e URL em todo item — 2026-12-09

- **Novos tipos:** cartão (nome, número, validade, CVV), identidade (nome completo, e-mail, telefone, documento, endereço) e chave SSH (chave privada, chave pública, frase secreta), cada um com notas, ícone e filtro próprios na lista.
- **URL em todo tipo:** nota segura e os tipos novos também têm o campo URL, que entra no resumo cifrado (como no login), aparece na busca e mostra o ícone do site quando os ícones estão ligados.
- **Proteção extra:** tudo além de título, URL e usuário fica no corpo, que a proteção extra guarda. Itens antigos abrem como antes: o servidor não muda, porque só guarda envelopes cifrados.

### CLI 0.2.5 (PyPI) — 2026-11-20

- **Ambientes filhos com herança:** `env create <nome> --parent <env> [--ttl 7d]` cria um ambiente que herda tudo do pai e guarda só o que muda. `unset <chave> --env <filho>` esconde uma chave herdada sem tocar no pai. `env show <env> --resolved` mostra a origem de cada chave (valores mascarados) e `env diff <filho>` compara os nomes com o pai. `get`, `list`, `export`, `run` e o sync de integrações leem o conjunto resolvido, e cada valor herdado é decifrado com a chave do ambiente de origem. CLIs anteriores falham no primeiro segredo herdado de um filho: atualizar antes de usar. Fluxo com git worktrees em `docs/features/environment-inheritance.md`.
- **Ambientes restritos:** `env create --restricted`, `env update --restricted` / `--open` e a restrição em `env list`.
- **Chave de API só de leitura:** a CLI mostra e explica a chave só de leitura; o token de CI lista os ambientes a que tem acesso.
- **Tipos Secret e Config:** as variáveis podem ser marcadas como secret ou config, e o tipo vai junto no sync. Variáveis de antes dos tipos ficam sem tipo e nunca rebaixam um Secret da Vercel.
- **Envio automático para a hospedagem ao salvar**, com `integrations sync --delete` para reenviar remoções pendentes depois de uma falha.

### Hero da landing: "o segredo" no lugar do modelo 3D — 2026-11-18

- **Hero novo:** saem o modelo 3D em Three.js e o gradiente de fundo. Entram um fragmento de luz com 90 estilhaços em órbita e um fundo de raios de luz com flocos desfocados, nos temas escuro e claro, com imagens de fundo próprias para tela estreita.
- **Sem script:** o loop de 16 s é só CSS, com keyframes em `translate`, `transform` e `opacity`, que rodam no compositor. Ele pausa quando o hero sai da tela e fica parado no primeiro quadro com `prefers-reduced-motion`.
- **Peso:** de 180 a 265 KB de imagens por tema e formato de tela, mais 7,6 KB de CSS comprimido; o hero deixa de carregar o Three.js.
- **Mobile:** a caixa da cena cresce de 400 para 572 px, para o fragmento aparecer acima do painel de terminal.
- **Origem:** as camadas e os keyframes de cada estilhaço saem de `ux-ui/motion/hero-secret/scripts/build_assets.py --web`, a partir das imagens-fonte; a mesma pasta guarda o filme HyperFrames em que o loop foi desenhado.

### Chat de suporte: Haiku, busca corrigida e respostas mais limpas — 2026-11-12

- **Modelo: Claude Haiku 5.5** no lugar do Sonnet 5.5. Num comparativo com a chave real (8 perguntas: Docker, preço, arrependimento, fora do assunto, inglês, token de CI só no staging, pegadinha de preço, ambiente restrito no Free), os dois acertaram as 8; o Haiku custou US$ 0,0033 contra US$ 0,054 do Sonnet. Sem fallback do servidor em recusa (o Haiku não tem).
- **Busca na documentação corrigida:** a terceira rodada de busca era recusada pela API ("thinking block bound to a different conversation"). Toda requisição passa a pedir `drop_block` (beta `thinking-binding-controls-2026-08-01`), que descarta o pensamento que não confere em vez de recusar a pergunta.
- **Resposta vazia:** se o modelo terminar sem texto, o chat diz que não encontrou a resposta e indica a documentação e o e-mail.
- **Formatação:** o painel mostra **negrito**, e o bot evita tabelas e títulos, que apareciam com os símbolos crus.
- **Base de conhecimento:** opções para limitar token de CI (`--environment`) e chave de API (`--env`) a um ambiente, e as unidades de validade.

### Chat de suporte com o Claude — 2026-11-12

- **Botão com a carinha de bot** no canto inferior direito da landing, das páginas legais e da documentação. Responde qualquer dúvida sobre o CriptEnv com o Claude Sonnet (`claude-sonnet-5-5`), no idioma da página, com streaming. A pessoa pode esconder o botão; o link **Suporte** no rodapé abre o chat de novo.
- **Conhecimento:** uma base de perguntas e respostas escrita para o suporte (produto, segurança, credenciais, Docker, CI, hospedagem, ambientes, equipe, planos, cobrança, cancelamento, conta), sempre carregada com cache, mais busca por trechos na documentação do site.
- **Custo e abuso:** 20 mensagens por hora por visitante, teto diário configurável (`SUPPORT_DAILY_LIMIT`, padrão 500), perguntas de até 1.000 caracteres, só as últimas 10 mensagens vão ao modelo. Sem `ANTHROPIC_API_KEY`, o chat fica desligado.
- **Privacidade:** o texto das conversas não é guardado nem vai para log; o histórico fica só no navegador. A Política de Privacidade passa à versão 2.1, com a Anthropic como operadora.
- O limitador de requisições em memória passa a respeitar a janela de cada bucket (antes expirava sempre em 60 s).

### Termos de Uso e Política de Privacidade 2.0: assinaturas — 2026-11-12

- **Termos de Uso:** deixam de descrever o serviço como só gratuito. Nova cláusula 5 com os planos e preços, contratação no Mercado Pago, renovação automática, 7 dias de tolerância para cobrança recusada, cancelamento, arrependimento em até 7 dias (art. 49 do CDC), troca de plano, conta acima do limite, exclusão da conta com assinatura ativa e nota fiscal. Se o serviço for descontinuado antes do fim de um período pago, a parte não usada é devolvida (1.5.1).
- **Política de Privacidade:** dados pedidos de quem assina (CPF ou CNPJ, nome, endereço, e-mail do pagador), para que servem, onde ficam e por quanto tempo; o Mercado Pago como operador da cobrança; dados do cartão nunca passam pelo CriptEnv; o que acontece com a assinatura e com as notas ao excluir a conta.
- **Aceite:** novos cadastros registram a versão `2.0` (`TERMS_VERSION`). A tela de assinatura passa a levar às regras de assinatura dos Termos antes do pagamento.
- `docs/legal/termos-de-uso-e-politica-de-privacidade.md` acompanha as duas páginas.

### Chave de API em rota que grava: 403 em vez de 401 — 2026-11-11

- Uma chave de API válida usada para gravar (`criptenv set`, `criptenv env create` e as outras rotas que exigem login ou token de CI) recebia `401` e a CLI dizia "a chave é inválida, venceu ou foi revogada". Agora recebe `403` com o motivo: chaves de API só leem segredos e auditoria; para alterar, use um token de CI (`criptenv ci login`) ou o login (`criptenv login`). Chave inválida ou revogada continua com `401`.

### Área logada: Atividade, Acessos, Segurança, Comparar e busca rápida (UX.5 e UX.6) — 2026-11-11

- **Atividade (`/activity`):** a auditoria de todos os seus projetos numa tela, com filtros por projeto, origem (pessoas, CI, chave de API), período e ação, guardados na URL. Agrupada por dia; exporta CSV do que está carregado (o CSV neutraliza células que começariam uma fórmula). Novo `GET /api/v1/me/audit`, que respeita a janela do plano de cada projeto e esconde os ambientes restritos de quem não é dono ou admin. O feed do dashboard usa o mesmo endpoint em vez de buscar projeto por projeto.
- **Acessos (`/access`):** tokens de CI e chaves de API de todos os projetos em que você é dono ou admin, com situação (ativa, vencida, revogada), sem expiração e sem uso há 30 dias. Revoga na própria tela, com confirmação. Novo `GET /api/v1/me/credentials`.
- **Segurança (`/security`):** nota de 0 a 100 e a lista do que corrigir, cada item com o link para onde se resolve: 2FA desligado e segredo vencido (graves), credencial sem expiração, credencial parada e ambiente sem envio há 90 dias (médios), projeto com mais de 2 donos ou admins e integração com erro (leves). Cada regra tira pontos uma vez. O menu mostra quantos problemas graves há. O `GET /me/overview` ganha `stale_secret_count` e `manager_count`.
- **Comparar ambientes (`/projects/{id}/compare`):** nova aba do projeto com as chaves que só existem em um ambiente e as que existem nos dois. Com o cofre destravado, compara os valores no navegador e mostra igual ou diferente com a prévia mascarada do `criptenv diff --show-values`. Nenhum valor sai do navegador.
- **Busca rápida (Ctrl/Cmd+K):** acha todas as telas, projetos, ambientes e os secrets do projeto aberto, e copia os comandos `criptenv list` e `criptenv run` do projeto. Funciona só com o teclado (setas e Enter) e com leitor de tela.
- **Estados vazios com o comando da CLI** e botão de copiar, em projetos, secrets, integrações e acessos.
- Decisões tomadas na implementação, com o porquê, em `docs/superpowers/plans/2026-11-11-ux5-ux6.md`.

### Landing e documentação: um acesso para cada lugar — 2026-11-11

- **Landing: nova seção "Um acesso para cada lugar"**, depois de "Como funciona", com quatro cartões: Login (você e o time), Token de CI (pipelines), Chave de API (contêineres e scripts, somente leitura) e Integração com a hospedagem (Vercel, Render, Cloudflare). Cada um diz para quem serve, o que pode fazer, mostra um comando real e aponta para a documentação. Nos três idiomas.
- **Documentação atualizada** para ambientes restritos e limites por plano (3, 5 e 7), chaves de API somente leitura e o papel de cada credencial: páginas de ambientes, autenticação, auditoria, tokens de CI, comandos da CLI (`env create --restricted`, `env update`, `api-keys create`), guias de equipe e migração, segurança, GitHub Action, READMEs e `docs/technical`.
- **Correções de texto que já estavam erradas:** o guia de equipe dizia que Developer edita segredos (gravar exige admin); exemplos criavam `development`, `staging` ou `production`, que já nascem com o projeto; o README da API listava o caminho antigo das chaves de API.

### Login dura 20 dias sem uso — 2026-11-11

- **`SESSION_INACTIVITY_DAYS` passa de 7 para 20.** Uma sessão (web ou CLI) só cai por falta de uso depois de 20 dias sem nenhuma requisição; o teto de 30 dias desde o login (`SESSION_EXPIRE_DAYS`) não muda. Instalações que definem a variável no próprio `.env` continuam com o valor de lá.
- Documentação da API atualizada nos três idiomas.

### Chaves de API só de leitura — 2026-11-11

Decisão do Jean: uma chave de API fica meses dentro de um contêiner ou de um arquivo e funciona sem senha nem segundo fator, então não deve conseguir alterar nem apagar nada. Gravar segredos e sincronizar com a hospedagem continua com o token de CI (sessão curta) e com o login.

- **Escopos de chave de API: só `read:secrets` e `read:audit`.** Saem `write:secrets`, `delete:secrets`, `write:integrations` e `admin:project`: criar ou alterar uma chave com eles responde 422, e a tela e a CLI deixam de oferecê-los. Nenhuma rota jamais aceitou chave de API para essas ações, então nenhuma chave perde algo que fazia.
- **`admin:project` deixa de valer como curinga.** Uma chave antiga criada pela CLI só com `admin:project` lia segredos por tabela e deixa de ler; crie outra com `read:secrets`. Escopos removidos que ficaram em chaves antigas não aparecem mais na lista e não dão acesso a nada.
- **`read:audit` passa a funcionar:** `GET /api/v1/projects/{id}/audit` aceita chave de API com esse escopo, para mandar o histórico a um painel de monitoramento. Só em chave para todos os ambientes (uma chave presa a um ambiente recebe 422 ao ser criada e 403 ao ler), sem os eventos de ambientes restritos, e com o papel atual de quem criou a chave.
- **Lista de ambientes na chave de API e no token de CI:** é lida de novo cada vez que o formulário abre (um ambiente criado na mesma página passa a aparecer), mostra os restritos marcados e explica que "Todos os ambientes" não inclui os restritos. No token de CI, o campo de texto livre virou essa mesma lista.
- Documentação da API (Autenticação) atualizada.

### Ambientes extras e ambientes restritos — 2026-11-10

Desenho em `docs/superpowers/specs/2026-11-10-restricted-environments-design.md`, plano em `docs/superpowers/plans/2026-11-10-restricted-environments.md`.

- **Limite de ambientes por projeto mudou: Free 3, Pro 5, Max 7.** Antes, Pro e Max eram sem limite. `unlimited` continua sem limite. Ambiente arquivado não conta. Acima do limite nada é apagado: só não dá para criar outro (402).
- **Criar ambientes pelo web.** Configurações do projeto ganham a seção "Ambientes": criar, restringir, abrir ao time e arquivar, com o uso do plano ("3 de 5 ambientes"). Antes só a API e a CLI criavam.
- **Ambiente restrito.** Um ambiente extra pode ser marcado como restrito: só o criador do projeto e os administradores o leem, alteram e enxergam. Para desenvolvedores e leitores ele não existe: some das listas e pedir por ele responde 404. `production`, `staging`, `development` e o ambiente padrão do projeto não podem ser restritos (422), e um ambiente restrito não pode virar o padrão.
- **Onde a restrição vale:** lista e detalhe de ambientes, cofre (baixar e versão), rotação e expiração, lista de segredos expirando, matriz de segredos, visão geral (`/me/overview`), auditoria do projeto, vínculos de envio automático nas integrações e lista de tokens de CI.
- **Tokens de CI e chaves de API: escopo vazio passa a significar "todos os ambientes não restritos".** Um ambiente restrito só é alcançado por um token ou uma chave presos a ele pelo nome. Uma chave de API continua agindo como quem a criou: se essa pessoa deixa de ser administradora, a chave deixa de alcançar o ambiente.
- **Sync com a hospedagem:** o sync é endereçado a um destino do provedor, não a um ambiente do CriptEnv. Quando o destino está vinculado (envio automático) a um ambiente restrito, uma sessão de CI só consegue ler ou sobrescrever esse destino se o token foi criado para aquele ambiente (senão 404), e o evento de auditoria desse sync fica escondido de quem não alcança o ambiente. Sem vínculo, o servidor não tem como saber de que ambiente vieram as variáveis enviadas.
- CLI: `criptenv env create NOME --restricted`, `criptenv env update ID --restricted | --open`, e `criptenv env list` marca os restritos.
- API: campo `restricted` em criar, alterar e na resposta de ambiente. Migração `20261110_0021` (coluna `environments.restricted`; os ambientes que já existem ficam abertos).
- Limites conhecidos: restringir um ambiente que estava aberto não tira de ninguém o que já foi baixado (a tela avisa e recomenda rotacionar); a senha do cofre continua uma por projeto, a proteção é o servidor não entregar os dados; o nome do ambiente pode aparecer em eventos de auditoria de tokens e chaves presos a ele; a contagem de atividade do painel soma todos os ambientes.
- Testes: a suíte da API deixa de depender do `.env` local para saber se a cobrança está ligada.

### Cobrança: assinatura dos planos Pro e Max pelo Mercado Pago — 2026-11-10

Terceira e última entrega dos planos de assinatura (`docs/superpowers/specs/2026-11-09-subscription-plans-design.md`, plano em `docs/superpowers/plans/2026-11-10-billing.md`).

- **A cobrança entra desligada.** `BILLING_ENABLED=false` é o padrão: sem ligar, nenhuma rota, tela, job ou tópico de webhook de cobrança age, e instalações próprias (self-host) não mudam em nada. Para ligar, veja "Ativar a cobrança" em `deploy/vps/README.md`. Variáveis novas: `BILLING_ENABLED` e `BILLING_NOTIFY_EMAIL`; sem o e-mail de avisos preenchido a cobrança também fica desligada.
- **Nenhuma chamada real ao Mercado Pago foi feita nos testes.** A integração segue a documentação publicada (lida em 2026-11-10) e tem testes de contrato; o roteiro manual do README precisa passar antes de ligar em produção.
- Preços: Pro R$ 29,00 por mês ou R$ 290,00 por ano; Max R$ 69,00 por mês ou R$ 690,00 por ano.
- **Assinar.** `POST /api/v1/billing/checkout` cria a assinatura no Mercado Pago e devolve onde pagar. O plano só vale com pagamento aprovado, lido da API deles com o nosso token (por webhook, pelo botão "Já paguei" ou pelo job de hora em hora). Nenhum dado de cartão passa pelo CriptEnv.
- **`users.plan` passa a ser escrito pelo serviço de assinatura** para quem assina. Contas com o plano posto à mão continuam como estão enquanto não assinarem.
- **Subir de plano** vale na hora: a assinatura antiga é encerrada e o que não foi usado dela é devolvido, proporcional ao tempo. **Descer de plano ou trocar mensal ↔ anual**: o cliente paga agora e o plano novo passa a valer quando o período já pago termina. Essa troca só pode ser feita nos últimos 31 dias do período pago, porque a assinatura nova é cobrada a cada ciclo desde o dia em que é paga.
- **Cancelar** mantém o plano até o fim do período pago. Em até 7 dias da primeira cobrança de uma assinatura nova, o valor é devolvido automaticamente e a conta volta ao Free na hora, uma vez por conta; da segunda vez, o pedido chega por e-mail a `BILLING_NOTIFY_EMAIL`.
- **Pagamento recusado ou ausente**: o plano vale por mais 7 dias, com e-mail e faixa no painel; depois a conta volta ao Free. Nada é apagado nem escondido: valem as regras de conta acima do limite.
- **Excluir a conta cancela a assinatura no Mercado Pago antes**, sem reembolso. Se o Mercado Pago não responder, a exclusão falha (502) e nada é apagado.
- A cada pagamento aprovado, `BILLING_NOTIFY_EMAIL` recebe os dados para emitir a nota (plano, valor, CPF ou CNPJ, nome e endereço). O mesmo endereço recebe reembolsos que falharam e cancelamentos que precisam ser feitos à mão.
- Rotas novas, todas 404 com a cobrança desligada: `GET /api/v1/billing`, `POST /api/v1/billing/checkout`, `POST /api/v1/billing/cancel`, `POST /api/v1/billing/sync`, `PATCH /api/v1/billing/tax-info`. `GET /api/v1/me/plan` e `GET /api/v1/projects/{id}/plan` ganham `can_upgrade` e `grace_until`.
- Webhook `POST /webhooks/mercadopago`: passa a tratar os tópicos `subscription_preapproval` e `subscription_authorized_payment`. Nesses tópicos, falha ao falar com o Mercado Pago responde 500 para eles entregarem de novo; o tópico `payment` do Pix de contribuição não mudou.
- Job novo `billing_cycle`, de hora em hora, no serviço `scheduler`: fim do período pago, tolerância de 7 dias, checkout abandonado (48 h) e pagamentos cujo webhook não chegou.
- Web: tela **Assinatura** em `/account/billing`, cartão "Plano" na conta, atalho "Ver planos" onde o limite é atingido (só para o dono do plano) e a seção de preços da landing com Free, Pro e Max, mensal e anual.
- E-mails: assinatura confirmada, pagamento recusado, cancelamento e volta ao Free.
- Migração `20261110_0020` (tabelas `subscriptions` e `subscription_payments`, coluna `users.refund_used_at`). Auditoria: `subscription.activated`, `.renewed`, `.upgraded`, `.scheduled`, `.past_due`, `.canceled`, `.refunded`, `.ended`.
- Limites conhecidos: não dá para impor "só cartão" (a tela de pagamento é do Mercado Pago); estorno contestado no cartão (chargeback) não é tratado; a validação de CPF ou CNPJ é só de formato.

### O que o Max promete: envio automático, deploy e sync por CI — 2026-11-10

Segunda de três entregas dos planos de assinatura (`docs/superpowers/specs/2026-11-09-subscription-plans-design.md`, plano em `docs/superpowers/plans/2026-11-10-max-sync-features.md`). Nada é vendido ainda: `users.plan` é alterado à mão.

- **Mudança que quebra pipelines: sincronizar com a hospedagem por sessão de CI passa a exigir o plano Max do dono do projeto.** `POST /api/v1/projects/{id}/integrations/{id}/sync` com sessão `ci_s_` responde **402** (`Plan feature required: ci_sync`) em projetos de dono Free ou Pro; é o caminho do `criptenv ci deploy --provider`. Listar conexões por CI não muda. Instalação própria com `DEFAULT_PLAN=unlimited` não muda.
- **Envio automático (Max).** Cada conexão guarda um vínculo ambiente do CriptEnv → destino na hospedagem (`auto_sync_targets`). Ao salvar, apagar, rotacionar ou importar com o cofre aberto, o web e a CLI enviam o ambiente para as conexões vinculadas a ele. O servidor continua sem a senha do cofre: quem envia é o cliente, pelo mesmo `sync` de sempre. Conexões que já existem ficam sem vínculo.
- **Apagar na hospedagem (Max).** O `sync` aceita `delete_keys` (só no push): remove **apenas** essas chaves do provedor, nunca um espelho completo. Uma chave que também está em `secrets` não é apagada. Sem o recurso `auto_sync`, responde 402. O envio manual continua só criando e atualizando.
- **Novo deploy depois do envio (Max).** Com a opção `redeploy` ligada na conexão, um push bem-sucedido agenda um deploy para cerca de 1 minuto depois do último envio; vários salvamentos seguidos viram um deploy só. Vercel: refaz o deploy de produção mais novo, só para o destino `production` e só se ele estiver pronto (com um build em andamento ou com falha, nada é refeito, para não pôr código antigo no ar; o motivo fica em `last_error`). Render: cria um deploy do serviço. Cloudflare Workers: não precisa (cada envio já publica uma versão). A opção nasce ligada em conexão nova de projeto com o recurso e desligada nas existentes. A resposta do `sync` ganha `deploy_scheduled`.
- **O deploy depende do agendador** (`SCHEDULER_ENABLED=true`; no `deploy/vps`, o serviço `scheduler`). Sem ele, o deploy fica agendado e nunca dispara. Falha no deploy fica em `last_error` da conexão (`Deploy failed: ...`) e não é repetida; o próximo envio agenda outro.
- Rota nova `PATCH /api/v1/projects/{id}/integrations/{id}` (`auto_sync_targets`, `redeploy`), só para admin. Ligar exige o recurso no plano do dono (402); **desligar funciona em qualquer plano**. Voltar ao Free não apaga vínculo nem opção: eles só deixam de valer.
- `GET .../integrations` passa a trazer `features` (recursos de sincronização do plano do dono) e cada conexão traz `auto_sync_targets` e `redeploy`.
- Falha no envio automático ou no deploy **nunca desfaz o que foi salvo no cofre**: o web mostra um aviso com "Reenviar"; a CLI avisa em stderr, mostra o comando manual e sai com código 0. Uma remoção que a hospedagem não recebeu não se perde: o web diz quais variáveis ainda estão lá e as manda de novo no "Reenviar" e no próximo salvamento; na CLI, o comando de reenvio já vem com `--delete`.
- CLI: `criptenv integrations sync --delete CHAVE` (repetível, só no push) remove a chave no provedor.
- Web: os envios de salvamentos seguidos saem um de cada vez, na ordem em que foram feitos.
- Web: opções "Envio automático" e "Disparar novo deploy depois do envio" em cada conexão, visíveis para todos e travadas com "Disponível no plano Max." para quem não tem.
- Migração `20261110_0019` (colunas `auto_sync_targets`, `redeploy`, `deploy_due_at` em `integrations`). Auditoria: `integration.updated`, `integration.deploy_triggered`, e `deleted_count`/`deploy_scheduled` em `integration.synced.push`.
- Limite conhecido: como o envio parte do cliente e a CLI é aberta, o servidor não distingue um envio automático de um manual repetido. O que ele bloqueia por plano é apagar na hospedagem, o deploy e o sync por CI.

### Planos Pro e Max e limites por plano — 2026-11-09

Primeira de três entregas dos planos de assinatura (`docs/superpowers/specs/2026-11-09-subscription-plans-design.md`). Nada é vendido ainda: `users.plan` é alterado à mão.

- **Instalação própria (self-host): defina `DEFAULT_PLAN=unlimited` antes de atualizar.** Sem a variável, o padrão continua `free`, e a partir desta versão ele limita também projetos, ambientes, membros, conexões e a auditoria visível. Nada é apagado se você esquecer: basta definir a variável e reiniciar a API.
- Planos `pro` e `max` em `apps/api/app/plans.py`, ao lado de `free` e `unlimited`.

  | Limite | free | pro | max | unlimited |
  |---|---|---|---|---|
  | Projetos (de que o usuário é dono) | 3 | sem limite | sem limite | sem limite |
  | Ambientes por projeto | 3 | sem limite | sem limite | sem limite |
  | Membros por projeto | 3 | 10 | 25 | sem limite |
  | Conexões com hospedagem por projeto | 1 | sem limite | sem limite | sem limite |
  | Histórico de auditoria visível | 7 dias | 30 dias | 90 dias | tudo |
  | Cofre pessoal | 120 itens, 10 pastas | sem limite | sem limite | sem limite |

- Tudo que é por projeto segue o plano do **dono do projeto**, não de quem está agindo. Convites pendentes ocupam vaga de membro; vencidos e revogados não. Ambientes arquivados não contam; projetos arquivados contam.
- Criar além do limite responde **402** (`Plan limit reached: <chave> (<limite>)`): projeto, ambiente, membro, convite (criar e aceitar) e conexão. **Ler, editar, exportar e apagar nunca são bloqueados** e nada é apagado quando uma conta fica acima do limite.
- Um projeto novo já nasce com 3 ambientes, então no plano gratuito não cabe ambiente extra.
- Auditoria: a listagem (e a exportação, que usa a listagem) mostra só a janela do plano. As linhas mais antigas continuam no banco e voltam a aparecer se o plano subir.
- `GET /api/v1/me/plan` passa a trazer `usage.projects`. Rota nova `GET /api/v1/projects/{id}/plan`: o plano do dono com o uso do projeto, para qualquer membro.
- Web: uso ("2 de 3 projetos") e aviso de limite ao criar projeto, convidar membro e conectar hospedagem; nota da janela na auditoria. Os avisos ainda não oferecem upgrade.
- Web: aviso de **sincronização de mão única** na página de integrações, no modal de sincronização e nas docs: o CriptEnv envia para a hospedagem, mas não recebe de volta o que for criado ou alterado lá.
- Os recursos `auto_sync`, `sync_redeploy` e `ci_sync` estão declarados nos planos `max` e `unlimited`, mas ainda não mudam nenhum comportamento (entrega 2).
- Sem migration.

### Pastas no cofre pessoal e limites por plano — 2026-11-07

- Cofre pessoal: cada usuário cria as próprias pastas (um nível), escolhe a pasta de cada item no formulário e move itens com "Mover para pasta". Coluna de pastas à esquerda, com "Todas", "Sem pasta" e a contagem de itens; no celular, vira uma linha no topo. Os filtros Todos, Logins e Notas e a busca valem dentro da pasta escolhida.
- Zero-knowledge: o nome da pasta é cifrado com a chave do cofre (AAD `criptenv:pv1:folder:<id>:name`), e a pasta de cada item fica no resumo cifrado (`folderId`). O servidor não sabe quais itens estão juntos. Apagar uma pasta não apaga nem reescreve itens: eles aparecem em "Sem pasta".
- Mover de pasta não pede a senha extra, nem em item protegido: só o resumo é cifrado de novo e o corpo vai como está.
- Planos: os limites saem de `apps/api/app/plans.py`. O plano gratuito permite **120 itens e 10 pastas** (antes, 1000 itens fixos), e o `unlimited` não tem limite. `DEFAULT_PLAN` (padrão `free`) define o plano de quem não tem um próprio; um valor desconhecido impede a API de subir. `GET /api/v1/me/plan` informa o plano ao web, que mostra o uso ("3 de 10 pastas") e avisa ao chegar no limite. Passar do limite responde **402** (antes era 409).
- Rotas novas: `GET|POST /api/v1/personal-vault/folders` e `PUT|DELETE /api/v1/personal-vault/folders/{id}`, só com sessão web. Apagar a conta apaga as pastas.
- Migrations `20261107_0017` (coluna `users.plan`, vazia = `DEFAULT_PLAN`) e `20261107_0018` (tabela `personal_vault_folders`).
- Deploy: publicar a API antes do web. Se o web novo subir primeiro, o cofre abre sem as pastas e avisa "Não foi possível carregar as pastas". Os itens continuam aparecendo.

### Tipos Config e Secret nas variáveis — 2026-11-06

- Cada variável de ambiente de projeto tem um tipo: **Config** (padrão) ou **Secret**. Dentro do CriptEnv as duas continuam visíveis e editáveis; o tipo só define como a variável chega na Vercel.
- Sync para a Vercel: Secret vai como `sensitive` / `visibility: secret` (ninguém lê depois de salvo, inclusive em Development); Config vai como `encrypted` / `visibility: config`.
- Trocar o tipo de uma variável que já está na Vercel: o sync tira o registro antigo só do target sincronizado (PATCH quando ele cobre outros targets, DELETE quando não) e cria de novo. O resultado lista as chaves recriadas; uma falha no meio diz quais chaves ficaram sem valor na Vercel.
- Push do vault sem o campo `kind` (CLI antiga, rotação, import de `.env`) mantém o tipo que cada chave já tinha. Sync sem `kind` (CLI antiga, jobs de CI) mantém o comportamento de antes e nunca converte nada.
- Web: escolha Config/Secret no formulário e rótulo do tipo na lista. CLI: `criptenv set KEY=valor --secret` / `--config`, e `criptenv list` mostra o tipo.
- Migration `20261106_0016`: coluna `vault_blobs.kind`. As linhas existentes ficam sem tipo escolhido (NULL): aparecem como Config, sincronizam como antes e nunca são convertidas na Vercel até alguém escolher o tipo.
- Se a Vercel recusar a troca de tipo de uma chave, essa chave fica como estava e o resto é sincronizado; o erro diz qual chave e por quê.

### Cofre pessoal: correções da revisão (Fase B) — 2026-11-06

- Item apagado em outra aba: editar mostra "Este item foi apagado em outra aba." e recarrega a lista; apagar de novo só recarrega.
- Um envelope que não decifra aparece como "Item ilegível" (só com a opção de apagar), em vez de derrubar a lista inteira.
- Dois `POST /config` simultâneos: um recebe 201 e o outro 409, não mais 500.
- A chave de recuperação aceita qualquer separador colado de um documento (travessões, `_`, `.`, quebras de linha).
- A API só aceita ids de item no formato UUID minúsculo com hífens, o mesmo texto que o cliente amarra no AAD.
- Salvar de novo um item novo depois de uma resposta perdida só recarrega a lista; o limite de itens continua aparecendo como erro.
- Testes: 403 nas 7 rotas do cofre, trava por inatividade fechando o "revelar" aberto, e edição desatualizada contra o Postgres real (Cypress).

### Cofre pessoal (web) — 2026-11-06

Cofre por usuário, parecido com o do Bitwarden, para logins e notas seguras fora dos projetos. Só no dashboard web. Modelo criptográfico em `docs/security/personal-vault.md`.

**API:**
- Tabelas `personal_vaults` e `personal_vault_items` (migration `20261106_0014`) e rotas `/api/v1/personal-vault/config` e `/items` (CRUD com `expected_version` e 409 em conflito, até 1000 itens).
- `get_current_web_user`: só aceita o cookie de sessão e responde 403 a qualquer header `Authorization`. Assim CLI, API keys e tokens de CI ficam de fora.
- Apagar a conta apaga também o cofre.

**Web:**
- Página `/vault` (item "Cofre" na sidebar). Criação com senha mestra e senha de proteção extra e uma chave de recuperação para imprimir (nada é gravado antes de confirmar). Desbloqueio a cada acesso, trava após 10 minutos sem uso e recuperação que gera uma chave nova.
- Itens de login e nota segura, com busca, filtro e "Proteção extra": o corpo só abre com a senha extra, pedida a cada revelar.
- Troca da senha mestra e da senha extra sem cifrar os itens de novo.
- PBKDF2-SHA256 com 600 mil iterações, só WebCrypto, sem dependência nova.
- Fix no cliente HTTP: um 409 numa mutação agora também invalida o cache de GET. Antes, a lista recarregada depois de um conflito podia vir do cache velho.
- Todo envelope leva associated data (AAD) do AES-GCM com o campo, o id do item (gerado no cliente) e a flag `protected`. Assim o servidor não consegue trocar conteúdo entre itens nem tirar a proteção extra sem ser detectado.
- VK e PK nunca viram bytes nem texto: são embrulhadas com `wrapKey`/`unwrapKey`.
- A troca de senha recusa uma senha mestra igual à extra (e o contrário).
- Sessões sem origem web (de antes da migration `0015`, ou da CLI) recebem 403 e um aviso para entrar de novo.

### CLI 0.2.4 (PyPI) — 2026-11-04

- **Erros de API sem traceback:** `CriptEnvAPIError` passou a ser `ClickException`. Antes, qualquer erro de API não tratado (401/404/5xx/rede) imprimia o traceback do Python na maioria dos comandos; agora sai `Error: ...` com status 1.
- **401 com API key:** a mensagem diz que a key foi rejeitada (inválida, expirada ou revogada) e aponta para `CRIPTENV_API_KEY`, em vez de sugerir `criptenv login`.
- **Key restrita a um ambiente:** `run`/`export` explicam que a key é restrita ao ambiente X e não acessa Y, em vez de "Environment not found". `api-keys create --env` valida o ambiente antes de chamar a API e `api-keys list` mostra a coluna ENV.
- **`CRIPTENV_API_KEY` sem estado local:** comandos autenticados usam um banco em memória e não criam `~/.criptenv/vault.db`; funciona com HOME somente leitura. `criptenv use` recusa nesse modo.
- **`projects create` automatizável:** lê `CRIPTENV_VAULT_PASSWORD` (sem confirmação) e, sem a variável e sem terminal, falha na hora em vez de esperar input.
- **Integrações contra a API real:** `integrations list` mostrava sempre vazio (lia `items`, a API responde `integrations`), `validate` lia campos errados, e `sync`/`ci deploy --provider` não enviavam secrets e reportavam sucesso sem checar a resposta. Agora `sync` faz push e pull de verdade e falhas saem com status 1. `connect` aceita Cloudflare (`--account-id`) e times da Vercel (`--team-id`).
- **Docs:** `criptenv login --email-address you@example.com` (`--email` é flag).

### UX.4 — Detalhe do secret (Phase 3.5) — 2026-10-28

**API:**
- Fix: `POST .../secrets/{key}/expiration` respondia 500 na **primeira** definição de expiração. `updated_at` só tem `onupdate`, então vem `NULL` numa linha nova, e o `ExpirationResponse` exigia datetime. O campo passou a ser opcional, como a coluna. Teste de regressão no schema.

**Web:**
- Painel lateral do secret (`components/shared/secret-detail-sheet.tsx`, Radix `Dialog` em modo sheet): histórico de rotações, expiração (ver/definir/remover) e as ações de copiar e rotacionar, que reaproveitam os fluxos de `use-project-secrets.ts`.
- Abre pelo nome da chave na linha da tabela e por deep link `?key=NOME`, que o card de atenção e a matriz já geravam. O card de atenção agora manda também `&env=`, para abrir no ambiente certo.
- Histórico e expiração funcionam com o vault trancado; copiar e rotacionar continuam exigindo o vault destravado.
- Fechar devolve o foco à linha que abriu o painel. O Radix não faz isso sozinho num dialog controlado sem `Trigger`.
- Testes: Jest do painel (vault trancado/destravado, expiração, foco) e Cypress de expiração pelo painel.

### UX.3 — Visão geral do projeto (Phase 3.5) — 2026-10-27

**API:**
- `GET /api/v1/projects/{id}/secrets/matrix`: lista quais chaves existem em quais ambientes, com versão e `updated_at` de cada uma, só a partir dos metadados do vault. Ambientes arquivados ficam de fora, ciphertext, IV e tag nunca vão na resposta, e quem não é membro recebe 404.
- Testes: um fixture autouse limpa o rate limiter em memória antes de cada teste. Antes, as contagens vazavam entre testes, e os testes HTTP que rodavam por último recebiam 429 conforme a ordem de execução.

**Web:**
- A visão geral do projeto deixa de ser um menu e mostra:
  - contadores de ambientes, secrets e membros;
  - a matriz de chaves por ambiente, com filtro "Só divergentes" e link para cada chave;
  - os alertas do projeto (o mesmo `AttentionCard` do dashboard);
  - as 5 atividades mais recentes;
  - "Como usar este projeto": abas CLI, GitHub Actions, GitLab CI e API, com o ID do projeto já preenchido.
- `ProjectSectionCards` foi removido (as abas do projeto já fazem a navegação), junto com as chaves de tradução que ficaram órfãs.

### SEO: sitemap completo e canonical corrigido — 2026-10-26

- **Canonical errado em todas as páginas:** o layout raiz `[locale]/layout.tsx` declarava `alternates` (canonical e hreflang) para `/`, e todas as páginas herdavam isso. Assim as 50 URLs públicas diziam ao Google que eram cópia da home, e só ela seria indexada. O `openGraph.url` também apontava para a home. Os dois saíram do layout: cada página passa a ser o próprio canonical, e o hreflang vem do sitemap. `buildAlternates` foi removido (não tinha outro uso).
- **`public/sitemap.xml` gerado:** `scripts/generate-sitemap.mjs` (`npm run sitemap`) lê as rotas públicas (`(marketing)`, `(docs)`). Agora são 40 páginas e 50 URLs (antes eram 3). Só as páginas traduzidas com next-intl (home, `/docs` e getting-started) recebem as versões `/en` e `/es` com hreflang e `x-default`; as demais aparecem só em português, para não anunciar cópias não traduzidas.
- **CI:** o passo `npm run check:sitemap` falha quando uma página nova entra sem regenerar o sitemap.

### UX.2 — Dashboard como centro de comando (Phase 3.5) — 2026-10-26

**API:**
- `GET /api/v1/me/overview`: projetos do usuário com papel, ambientes (contagem de secrets, versão, última alteração), número de membros e última atividade, mais `attention`: secrets expirados ou expirando em até 7 dias, convites pendentes, credenciais sem expiração ou sem uso há 30 dias ou mais, e integrações com erro. Credenciais e convites aparecem só para owner/admin. Contagens via `GROUP BY`, sem laço por projeto.
- `GET /api/v1/me/activity-stats?days=N` (1–90): eventos de auditoria por dia, separados em alterações de secrets e outras ações, com zero nos dias vazios.
- Migration `20261026_0013`: índice `audit_logs (project_id, created_at)`.

**Web:**
- Dashboard com o card "Precisa de atenção" (ordenado por severidade, cada item com link para a correção), o checklist de primeiros passos (dispensável), a grade de projetos com indicador de saúde e o gráfico de 30 dias em SVG (com tabela para leitores de tela). Os cards de contagem passam a vir do overview, sem o fan-out por projeto, ambiente e vault.
- O selo do cabeçalho mostra "N alertas" em vez do "Tudo sincronizado" fixo; a sidebar mostra o contador de integrações com erro.
- `formatRelativeTime` também formata datas futuras ("em 3 dias").

### UX.1 — Fundação da experiência autenticada (Phase 3.5) — 2026-10-26

**API:**
- `AuditLogResponse` ganha `actor` (`id`, `name`, `email`, `avatar_url`) e `auth_type` (`session` | `api_key` | `ci_session`, derivado de `metadata.auth_type`). Os atores de uma página são resolvidos em **uma** query (`AuditService.get_actors`), sem N+1.

**Web:**
- Feed de atividade legível: `lib/audit/describe.ts` traduz cada ação emitida pela API em frase ("Você rotacionou API_KEY", "CI atualizou o vault (2 secrets)"), com ícone e tom; ação desconhecida cai num fallback. O mapa antigo do `AuditEntry` usava nomes que a API nunca emite (`secret.created`, `env.created`, `key.rotated`).
- `AuditEntry` mostra quem fez (você / nome / CI / API key / sistema) em vez de `Usuário <uuid>`.
- Dashboard: atividade dos 10 projetos mais recentes (antes só do primeiro), rótulos traduzidos ("Projetos", "Última atividade em <projeto>").
- `formatRelativeTime`/`formatDate` respeitam a locale ativa (`Intl.RelativeTimeFormat`) e ficam relativos até 30 dias (antes: texto fixo em PT e data absoluta após 7 dias).
- Integrações na sidebar; navegação do projeto e página de visão geral traduzidas; rótulos da página de auditoria em pt-BR/es.

### CLI 0.2.2 (PyPI) — 2026-10-26

- **`ci deploy` funcional:** usava `RemoteVault.load_state`, que chama as rotas de projeto, ambientes e `vault/pull` — todas rejeitam sessão de CI (401). Agora o estado vem de `GET /ci/secrets` (blobs, versão, `environment_id`, `vault_config` público) via `RemoteVault.load_ci_state`, e a escrita segue por `vault/push`, que já validava `write:secrets`, ambiente do token e vault proof. Nenhuma mudança na API.
- `ci deploy --provider` sai com status 1 se a sincronização falhar.
- `audit list` quebrava com `TypeError` em logs sem usuário (ações de sessão de CI têm `user_id` nulo); mostra `system`.
- Validado E2E (Docker local): deploy com token `write:secrets` de produção; recusa (exit 1) para outro ambiente, token só-leitura e vault password errada; o usuário decifra os valores enviados pelo CI.

### CLI 0.2.1 (PyPI) + API — 2026-10-26

Login por API key nunca funcionou (caminho recomendado para CI fora do GitHub Actions):
- **CLI:** `--api-key` estava declarado com `flag_value` e o Click o tratava como flag pura, então `criptenv login --api-key cek_xxx` falhava com "unexpected extra argument". Agora aceita valor, prompt quando omitido e a variável `CRIPTENV_API_KEY`.
- **API:** `GET /api/auth/session` aceitava só sessão de usuário; o CLI valida a key ali e recebia 401. Passou a usar `get_current_user_or_api_key`.
- **Docs:** exemplos corrigidos (`login --email-address`, `ci ... --env`, referência do GitHub Action `77mdias/criptenv/packages/github-action@github-action-v1`); guias de GitLab/CircleCI passam a usar `CRIPTENV_API_KEY` + `criptenv run`, já que `ci deploy` ainda não tem endpoint na API.
- **Release:** workflow `release-cli.yml` publica no PyPI por Trusted Publishing ao criar a tag `cli-v*`.

### CLI 0.2.0 (PyPI) — 2026-10-26

Primeira publicação no PyPI desde a 0.1.0 (2026-05), que ainda usava o modelo de vault local. A 0.2.0 alinha o pacote ao vault remoto descrito em `/docs`.

**Fixes:**
- `members`, `invites`, `audit`, `api-keys`, `sessions` e `integrations` quebravam com `asyncio.run() cannot be called from a running event loop`: usavam o `cli_context` síncrono dentro de corrotinas. Migrados para `async_cli_context`/`resolve_project_id_async`; os mocks dos testes passaram a ser async context managers.
- `sessions` esperava `{"sessions": [...]}` e os campos `device_info`/`is_current`; a API devolve uma lista de `SessionResponse` (`user_agent`/`current`). Erros agora saem com status 1.
- Comandos `ci` saíam com status 0 em erro (pipeline passava silenciosamente); agora saem com 1.

**Breaking:** `criptenv login --email` virou flag; o e-mail vai em `--email-address`.

### Refactor/Security/CI — Sprint 3 da auditoria completa 2026-10

**Backend (API):**
- **Transações unificadas**: `RotationService` e `IntegrationService` não fazem mais `commit()` interno — usam `flush()` e a fronteira transacional fica com `get_db` (request) ou com o job do scheduler, garantindo que a mutação e o audit log caiam na mesma transação. O job de expiração continua commitando por unidade (testes confirmam).
- **Lint Python no CI**: `ruff.toml` (`F` + `E9`), job `python-lint` no `ci.yml`, alvos `make api-lint`/`make cli-lint` (incluídos em `make lint`) e `apps/api/requirements-dev.txt` (pytest, ruff, aiosqlite). A limpeza removeu 87 imports não usados na API e 16 no CLI, além de variáveis mortas.
- **Gate de migrações**: job que falha quando o Alembic tem mais de uma head.
- **Re-export preservado**: `ValidatedWebhookTarget` continua exportado por `webhook_service` (o autofix do ruff o havia removido e quebrava 5 testes).

**CLI:**
- **Bug de runtime corrigido** (encontrado pelo gate do ruff, F823): `criptenv integrations connect` sempre falhava com `UnboundLocalError` — as atribuições a `token`/`project_id_opt` dentro da closure `_do_connect()` os tornavam locais, então `if not token` estourava antes de qualquer prompt. Corrigido com `nonlocal` + teste de regressão (validado: falha sem o fix).
- **`criptenv run -- <cmd>`**: injeta os segredos do ambiente no subprocesso sem gravar plaintext em disco, propaga o exit code do filho e reporta binário inexistente com mensagem clara.
- **`criptenv diff [arquivo]`**: compara o `.env` local com o vault remoto (chaves só locais, só remotas e valores divergentes), sai com status 1 em caso de drift (gate de CI) e com `--show-values` imprime apenas preview mascarado.
- 8 testes novos cobrindo injeção de env, propagação de exit code, os três tipos de diferença e o mascaramento de valores.

**Web:**
- **Primitiva Radix Dialog** (`components/ui/dialog.tsx`) com focus trap, Esc, `aria-modal`, scroll lock e restauração de foco; migrados `ExportModal`, `SecretForm`, `ImportModal`, `ConfirmActionDialog`, `PermissionDialog`, `CreateProjectDialog` e `ExpirationModal` (antes overlays `fixed inset-0` sem acessibilidade).
- **`account/page.tsx` decomposto** de 1078 → 843 linhas: helpers em `account/_components/account-ui.tsx` e seções em `linked-accounts-card.tsx` e `sessions-card.tsx` (apresentacionais, com a lógica de dados preservada na página).

**Limpeza:**
- Removida a suíte obsoleta `testsprite_tests/` (afirmava o comportamento pré-CR-01); coberta pelas suítes mantidas que rodam no CI.
- 14 branches locais já mergeadas na `main` removidas; `backup/*` e branches com worktree ativo preservadas. Permanecem 3 branches com trabalho não mergeado (`feature/i18n-support` 10 commits à frente, `dependabot-web-dependencies` 2, `feature/project-rbac-invites-modals` 1) para decisão do time.
- `AGENTS.md` v1.3: alvos de lint Python, gate de ruff, nota de que E2E/Docker só bloqueiam merge se marcados como required checks no GitHub.

### Security/Reliability — Sprint 2 da auditoria completa 2026-10

**Backend (API):**
- **Concorrência (OCC real)**: `VaultService.push_blobs` troca o read-then-write por um `UPDATE ... WHERE secrets_version = <esperado>` atômico — pushes concorrentes com o mesmo `expected_version` não podem mais ambos vencer (lost update silencioso). `RotationService.rotate_secret` agora incrementa `environments.secrets_version` pela mesma via e aceita `expected_version` opcional (409 `VERSION_CONFLICT` no router). Regressões em `tests/test_vault_concurrency.py` (3 testes com SQLite em arquivo e sessões concorrentes reais).
- **Tokens bearer em repouso**: tokens de reset de senha e verificação de e-mail passam a ser persistidos como digest SHA-256 (plaintext exposto uma única vez via `plaintext_token`, como nas sessões); tokens OAuth de provider (access/refresh) são selados com AES-256-GCM sob `INTEGRATION_CONFIG_SECRET` com leitura retrocompatível de linhas legadas (`app/crypto/oauth_tokens.py`). Migração: tokens de reset/verificação emitidos antes do deploy deixam de valer (curta duração).
- **Lockout de 2FA**: `two_factor_challenges.failed_attempts` (migração `20261015_0012`) consome o desafio após 5 códigos errados, fechando a janela de 10 minutos para brute force distribuído; o endpoint commita o contador antes de responder 401 (antes o rollback do `get_db` descartaria o lockout).
- **Rate limit atômico**: `check_and_increment` faz um único INCR no Redis (e atualização atômica no backend em memória), eliminando a corrida em que N requisições simultâneas liam o mesmo contador e passavam juntas.
- **Observabilidade**: logging JSON estruturado com `request_id` de correlação (`X-Request-ID` gerado/propagado por `RequestContextMiddleware`), nível INFO em produção (antes só WARNING+), `LOG_FORMAT`/`LOG_LEVEL` configuráveis e Sentry opcional via `SENTRY_DSN` (no-op sem DSN ou SDK).
- **Integrações**: `sentry-sdk==2.43.0` adicionado ao `requirements.txt`.

**CLI:**
- `ci login` aceita o token por prompt oculto (evita shell history/`ps`); `login --api-key` sem valor também pergunta de forma oculta.
- `pull`/`export` gravam arquivos plaintext com permissão **0600** (antes 0644).
- Resposta 401 vira mensagem acionável (`run criptenv login`) em vez de "API error 401".
- Piso de iterações PBKDF2 aplicado no cliente (`MIN_PBKDF2_ITERATIONS = 100_000`): um servidor comprometido não consegue mais servir `iterations=1` e enfraquecer a derivação.
- Corrigido bug em que os helpers de exportação `sync`/`import_export` quebravam os decorators do Click.
- Regressões em `tests/test_security_hardening.py` (7 testes).

**Web:**
- Cache caseiro de 15s do `lib/api/client.ts` substituído pelo **React Query** como store único de server-state: `peekCached` lê o mesmo cache das queries de componente, mutações invalidam via `queryClient`, e o guard de geração continua impedindo que respostas obsoletas repovoem o cache. `QueryProvider` montado no layout do dashboard (`src/lib/api/query-client.ts`, `src/components/providers/query-provider.tsx`). Migração dos call sites para `useQuery` permanece como follow-up.

### Security — Sprint 1 da auditoria completa 2026-10 (P0s + quick wins)

- **Security (api):** fechado vetor de account takeover via OAuth — o link automático de conta OAuth a usuário existente por e-mail agora exige `email_verified=true` do provider. `OAuthUserInfo` ganha `email_verified`; Google lê `email_verified` do userinfo, Discord lê `verified`, GitHub só marca `True` quando há e-mail primário verificado (endereços noreply sintéticos ficam `False`). Novas contas espelham o status do provider em vez de marcar `True` às cegas. Regressões em `apps/api/tests/test_oauth_email_verification.py` (4 testes).
- **Security (web):** `ExportModal` não renderiza mais os segredos em plaintext num `<textarea>` — o `.env` é materializado em memória apenas no clique de download, com aviso de manuseio seguro e contagem de segredos no lugar do preview. Testes em `src/components/shared/__tests__/export-modal.test.tsx` (3 testes).
- **Fix (cli):** `save_ci_session` quebrava com `NameError` (`json.dumps` sem import no escopo do módulo) — qualquer `criptenv ci login` falhava ao persistir a sessão. Import movido para o topo de `vault/queries.py`; regressões em `tests/test_ci_session_queries.py` (3 testes).
- **Fix (api):** `get_db_api_key` agora eager-carrega `APIKey.user` (`selectinload`) — o acesso lazy levantava `MissingGreenletError` em produção (testes antigos só usavam mocks e nunca pegaram). Provado por script contra sessão async real; regressões em `tests/test_api_key_auth_real_db.py` (3 testes contra SQLite in-memory com os modelos reais).
- **Chore (docker):** imagem da API roda como usuário não-root `criptenv` (uid 10001) e ganha `HEALTHCHECK` no Dockerfile (antes só no compose).
- **Chore (repo):** removidos 56 PNGs de preview commitados na raiz; `.gitignore` bloqueia novos PNGs na raiz.
- **Docs:** `AGENTS.md` e `CLAUDE.md` corrigidos — afirmavam que não havia CI nem containerização; agora documentam os 5 workflows, Dockerfiles multi-stage, compose files e deploy VPS. Auditoria completa em `docs/audits/2026-10-auditoria-completa.md`.

### Feat — Redesign da página Account + gestão de sessões (logout por sessão) (2026-10-01)

- **Feat (web):** página `/account` redesenhada seguindo o design system (Cards, badges, fonte mono, CSS vars): cabeçalhos de seção com chip de ícone + descrição; linhas de configuração com ação alinhada à direita (Segurança, Contas vinculadas, Sessões, Zona de perigo) substituindo os botões "soltos"; avatares de provedor OAuth com cores de marca; sessões com user-agent parseado (`Chrome · Linux` via novo `src/lib/device-info.ts`); zona de perigo com tint vermelho e bloco de confirmação dedicado; estados vazios ilustrados. Layout em duas colunas no desktop (`lg:[1fr_300px]`): cards de configuração à esquerda e sidebar à direita com resumo da conta (avatar, membro desde, sessões ativas, contas vinculadas — sticky no scroll) e checklist de segurança com indicadores de ponto (verde ok / vermelho suave pendente) + atalho "Ativar 2FA" quando inativo. Status discretos em linha (dot + label) para "Esta sessão", 2FA Ativa/Inativa e verificação de email no card de Perfil, mantendo altura das rows uniforme.
- **Feat (web):** botão **"Sair da conta"** no cabeçalho (logout da sessão atual), botão **"Encerrar"** por sessão (inclui logout na sessão atual) e **"Encerrar outras"** no cabeçalho da seção de sessões — antes, o botão "Sair de todas" chamava `POST /api/auth/signout`, que na prática só encerrava a sessão atual (bug de label/behavior).
- **Feat (api):** `GET /api/auth/sessions` passa a marcar `current: true` na sessão do chamador (comparação do hash do cookie/bearer); novo `DELETE /api/auth/sessions/{session_id}` (revoga sessão própria, 404 caso inexistente/estranha) e `POST /api/auth/sessions/revoke-all` (revoga todas exceto a atual, retorna `revoked`). Novos métodos `AuthService.get_session_by_token`, `revoke_session`, `revoke_all_sessions` (escopados por `user_id` — sem BOLA entre contas).
- **Verified:** API **585 passed / 2 skipped** (5 testes novos em `test_auth_routes.py`); CLI **191 passed**; web lint limpo e `vinext build` completo. Detalhes em DEC-063.


### Feat — i18n da área autenticada do dashboard (pt-BR/en/es) (2026-09-24)

- **Conversão completa do `(dashboard)`:** shell (nav, "Verificando sessão..."), home do dashboard, lista de projetos, diálogo de novo projeto, conta, membros, auditoria, configurações do projeto, integrações, ajuda e secrets — um catálogo por área (`messages/<locale>/{dashboard,account,members,audit,settings,integrations,help,secrets}.json`) para que migrações paralelas nunca tocassem o mesmo arquivo.
- **Ferramenta nova — `npm run check:i18n`:** auditor de cobertura de chaves (`scripts/audit-i18n-keys.mjs`). Mapeia cada variável tradutora do arquivo ao seu namespace, expande chaves de template contra os arrays de chave do arquivo (incluindo arrays tipados sem `as const` e acessos como `${feature.key}`) e valida cada chave nos 3 locales. Motivação: a conversão da landing deixou dois catálogos em formato divergente do que os componentes liam (array onde o código indexava objeto) e o next-intl só reporta `MISSING_MESSAGE` no console — invisível para os testes. Estado atual: **1593 lookups resolvidos, 0 problemas**, exit 1 em qualquer lacuna.
- **Refactor (web):** `createProjectSchema` vira factory `createProjectSchema(t)` (mesmo padrão do login) para resolver mensagens Zod por locale; `dashboard-nav.ts` passa a emitir `labelKey` e os três consumidores (`sidebar-nav`, `mobile-sidebar-nav`, `dashboard-floating-bar`) resolvem com `useTranslations("dashboard.nav")`.
- **Tests (web):** `renderWithIntl` inclui por padrão todos os namespaces; `jest.config` ganha o alias `@messages/*` para importar catálogos de testes profundos sem caminhos relativos frágeis; testes de `create-project-dialog`, `schemas`, `settings/page`, `permission-dialog`, `role-picker`, `project-alert-settings`, `secret-form/row/table` e `vault-unlock-panel` atualizados ao padrão com provider.
- **Verified:** `npm run check:i18n` exit 0 (1593 lookups × 3 locales); Jest **26/26 suítes, 112/112 testes**; `vinext build` verde; smoke em workerd com zero `MISSING_MESSAGE` nas rotas públicas (as rotas do dashboard são protegidas pelo proxy e cobertas por teste de componente + auditor).
- **Achado de inventário:** a área de secrets tem arquivos co-localizados que não apareceram no levantamento inicial (`secrets-client.tsx`, `secrets/_components/*`) — convertidos nesta entrega, incluindo a chave `secrets.client.removeDescription` que faltava.

### Feat — i18n do Web: infraestrutura pt-BR/en/es + piloto traduzido (2026-09-23)
### Fix — Avatar não atualiza na UI após upload (cache de URL estável) (2026-11-19)

- **Fix (api):** `AvatarService.upload_avatar` passa a retornar a URL pública com cache-buster `?v={time.time_ns()}` (backends `r2` e `supabase`) e o upload para o R2 grava `Cache-Control: public, max-age=604800, immutable` (header assinado no SigV4). Causa raiz: o objeto é sobrescrito sob a mesma chave `{user_id}{ext}`, logo a URL nunca mudava e browser/CDN serviam a imagem antiga mesmo com o objeto novo no R2 — sintoma: "o upload vai, a imagem do avatar no site não atualiza". Com o `?v=` no `avatar_url` persistido, o `<img>` do top-nav e da página da conta recarrega naturalmente. Detalhes em DEC-062.
- **Verified:** `pytest tests/test_avatar_service.py tests/test_auth_routes.py tests/test_auth_service.py` — **39 passed** (asserções de URL atualizadas para o sufixo `?v=` + header `cache-control` no PUT do R2).

### Fix — Avatares do R2 bloqueados pela CSP (2026-09-23)

- **Fix (web/worker):** a diretiva `img-src` da CSP passa a permitir as origens públicas do R2. Antes era `img-src 'self' data: blob:`, então o browser bloqueava `https://avatars.77mdevseven.tech` (e `*.r2.dev`) e o avatar não renderizava — a UI caía no fallback de iniciais mesmo com o upload retornando `POST /api/auth/me/avatar 200` e o objeto existindo no bucket. As origens vêm de `AVATAR_PUBLIC_ORIGIN` (lista separada por vírgula) ou dos defaults `https://avatars.77mdevseven.tech` e `https://*.r2.dev`; `withSecurityHeaders` agora monta a CSP a partir do `env` (regressão de DEC-053).
- **Verified:** `vinext build` verde; ESLint limpo no `worker/index.ts`; web unit **107/107**. Header CSP a confirmar em produção via `curl -I` (o dev server não passa pelo Worker). Detalhes em DEC-061.

### Feat — i18n do Web: infraestrutura pt-BR/en/es + piloto traduzido (2026-09-23)

- **Infra (web):** `next-intl` 4.x integrado ao vinext (que o auto-detecta via `src/i18n/request.ts`; sem `createNextIntlPlugin`). Módulos `src/i18n/{routing,request,messages,navigation,alternates}.ts`: locales `pt-BR`/`en`/`es` com `localePrefix: "as-needed"` (pt-BR sem prefixo, preservando as URLs já publicadas), catálogos por namespace em `messages/<locale>/{common,auth,marketing}.json`, navegação ciente de locale e geração de canonical + hreflang.
- **Rotas:** toda a árvore movida para `src/app/[locale]/` (`git mv` de `(auth)`, `(dashboard)`, `(docs)`, `(marketing)`, `cli-auth`, `error.tsx`, `not-found.tsx`). `src/app/[locale]/layout.tsx` substitui `src/app/layout.tsx` como layout raiz, com `<html lang={locale}>` dinâmico e `setRequestLocale` — sem esta chamada os Server Components ignoram o segmento de URL e caem no `defaultLocale`. `global-error.tsx` permanece na raiz (documento próprio, DEC-055) e mantém `next/link` de propósito, pois renderiza fora do `NextIntlClientProvider`.
- **Proxy:** `src/proxy.ts` compõe o middleware do next-intl com o guard de auth preexistente, removendo o prefixo de locale antes da checagem e **preservando o idioma no redirect de login** (`/en/dashboard` → `/en/login?redirect=…`).
- **Piloto traduzido (pt-BR/en/es):** layout de auth, página de login, header e footer do marketing e a landing page (página + 4 seções, 133 chaves). Seletor de idioma novo (`src/components/i18n/locale-switcher.tsx`) no header de marketing.
- **Fix (web):** `transpilePackages` com os 9 pacotes ESM da cadeia do next-intl em `next.config.ts` — sem isso o Jest nem consegue importar o pacote (`next/jest` deriva a allow-list de transformação dessa opção; `transformIgnorePatterns` no `jest.config` não funciona, pois o padrão `/node_modules/` default sempre vence na união por `|`).
- **Tests (web):** `loginSchema` → `createLoginSchema(t)` (factory por locale; mantém o contrato `errors.x.message` nos schemas não migrados); helper `src/test/render-with-intl.tsx` (provider pt-BR, estrutura de namespaces espelhando `loadMessages`) e `src/test/server-intl.ts` (tradutor de catálogo para **async Server Components**, que `@testing-library/react` não renderiza); mock de `next-intl/middleware` no teste do proxy, com cobertura nova de prefixo de locale e da precedência do redirect de idioma. **26/26 suítes, 112/112 testes.**
- **Verified:** `vinext build` verde (rotas emitidas como `/:locale/...`); `tsc --noEmit` com 0 erros nos arquivos tocados (394 erros restantes são pré-existentes: tipagem do jest-dom, `CalloutProps`/`ResponseBlockProps` nos docs, `variant="outline"`); 14 verificações de runtime em workerd cobrindo `<html lang>`, conteúdo traduzido nos 3 idiomas, metadata por locale, hreflang + canonical (`x-default` = pt-BR), detecção por `Accept-Language`, precedência do cookie `NEXT_LOCALE`, fallback de locale não suportado, canonicalização de `/pt-BR/docs` → `/docs`, 404 e guard de auth com/sem prefixo.
- **Docs:** `plans/i18n-en-es-support.md` (plano completo + §8.bis com o relatório do piloto) e DEC-063.
- **Pendente:** namespaces `dashboard` e `docs` (40 páginas), schemas Zod restantes, páginas legais (bloqueadas por revisão jurídica — ficam só em pt-BR), API e CLI (hoje em inglês; catálogo JSON já decidido em DEC-063, sem `gettext`).

### Fix — Cypress E2E verde após aceite de termos (2026-09-23)

- **Fix (e2e):** `cy.signup()` agora marca o checkbox obrigatório de aceite (`#accept-terms`) antes de submeter — sem isso o formulário era bloqueado pela validação client-side e nenhum request saía do navegador (3 specs falhando no timeout de `/verify-email/sent`).
- **Fix (e2e env):** `apps/api/.env.test` / `.env.test.example` passam a definir explicitamente `RESEND_API_KEY=` (vazio) e `APP_ENV=development`. Causa: o pydantic-settings faz fallback para o `.env` do desenvolvedor para toda chave ausente no ambiente, vazando a chave real do Resend para a API de E2E — que então rejeitava o fixture `e2e.user@example.com` com 500 no `POST /api/auth/send-verification` (bloqueio preexistente documentado no current-task.md, mascarado pela falha anterior do checkbox).
- **Verified:** suíte completa `npm run test:e2e` — **5/5 passing** (auth 2/2, project-alert-settings 1/1, project-vault 2/2, 0 skipped; antes: 1 passing, 3 failing, 1 skipped).

### Feat — Server-Side Record of Terms Acceptance (2026-09-23)

- **DB (api):** `users` ganha `terms_accepted_at TIMESTAMPTZ` e `terms_version VARCHAR(50)` — evidência de aceite dos Termos/Privacidade (quando e qual versão do instrumento). Migration `20260923_0011_add_terms_acceptance_to_users.py` (ADD COLUMN IF NOT EXISTS, downgrade reversível).
- **Feat (api):** `UserSignup` passa a exigir `accept_terms: true` (field validator → 422 caso ausente ou falso); o router grava `terms_version=settings.TERMS_VERSION` (nova config, default "1.0") e o timestamp no cadastro. OAuth registra aceite por primeiro uso na criação do usuário (cláusula 0.3). `UserResponse` expõe `terms_accepted_at`/`terms_version`.
- **Clients:** web (`lib/api/auth.ts`) e CLI (`api/client.py`) enviam `accept_terms: true` no signup.
- **Docs (legal):** cláusula 0.3 (MD + página) agora descreve o registro eletrônico do aceite (data/hora + versão vinculados à conta).
- **Verified:** API 577 passed / 2 skipped (3 novos testes: 422 sem aceite, 422 com recusa, evidência no UserResponse); CLI 191; web 107, lint, check:vinext 100%, build. Migration validada em Postgres real descartável: create_all → stamp 0010 → colunas removidas (schema legado simulado) → `upgrade head` executa apenas a 0011 e recria as colunas; teste de integração de signup+projeto passou com Resend desabilitado (bloqueio preexistente de fixture example.com) e a linha gravada confirmou `terms_version=1.0` + timestamp.
- **Known pre-existing (não causado por esta mudança):** `alembic upgrade` do zero falha na revision 0001 (`ci_tokens` inexistente — a cadeia nunca foi baseline completa; bancos reais nascem via `create_all`), e `test_project_create_requires_vault_proof_against_postgres` falha com `401 != 422` mesmo no código original (testes sempre skippados; reproduzido via stash).

### Feat — Aceite Explícito dos Termos no Signup (2026-09-23)

- **Feat (web):** checkbox obrigatório de aceite no formulário de cadastro — "Eu li e aceito os Termos de Uso e a Política de Privacidade" com links para as páginas jurídicas (abrem em nova aba, preservando o estado do formulário). Novo componente `src/components/ui/checkbox.tsx` (input nativo + label rica + erro com `aria-invalid`/`aria-describedby`, seguindo o padrão do `Input`).
- **Feat (web):** aviso de aceite por primeiro uso junto aos botões OAuth ("Ao continuar com Google, GitHub ou Discord, você aceita os Termos e a Política") — cobre o fluxo de cadastro via provedores, que não passa pelo checkbox, conforme cláusula 0.3.
- **Validation (web):** `signupSchema` passa a exigir `acceptTerms: true` via `z.boolean().refine`; testes do schema e da página de signup atualizados (bloqueio sem aceite, sucesso com aceite, links jurídicos com hrefs corretos em ambas as posições).
- **Docs (legal):** cláusula 0.3 dos Termos (MD canônico e página `/termos-de-uso`) agora descreve a mecânica de aceite: checkbox expresso no cadastro por e-mail e primeiro uso no OAuth. DEC-060 atualizada (pendência de checkbox resolvida).

### Feat — Termos de Uso e Política de Privacidade (LGPD) (2026-09-23)

- **Docs (legal):** documento jurídico combinado canônico em `docs/legal/termos-de-uso-e-politica-de-privacidade.md` (versão 1.0), redigido a partir de auditoria do código: escopos OAuth reais (GitHub `read:user user:email`, Google `openid email profile`, Discord `identify email`), dados de sessão (IP/user-agent), logs de auditoria sem conteúdo de segredos, doações Pix/Mercado Pago com payer opcional, exclusão de conta em cascata (`DELETE /api/auth/me`) e limites do modelo Zero-Knowledge (terminal, exports `.env`, vault local SQLite, runners de CI).
- **Feat (web):** páginas públicas `/termos-de-uso` e `/politica-de-privacidade` como Server Components sob `(marketing)` — sem JS de cliente, com metadados SEO, alertas destacados (irrecuperabilidade, produção vs. desenvolvimento, não-reembolso) e Anexo técnico "o que o servidor vê/nunca vê". Componentes compartilhados em `src/components/legal/` (`LegalDocument`, `LegalSection`, `LegalAlert` e afins).
- **UX (web):** rodapé global ganha links "Termos de Uso" e "Privacidade"; página de doações exibe aviso resumido de voluntariedade/não-reembolso com âncora para a cláusula 5 dos Termos.
- **Legal:** cláusulas de serviço AS-IS sem SLA nem suporte obrigatório, direito de descontinuidade sem aviso, irrecoverabilidade por desenho, isenção de danos indiretos (lucros cessantes, pipelines CI/CD, vazamentos locais, indisponibilidade) com salvaguardas CDC/dolo, responsabilidade do admin de equipe por permissões e atos de membros, doações não comerciais e não reembolsáveis sob fluxo do Mercado Pago, coleta mínima OAuth, não comercialização de dados, operadores nomeados (Cloudflare, Mercado Pago, Resend, VPS), transferência internacional (art. 33 LGPD), retenção, direitos do titular (15 dias) e exclusão definitiva com efeitos em cascata documentados. Registrado como DEC-060.

### Feat — Branded Error Pages: Worker Crash, Render Errors and 404 (2026-09-23)

- **Feat (web):** emergency fallback page for unhandled Worker errors (`worker/error-page.ts`) — self-contained HTML (inline CSS, zero JS, zero external requests), 503 + `Retry-After: 60`, `x-emergency-fallback: 1` header for monitoring, dark-first respecting `prefers-color-scheme`, brand accent `#ff4500`, Cloudflare Ray ID surfaced for support, and a reassuring zero-knowledge message. `worker/index.ts` wraps the vinext handler call in try/catch; the renderer itself never throws (plaintext last-resort fallback).
- **Feat (web):** App Router error boundaries — `src/app/error.tsx` (root segment) and `src/app/(dashboard)/error.tsx` (dashboard-specific copy: "seus secrets estão protegidos"), both client components using this Next version's `retry()` prop (not `reset()` — verified against local `node_modules/next` docs) with `error.digest` surfaced for support. `src/app/global-error.tsx` renders its own `<html>/<body>` with self-imported `globals.css` and theme bootstrap.
- **Feat (web):** `src/app/not-found.tsx` — branded 404 with fading giant "404", CLI-themed terminal card (`$ criptenv get esta-pagina` → `error: secret not found (code 404)`) and links to `/` and `/login`; renders inside the marketing layout. `wrangler.jsonc` `assets.not_found_handling: "none"` confirmed correct (delegates to the app).
- **Verified:** `wrangler dev` with production build — forced crash returns the branded 503 with correct headers; `/error-test` throwing page renders the error boundary and `retry()` re-captures on re-throw; unknown route returns 404 branded page. ESLint clean on all new files; CLI 191 and API 574 tests green.

### Fix — Cloudflare Workers Error 1101 on Landing Page (2026-09-23)

- **Hotfix (web):** every request to `/` returned 1101 ("Worker threw exception") after the landing SSR refactor. Root cause: `landing-motion.tsx` still statically imports `gsap`/`@gsap/react` and calls `gsap.registerPlugin` at module scope; `@gsap/react` schedules a `setTimeout` during plugin init, a disallowed global-scope operation on Workers. Fixed by wrapping it behind `landing-motion-lazy.tsx`, a client-only `next/dynamic` (`ssr: false`) wrapper — same pattern as `hero-scene-lazy`.
- **Verified:** production build + `wrangler dev` — `/`, `/login`, `/signup`, `/forgot-password` return 200 (previously `/` returned 500 with "Disallowed operation called within global scope" at `registerPlugin → setTimeout`).

### Landing SSR — Animated Sections and Page-Level Fix (2026-09-22, branch `feature/landing-ssr-animated-sections`)

- **Breaking finding (web):** with `page.tsx` as a Client Component, vinext served the entire landing as an empty shell (~21 KB) in production — no section had server-rendered HTML. The page is now a Server Component: landing HTML went from ~21 KB shell to ~215 KB of fully indexed content.
- **SEO (web):** `ProblemToVaultSection` and `SecurityScrollytelling` render their copy server-side; GSAP/ScrollTrigger are imported at runtime inside `useEffect` (never evaluated during SSR/Workers), with animations driven via `gsap.context` and `ScrollTrigger.create` — pin/scrub/snap behavior preserved.
- **Refactor (web):** `PlatformPreviewSection` is a pure Server Component; theme image switching moved from `useTheme` (JS) to CSS (`dark:hidden`/`hidden dark:block`) with default lazy loading.
- **Fix (web):** Worker security headers are now applied only to `https:` requests — `vinext dev/start` execute the Worker locally, and CSP `upgrade-insecure-requests` was breaking the image optimizer's http redirects (`ERR_SSL_PROTOCOL_ERROR`).
- **A11y (web):** media-query hooks (`prefers-reduced-motion`, breakpoints) rewritten with `useSyncExternalStore` for hydration-safe SSR.
- **Three.js (web):** `HeroScene` moved to `hero-scene-lazy.tsx`, the only `ssr:false` client wrapper allowed in a Server Component page.
- **Tests (web):** `problem-to-vault-section` test mocks updated to the new GSAP integration; 105/105 unit tests pass, ESLint clean, Playwright before/after screenshots verified visual parity (light/dark/mobile) and working scrollytelling.

### Landing SEO/UX/A11y — Audit Round 2 (2026-09-22)

- **SEO (web):** Canonical language set to pt-BR — `title`, `meta description`, Open Graph and JSON-LD now match `lang="pt-BR"`; added a dedicated 1200×630 OG image (`public/images/og-cover.png`) and upgraded the Twitter card to `summary_large_image`.
- **Security (web):** `worker/index.ts` now applies security headers to every response (app and `/api/` proxy): CSP (`frame-ancestors 'none'`, `object-src 'none'`, `base-uri`, `form-action`; `unsafe-inline` kept for the inline theme bootstrap and JSON-LD), HSTS, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy` and `Permissions-Policy`.
- **UX/A11y (web):** Skip link "Pular para o conteúdo" plus a `<main id="conteudo">` landmark on marketing pages; smooth anchor scrolling behind `prefers-reduced-motion: no-preference`; `color-scheme` meta added and pinned in CSS.
- **A11y (web):** `--text-tertiary`/`--text-muted` recalculated to WCAG AA (light `#6b6b6b`/`#767676`, dark alpha `0.6`/`0.52`; all ≥4.5:1, hierarchy preserved).
- **Decision:** recorded as DEC-053 in `docs/project/decisions.md`; remaining pending item (SSR texts of animated sections) deferred to a dedicated task per maintainer.

### Security Remediation — P0 and P1 Findings (2026-09-21)

- **Security (P0, API):** API key CRUD under `/api/v1/projects/{project_id}/api-keys` now requires `admin` access to the project (previously any authenticated user could list, create, update or revoke any tenant's API keys — cross-tenant BOLA).
- **Security (P0, auth/CLI):** The CLI browser login now rejects non-loopback `callback_url` values, requires PKCE (S256), and returns the server-registered callback so the web page no longer redirects to a caller-supplied one. Previously a crafted link could deliver a victim's authorization code to an attacker, who exchanged it for a full session.
- **Security (P1, API):** `IntegrationService.get_integration`/`delete_integration`/`sync_integration`/`validate_integration` take a mandatory `project_id`, closing cross-project sync/validate that used a victim's stored provider credentials.
- **Security (P1, auth):** Password-reset and email-verification tokens are only echoed in the response body when `DEBUG` is on **and** `APP_ENV` is non-production; previously an unconfigured `RESEND_API_KEY` leaked working reset tokens to any caller.
- **Security (P1, webhooks):** Mercado Pago signature validation fails closed when `MERCADO_PAGO_WEBHOOK_SECRET` is unset (previously it skipped validation and accepted unsigned notifications).
- **Security (P1, rate limiting):** Credential endpoints (`signin`, `signup`, password reset, 2FA challenge, CLI code exchange) now get the documented `5/minute` limit instead of the anonymous `100/minute`; the bucket key uses a validated `X-Forwarded-For` only from configured `TRUSTED_PROXIES`; API keys are bucketed per credential instead of colliding on the constant `cek_live`.
- **Config:** Added `TRUSTED_PROXIES` (default `127.0.0.1,::1`).
- **Docs:** Documented the resolved CR-01/CR-02 status and the follow-up findings in `AGENTS.md`; added `plans/security-p1-remediation.md`.
- **Verification:** API 574 passed/2 skipped, CLI 191 passed, web unit 105 passed, ESLint and TypeScript checks clean on changed files.

### Security Remediation — Rotation and P2/P3 Findings (2026-09-21)

- **Security (P1, rotation):** `rotate_secret` assigned `vault_blob.encrypted_value`, which is not a column on `VaultBlob`, so the new ciphertext was never persisted while the IV, auth tag and version were — producing an undecryptable blob reported as a successful rotation. It now writes `ciphertext` and recomputes the canonical digest `sha256("{key_id}:{iv}:{ciphertext}:{auth_tag}")`, which the server derives from metadata only (zero-knowledge preserved). The web dashboard also sent the **plaintext** as `new_value` and now sends the ciphertext.
- **Security (P2, sessions):** The `sessions` table stored the raw bearer token while CI tokens, API keys and 2FA challenges were already hashed. Sessions now persist only the SHA-256 digest. **Existing sessions are invalidated by this change (one-time forced re-login);** there is no schema migration, the digest reuses the existing unique column.
- **Security (P2, invites):** Invite tokens are returned only to the caller that created the invite (any member, including a viewer, can list invites), and the `invite.accepted` audit entry no longer stores the token. Invite creation now requires `admin` instead of `developer`, matching `add_member` and CI token creation.
- **Security (P2, device flow):** The device grant exposed the `device_code` in the browser URL where it leaked to history/referrers/logs, and every poll minted a new session. The URL now carries the `user_code`, `/device/authorize` accepts it and resolves the pending request server-side, and `/device/poll` consumes the request so a replay returns `expired`.
- **Security (P2, config):** `DEBUG` now defaults to `False` and startup fails when `APP_ENV=production` with `DEBUG` on; `CORS_ORIGINS` containing `*` is rejected at startup (the API allows credentials); `/openapi.json` follows the `/docs` gate; the OAuth callback no longer returns raw exception text or a traceback to unauthenticated callers.
- **Security (P2, rotation scope):** Rotation routes validated only the project; `_check_access` now also resolves the environment scoped to that project, so an admin of one project can no longer create expiration records referencing another project's environment.
- **Security (P2, frontend):** The 2FA (`?next=`) and login (`?redirect=`) pages pushed a caller-supplied URL into the router, allowing an open redirect; both use a shared `safeRedirectPath` helper (unit-tested).
- **Security (P2/P3, hygiene):** `.gitleaks.toml` now extends the default ruleset (`[extend] useDefault = true`) instead of replacing it with zero rules; `cookies.txt` (live session token) and `.claude/test-user-credentials.md` are untracked and ignored; the dev compose database requires its password from the environment and binds `127.0.0.1:5433`; the CLI restricts `~/.criptenv` to `0700` and `vault.db` to `0600`.
- **Breaking (ops):** Production must configure `DEBUG=false` explicitly (or omit it) and must not use a wildcard `CORS_ORIGINS`; both now fail fast at startup.
- **Residual (deployment):** invite/reset tokens still travel in query strings and therefore appear in gunicorn access logs; redacting query strings at the edge or in the log format is left to the deployment.

### Project Alerts Implementation Complete; Validation Incomplete (2026-09-19)

- **API:** Added owner/admin-only alert settings endpoints, encrypted webhook configuration, safe previews, audit events and sanitized project serialization.
- **Delivery:** Added `alert_deliveries` persistence with unique delivery identity, fencing-token claims, a three-attempt shared budget, retry state and stable webhook idempotency keys.
- **Channels:** Added in-app, verified-owner/admin email and configured webhook delivery using one canonical payload (`payload_version: 1`); external channels remain at-least-once across crashes.
- **Scheduler:** Replaced the webhook-only placeholder flow with project settings, per-secret lead-time evaluation and channel fan-out; omitted per-secret lead time uses the project default only for new expiration records.
- **Web:** Added the responsive project Settings alert card and typed API client.
- **Security:** Alert payloads, emails and delivery errors exclude secret plaintext/ciphertext and webhook credentials.
- **Verification:** Implementation checks passed: API 501 passed/2 skipped, CLI 184 passed, web unit 101 passed, lint, Vinext check and build passed. Release validation is incomplete: Alembic `upgrade head` was not applied against a confirmed disposable database, and Cypress alert assertions were blocked before signup by the Resend `example.com` fixture rejection.

### Project Alert Foundations (2026-09-18)

- **API:** Added typed project alert settings with encrypted webhook configuration, safe previews, SSRF/DNS validation, owner/admin authorization and sanitized project responses.
- **API:** Added alert settings GET/PATCH/test-webhook routes, canonical alert payload builder and sanitized webhook transport behavior with connection pinning.
- **Audit:** Alert settings mutations use `project.alert_settings_updated` without storing webhook credentials in metadata.
- **Verification:** The foundations were subsequently implemented by the delivery, scheduler and web work recorded above; migration application and browser E2E remain blocked/pending as recorded in the current task.

### Documentation and Verification Audit (2026-09-18)

- **Documentation:** Reconciled current state, overview, tech stack, environment, architecture, feature status and deployment guides with the source code and current VPS Compose stack.
- **Deployment:** Documented PostgreSQL 15 on the VPS as the current database, Cloudflare R2 as the recommended avatar backend, and removed references to missing setup/backup/migration scripts.
- **Status accuracy:** Kept RailwayProvider, web alert configuration, GitHub Marketplace publication and VPS operations baseline explicitly pending.
- **Validation:** `npm run lint` and `npm run check:vinext` passed; API and CLI test commands are recorded with their verification status in `docs/project/current-state.md`.
- **Test isolation:** Prevented the email verification route test from calling Resend when a developer machine happens to expose `RESEND_API_KEY`.

### Added

#### Mobile Notifications and Bulk Secret Selection Plan (2026-05-30)

- **Planning**: Added an implementation plan for the mobile notification dropdown fix and admin/owner-only bulk secret selection/deletion workflow.
- **Frontend**: Planned a viewport-safe mobile notification sheet while preserving the existing desktop dropdown.
- **Frontend**: Planned key-based selection state, select-all, clear-selection, and single-write bulk deletion for unlocked environment secrets.
- **RBAC**: Planned to keep all bulk controls hidden from developers/viewers and guarded by existing `admin`/`owner` project role checks.

### Fixed


#### Mobile Notifications and Bulk Secret Selection (2026-05-30)

- **Frontend**: Notification dropdown now uses a viewport-safe fixed panel on mobile and keeps the anchored dropdown layout on larger screens.
- **Frontend**: Added admin/owner-only secret row selection, select-all, clear-selection, and bulk delete controls for unlocked vaults.
- **Frontend**: Bulk deletion filters selected secret keys client-side and pushes the encrypted vault once, preserving the zero-knowledge flow.
- **Tests**: Added coverage for mobile notification panel classes, admin-only secret row checkboxes, and bulk selection toolbar behavior.

#### Project RBAC, Invite Revocation, and Secret Modals (2026-05-29)

- **Backend**: Project responses now include the current user's project role for UI permission gating.
- **Backend**: Human-session vault writes and secret rotation/expiration mutations now require `admin`/`owner`; scoped CI writes continue to work.
- **Backend**: Developers can invite only `developer` or `viewer` roles and can revoke only their own pending invites.
- **Backend**: Revoking an invite now hard-deletes the invite and associated invite notifications.
- **Frontend**: Project Settings navigation is hidden from non-admin roles, with a permission modal on direct access.
- **Frontend**: Secret create/import/edit/delete/rotate/expiration actions are admin-only and use app modals instead of browser confirms.
- **Frontend**: Role selection now uses a black segmented role picker instead of native select highlighting.
- **Tests**: Added focused backend and frontend coverage for RBAC, invite deletion, role picking, permission dialogs, and hidden secret actions.

#### Invite Notifications and Mobile Email CTA (2026-05-29)

- **Backend**: Project invite creation now normalizes invited emails before duplicate checks, email delivery, and existing-user notification lookup.
- **Backend**: Invite notifications remain scoped to users who already have a CriptEnv account; unknown emails continue to receive only the email invite.
- **Frontend**: Notification dropdown now uses existing dashboard surface tokens, a solid accessible panel, and refreshes the list every time it opens so unread badges cannot point at a stale empty list.
- **Frontend**: Invite acceptance page now uses the existing auth layout card directly, removing nested full-screen/card wrappers so the flow fits in one fold without vertical scrolling.
- **Email**: CTA buttons now use centered, width-stable table markup without relying on the old `.btn` mobile media query, improving alignment in Gmail mobile.
- **Tests**: Added focused coverage for invite-triggered notifications, no-account invite behavior, mobile-safe email CTA markup, notification bell refresh/accessibility, and compact invite acceptance UI.

### Added

#### In-App Notification System (2026-05-28)

- **Backend**: Created `notifications` table with user-scoped, typed notifications supporting title, message, action URL, read tracking, and metadata.
- **Backend**: New API endpoints: `GET /api/v1/notifications`, `GET /api/v1/notifications/unread-count`, `PATCH /api/v1/notifications/{id}/read`, `PATCH /api/v1/notifications/read-all`.
- **Backend**: `NotificationService` handles creation, listing, unread counts, and bulk mark-as-read.
- **Backend**: When a project invite is created, if the invited email belongs to an existing user, an in-app notification is automatically created alongside the email.
- **Frontend**: `NotificationBell` component with dynamic badge showing unread count, dropdown panel with notification list, type icons, time-ago formatting, and click-through to action URLs.
- **Frontend**: Zustand store `useNotificationsStore` manages notification state, polling unread count every 30 seconds, and supports mark-as-read (single and bulk).
- **Frontend**: `src/lib/api/notifications.ts` client provides typed methods for all notification endpoints.
- **Email**: Updated email template colors to match the current frontend dark minimal identity — button gradient changed from indigo to `#171717 → #262626`, link colors updated to `#171717`, and security box styling aligned.
- **Migration**: `apps/api/migrations/versions/20260528_0009_create_notifications_table.py`.
- **Tests**: Added `tests/test_notification_routes.py` with 5 passing tests covering list, unread count, mark read, mark all read, and 404 handling.

#### CI/API Token Remote Auth Alignment (2026-05-28)

- **Backend**: API Key authentication now preserves credential metadata for scope and environment checks. Vault reads require `read:secrets`/`admin:project`, and `environment_scope` is enforced for environment/vault reads.
- **Backend**: CI sessions can now push vault blobs with `write:secrets` and sync integrations with `write:integrations`, while CI/API token management remains restricted to normal user sessions.
- **CLI**: `criptenv ci tokens list/create/revoke` now uses the human CLI session. `ci deploy` validates CI scopes, environment restrictions, and `CRIPTENV_VAULT_PASSWORD` before writing remote vault data.
- **GitHub Action**: Added optional `vault-password` input. Without it the action keeps exporting ciphertext; with it, secrets are decrypted locally in the runner.
- **Docs/UI**: Project settings and API docs now clarify the API Key vs CI Token split and document `Authorization: Bearer cek_...` as the supported API Key header.
- **Decision record**: Added DEC-048 for least-privilege programmatic credential alignment after the CLI remote migration.

#### Enforced Login 2FA Challenges and Trusted Devices (2026-05-28)

- **Backend**: Login now enforces TOTP 2FA for accounts with `two_factor_enabled=true` before issuing a session cookie. Challenges are stored server-side with hashed tokens and expire after 10 minutes.
- **Backend**: Added trusted 2FA devices using an HTTP-only `two_factor_device` cookie backed by hashed database records expiring after 30 days.
- **Backend**: OAuth login now redirects 2FA-enabled users to the web 2FA challenge before creating a session, unless the browser has a valid trusted-device cookie.
- **Frontend**: Added `/2fa` using the existing auth layout, with TOTP/backup-code entry and "remember this device for 30 days".
- **CLI auth**: Browser/device CLI authorization now routes through the same 2FA challenge when the account requires it.
- **Database**: Added `two_factor_challenges` and `two_factor_trusted_devices` tables via SQL and Alembic migrations.
- **Decision record**: Added DEC-047 for enforced 2FA login challenges.

#### Active Session Limits and Inactivity Cleanup (2026-05-27)

- **Backend**: Sessions are now limited to a maximum of 5 active per user. When a new session is created during login, the oldest active session is automatically revoked if the limit is exceeded.
- **Backend**: Added `last_accessed_at` tracking to the `sessions` table. Every authenticated request updates this timestamp.
- **Backend**: Sessions that haven't been accessed for more than 7 days (`SESSION_INACTIVITY_DAYS`) are considered inactive and are excluded from validation and listing. A background cleanup job runs every hour to permanently delete expired and inactive sessions.
- **Backend**: New scheduler job `session_cleanup` added alongside the existing `expiration_check` job.
- **Config**: New environment settings `SESSION_MAX_ACTIVE` (default: 5) and `SESSION_INACTIVITY_DAYS` (default: 7).
- **Migration**: `apps/api/migrations/versions/20260527_0006_add_session_last_accessed_at.py` adds the `last_accessed_at` column and index to existing databases via Alembic.
- **Deploy**: `apps/api/Dockerfile` now uses `entrypoint.sh` that automatically runs `alembic upgrade head` before starting Gunicorn. Every new container image will apply pending migrations on startup, making schema changes fully automatic in production.

### Changed

#### Secrets Browser Feature Module Refactor (2026-05-27)

- **Frontend**: Refactored `/projects/[id]/secrets` from a single large client page into a server route wrapper plus a feature-local client module, hook, vault crypto helpers, and focused presentation components.
- **Security**: Preserved zero-knowledge browser-only decryption/encryption, canonical vault checksum generation, and optimistic `expected_version` writes.
- **Reliability**: Added focused unit coverage for vault crypto sorting, checksum input shape, and version propagation.

#### Landing Final CTA Professional Close (2026-05-26)

- **Frontend**: Rebuilt the final landing CTA as a secure launch panel with controlled background imagery, trust proof points, primary signup action, GitHub secondary action, and a refined remote-vault terminal surface.
- **UX**: Aligned the closing section with the `How It Works` visual language so the last conversion moment feels like part of the same product story instead of a detached text-and-terminal block.
- **Decision record**: Added DEC-042 for the landing final CTA direction.

#### Landing How It Works Remote Vault Narrative (2026-05-26)

- **Frontend**: Rebuilt the landing `How It Works` section around the current remote-vault CLI model: login, project vault creation, encrypted remote secret writes, and explicit export/CI usage.
- **UX**: Replaced the old `init -> set -> push -> pull` card story with a professional sealed-flow layout showing CLI local decrypt, AES-256-GCM ciphertext, API vault storage, and web/CI consumption.
- **Copy accuracy**: Updated adjacent landing feature, hero terminal, and CTA terminal copy so the customer-facing story no longer implies a primary local secrets vault or bare push/pull sync flow.
- **Decision record**: Added DEC-041 for the landing remote-vault narrative direction.

#### Landing Pricing Trust Section (2026-05-25)

- **Frontend**: Replaced the animated pricing carousel with a static trust-focused pricing section that presents contribution support, free open-source usage, and proof points in one scan-friendly layout.
- **UX**: Made `/contribute` the primary pricing CTA while keeping `/signup` visible as the free adoption path.
- **Reliability**: Removed pricing-specific autoplay/timer/GSAP behavior from the landing page, reducing Cloudflare Workers SSR risk and improving reduced-motion behavior.
- **Decision record**: Added DEC-040 for the landing pricing trust-section direction.

#### Pix Contribution 2-Minute UI Window (2026-05-23)

- **Frontend**: `/contribute` now enforces a real 2-minute visible Pix window using the local creation time, even when Mercado Pago returns a longer provider expiration.
- **UX**: The QR panel countdown starts at `02:00`, shows a compact “Janela Pix de 2 minutos” progress bar, and hides QR/copy-paste details when the local window expires.
- **Payment status**: A backend `PAID` status still takes precedence over the local timeout so valid confirmations are not hidden.
- **Provider constraint**: The backend does not force a 2-minute Mercado Pago expiration because Checkout API Pix requires `date_of_expiration` between 30 minutes and 30 days.

### Added

#### Account Security 2FA Real QR Code and Backup Codes (2026-05-27)

- **Frontend**: `account/page.tsx` now renders a real scannable QR code using `qrcode.react` (`QRCodeSVG`) from the `otpauth://` URI returned by the backend. Replaced the previous static Lucide `QrCode` icon.
- **Backend**: `AuthService.setup_2fa()` now returns both the `otpauth` URI and the plaintext backup codes, and persists SHA-256 hashes of those codes in the new `users.two_factor_backup_codes` JSONB column.
- **Backend**: `AuthService.disable_2fa()` clears both the TOTP secret and backup codes.
- **Backend**: Added `AuthService.verify_backup_code()` for future login recovery flows.
- **Database**: Migration `007_add_two_factor_backup_codes.sql` adds the `two_factor_backup_codes` column idempotently.
- **Decision record**: Added DEC-045 for real 2FA implementation.

#### Pix Contribution Thank-You Emails (2026-05-23)

- **Backend**: Paid Pix contributions now send a bilingual Portuguese/English thank-you email when `payer_email` is provided.
- **Idempotency**: Contributions track `thank_you_email_sent_at` and `thank_you_email_error` so webhook retries, status sync, and status polling do not send duplicate successful thank-you emails.
- **Reliability**: Email delivery is best-effort. Resend failures are logged and stored on the contribution without blocking Mercado Pago payment reconciliation.
- **Migration**: Added Alembic revision `20260523_0005_add_contribution_thank_you_email_tracking` for thank-you email tracking columns.
- **Tests**: Added contribution service and email template coverage for paid transitions, missing emails, duplicate prevention, failure handling, retry-on-paid-status lookup, and dev mock behavior.

#### Email Verification System (2026-05-13)

- **Backend**: New `EmailVerificationToken` model with 24-hour expiry, similar to `PasswordResetToken`.
- **API endpoints**:
  - `POST /api/auth/send-verification` — sends or resends verification email (with dev token fallback when Resend is not configured).
  - `POST /api/auth/verify-email` — validates token and marks `email_verified = True`.
- **Signup flow**: `POST /api/auth/signup` no longer creates a session or sets cookies. It only creates the user and sends a verification email. The user must verify before signing in.
- **Signin enforcement**: `POST /api/auth/signin` returns `403 Forbidden` if the email is not verified, and automatically resends the verification email for convenience.
- **Middleware protection**: `get_current_user` now rejects requests from users with unverified emails with `403 Forbidden`.
- **Email template**: Added `send_email_verification()` to `EmailService` with a branded HTML/text template.
- **Frontend pages**:
  - `/verify-email` — handles the verification token from the email link and calls the API.
  - `/verify-email/sent` — confirmation screen after signup with a form to resend the verification email.
- **Login page**: Now detects `403` responses for unverified emails and displays a dedicated warning with a "Resend verification email" button.
- **Account page**: Added a "Reenviar" button next to the "Email não verificado" badge.
- **Tests**: Updated auth route tests, integration tests, and frontend unit tests to cover the new verification flow.

### Fixed
- **Avatar uploads**: Supabase Storage uploads now require `SUPABASE_URL` to be the project base URL, use `httpx` directly instead of shelling out to `curl`, authenticate server-side with `SUPABASE_SERVICE_KEY`, and report Storage path errors as upstream failures instead of incorrectly saying the bucket is missing.
- **Avatar response serialization**: Avatar/profile updates now refresh the user row after `flush()`, and avatar routes refresh once more after best-effort audit logging, so server-generated `updated_at` values do not trigger async SQLAlchemy lazy loading and `MissingGreenlet` errors while returning avatar responses.
- **CLI/Web vault interoperability**: Remote vault blobs now use the Web/API-compatible checksum format `sha256(key:iv:ciphertext:authTag)` when written by the CLI. The CLI also accepts legacy plaintext checksums while reading existing blobs, fixing `criptenv pull --output ...` failures with `Checksum mismatch` for secrets created in the web dashboard.
- **Web vault concurrency**: Web dashboard vault pushes now send `expected_version`, matching the API/CLI optimistic concurrency model and preventing stale browser writes from silently overwriting remote vault changes.
- **API dependency audit**: Added an explicit `pyasn1>=0.6.3` security floor to the API requirements so `pip-audit -r apps/api/requirements.txt` cannot resolve vulnerable `pyasn1 0.4.8` through transitive auth dependencies.
- **CLI Remote Terminal**: Core secret commands (`set`, `get`, `list`, `delete`, `import`, `export`, `rotate`) now operate directly against the remote project vault. Secrets are decrypted only in memory and are no longer mirrored into the local SQLite vault.
- **CLI password model**: Main CLI flows no longer prompt for a local master password. Secret commands prompt for the project Vault password only when they must decrypt or mutate secrets, and support `CRIPTENV_VAULT_PASSWORD` for automation.
- **CLI sync semantics**: `criptenv push FILE` is now an import alias for remote `.env` files, and `criptenv pull --output FILE` is now an export alias. Bare `push`/`pull` return clear guidance instead of pretending to sync a local secrets vault.
- **API vault concurrency**: Vault push accepts `expected_version` and returns `409 Conflict` for stale writes so the CLI can protect users from overwriting concurrent changes.
- **CI deploy**: `ci deploy` uses the auth-session storage key and imports an explicit file into the remote vault instead of depending on a local master-key vault.
- **CLI doctor**: `criptenv doctor` now checks `/health` instead of `/docs`, avoiding false 404 warnings against production deployments where docs may be unavailable.
- **CLI project/env routing**: Fixed stale project ID usage in environment commands and project vault sync helpers so resolved project IDs are used consistently.
- **CLI auth utilities**: `auth forgot-password` and `auth reset-password` now create an unauthenticated API client without trying to unlock the local secrets vault.
- **Database**: Added `ON DELETE CASCADE` to `sessions.user_id` foreign key. Fixes error when deleting users from Supabase dashboard due to lingering session rows blocking deletion via FK constraint. Includes migration `004_add_ondelete_cascade_sessions_user_id.sql`.
- **Database**: Comprehensive FK cleanup — added `ON DELETE` behaviors to all `users.id` foreign keys:
  - `CASCADE`: `sessions`, `project_members`, `api_keys` (records deleted with user)
  - `SET NULL`: `audit_logs`, `project_members.invited_by`, `project_invites.invited_by`, `api_keys.created_by`, `ci_tokens.created_by`, `secret_rotations.rotated_by` (records preserved, user reference nulled)
  - `RESTRICT` (unchanged): `projects.owner_id` — forces ownership transfer before deletion
  - Includes migration `005_add_ondelete_user_fks.sql`.

### Changed

#### Auth Screens Professional Redesign (2026-05-13)

- **Split auth layout**: Login, signup, and forgot-password now share a professional two-column auth surface with product/security context on desktop and a compact branded header on mobile.
- **Compact OAuth providers**: OAuth actions now render as a responsive three-column provider row for GitHub, Google, and Discord, keeping the existing backend redirect flow.
- **Forgot password consistency**: The forgot-password page now uses the shared auth surface for both request and sent states instead of rendering a nested full-screen card.
- **Decision record**: Added DEC-030 for the shared auth layout and compact OAuth direction.

### Fixed

#### Pipeline E2E and Web Lint Fixes (2026-05-13)

- **API import compatibility**: `AuthService` now imports `ProjectInvite` at module scope so invite type annotations resolve during test collection on Python versions that evaluate annotations eagerly.
- **Web lint compliance**: API keys panel and invite acceptance page now defer initial state updates from `useEffect` callbacks, satisfying `react-hooks/set-state-in-effect`.
- **Cleanup**: Removed unused WEB imports/types surfaced by ESLint.

#### Wave 1: Critical API/WEB/CLI Alignment Fixes (2026-05-13)

- **GAP-01 — Registered Secret Rotation router**: `app/routers/rotation.py` was present but never imported into `main.py`. Both `rotation_router` and `expiring_router` are now registered, making M3.5 endpoints (`rotate`, `expiration`, `history`, `expiring`) accessible.
- **GAP-02 — Fixed CLI `projects rekey`**: The command previously sent an empty body to `POST /api/v1/projects/{id}/vault/rekey`, causing 422 errors. It now implements the full zero-knowledge rekey flow: prompts for current/new vault passwords, verifies the current password, pulls each environment vault, decrypts all blobs client-side, re-encrypts with the new key, computes web-compatible checksums, and sends the complete `ProjectVaultRekeyRequest` payload.
- **Test coverage**: Updated `test_projects_rekey` to mock the new multi-step flow (password prompts, project fetch, environment list, vault pull, and full payload verification).

### Added

#### Wave 2: User Account Management (2026-05-13)

- **Forgot/Reset Password**: New `POST /api/auth/forgot-password` and `POST /api/auth/reset-password` endpoints. Tokens are stored in `password_reset_tokens` table with 1-hour expiration. Emails sent via Resend (`admin@77mdevseven.tech`). WEB forgot-password page now calls the API. New `/reset-password` page handles token validation. CLI adds `auth forgot-password` and `auth reset-password` commands.
- **Change Password**: New `POST /api/auth/change-password` endpoint verifies current password with bcrypt, updates hash, and invalidates all sessions. WEB account page adds change password form. CLI adds `auth change-password` command.
- **Update Profile**: New `PATCH /api/auth/me` endpoint supports updating name and email (with uniqueness check). WEB account page adds inline profile editing. CLI adds `profile update` command.
- **Delete Account**: New `DELETE /api/auth/me` endpoint hard-deletes user with cascade (sessions, tokens, OAuth accounts, memberships, owned projects). WEB account page adds danger zone with `DELETAR` confirmation. CLI adds `profile delete` command.
- **Two-Factor Authentication (2FA/TOTP)**: New `POST /api/auth/2fa/setup`, `POST /api/auth/2fa/verify`, and `POST /api/auth/2fa/disable` endpoints using `pyotp`. WEB account page adds 2FA setup flow with QR code display and backup codes. CLI adds `2fa setup`, `2fa verify`, and `2fa disable` commands.
- **Resend integration**: New `app/services/email_service.py` sends transactional emails. Falls back to mock responses in development when `RESEND_API_KEY` is not configured.
- **Dependencies**: Added `resend>=2.0.0` and `pyotp>=2.9.0` to API requirements.

#### Wave 3: WEB Coverage of Existing API (2026-05-13)

- **API Keys UI (GAP-08)**: New `ApiKeysPanel` component in project settings. Supports creating API keys with scope selection, environment restriction, and expiration; listing active keys; and revoking. Added `apiKeysApi` client and `APIKey` types to WEB.
- **Secret Rotation UI (GAP-09)**: Expanded `rotationApi` with `rotateSecret`, `setExpiration`, `deleteExpiration`, and `getRotationHistory`. Added rotation (🔁) and expiration (⏰) action buttons to `SecretRow`. Created `ExpirationModal` for configuring expiration policy (manual/notify/auto), days until expiration, and notification days. Secrets page now supports full client-side rotation with random value generation.
- **Accept Invite (GAP-10)**: New API endpoints `GET /api/auth/invites/lookup` and `POST /api/auth/invites/accept` for token-based invite acceptance. New WEB page `/invites/accept?token=xxx` displays invite details and allows one-click acceptance.
- **OAuth Accounts (GAP-11)**: Added `listOAuthAccounts` and `unlinkOAuthAccount` to WEB auth API. New "Connected Accounts" section in `/account` page displays linked GitHub/Google/Discord accounts with unlink buttons.

#### Wave 4 & 5: CLI Completeness and Polish (2026-05-13)

- **CLI Client Completeness (GAP-12)**: Added 8 missing methods to `CriptEnvClient`: `list_ci_secrets_keys`, `delete_ci_token`, `get_integration`, `delete_expiration`, `get_api_key`, `update_api_key`, `list_oauth_accounts`, `unlink_oauth_account`. CLI now covers 100% of API endpoints.
- **Railway Provider (GAP-13)**: Removed `railway` from valid CLI choices (`integrations connect`, `integrations sync`). Railway provider remains unimplemented in both API and CLI. Test updated to assert invalid choice rejection.
- **Audit Export CSV (GAP-14)**: WEB audit page now supports CSV export alongside JSON. Proper RFC-4180 escaping implemented.
- **AGENTS.md Fix (GAP-15)**: Removed stale reference to non-existent `src/stores/project.ts`.
- **Router Registration (GAP-16)**: Verified that `api_keys_router` indirect registration via `v1_router` is intentional (router uses relative prefix). No change needed.

#### Redis-Backed CLI Auth State (2026-05-12)

- **Shared CLI auth state**: Browser CLI login now stores pending `state`, auth code, and device code records in Redis when `REDIS_URL` is configured.
- **Multi-worker fix**: Production Gunicorn workers can now process `/api/auth/cli/initiate`, `/authorize`, `/token`, and device flow requests without losing state across worker boundaries.
- **Local fallback**: Development and tests keep the in-memory TTL store when Redis is not configured.
- **CLI production default**: The CLI now defaults to `https://criptenv-api.77mdevseven.tech`, while `CRIPTENV_API_URL=http://localhost:8000` remains the local development override.
- **CLI network timeout**: Increased API client timeout for Cloudflare Tunnel/public API calls and turned blank `httpx` timeout failures into actionable CLI errors.
- **Shell completion compatibility**: Fixed completion script generation for current Click versions by using the shell-specific completion class.
- **Decision record**: Added DEC-025 for Redis-backed CLI auth state.

#### Problem to Vault Vault Ceremony (2026-05-11)

- **Landing fold redesign**: Replaced the inline “Problem to Vault” diagram with a dedicated `ProblemToVaultSection` component focused on the encrypted vault as the main visual.
- **Vault ceremony motion**: Added GSAP-driven entrance choreography for scattered secret fragments, the AES-GCM local seal path, vault closing, and technical proof badges.
- **Technical proof points**: Surfaced `server sees: ciphertext`, `plaintext: never`, and `audit hash: chained` directly in the fold.
- **Reduced-motion fallback**: The section renders fully visible and static for users who prefer reduced motion.
- **Decision record**: Added DEC-024 for the Problem to Vault vault ceremony direction.

#### Landing Security Scrollytelling (2026-05-11)

- **Security narrative**: Replaced the static landing Security block with a pinned desktop scrollytelling sequence for AES-GCM, zero-knowledge, client-side-only crypto, and open-source auditability.
- **Motion system**: Added GSAP ScrollTrigger pinning, snapping, and progress state for the desktop section.
- **3D layer**: Added a lightweight dynamically loaded React Three Fiber vault scene for desktop users without reduced-motion preference.
- **Mobile fallback**: Added a stacked mobile narrative with the same topics and images, without scroll locking or WebGL canvas loading.
- **Decision record**: Added DEC-023 for the landing security scrollytelling direction.

#### Custom Production Domains (2026-05-10)

- **Frontend domain**: Production frontend references now use `https://criptenv.77mdevseven.tech`.
- **Backend domain**: Production API references now use `https://criptenv-api.77mdevseven.tech`.
- **Backend CORS/OAuth**: API env templates, rollback configs, and OAuth tests now use the custom frontend origin for `CORS_ORIGINS` and `FRONTEND_URL`.
- **Cloudflare Tunnel docs**: Deployment docs now describe the current tunnel-based API routing instead of DuckDNS/Nginx Proxy Manager.
- **Decision record**: Added DEC-022 for custom production domains through Cloudflare Tunnel.

#### VPS DuckDNS Drift Recovery (2026-05-10)

- **Explicit DuckDNS updates**: The VPS DuckDNS updater now detects the public IPv4 with `api4.ipify.org` and sends it explicitly to DuckDNS instead of relying on inferred request source IP.
- **Static IP override**: Added optional `DUCKDNS_FORCE_IP` for VPS providers with fixed public IPv4 addresses.
- **Operational runbook**: Documented DNS drift diagnosis and recovery commands for cases where local API/Nginx health is green but `criptenv.duckdns.org` times out publicly.
- **Decision record**: Added DEC-021 for explicit DuckDNS IPv4 updates.

#### Landing Pricing Redesign (2026-05-08)

- **Pricing cards**: Reworked the landing pricing carousel around honest project states: `Contribute`, `Open Source`, and `Maybe Later`.
- **Contribution CTA**: The contribution pricing card now links directly to `/contribute`.
- **Carousel stability**: Fixed stale autoplay/navigation state so timed rotation, arrows, and dots stay aligned with the visible card.

#### Mercado Pago Pix Contribution Flow (2026-05-08)

- **Public contribution page**: Added `/contribute` with a Pix amount form, optional payer name/email fields, QR code display, copy-paste Pix code, and status states for pending, paid, expired, and error outcomes.
- **Payment integration**: Wired the page to `POST /api/v1/contributions/pix`, `GET /api/v1/contributions/{id}/status`, and light `POST /api/v1/contributions/{id}/sync` polling.
- **Public API creation**: Anonymous visitors can create contribution payments while the backend still validates amount and normalizes blank optional payer metadata.
- **Validation coverage**: Added React Hook Form/Zod conversion coverage for numeric amount input and page tests for create, paid, expired, and error states.
- **Decision record**: Added DEC-020 documenting public Pix contributions with webhook-first status and light frontend sync.

#### Blocking CI, Security, E2E, and Build Gates (2026-05-08)

- **GitHub Actions**: Added CI, E2E, Security, Docker Build, and Dependabot configuration.
- **Frontend stability**: Fixed stale GET cache after mutations, cleaned web lint debt, made Vinext compatibility scan reach 100%, and hardened Cypress project creation against stale project lists.
- **Backend coverage**: Added route-manifest regression coverage for duplicate `/api/v1/api/v1` routes and opt-in PostgreSQL integration tests for signup/project/default-environment flows.
- **Scheduler safety**: Background expiration checks now open a fresh DB session per scheduled execution.
- **CLI coverage**: Added integration command coverage and a `ci deploy` no-session regression test; Railway connect now reports the backend provider gap clearly.
- **GitHub Action package**: Refactored action code for testability, added Jest/ESLint coverage, and versioned the generated `dist/` bundle.

#### Frontend Test Suite With Local E2E Database (2026-05-07)

- **Jest + React Testing Library**: Added runnable unit and interaction test infrastructure for `apps/web`.
- **Cypress E2E**: Added browser tests for signup, protected-route redirects, project creation, vault unlock, and secret lifecycle flows.
- **Isolated test database**: Added Docker Compose PostgreSQL test service, safe env templates, and guarded API reset/run scripts for local E2E.
- **Automation**: Added web test npm scripts and Make targets for unit and E2E execution.

#### Integration Config Encryption (TASK-068) (2026-05-06)

- **At-rest encryption**: Added AES-256-GCM envelope encryption for `integrations.config`, with HKDF-SHA256 key derivation from dedicated `INTEGRATION_CONFIG_SECRET`.
- **Service compatibility**: `IntegrationService` now stores encrypted provider config, decrypts before calling Vercel/Render providers, and re-encrypts legacy plaintext config on access.
- **Migration**: Added Alembic revision `20260506_0003_encrypt_integration_configs` to backfill existing plaintext integration configs without changing the JSONB schema.
- **Env templates**: Added `INTEGRATION_CONFIG_SECRET` to API and VPS production examples.
- **Tests**: Added coverage for roundtrip encryption, wrong-key failure, plaintext non-leakage, legacy detection, provider-service decrypt flow, and missing-secret errors.

#### VPS Backend Migration Planning (2026-05-06)

- **VPS deploy stack**: Added Docker artifacts for FastAPI on a VPS with Gunicorn/Uvicorn, Redis, Nginx Proxy Manager, and DuckDNS.
- **Redis rate limits**: Added Redis-backed rate-limit storage for multi-worker API deployments while keeping in-memory storage as the local default.
- **Scheduler isolation**: Documented and configured a dedicated one-worker scheduler service so APScheduler does not duplicate jobs across public API workers.
- **Deployment docs**: Updated production guidance from Render Free Tier to VPS Docker + DuckDNS + Let's Encrypt, with Render retained as rollback/legacy hosting.
- **Production validation**: Smoke tested `https://criptenv-api.77mdevseven.tech/health`, `https://criptenv-api.77mdevseven.tech/api/health`, and `https://criptenv.77mdevseven.tech/api/health`.
- **Worker health aliases**: Added `/api/health` and `/api/health/ready` backend aliases so the Cloudflare Worker `/api/*` proxy can expose health checks without path rewriting.

#### Floating Bar Docs Link (2026-05-05)

- **Landing floating bar**: Added a `Docs` item that links directly to `/docs` while preserving smooth scrolling for landing-page section anchors.
- **Docs welcome page**: Rendered the floating bar on `/docs` so the documentation entry page exposes the same quick navigation affordance.
- **Cross-route section links**: Section items clicked from `/docs` now navigate to landing hashes such as `/#how-it-works`, and `Docs` is the final floating-bar item separated by a visual divider.

#### Docs Navbar Brand Alignment (2026-05-05)

- **Docs navbar**: Updated `/docs` navigation to match the AbacatePay-style two-row header, with clean row separators, the CriptEnv logo asset rendered in black/white theme colors, a visible `Início` link to `/`, and a compact Dashboard CTA with chevron.
- **Docs search**: The navbar search field now opens the existing documentation search modal on click while preserving the `Ctrl K` shortcut.

#### Project-Scoped Vault Passwords (2026-05-05)

- **Project vault config**: Project creation now requires client-generated `vault_config` and `vault_proof`; the API stores only sanitized vault metadata plus a bcrypt proof hash in `projects.settings.vault`.
- **Vault write protection**: Vault `push` requires a valid `vault_proof` for v1 project vaults, while pull/version continue returning ciphertext only.
- **Vault rekey**: Added `POST /api/v1/projects/{id}/vault/rekey` for admin/owner password rotation with client-side re-encryption of all environment blobs.
- **Web vault flow**: Project creation asks for a vault password, secrets unlock with the project vault password, and project settings can rotate or migrate the vault password.
- **CLI vault flow**: Added `criptenv projects create`; `push`, `pull`, and `ci deploy` now convert between the local master-key vault and the project vault key using `CRIPTENV_VAULT_PASSWORD` when non-interactive.
- **Tests**: API vault security coverage added; CLI crypto tests now cover project vault config/proof/verifier derivation.

### Fixed

#### OAuth Production Redirects (2026-05-04)

- **Frontend OAuth base URL**: Removed the hardcoded `http://localhost:8000` fallback from [`apps/web/src/components/ui/oauth-button.tsx`](../apps/web/src/components/ui/oauth-button.tsx) and centralized public API URL resolution for web auth flows.
- **OAuth callback session cookie**: Fixed [`apps/api/app/routers/oauth.py`](../apps/api/app/routers/oauth.py) so the OAuth callback writes the `session_token` cookie onto the redirect response that is actually returned to the browser.
- **Regression coverage**: Added backend coverage to verify OAuth callback redirects to `FRONTEND_URL` and carries the session cookie in the response.

#### Cloudflare Worker API Bridge (2026-05-04)

- **Runtime API proxy**: [`apps/web/worker/index.ts`](../apps/web/worker/index.ts) now proxies `/api/*` requests to the configured backend URL using Cloudflare runtime bindings, preventing production 404s when the client bundle does not receive `NEXT_PUBLIC_API_URL`.
- **Forwarded OAuth callback origin**: [`apps/api/app/services/oauth_service.py`](../apps/api/app/services/oauth_service.py) and [`apps/api/app/routers/oauth.py`](../apps/api/app/routers/oauth.py) now honor forwarded host/protocol headers so OAuth callback URLs can stay on the public worker domain when requests are proxied through Cloudflare.

### Documentation & Deployment Preparation (2026-05-03)

#### Documentation Updates

- **`docs/features/implemented.md`**: Updated to reflect all completed features including OAuth (M3.7), Public API (M3.4), Cloud Integrations (Vercel ✅, Render ✅), CI Tokens (M3.3), Secret Alerts web integration, APScheduler, and Alembic migrations. Marked CR-01/CR-02 as resolved.
- **`docs/features/in-progress.md`**: Reorganized to show only genuinely pending work: RailwayProvider, Integration Config Encryption, Web Alert Configuration UI, GitHub Action publishing. Confirmed CR-01/CR-02 security issues are resolved.
- **`docs/features/backlog.md`**: Removed implemented items from backlog. Reorganized priority tiers. Updated dependency map to show Phase 3 at ~90%.
- **`docs/tasks/next-tasks.md`**: Marked TASK-066/067/051 as completed. Added implementation specifications for TASK-061 (RailwayProvider) and TASK-068 (Integration Config Encryption). Defined recommended execution order.
- **`docs/project/current-state.md`**: Updated Phase 3 completion to ~90%. Marked security issues as resolved.
- **`docs/technical/deployment-guide.md`** (new): Complete deployment guide for Web (Cloudflare), API (Render/Railway), CLI (PyPI), and GitHub Action Marketplace.

#### Deployment Artifacts

- **`apps/web/.env.production`**: Production environment variables template
- **`apps/api/Procfile`**: Uvicorn configuration for Render free tier
- **`apps/api/render.yaml`**: Render Blueprint for free tier deploy (no database)
- **`apps/api/railway.toml`**: Railway deployment configuration
- **`scripts/deploy.sh`**: Unified deploy script supporting web/api/cli targets
- **`docs/technical/deployment-guide.md`**: Complete deployment guide

#### Architecture Decision — Free Tier Stack

- **Database**: Supabase Free Tier (permanent, 500MB) instead of Render Postgres (expires in 90 days on free tier)
- **API**: Render Free Tier instead of Starter ($7/mo) — accepts cold starts for MVP/demo phase
- **Web**: Cloudflare Pages + Workers (free tier with generous limits)
- **Total infrastructure cost**: **$0/month** for development/MVP phase

#### Test Verification

- **API tests**: 275 passed ✅
- **CLI tests**: 127 passed ✅

### Added

#### M3.4: Public API (Completed)

##### Backend (apps/api)

- **RateLimitMiddleware activated**: `app.middleware.rate_limit.RateLimitMiddleware` now registered in `main.py` with per-auth-type limits (API key: 1000/min, CI token: 200/min, session: 100/min, anonymous: 100/min, auth: 5/min)
- **Dual authentication**: `get_current_user_or_api_key()` in `app/middleware/auth.py` enables both session tokens (JWT) and API keys (`cek_` prefix) on the same endpoints
- **API Key auth on read endpoints**: Vault pull/version, projects list/get, environments list/get now accept API keys via `Authorization: Bearer cek_...`
- **OpenAPI security schemes**: Custom `custom_openapi()` in `main.py` documents both `BearerAuth` and `ApiKeyAuth` with dual-auth badges on public endpoints
- **Rate limit headers**: All API responses include `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`

##### Tests

- **Dual auth integration tests**: `apps/api/tests/test_dual_auth.py` — 7 tests covering vault pull, projects list/get, environments list, unauthorized access, and rate limit header presence

#### M3.3: CI Tokens (Completed)

##### CLI (apps/cli)

- **`ci deploy` real implementation**: `apps/cli/src/criptenv/commands/ci.py` — actual push of local vault secrets to cloud via `CriptEnvClient.push_vault()`
- **CI context fix**: All CI commands (`login`, `logout`, `secrets`, `deploy`, `tokens *`) now correctly use `cli_context()` instead of broken `ctx.obj["db"]` pattern
- **`CRIPTENV_MASTER_PASSWORD` env var**: `apps/cli/src/criptenv/context.py` supports non-interactive CI/CD usage via environment variable
- **Integration sync on deploy**: `ci deploy --provider <name>` finds the connected integration and triggers cloud sync
- **API client methods**: `list_integrations()` and `sync_integration()` added to `CriptEnvClient`

#### M3.2: Cloud Integrations (Vercel + Render)

##### Backend (apps/api)

- **RenderProvider**: `app/strategies/integrations/render.py` — full implementation with push_secrets, pull_secrets, validate_connection, get_services, get_environments
- **Provider registration**: `app/strategies/integrations/__init__.py` imports RenderProvider

##### CLI (apps/cli)

- **`integrations` command group**: `apps/cli/src/criptenv/commands/integrations.py` — `list`, `connect`, `disconnect`, `sync` subcommands
- **CLI registration**: `apps/cli/src/criptenv/cli.py` registers `integrations_group`

##### Tests

- **RenderProvider tests**: `apps/api/tests/test_integration_providers.py` — 6 tests for push, pull, validate, environments, provider name, and base URL

### Changed

- **Rate limit error format test**: Updated `test_openapi_docs.py` to match the project's consistent `{"error": {"code": "..."}}` format instead of legacy FastAPI `detail`

---

### Added

#### M3.7: OAuth Authentication (GitHub, Google, Discord)

##### Backend (apps/api)

- **OAuthAccount model**: `app/models/oauth_account.py` — Links OAuth providers to users with fields: user_id, provider, provider_user_id, provider_email, access_token, refresh_token, expires_at, timestamps
- **OAuthService**: `app/services/oauth_service.py` — Complete OAuth implementation with three providers:
  - `GitHubOAuthProvider`: Exchanges code for token, fetches user info (id, name, email, avatar_url)
  - `GoogleOAuthProvider`: OAuth 2.0 with userinfo endpoint
  - `DiscordOAuthProvider`: OAuth 2.0 with avatar URL construction
  - All providers use 30-second timeout for httpx requests
  - `authenticate_with_oauth()` creates new users or links to existing accounts
  - `generate_kdf_salt()` method for OAuth users (no password)
  - State encoding/decoding for CSRF protection
- **OAuthRouter**: `app/routers/oauth.py` — FastAPI endpoints:
  - `GET /api/auth/oauth/{provider}` — Initiates OAuth flow, sets oauth_state cookie
  - `GET /api/auth/oauth/{provider}/callback` — Handles callback, creates session, redirects to frontend
  - `GET /api/auth/oauth/accounts` — Lists linked OAuth accounts
  - `DELETE /api/auth/oauth/{provider}` — Unlinks OAuth account
- **OAuth Migration**: `migrations/versions/20260503_0002_create_oauth_accounts.py` — Creates oauth_accounts table
- **Config additions**: `FRONTEND_URL` setting for OAuth redirect destination
- **authlib dependency**: Added to `requirements.txt` for OAuth support

##### Frontend (apps/web)

- **OAuthButton component**: `src/components/ui/oauth-button.tsx` — Button with FontAwesome brand icons (GitHub, Google, Discord), hover color effects
- **OAuthButtonGroup**: Renders all three OAuth provider buttons
- **OAuth callback page**: `src/app/(auth)/oauth/callback/page.tsx` — Handles post-OAuth redirect, verifies session via `authApi.session()`, redirects to dashboard
- **Login page updated**: `login/page.tsx` — Added OAuthButtonGroup with separator
- **Signup page updated**: `signup/page.tsx` — Added OAuthButtonGroup with separator
- **Environment variables**: `NEXT_PUBLIC_API_URL` and `NEXT_PUBLIC_COOKIE_NAME` added to `.env`

##### OAuth Flow

1. User clicks OAuth button → frontend redirects to backend `/api/auth/oauth/{provider}`
2. Backend sets `oauth_state` cookie and redirects to provider's authorization URL
3. User authorizes → provider redirects to `/api/auth/oauth/{provider}/callback?code=...&state=...`
4. Backend validates state, exchanges code for tokens, creates/links user, sets `session_token` cookie
5. Backend redirects to frontend `/oauth/callback`
6. Frontend calls `authApi.session()` to verify session, redirects to `/dashboard`

##### Security Features

- CSRF protection via state parameter (encoded in cookie, validated on callback)
- HTTP-only, SameSite=Lax cookies for session
- secure=True in production, secure=False for development HTTP
- OAuth users have no password (kdf_salt generated, email_verified=True by default)

### Changed

- **Auth response hardening**: Signup/signin no longer return session tokens in JSON; the web app uses HTTP-only cookies only.

#### Phase 3 Rescue

- **Persistent CI sessions**: Added `ci_sessions` model/table and hardened CI secret endpoints so `ci_s_` tokens must be persisted, unexpired, scoped for `read:secrets`, and allowed for the requested environment.
- **Expiration metadata in Web UI**: Secrets page now fetches `/api/v1/projects/{project_id}/secrets/expiring?include_expired=true` and displays real expiration badges per secret row.
- **Vercel integrations UI**: Replaced integrations placeholder with project-scoped Vercel integration list/create/validate/delete UI.
- **GitHub Action publishing readiness**: Fixed action metadata outputs, aligned default API URL with `/api/v1`, documented zero-knowledge limitation, and generated `dist/index.js`.
- **Alembic migration setup**: Added Alembic async configuration, first revision for `ci_sessions`, and Makefile commands for upgrade/current/history/downgrade/revision workflows.

### Changed

- **Auth response hardening**: Signup/signin no longer return session tokens in JSON; the web app uses HTTP-only cookies only.
- **CLI login compatibility**: CLI API client extracts `session_token` from response cookies and stores it encrypted locally.
- **Integration service reliability**: Vercel integration sync now records real UTC timestamps and redacts configured secret values from stored/returned errors.
- **Database operations**: `make db-migrate` is now an alias for `make db-upgrade`; the legacy shell script delegates to Alembic.

### Fixed

- **Settings test collection**: API settings now ignore unrelated environment variables so local OAuth placeholders do not break pytest collection.

#### M3.5 Secret Alerts & Rotation

##### API (apps/api)

- **SecretExpiration Model**: `SecretExpiration` model with fields for expires_at, rotation_policy, notify_days_before, last_notified_at
- **RotationService**: Service layer for rotation operations with audit logging
- **RotationRouter**: FastAPI endpoints for rotation operations (`POST /rotate`, `POST /expiration`, `GET /rotation`, `GET /rotation/history`, `GET /secrets/expiring`)
- **WebhookService**: HTTP notification service with exponential backoff retry logic
- **ExpirationChecker**: Background job that checks for expiring secrets and triggers notifications
- **WebhookChannel**: `NotificationChannel` implementation for HTTP webhooks

##### CLI (apps/cli)

- **rotate command**: `criptenv rotate KEY [--value new_value] [--env env] [--force]` — Rotates secret with auto-generated or manual value
- **secrets expire command**: `criptenv secrets expire KEY --days 90 [--policy notify|auto|manual]` — Sets expiration on a secret
- **secrets alert command**: `criptenv secrets alert KEY --days 30` — Configures alert timing
- **rotation list command**: `criptenv rotation list [--days 30] [--env env]` — Lists secrets pending rotation
- **API Client methods**: `rotate_secret()`, `set_expiration()`, `get_rotation_status()`, `list_expiring()` added to `CriptEnvClient`

##### Web UI (apps/web)

- **ExpirationBadge component**: Visual badge showing secret expiration status (green/yellow/red/expired)
- **Secret row integration**: Expiration badge integrated into `SecretRow` component

#### M3.6 APScheduler Lifespan

- **SchedulerManager**: Abstracted scheduler lifecycle management with singleton pattern
- **Lifespan integration**: APScheduler starts/stops with FastAPI application
- **Config options**: `SCHEDULER_ENABLED` and `SCHEDULER_INTERVAL_HOURS` settings

### Tests

- **33 CLI rotation tests**: Tests for rotate, expire, alert, rotation list commands
- **6 integration tests**: E2E tests for complete rotation lifecycle
- **Webhook service tests**: Tests for retry logic, payload building, channel abstraction

## [0.2.0] - 2026-04-30

### Added

#### CLI (apps/cli)

- **CLI Package**: Click-based CLI with 14 commands (`criptenv init/login/logout/set/get/list/delete/push/pull/env/projects/doctor/import/export`)
- **Encryption Module**: AES-256-GCM with PBKDF2HMAC key derivation (100k iterations) and HKDF per-environment keys
- **Local Vault**: SQLite database at `~/.criptenv/vault.db` with tables for config, sessions, environments, secrets
- **API Client**: Async httpx client for all backend endpoints (auth, projects, environments, vault)
- **Session Manager**: Encrypted session token storage with master key derivation
- **Context Helpers**: `cli_context()` and `local_vault()` context managers bridging async vault/API with sync Click commands
- **Import/Export**: `.env` file import with quote handling, export in `.env` and JSON formats
- **Doctor Command**: Diagnostic checks for config dir, vault DB, master password, session, API connectivity

#### API Changes

- **AuthResponse**: Added `token` field to response body for CLI compatibility (zero breaking change for web frontend)

#### Tests

- **93 CLI tests**: crypto (30), vault (22), commands (23), secrets flow (8), import/export + doctor (10)
- **Test isolation**: Temporary directory fixtures with proper cleanup between tests

### Documentation

- **PHASE-1 Plan**: `docs/phase-1/M1-IMPLEMENTATION-PLAN.md` — Main implementation plan
- **PHASE-1 Milestones**: `docs/phase-1/M1-1` through `M1-6` — Detailed milestone specs
- **PHASE-1.5 Plan**: `plans/phase1.5-cli-integration.md` — Integration plan for connecting stubs to real logic

### Technical Details

| Component      | Technology                                        |
| -------------- | ------------------------------------------------- |
| CLI Framework  | Click 8.1+                                        |
| Encryption     | AES-256-GCM (cryptography 42+)                    |
| Key Derivation | PBKDF2HMAC-SHA256 (100k iterations) + HKDF-SHA256 |
| Local Storage  | SQLite via aiosqlite                              |
| HTTP Client    | httpx (async)                                     |
| .env Parsing   | Manual parser with UTF-8/Latin-1 fallback         |

## [0.1.0] - 2026-04-30

### Added

#### Backend API (apps/api)

- **Authentication**: Session-based auth with `/api/auth/*` endpoints (signup, signin, signout, session, sessions)
- **Projects CRUD**: Full project management at `/api/v1/projects`
- **Environments CRUD**: Environment management per project at `/api/v1/projects/{id}/environments`
- **Vault**: Secret push/pull/version at `/api/v1/projects/{p_id}/environments/{e_id}/vault`
- **Members**: Team member management at `/api/v1/projects/{id}/members`
- **Invites**: Invite flow (create, list, accept, revoke) at `/api/v1/projects/{id}/invites`
- **Tokens**: CI/CD tokens at `/api/v1/projects/{id}/tokens`
- **Audit**: Paginated audit logs at `/api/v1/projects/{id}/audit`
- **Health endpoints**: `/health`, `/health/ready` for status checks

#### Backend Architecture

- **Strategy Pattern**: Complex flows handled via strategies (access, invite_transitions, vault_push, audit_filters)
- **Service Layer**: Business logic in services (auth_service, project_service, vault_service, audit_service)
- **Async SQLAlchemy**: PostgreSQL with asyncpg driver, connection pooling
- **JWT-like Sessions**: Token-based auth with configurable expiration

#### Frontend Web (apps/web)

- **Auth Pages**: Login, Signup, Forgot Password
- **Dashboard**: Overview page with project summary
- **Project Management**: List and detail views
- **Secrets Browser**: View secrets (masked), CRUD operations
- **Audit Timeline**: Visual audit log with chronological events
- **Team Settings**: Member list, role management, invite flow
- **Account Settings**: User profile and security
- **Integrations Page**: Third-party integration management
- **Landing Page**: Marketing page with hero, features, pricing, CTA sections

#### Frontend Components

- **UI Primitives**: badge, button, card, input, separator, skeleton, status-badge, theme-switch
- **Layout Components**: app-shell, footer, marketing-header, marketing-sidebar, sidebar-nav, top-nav
- **Shared Components**: create-project-dialog, empty-state

#### State Management

- **Zustand Stores**: useUIStore, useProjectStore for local state
- **React Query**: Server state management
- **Theme System**: Dark mode default with CSS variables, localStorage persistence

### Documentation

- **CLAUDE.md**: Root project guidance
- **API README**: Backend documentation with endpoint table
- **Frontend Docs**: UI-ARCHITECTURE, FRONTEND-MAP, UI-SPEC-COMPONENTS, LAYOUT-STRUCTURE
- **Phase Plan**: `docs/development/phases/PHASE2-WEB-UI.md`

### Technical Stack

| Component  | Technology                                        |
| ---------- | ------------------------------------------------- |
| Backend    | FastAPI + SQLAlchemy async + asyncpg              |
| Frontend   | Next.js 16 + React 19 + TailwindCSS v4 + Radix UI |
| Database   | PostgreSQL                                        |
| Auth       | JWT-like session tokens                           |
| Validation | Zod + react-hook-form                             |

[unreleased]: https://github.com/77mdias/criptenv/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/77mdias/criptenv/releases/tag/v0.1.0

## [unreleased]

### Changed

- **api(avatar):** added Cloudflare R2 avatar storage support with signed S3-compatible uploads/deletes and R2 environment configuration.
- **deploy(vps):** added a guarded PostgreSQL reset script for blank VPS databases, validating `.env` database credentials, bootstrapping the current schema, stamping Alembic, and bounding API health probes.
- **web(contribute):** improved mobile responsiveness on `/contribute` by reducing base paddings/text scale and enforcing safer width behavior in marketing grid cards to prevent horizontal overflow.
- **web(contribute):** Pix countdown UI now shows a 2-minute maximum payment window with a visual progress bar that decreases in real-time until expiration.
