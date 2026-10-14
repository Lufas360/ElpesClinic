# Requisitos Técnicos de RGPD e Cibersegurança (RGPD-02)

**Autor:** António Oliveira (DPO / Cybersecurity)  
**Data:** Outubro de 2026 

---

## 1. Encriptação em Repouso e em Trânsito (RNF-09)

### 1.1 Em Trânsito (In Transit)
* **TLS 1.3 Obrigatório:** Todo o tráfego HTTP é redirecionado para HTTPS na porta 443 via Nginx/Reverse Proxy.
* **Cifras e HSTS:** Suporte exclusivo a cifras seguras (GCM/Poly1305) com cabeçalho `Strict-Transport-Security: max-age=63072000; includeSubDomains; preload`.
* **APIs de Terceiros:** Comunicações com Meta (Webhooks de anúncios e WhatsApp Cloud API) devem exigir validação de assinatura HMAC no cabeçalho e transporte HTTPS autenticado.

### 1.2 Em Repouso (Field-Level Encryption na Base de Dados)
Para cumprir o princípio da proteção de categorias especiais de dados (Art. 9.º do RGPD), os campos sensíveis não são gravados em texto claro. Devem ser cifrados a nível de aplicação antes do `INSERT`/`UPDATE` com **AES-256-GCM**:
* **Cartão de Cidadão / NIF / Documento de Identificação:** Cifrado obrigatoriamente.
* **Contactos Pessoais:** `telefone` e `email`.
* **Dados Clínicos:** `notas_acompanhamento`, `observacoes_clinicas`, `alergias`, `antecedentes`.
* **Caminhos de Anexos/Imagens:** Referências e caminhos de ficheiros de fotos clínicas e exames.

> **Gestão de Chaves:** A chave simétrica mestra (`DB_ENCRYPTION_KEY`, 32 bytes) deve ser injetada por variável de ambiente. É estritamente proibido guardá-la no repositório Git.

---

## 2. Matriz de Acessos e Visibilidade de Dados (RF-21 / RBAC)

A plataforma opera com modelo de controlo de acessos baseado em papéis (*Role-Based Access Control*):

| Dado / Recurso | Perfil: Staff / Receção | Perfil: Admin / Direção Clínica (Dra. Elsie) |
| :--- | :--- | :--- |
| **Identificação Geral** (Nome, Contacto, Canal de Origem) | Leitura / Edição | Leitura / Edição |
| **Estado do Pipeline / Kanban** | Leitura / Edição | Leitura / Edição |
| **Agenda e Horários de Consulta** | Leitura / Edição | Leitura / Edição |
| **NIF / Morada de Faturação** | Leitura (Emissão de recibo) | Leitura / Edição |
| **Notas Clínicas e Antecedentes Médicos** | **Sem Acesso** (Oculto) | Leitura / Edição |
| **Fotografias de Acompanhamento Clínico** | **Sem Acesso** (Oculto) | Leitura / Edição |
| **Fotografias Autorizadas para Redes Sociais** | Leitura (Apenas as marcadas) | Leitura / Edição |
| **Exportação Massiva de Dados (CSV/Excel)** | **Bloqueado** | Autorizado (Gera Log de Auditoria) |

---

## 3. Retenção, Eliminação e Direitos dos Titulares

### 3.1 Contactos Comerciais / Leads da Landing Page
* **Retenção Ativa:** Contactos em acompanhamento são mantidos até à realização da consulta ou encerramento do processo.
* **Leads Desistentes:** Se um contacto passar para o estado *"Desistiu / não pretende avançar"*, deve ser mantido por um período de retenção de **12 meses**.
* **Eliminação / Anonimização:** Decorridos 12 meses sem nova interação, um processo de fundo substitui automaticamente nome, telefone e email por hashes irreversíveis (`Anonimizado_ID`).

### 3.2 Processo Clínico (Art. 9.º RGPD e Sigilo Médico)
* Registos de consultas efetuadas e dados de saúde integram o processo clínico formal, estando sujeitos aos prazos legais de arquivo médico aplicáveis em Portugal (não podem ser eliminados por mero pedido de opt-out comercial do titular).

### 3.3 Fotografias Clínicas e Divulgação (RGPD 02)
* **Revogação de Consentimento:** Se o doente revogar a autorização de publicação nas redes sociais, o sistema deve desativar a flag de publicação (`foto_publicacao_redes.autorizado = false`) e criar um alerta de remoção de conteúdos. A foto clínica original mantém-se sob arquivo médico.
* **Proibição de IA e Anúncios:** Imagens de pacientes e notas de saúde não podem, em circunstância alguma, ser enviadas para APIs externas de treino de modelos de inteligência artificial ou campanhas pagas.

---

## 4. Regras de Logs e Exportações

### 4.1 Sanitização de Logs de Aplicação (Log Redaction)
* Proibido fazer log de objetos completos de utilizadores ou pedidos HTTP brutos.
* Campos a mascarar obrigatoriamente antes de escrita em consola/ficheiro:
  * `telefone`: Máscara aplicada (ex.: `91****123`).
  * `email`: Máscara aplicada (ex.: `a****@dominio.com`).
  * `cartao_cidadao` / `nif`: Ocultado por completo (`[REDACTED]`).
  * `notas_clinicas`: Ocultado por completo.

### 4.2 Trilho de Auditoria (*Audit Trail*)
* Qualquer acesso a dados clínicos ou exportação de dados deve gerar um registo imutável com a seguinte estrutura:
  `{ timestamp: ISO8601, user_id: string, action: "VIEW_CLINICAL" | "EXPORT_DB", entity_id: string, ip: string }`.

---

## 5. Registo de Consentimento da Landing Page (RF-26)

Para comprovar a licitude da captação de dados segundo o Art. 6.º do RGPD, a tabela de contactos/leads deve persistir um objeto estruturado de consentimento com os seguintes atributos obrigatórios:

```json
{
  "consentimento": {
    "aceitou_termos": true,
    "timestamp": "2026-10-08T11:00:00Z",
    "ip_origem": "194.65.12.34",
    "user_agent": "Mozilla/5.0 ...",
    "versao_politica": "1.0",
    "marketing_opt_in": true
  }
}