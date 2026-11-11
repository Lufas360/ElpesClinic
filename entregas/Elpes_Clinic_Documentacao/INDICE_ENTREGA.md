# Elpes Clinic — Documentação para entrega académica

Snapshot: 5 de novembro de 2026.

Esta pasta reúne a documentação e os ficheiros de apoio ao desenvolvimento do projeto, preservando a organização do repositório. Os documentos originais foram copiados sem alterações.

## Organização

- `README.md`: apresentação e instruções gerais do projeto.
- `specs/`: âmbito, requisitos, especificações funcionais e template de especificação.
- `docs/gestao-projeto/`: os seis documentos fornecidos para a entrega (EVM/burndown, relatório de estado, RAID, estimativa bottom-up, roster e SoW).
- `docs/internal/`: documentação interna, planeamento, progresso, backlog e atas em `atas/`. Inclui documentos HTML que podem ser abertos num navegador.
- `docs/design/` e `design.md`: contrato visual e convenções de interface.
- `docs/engineering/`: arquitetura, modelo de dados, RGPD técnico, workflow, regras de revisão, decisões e lições aprendidas.
- `docs/`: documentos de RGPD em PDF e restantes documentos de apoio.
- `internal/records/`: registo do backlog do Linear.
- `AGENTS.md`, `CLAUDE.md`, `.agents/`, `.github/` e `.claude/settings.json`: convenções, instruções, templates e configuração dos processos de desenvolvimento e revisão.
- `package.json`, `package-lock.json`, `backend/pyproject.toml` e `backend/uv.lock`: declarações e versões de dependências.
- Restantes ficheiros de configuração: TypeScript, lint, Vite, Docker, editor, atributos e exclusões, versão de Python e exemplo de variáveis de ambiente.
- `Elementos e Nome.xlsx`: ficheiro do grupo existente na raiz do repositório.

## Critério de inclusão

Inclui documentação interna, requirements, ficheiros Markdown, documentos Word, folhas de cálculo, PDFs, documentos HTML, modelos de dados e configurações de apoio ao desenvolvimento.

Exclui o código da aplicação, testes, scripts executáveis, assets, dependências instaladas, caches, builds, histórico Git, artefactos gerados e ficheiros com segredos (como `.env`). Os ficheiros de configuração `eslint.config.js` e `vite.config.ts` são incluídos como configuração de desenvolvimento. Alguns documentos ou configurações podem referenciar código e assets que não fazem parte desta entrega.

As pastas cujo nome começa por ponto podem estar ocultas no explorador de ficheiros.

## Inventário

- `.agents/skills/build-checkpoint/SKILL.md`
- `.agents/skills/gitbutler/SKILL.md`
- `.agents/skills/gitbutler/references/concepts.md`
- `.agents/skills/gitbutler/references/examples.md`
- `.agents/skills/gitbutler/references/reference.md`
- `.agents/skills/maintainer-review/SKILL.md`
- `.agents/skills/plan-checkpoints/SKILL.md`
- `.agents/skills/review-gates/SKILL.md`
- `.agents/skills/review-gates/references/code-review.md`
- `.agents/skills/review-gates/references/findings.schema.json`
- `.agents/skills/review-gates/references/ui-review.md`
- `.claude/settings.json`
- `.env.example`
- `.gitattributes`
- `.github/CODEOWNERS`
- `.github/pull_request_template.md`
- `.github/workflows/g1-behavior.yml`
- `.github/workflows/merge-audit.yml`
- `.github/workflows/pr-gates.yml`
- `.gitignore`
- `.vscode/tasks.json`
- `AGENTS.md`
- `CLAUDE.md`
- `Elementos e Nome.xlsx`
- `README.md`
- `backend/.python-version`
- `backend/pyproject.toml`
- `backend/uv.lock`
- `design.md`
- `docker-compose.yml`
- `docs/Elpes_RGPD_Dados_Processo_Clinico.docx.pdf`
- `docs/Elpes_RGPD_Fotografias_Antes_Depois.docx.pdf`
- `docs/design/components.md`
- `docs/design/overlays.md`
- `docs/engineering/adr/0001-backend-stack.md`
- `docs/engineering/backend-guide.md`
- `docs/engineering/data-model.md`
- `docs/engineering/data-model/onda-model.json`
- `docs/engineering/lessons/README.md`
- `docs/engineering/lessons/ui-beveled-focus.md`
- `docs/engineering/review-rules.md`
- `docs/engineering/rgpd-tecnico.md`
- `docs/engineering/workflow.md`
- `docs/gestao-projeto/EVM_Burndown_ElpesClinic-4.xlsx`
- `docs/gestao-projeto/Estimation_Bottom-up_Form_v1.1.xlsx`
- `docs/gestao-projeto/Project_Status_Report_Elpes_Clinic_CRM_v1.0.docx`
- `docs/gestao-projeto/RAID_Register_Elpes_Clinic_CRM_v1.0-3.xlsx`
- `docs/gestao-projeto/Roster_Elpes_Lab_PL5.docx`
- `docs/gestao-projeto/SoW_Elpes_Clinic_CRM_v2.docx`
- `docs/internal/Elpes_Clinic_Documento_Requisitos_Gestao_Projetos.docx`
- `docs/internal/atas/ata-01.md`
- `docs/internal/atas/ata-02.md`
- `docs/internal/atas/ata-03.md`
- `docs/internal/atas/ata-04.md`
- `docs/internal/atas/ata-05.md`
- `docs/internal/backlog.html`
- `docs/internal/client-meeting-01.html`
- `docs/internal/engineering-plan-pre-meeting.html`
- `docs/internal/engineering-plan.html`
- `docs/internal/hours-and-progress.md`
- `docs/internal/index.html`
- `docs/internal/linear-tasks.md`
- `docs/internal/meeting-brief.html`
- `docs/internal/team-meeting-agenda.html`
- `docs/internal/week-one.md`
- `eslint.config.js`
- `internal/records/linear-backlog.json`
- `package-lock.json`
- `package.json`
- `specs/features/TEE-17-whatsapp-webhooks.md`
- `specs/features/TEE-18-inbox-reads.md`
- `specs/features/TEE-19-reply-and-send.md`
- `specs/features/TEE-40-app-shell.md`
- `specs/features/TEE-43-backend-foundation.md`
- `specs/features/TEE-8-contact-identities.md`
- `specs/features/_template.md`
- `specs/overview.md`
- `specs/requirements.md`
- `tsconfig.app.json`
- `tsconfig.json`
- `tsconfig.node.json`
- `vite.config.ts`
