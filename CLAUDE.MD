# Projeto Conecta - Padrões Profissionais de Interface (UI)

## Regras de Design (Anti-Estética de IA)

> **SUBSTITUÍDAS em 06/nov/2026 (DEC-093)** pelas regras do rebranding aprovado: tokens de `tokens.css` + design system `conecta-ds.css` (prefixo `c-`), raios 0/4/8 px, régua de espaçamento 4·8·16·24, tabelas densas. As regras abaixo ficam como histórico; ver a seção "Exceção estendida: rebranding e redesign do Conecta (Fase 15, nov/2026)" no fim deste arquivo.

- **Visual SaaS Moderno**: Evite gradientes genéricos, sombras pesadas e o visual padrão "Bootstrap".
- **Sistema de Grade de 8px**: Use uma convenção de espaçamento onde todas as dimensões (margens, preenchimentos, lacunas) são múltiplos de 8 pixels (8px, 16px, 24px, etc.) para garantir consistência visual.
- **Espaço em Branco (White Space)**: Aumente o "respiro" entre os elementos (microspace e macrospace) para melhorar o foco na ação do usuário e reduzir a distração.
- **Hierarquia Tipográfica**: Use pesos e tamanhos de fonte distintos para separar claramente títulos, subtítulos e corpo de texto, facilitando a leitura.
- **Componentes**: Utilize bordas sutis (1px), sombras suaves e cantos arredondados consistentes (entre 6px e 8px).
- **Cores**: Mantenha uma paleta sóbria e limitada, focada na legibilidade dos dados.

## Restrições Técnicas e Segurança

- **Modo padrão (ajustes de UI)**: para pedidos de ajuste visual/estético, é proibido alterar rotas de backend, lógica de banco de dados ou funcionalidades existentes. As alterações devem se limitar estritamente a classes CSS/Tailwind ou estruturas visuais de componentes.
- **Trabalho full-stack autorizado explicitamente**: quando o usuário solicitar explicitamente uma nova funcionalidade/integração full-stack (ex.: integração Microsoft 365), é permitido criar/alterar rotas de backend, serviços, migrations de banco e RBAC, desde que:
  - a implementação siga os padrões arquiteturais já existentes no Conecta (camadas `routers/services/repositories/schemas` em `apps/backend/rh_api/`, SQL puro via `pyodbc`, migrations idempotentes em `infra/sql/migrations/`);
  - funcionalidades e rotas já existentes não sejam reescritas, removidas ou comportamento alterado sem necessidade;
  - toda mudança seja auditável e verificada de ponta a ponta (backend, frontend, permissões, menu) antes de ser considerada concluída.
- **Identidade visual**: novos componentes de UI devem seguir as Regras de Design acima; não alterar o design de telas já existentes.
- **Eficiência de Tokens**: Retorne apenas as alterações necessárias (estilo diff) ou substitua blocos específicos de código. Não gere arquivos inteiros desnecessariamente.

### Exceção autorizada: roadmap de expansão (respostas.txt)

As regras acima continuam valendo como padrão para qualquer manutenção, correção de bug ou tarefa não relacionada ao roadmap. Para as ideias explicitamente aprovadas pelo RH em `respostas.txt` (categorias "Pode aplicar" e "Pode aplicar mas com alteração", registradas no relatório `Correções Conecta`), o RH autorizou pontualmente ir além de UI quando a ideia exigir:

- Novas rotas de backend, lógica de negócio e alterações de schema/banco, desde que aditivas (novas tabelas/colunas) e sem quebrar rotas, dados ou fluxos já existentes.
- Nova infraestrutura leve quando a própria ideia pedir (ex.: Redis para cache/fila, Playwright para testes), desde que documentada e opcional/degradável (o sistema deve continuar funcionando sem essas peças, caso não estejam disponíveis no ambiente).
- Identidade visual e padrões de design continuam obrigatórios (grade de 8px, sem gradiente genérico, cores sóbrias) mesmo para as telas novas.

Fora do escopo do roadmap aprovado em respostas.txt, a restrição original de "zero alteração lógica / só UI" continua em vigor.

### Exceção estendida: próxima evolução (respostas.txt, rodada de 25/ago/2026)

A mesma exceção acima é estendida às novas frentes descritas na rodada seguinte de `respostas.txt` (Central de Treinamentos, entidade "Operação" cascateando por Provas/Processos/Treinamentos, expansão de Configurações, redesign do Drive-Conecta, sistema de notificações e relacionamento entre usuários), sob as mesmas condições: aditivo, sem quebrar rotas/dados/fluxos existentes, seguindo os padrões arquiteturais já em uso.

