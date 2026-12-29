# Proposta: leitura de segredos durante a queda da VPS

**Status:** proposta de 2026-12-29. Nada foi construído nem contratado. Depende de decisão do Jean.

## O que falta depois do cache e do backup

| Situação durante a queda | Hoje, com cache e backup |
|---|---|
| Reiniciar ou refazer deploy num host que já rodou o app | Sobe pelo cache, por até 72 h |
| Subir o app num **host novo**, sem cache | Não sobe. Saída: exportação de emergência ou restaurar o servidor |
| Pipeline que lê segredos | Falha |
| Dashboard, gravação, rotação | Indisponíveis até restaurar |

A réplica resolve só a segunda e a terceira linhas.

## Uma restrição do código atual

Uma cópia somente leitura do Postgres não basta: **ler também grava.** Validar a chave atualiza `last_used_at`, validar a sessão atualiza `last_accessed_at`, e `vault/resolved` insere uma linha de auditoria. Contra um banco somente leitura, toda leitura daria erro. Qualquer réplica com a API atual exige antes um modo somente leitura na API.

## Opções

### A. Nada além do que já existe

Custo zero. O tempo de recuperação é o de restaurar o backup numa VPS nova; o ensaio local, com imagem pronta e base mínima, levou menos de um minuto, mas contratar a máquina, copiar arquivos e virar o túnel é trabalho manual.

### B. Segunda VPS com réplica do Postgres

A API completa roda em outro provedor, com replicação por streaming e o modo somente leitura.

- **Consistência:** atraso normal de segundos. Uma revogação chega junto.
- **Custo:** cerca de € 6 por mês. A referência é a Hetzner CX23, € 5,49 mais € 0,50 do IPv4, sem imposto. Há relatos de que esses planos ficaram indisponíveis em parte de 2026: confirmar antes de contar com o preço.
- **Trabalho:** modo somente leitura na API, replicação cifrada entre provedores, mais uma máquina para atualizar e vigiar, com cópia completa do banco.
- **Failover:** precisa de endereço próprio. Ligar as duas máquinas ao mesmo Cloudflare Tunnel não serve: a Cloudflare manda cada pedido para a réplica **mais próxima**, não para a principal, então a cópia receberia tráfego, inclusive gravações, com tudo no ar.

### C. Espelho de texto cifrado na borda (Cloudflare Worker + KV)

A cada mudança, o servidor publica no KV, para cada chave de API, o pacote cifrado que ela pode ler. Um Worker responde à leitura conferindo o hash da chave.

- **O que fica lá:** o mesmo texto cifrado e os mesmos metadados que o servidor já guarda, só dos ambientes com chave de API. Continua zero-knowledge.
- **Consistência:** eventual; a documentação fala em 60 segundos ou mais. Uma revogação demora isso para valer no espelho, e só vale se o servidor conseguiu publicá-la antes de cair.
- **Custo:** cabe no plano gratuito para o uso atual (100 mil leituras e mil gravações por dia, 1 GB).
- **Trabalho:** job de publicação, Worker, apagar na revogação, testes de acesso.
- **Limites:** só chave de API; sem login, sem token de CI. A mesma Cloudflare já atende o túnel e o site: se ela cair, caem os dois.

## Comparação

| | A. Nada mais | B. Segunda VPS | C. Espelho cifrado |
|---|---|---|---|
| Custo mensal | 0 | ~€ 6 + impostos | 0 no uso atual |
| Provedor diferente da VPS | – | Sim | Sim (já usado no túnel) |
| Host novo durante a queda | Não | Sim | Sim |
| Atraso dos dados | – | Segundos | ~1 minuto |
| Operação contínua | Nenhuma | Alta | Baixa |
| Nova superfície de ataque | Nenhuma | Banco inteiro noutra máquina | Texto cifrado e hashes no KV |

**Continua indisponível em B e C:** gravar, rotacionar, sincronizar com a hospedagem, dashboard, convites, cobrança, webhooks e alertas.

## Como a CLI usaria

Uma variável nova, `CRIPTENV_FALLBACK_URL`, na ordem:

1. servidor principal, com o prazo atual de 10 s;
2. espelho ou réplica, só se o principal não respondeu ou deu `5xx`;
3. cache local.

- Uma recusa (`401`, `403`, `404`) do principal encerra a busca. A réplica nunca é usada para contornar uma recusa.
- O aviso no stderr diz a origem e a data dos dados.
- O endereço vem da configuração, não do servidor: descobrir por DNS ou pela API daria a quem controlasse o principal o poder de desviar a leitura.

## Recomendação

**Ficar em A agora.** O cache cobre os hosts que já existem, e o backup testado limita o estrago. Partir para **C** se aparecer um destes sinais:

- uma queda real em que foi preciso subir um host novo e a exportação de emergência não bastou;
- clientes pagantes dependendo da instância para deploy;
- pipelines que não podem esperar uma restauração.

B só se justifica com alta disponibilidade também para gravação, o que é outro projeto.

## Decisões que dependem de você

- [ ] Ficar em A, ou começar C.
- [ ] Se C: aceitar que uma revogação feita durante a queda não chega ao espelho.

## Fontes

- [Cloudflare Tunnel: disponibilidade e réplicas](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/configure-tunnels/tunnel-availability/)
- [Workers KV: preços](https://developers.cloudflare.com/kv/platform/pricing) e [consistência](https://developers.cloudflare.com/kv/concepts/how-kv-works/)
- [Hetzner: ajuste de preços](https://docs.hetzner.com/general/infrastructure-and-availability/price-adjustment/) e [disponibilidade dos planos](https://www.bitdoze.com/hetzner-cloud-cost-optimized-plans/)

Preços consultados em 2026-12-29 pela busca, não na tela de contratação.