Ressalva de segurança explícita: o pedido de tornar credenciais do arquivo `.env` (segredos, chaves de API, senhas) editáveis pela UI **não é implementado como pedido literalmente** — segredos de infraestrutura não devem transitar em texto plano por tela alguma. Configurações de negócio (catálogos, regras, cadastros) continuam liberadas para virar UI de administração.

Os dois aplicativos móveis (Conecta mobile e Central de Treinamento mobile) tiveram a produção pausada pelo próprio RH nesta rodada — não devem ser iniciados até nova instrução.

### Nova convenção de arquivos de roadmap (a partir de 27/ago/2026)

O arquivo `respostas.txt` foi descontinuado e seu conteúdo migrado para `Correções.txt`. A partir desta data, o roadmap é mantido em dois arquivos na raiz do projeto:

- **`Prompt.txt`**: ideias e implementações novas (o conteúdo é substituído a cada nova rodada; o que já foi tratado sai daqui).
- **`Correções.txt`**: ajustes, correções de bugs e o backlog de ideias aprovadas ("Pode aplicar" / "Pode aplicar mas com alteração") registradas no relatório `Correções Conecta`.

As menções a `respostas.txt` nas seções acima são histórico das rodadas em que foram aprovadas; o conteúdo equivalente hoje vive em `Correções.txt`, sob as mesmas condições (aditivo, sem quebrar rotas/dados/fluxos existentes).

### Exceção estendida: redesign da tela inicial e novas funcionalidades (Prompt.txt, rodada de 27/ago/2026) — CONCLUÍDA

> Rodada já implementada (ver commit `ff3c3ba`, "Aplica novo design da tela inicial, avatares ilustrados, disponibilidade de horarios..."). A pasta `docs/Desing/` continha os assets brutos de referência (imagens/paleta) usados nesta rodada e não existe mais no repositório — já foi consumida; não é uma referência quebrada a corrigir, é material de entrada já processado. Achado DOC-003 do [programa de evolução do Conecta](connecta-evolution/README.md) verificado e fechado.

A mesma exceção segue valendo para o pedido descrito em `Prompt.txt` desta rodada: aplicar o novo design da tela inicial (assets de referência que estiveram em `docs/Desing/`, já consumidos), com as seguintes frentes full-stack autorizadas:

- Nova etapa de "disponibilidade de horários" na criação de processo seletivo, gerando slots (com ou sem horário definido) integrados ao agendamento de Entrevistas/Calendário já existente.
- Sistema de avatares ilustrados como foto de perfil (aditivo — usuário sem avatar escolhido continua com o avatar de iniciais atual).
- Aba "Ambiente" em Configurações (modo escuro, ativar tour guiado, escolher avatar, configurar notificações).

Mesmas condições de sempre: aditivo, sem quebrar rotas/dados/fluxos existentes, seguindo os padrões arquiteturais já em uso e a identidade visual (grade de 8px, sem gradiente genérico, cores sóbrias).


### Exceção estendida: vertente Monitoria (promt.txt, rodada de 20/set/2026)

O RH autorizou explicitamente a nova vertente **Monitoria** (Central de Monitoria) no mesmo nível de App, Centro de Treinamentos e Conecta Provas, incluindo alterações full-stack (novas tabelas/migrations V037–V038, rotas `/monitoria/*`, RBAC, perfis Qualidade e Control Desk, escopo por operação, tela inicial por sessões, tema/logo por operação). Condições mantidas: aditivo, sem quebrar rotas/dados/fluxos existentes, padrões de `routers/services/repositories/schemas`, SQL puro via `pyodbc`, identidade visual do Conecta (grade de 8px, sem gradiente, cores sóbrias). Regras de domínio inegociáveis: monitoria realizada é IMUTÁVEL (trigger de banco + sem rotas de update/delete + testes), "Baixada" foi renomeada para "Anulada", todo indicador usa o motor único `services/monitoria_indicadores.py`, e a Zona de Risco da Monitoria só altera configuração. Rodada de 27/set/2026: a exclusão de monitoria pedida pelo RH é **lógica** (tabela `monitoria_exclusoes`, só Administrador, motivo + confirmação pelo ID, registrada em `monitoria_logs` e restaurável) — a monitoria em si continua imutável; toda consulta nova sobre `dbo.monitorias` deve aplicar `SQL_MONITORIA_NAO_EXCLUIDA` (`repositories/monitoria_schema.py`). Uma operação pode ter vários formulários (cópias via "Duplicar"), só um ativo. Estado e decisões da rodada: `MONITORIA_PROGRESSO.md`. Os apps móveis continuam fora do escopo desta rodada.

### Exceção estendida: Conecta Tecnologia — Chamados / Suporte TI (rodada de 03/out/2026)

O RH autorizou explicitamente o módulo de **Chamados (Suporte TI)** dentro do Conecta Tecnologia, incluindo alterações full-stack: nova migration V059 (tabelas `chamado*`, sequence, índices, seed de categorias/configuração e das permissões `chamados.*`), rotas `/chamados/*`, RBAC (grupo "Chamados", dono `tecnologia`; `chamados.abrir` e `chamados.atender` abrem o módulo), item "Suporte TI" na navbar de Tecnologia, jobs agendados e notificações (categoria `chamados`). Condições mantidas: aditivo, sem quebrar rotas/dados/fluxos existentes, padrões de `routers/services/repositories/schemas`, SQL puro via `pyodbc`, identidade visual do Conecta (grade de 8px, sem gradiente, cores sóbrias, tokens existentes). Regras de domínio: nenhum perfil é fixo no código (as chaves `chamados.*` são editadas em Perfis e Permissões; o seed é só o valor inicial); toda checagem de permissão e de escopo de operação é feita no backend (sem vínculo de operação não se abre nem se vê chamado de operação, exceto Administrador e Gestor); quem abriu o chamado sempre o enxerga; status e urgência são códigos ASCII no banco; datas do módulo em UTC (`SYSUTCDATETIME`); anexos fora do banco, atrás de `StorageProvider` (hoje disco local, subpasta `chamados` dos uploads), com exclusão lógica por 30 dias. Estado, decisões e roteiro de teste: `docs/chamados/ENTREGA.md`. Os apps móveis continuam fora do escopo.

### Exceção estendida: Relatórios e Históricos (rodada de 23/out/2026)

O RH autorizou explicitamente a página **Relatórios e Históricos**, que centraliza relatórios e históricos do Conecta (Turnos e Plantões, Monitoria, RH e Sistema), incluindo alterações full-stack: nova sessão `sessao.relatorios.acessar` e uma permissão por relatório (`relhub.<area>.<relatorio>`, grupo "Relatórios e Históricos"), semeada em `perfil_permissoes` espelhando o que cada perfil já tem hoje (Operador, Candidato e Colaborador ficam de fora; só entra o que o perfil já podia ver), rota `/relatorios-hub/exportar` (XLSX, CSV e PDF sem biblioteca nova, auditado), item na navbar e card na Início por sessões. Condições mantidas: aditivo, o backend continua exigindo a permissão de base de cada rota de origem (a chave `relhub.*` só liga o relatório na página), padrões de `routers/services/repositories`, identidade visual do Conecta (grade de 8px, sem gradiente, cores sóbrias). Migram para a página (saem dos menus; rotas antigas só redirecionam): aba Relatórios do WFM (a aba **Painel** fica no WFM), Auditoria/Histórico do WFM, Relatórios da Monitoria e Relatórios Gerais do RH. Ficam onde estão e também aparecem na página: Histórico, Dashboard e Planos de ação da Monitoria, Painel do WFM, Dashboard de Funil, Histórico de exames e Logs. O "Compartilhar por e-mail" saiu da Monitoria (as rotas de compartilhar continuam no backend, sem tela). Os relatórios de RH respeitam as áreas inativas (`RH_AREAS_INATIVAS`). Os apps móveis continuam fora do escopo.

### Exceção estendida: ajustes de Escalas e Monitoria (rodada de 29/out/2026)

O RH autorizou explicitamente ajustes full-stack em **Escalas (WFM)** e **Monitoria**: (1) o motivo real de qualquer erro chega à tela ("Falha ao salvar a escala: ..."), pois o tratador de `HTTPException` agora lê `detail` em dict (`mensagem`) e devolve `detalhes`; (2) painel "Aprovações pendentes" e bolinha na lista de escalas (`GET /wfm/escalas/aprovacoes-pendentes`, permissão `wfm.escala.aprovar`) e filtro do Supervisor "Todas as equipes" (somente leitura, `todas_equipes` em `GET /wfm/escala`); (3) turno com código automático (abreviação do nome) e tipo "Escala Especial" (não conta no limite de escalas nem na repetição de dias); limite de escalas por operador configurável em Configurações da escala (`max_escalas_operador`, padrão 4); (4) feriado ligado à escala: "Não gera serviço" aplica Folga a todos, "Gera serviço" aplica o turno/horário a quem foi escolhido (e Folga aos demais) ao salvar, em meses não fechados, invalidando a aprovação; (5) Nome e CPF do cliente (opcionais, CPF validado) na monitoria. Migrations aditivas V065 (monitorias) e V066 (WFM), geradas do mesmo DDL do bootstrap e com rollback. Mesmas condições de sempre: aditivo, sem quebrar rotas/dados/fluxos existentes, identidade visual (grade de 8px, sem gradiente, cores sóbrias).

### Exceção estendida: rebranding e redesign do Conecta (Fase 15, nov/2026)

O Paulo autorizou explicitamente o redesign da **Onda 1** (Fases 07–14 do rebranding, decisões DEC-032 a DEC-090). Condições:

- O kit aprovado fica **só local** em `_redesign-kit/` (ignorado pelo Git) — nunca adicionar, commitar ou subir essa pasta.
- Permitido mudar o visual de: Turnos e Plantões, Monitoria, Relatórios e Históricos, Login, Início, Equipes, Mural, Administração e a moldura (topo/navegação).
- Nenhuma cor, espaço ou raio fora dos tokens (`tokens.css`); componentes pelo design system `conecta-ds.css` (prefixo `c-`).
- Letra Nunito Sans servida localmente (DEC-033), sem Google Fonts.
- Backend só aditivo e só onde o desenho pede (ex.: `contato_cliente` na monitoria, migration V067, DEC-095).
- Regras de negócio, permissões, escopo por operação, auditoria, autenticação e imutabilidade da monitoria **não mudam**. Históricos continuam completos.
- Trabalho na branch `redesign-2026`, uma área por vez, um PR por fatia para essa branch. Nada vai para a `main` sem o Paulo, que decide o deploy (DEC-097).
- 4 portões por fatia: testes existentes verdes · `revisar.mjs` com 0 falhas no localhost · capturas amostra × tela real · roteiro de teste do Paulo.

### Exceção estendida: Chat interno (aprovado pelo Paulo em 13/11/2026)

O Paulo autorizou explicitamente o **Chat interno** (amostra aprovada em 13/11/2026), em etapas. A Etapa 1 inclui alterações full-stack: migration V072 (tabelas `chat_canais`, `chat_mensagens` e `chat_leitura`, canal "Geral" para cada Unidade ativa, permissões `chat.usar` e `chat.administrar`), rotas `/chat/*` com tempo real por WebSocket em `/chat/ws` (hub em memória, 1 processo; dependência `wsproto` no `requirements.txt`). Etapas seguintes aprovadas: canais configuráveis (V073) e anexos (V074; dependência `pillow`, aprovada em 13/11/2026, para reduzir imagens a 1600 px e tirar metadados; antivírus Windows Defender degradável via `RH_CHAT_ANTIVIRUS`), função "chat" do core, presente em todos os módulos e ligada ou desligada por Unidade (começa DESLIGADA em todas; cada operação ou setor liga quando precisar, na tela Acessos; decisão do Paulo em 13/11/2026) e o ícone do Chat no topo de todas as telas. Condições:

- Aditivo, sem quebrar rotas/dados/fluxos existentes; padrões `routers/services/repositories/schemas`, SQL puro via `pyodbc`, migration gerada do mesmo DDL do bootstrap (com rollback).
- Toda checagem de permissão e de Unidade é feita no backend: só vê canal quem tem `chat.usar`, está vinculado à Unidade (Administrador e Gestor veem todas) e com a função "chat" ligada no módulo e na Unidade (desligado vence permissão pessoal: some o ícone, as rotas respondem 404 e o WebSocket recusa). `chat.usar` vai para todos os perfis internos, TI incluída; `chat.administrar` só para o Administrador. Quem envia também é conferido no servidor. O WebSocket só avisa; enviar é sempre pelo HTTP. Canal fora do escopo responde 404.
- Datas do módulo em UTC (`SYSUTCDATETIME`); a tela converte para a hora local. O token da sessão vai na primeira mensagem do WebSocket (nunca na URL).
- Visual pelo rebranding aprovado: só tokens e peças `c-` (`conecta-chat.css`, prefixo `c-chat-`), Nunito Sans, régua 4·8·16·24, claro e escuro, faixas 600 e 1180 px.
- Branch própria `feat/chat-interno`, empilhada sobre `feat/acessos-rebranding`: nunca entra nas branches do rebranding nem do Diário de bordo; sobe depois delas, quando o Paulo decidir. Anexos, curtir, mensagens diretas e janela flutuante ficam para as próximas etapas. Os apps móveis continuam fora do escopo.
