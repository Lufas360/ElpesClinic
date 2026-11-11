---
theme: default
title: Elpes Clinic CRM · Como gerimos o projeto
info: Apresentação intermédia · Gestão de Projetos 2026/27 · Elpes Lab, PL5
author: Elpes Lab
colorSchema: light
aspectRatio: 16/9
canvasWidth: 980
transition: slide-left
highlighter: shiki
fonts:
  sans: Space Grotesk
  serif: Chakra Petch
  weights: '400,500,600,700'
layout: cover
class: cover
---

<div class="cover-wrap">
  <img src="/elpes-logo-mark.png" class="mark" v-motion :initial="{ opacity: 0, scale: .7, rotate: -25 }" :enter="{ opacity: 1, scale: 1, rotate: 0, transition: { duration: 900 } }" />
  <div v-motion :initial="{ opacity: 0, x: 30 }" :enter="{ opacity: 1, x: 0, transition: { delay: 350, duration: 700 } }">
    <div class="eyebrow">Apresentação intermédia · 2026/27</div>
    <h1>Como gerimos<br/>o projeto Elpes Clinic CRM</h1>
    <p class="lead">Todos os artefactos desde o começo do projeto.</p>
    <div class="meta">
      <span class="chip bevel">Elpes Lab · PL5</span>
      <span class="chip bevel">Cliente: Elpes Clinic</span>
      <span class="chip bevel">PM² · Kanban · EVM</span>
    </div>
  </div>
</div>

<style>
.cover { display: flex; align-items: center; }
.cover-wrap { display: grid; grid-template-columns: 200px 1fr; gap: 44px; align-items: center; text-align: left; }
.cover .mark { width: 200px; }
.cover h1 { font-size: 40px !important; line-height: 1.08 !important; margin-top: 4px !important; }
.cover .lead { margin-top: 14px; color: var(--muted); font-size: 16px; max-width: 520px; }
.cover .meta { margin-top: 22px; display: flex; gap: 8px; }
</style>

<!--
LUÍS. Apresentar a equipa e o cliente numa frase. Avisar que hoje falamos de gestão e não do produto.
-->

---
layout: default
zoom: 1.3
---

<Speaker name="Luís" role="PM" />

<div class="eyebrow">O ponto de partida</div>

# Conhecer a equipa

<div class="grid3" style="margin-top: 22px">
  <div class="frame stat">
    <div class="label">Canais sem visão única</div>
    <div class="value"><CountUp :to="4" /></div>
    <div class="sub">Instagram · Facebook · WhatsApp · site</div>
  </div>
  <div class="frame stat">
    <div class="label">Pessoas na equipa</div>
    <div class="value"><CountUp :to="10" /></div>
    <div class="sub">papéis PM² atribuídos no roster</div>
  </div>
  <div class="frame stat">
    <div class="label">Horas de orçamento</div>
    <div class="value"><CountUp :to="900" :duration="1800" /></div>
    <div class="sub">90 h × 10 membros</div>
  </div>
</div>

<div v-click class="thesis frame">
  <span class="q">“</span>
  <p>Usamos IA para programar, e isso torna o código <b>barato</b>.<br/>O que passa a ser escasso é o <strong>controlo</strong>: saber o que está feito, o que está certo e quanto falta.</p>
</div>

<style>
.thesis { margin-top: 26px; padding: 22px 28px 22px 64px; background: linear-gradient(90deg, var(--wash), #fff); }
.thesis .q { position: absolute; left: 20px; top: 2px; font: 700 60px var(--heading); color: var(--accent); opacity: .5; }
.thesis p { font-family: var(--heading); font-size: 20px; line-height: 1.35; }
.thesis b { color: var(--ink); }
</style>

<!--
LUÍS
- Cliente real, 10 pessoas, 900 h, quatro canais sem visão única.
- Tese (clique): a IA torna o código barato; o escasso passa a ser o controlo.
- Passagem: "Como é que se passa de uma conversa para um plano?" → Ashira
-->

---
zoom: 1.12
---

<Speaker name="Ashira" role="PMA" />

<div class="eyebrow">1 · Iniciação</div>

# Roadmap

Começámos por nos organizar em vez de ir diretamente para o código. Criámos documentos e definimos quais os critérios para acabar cada issue.

<Timeline />

<div class="grid3" style="margin-top: 12px" v-click>
  <div class="frame stat"><div class="label">Atas no repositório</div><div class="value">5</div><div class="sub">decisões rastreáveis desde 17/09</div></div>
  <div class="frame stat"><div class="label">Requisitos</div><div class="value">v1.1</div><div class="sub">cada critério ligado a issues no Linear</div></div>
  <div class="frame stat"><div class="label">Statement of Work</div><div class="value">v2</div><div class="sub">baseline de âmbito, prazo e mudança</div></div>
</div>


<Example v-click="2" title="Ata n.º 2 · 24/09" src="docs/internal/atas/ata-02.md">

<div class="ex-quote">“O grupo combinou que <mark>cada issue corresponde a um PR</mark>, e que os PRs devem ser o mais pequenos possível. […] <mark>O tempo gasto é registado em cada PR</mark>, o que ajuda a contabilizar as horas e depois a montar a documentação. A presença nas aulas também conta como horas.”</div>
<div class="ex-label">O que aconteceu a seguir</div>
<p>A regra passou ao registo de decisões (DL-04) e ao SoW (§3.1, §4.1).</p>

</Example>

<!--
ASHIRA
- 23/09 reunião com a dona da clínica → 24/09 ata, PM, repositório, tarefas no Linear.
- Requisitos v1.1 e SoW v2: tudo o que decidimos está escrito e datado.
- Clique final: EXEMPLO, Ata n.º 2 · 24/09.
-->

---
zoom: 1.3
---

<Speaker name="Ashira" role="PMA" />

<div class="eyebrow">1 · Iniciação</div>

# Project Roles

<div class="org">
  <div class="tier" v-click>
    <div class="node po bevel"><b>Project Owner</b><small>Dona da Elpes Clinic · decide âmbito e mudanças</small></div>
    <div class="node fac"><b>Docentes</b><small>informados e consultados</small></div>
  </div>
  <div class="tier" v-click>
    <div class="node pm bevel"><b>PM</b><small>Luís · plano, cliente, mudança, merge</small></div>
    <div class="node"><b>PMA</b><small>Ashira · registos e atas</small></div>
    <div class="node"><b>BM</b><small>Gladys · necessidades → requisitos</small></div>
    <div class="node"><b>DPO</b><small>António · RGPD</small></div>
  </div>
  <div class="tier" v-click>
    <div class="node"><b>Qualidade</b><small>Isaque · validação</small></div>
    <div class="node"><b>Testers</b><small>Gonçalo · David</small></div>
    <div class="node"><b>Developers</b><small>Daniel · Yel · João</small></div>
  </div>
</div>

<div v-click class="logs">
  <span class="chip">Registo de riscos</span><span class="chip">Issues</span><span class="chip">Mudanças</span><span class="chip">Decisões</span>
  <span class="muted">· revistos na reunião semanal (SoW §3.5)</span>
</div>

<style>
.org { margin-top: 18px; display: flex; flex-direction: column; gap: 10px; }
.tier { display: flex; gap: 10px; justify-content: center; }
.node { flex: 1; max-width: 220px; border: 1px solid var(--line); background: #fff; padding: 9px 12px; text-align: center; }
.node b { display: block; font-family: var(--heading); text-transform: uppercase; font-size: 14px; }
.node small { font-size: 11px; color: var(--muted); line-height: 1.3; display: block; }
.node.po { background: linear-gradient(90deg, var(--accent), var(--bright)); border: 0; }
.node.po b, .node.po small { color: #fff; }
.node.pm { border-color: var(--accent); background: var(--wash); }
.node.fac { border-style: dashed; }
.logs { margin-top: 16px; display: flex; gap: 8px; align-items: center; justify-content: center; font-size: 12px; }
</style>


<Example v-click="5" title="Registo de decisões · DL-11" src="RAID Register v1.0, folha Decisions">

<dl class="ex-kv">
<dt>ID</dt><dd>DL-11 (DEC-02) · 29/10</dd>
<dt>Decisão</dt><dd>Um lembrete 24 h antes da consulta; marcações com menos de 24 h recebem só a confirmação; opt-outs respeitados; falha de entrega visível à equipa.</dd>
<dt>Decidido por</dt><dd>Luís (PM), com a cliente</dd>
<dt>Efeito na baseline</dt><dd class="ok">Nenhum: lembretes já previstos no SoW §2.4</dd>
<dt>Consequência</dt><dd>Estimativa de MSG-08 revista: lembretes de 48 h abandonados</dd>
</dl>

</Example>

<!--
ASHIRA
- Seguimos o PM² recomendado pelos docentes, versão leve: papéis, Project Owner = cliente, quatro registos.
- Cada pessoa tem um papel e um dono de tarefa no Linear.
- Clique final: EXEMPLO, Registo de decisões · DL-11.
-->

---
zoom: 1.05
---

<Speaker name="Ashira" role="PMA" />

<div class="eyebrow">1 · Iniciação</div>

# O que entra, o que fica de fora

<div class="grid2" style="margin-top: 18px">
  <div class="frame box">
    <h3>Dentro do MVP</h3>
    <ul class="clean">
      <li>Inbox unificado: WhatsApp, Instagram, Messenger</li>
      <li>Google Calendar como agenda da clínica</li>
      <li>Quadro da jornada do cliente</li>
      <li>Contactos e histórico de conversas</li>
      <li>Landing page de campanha → CRM</li>
      <li>Confirmações e lembretes</li>
    </ul>
  </div>
  <div class="frame box out">
    <h3>Fora do MVP</h3>
    <ul class="clean">
      <li class="strike">Inteligência artificial (triagem automática)</li>
      <li class="strike flag">Gestão de campanhas de publicidade</li>
      <li class="strike flag">Formulários nativos da Meta</li>
      <li class="strike">Processo clínico, faturação, pagamentos</li>
      <li class="strike">Apps nativas, email, auto-marcação</li>
    </ul>
    <div v-click class="pin">Pode ainda vir a ser realizado</div>
  </div>
</div>

<div v-click class="threshold">
  <b>Limiar de sucesso:</b> para o projeto ser bem-sucedido precisamos de ter as 5 funções a passar os testes e registar o nosso esforço.
</div>

<style>
.box { padding: 14px 18px; }
.box h3 { margin-bottom: 6px; color: var(--bright); }
.box.out h3 { color: var(--missed); }
.box li { font-size: 13px; }
.flag { position: relative; }
.pin { position: absolute; right: 14px; bottom: 10px; font-family: var(--heading); font-size: 12px; color: var(--missed); text-transform: uppercase; letter-spacing: 1px; border: 1px dashed var(--missed); padding: 2px 8px; }
.threshold { margin-top: 14px; font-size: 13px; padding: 10px 14px; border-left: 3px solid var(--accent); background: var(--wash); }
</style>


<Example v-click="3" title="Ata 2 e SoW §2.1" src="ata-02.md (24/09) · SoW v2 §2.1">

<div class="ex-label">Ata n.º 2 · 24 de setembro</div>
<div class="ex-quote">“<mark>Para depois do MVP ficam as campanhas publicitárias no Instagram</mark> e o uso de IA para ler mensagens de novos clientes e sinalizar o que é urgente.”</div>
<div class="ex-label">SoW v2 · §2.1</div>
<div class="ex-quote">“Several items are explicitly excluded: artificial intelligence features […]; <mark>the management of advertising campaigns</mark>; clinical records, prescriptions, billing and payments […]”</div>

</Example>

<!--
ASHIRA
- Âmbito do SoW: seis componentes.
- Fora do MVP: pode ainda vir a ser realizado. PLANTAR a lista (volta na secção de mudança).
- Limiar de sucesso: "feito" é verificável, não opinião.
- Passagem: "Com o âmbito fixo, faltava saber quanto custa." → Daniel
- Clique final: EXEMPLO, Ata 2 e SoW §2.1.
-->

---
zoom: 1.2
---

<Speaker name="Daniel" role="Developer" />

<div class="eyebrow">2 · Planeamento</div>

# O que temos de fazer

Que tarefas têm de ser realizadas para o projeto estar concluído.

<div class="phases">
  <div v-for="(p, i) in [
    { n: '0–1', k: 'Fundações', t: 17 },
    { n: '1', k: 'Decisões e acessos', t: 11 },
    { n: '2', k: 'Fundação e leads', t: 8 },
    { n: '3', k: 'Calendário e canais', t: 7 },
    { n: '4', k: 'Fluxo ligado', t: 14 },
    { n: '5', k: 'Piloto', t: 4 },
  ]" :key="p.k" class="ph bevel" v-motion :initial="{ opacity: 0, y: 16 }" :enter="{ opacity: 1, y: 0, transition: { delay: 150 + i * 140 } }">
    <span class="n num">Fase {{ p.n }}</span>
    <b>{{ p.k }}</b>
    <span class="t num">{{ p.t }}</span><small>tarefas</small>
  </div>
</div>

<div class="grid3" style="margin-top: 18px" v-click>
  <div class="frame stat"><div class="label">Ready</div><div class="sub">só entra com <b>dono, estimativa e critérios de aceitação</b></div></div>
  <div class="frame stat"><div class="label">Done</div><div class="sub">só sai quando cumpre os critérios, validado por QA ou pela cliente</div></div>
  <div class="frame stat"><div class="label">Prioridade</div><div class="sub"><b>MoSCoW</b> protege as quatro funções essenciais</div></div>
</div>

<style>
.phases { display: grid; grid-template-columns: repeat(6, 1fr); gap: 8px; margin-top: 22px; }
.ph { border: 1px solid var(--line); background: linear-gradient(180deg, var(--wash), #fff); padding: 12px; display: flex; flex-direction: column; min-height: 130px; }
.ph .n { font-size: 10px; color: var(--muted); letter-spacing: 1px; }
.ph b { font-family: var(--heading); text-transform: uppercase; font-size: 13px; line-height: 1.2; margin-top: 2px; flex: 1; }
.ph .t { font-size: 32px; color: var(--bright); line-height: 1; }
.ph small { font-size: 10px; color: var(--muted); }
</style>


<Example v-click="2" title="Cartão no Linear · TEE-12" src="Linear, equipa TeenTitans, lido a 10/11">

<div class="ex-card">
<div class="id">TEE-12 · CAL-02</div>
<h4>Synchronize Google events into the dashboard calendar</h4>
<div class="ex-pills"><span class="st">Backlog</span><span>Calendar &amp; channels</span><span>Calendar</span><span>David Gregório</span><span>High</span></div>
<div class="ex-label">Critérios de aceitação</div>
<p>Reconciliação inicial e incremental trata eventos alterados e apagados, notificações duplicadas e recuperação; vistas dia/semana/mês usáveis no telemóvel; fuso Europe/Lisbon.</p>
<div class="ex-label">Estimativa (PM-06)</div><p>12 / 22 / 38 h → 23 h esperadas</p>
</div>

</Example>

<!--
DANIEL
- Decomposição em 61 tarefas e 6 fases, com portas e não datas.
- Kanban: regras claras para Ready e Done.
- Clique final: EXEMPLO, Cartão no Linear · TEE-12.
-->

---
zoom: 1.3
---

<Speaker name="Daniel" role="Developer" />

<div class="eyebrow">2 · Planeamento</div>

# Estimativas

Com a informação que tínhamos sobre tarefas que já estavam feitas e a nossa experiência.

<div class="pert">
  <div class="frame card">
    <div class="eyebrow">Exemplo · CAL-02</div>
    <h3>Sincronizar eventos do Google Calendar</h3>
    <svg viewBox="0 0 440 120" class="tri">
      <line x1="20" x2="420" y1="96" y2="96" class="ax" />
      <polygon points="40,96 145,22 400,96" class="area" />
      <g v-click="1"><line x1="40" x2="40" y1="96" y2="104" /><text x="40" y="117" text-anchor="middle">12 h · melhor</text></g>
      <g v-click="2"><line x1="145" x2="145" y1="22" y2="104" class="ml" /><text x="145" y="117" text-anchor="middle">22 h · provável</text></g>
      <g v-click="3"><line x1="400" x2="400" y1="96" y2="104" /><text x="400" y="117" text-anchor="middle">38 h · pior</text></g>
      <g v-click="4"><line x1="164" x2="164" y1="10" y2="96" class="e" /><text x="170" y="16" class="et">E = 23 h</text></g>
    </svg>
  </div>
  <div class="frame card formula" v-click="4">
    <div class="eyebrow">PERT</div>
    <p class="f num">E = (B + 4·M + P) / 6</p>
    <p class="f2 num">(12 + 4·22 + 38) / 6 = <strong>23 h</strong></p>
    <p class="f2 num">σ = (P − B) / 6 = 4,3 h</p>
    <p class="muted small">Formulário do docente (PM-06, 24/10), preenchido pela equipa toda.</p>
  </div>
</div>

<style>
.pert { display: grid; grid-template-columns: 1.5fr 1fr; gap: 16px; margin-top: 18px; }
.card { padding: 14px 18px; }
.tri { width: 100%; margin-top: 8px; overflow: visible; font-family: var(--heading); }
.tri .ax { stroke: var(--line); }
.tri .area { fill: var(--wash); stroke: var(--accent); stroke-width: 1.5; }
.tri line { stroke: var(--muted); }
.tri .ml { stroke: var(--accent); stroke-dasharray: 3 3; }
.tri .e { stroke: var(--missed); stroke-width: 2; }
.tri text { font-size: 10.5px; fill: var(--ink); }
.tri .et { fill: var(--missed); font-weight: 700; font-size: 13px; }
.formula .f { font-family: var(--heading); font-size: 20px; margin: 8px 0 10px; }
.formula .f2 { font-family: var(--heading); font-size: 15px; margin-bottom: 6px; }
.small { font-size: 11px; margin-top: 10px; }
</style>


<Example v-click="5" title="Linha do formulário PM-06" src="Estimation_Bottom-up_Form_v1.1.xlsx">

<dl class="ex-kv">
<dt>Tarefa</dt><dd>TEE-12 · CAL-02</dd>
<dt>Melhor</dt><dd>12 h</dd>
<dt>Mais provável</dt><dd>22 h</dd>
<dt>Pior</dt><dd>38 h</dd>
<dt>Esperado</dt><dd class="ok">23 h</dd>
<dt>Pressupostos</dt><dd>Reconciliação inicial/incremental, apagados, recuperação, vistas de calendário e fuso de Lisboa.</dd>
</dl>
<div class="ex-label">Total do formulário</div>
<p>Trabalho restante: 349 h esperadas; 276 a 421 h com confiança de 2 % a 98 %.</p>

</Example>

<!--
DANIEL
- Nunca integrámos Google nem Meta → três pontos.
- Exemplo (cliques): 12 / 22 / 38 → 23 h esperadas.
- Clique final: EXEMPLO, Linha do formulário PM-06.
-->

---
zoom: 1.25
---

<Speaker name="Daniel" role="Developer" />

<div class="eyebrow">2 · Planeamento</div>

# Orçamento de horas

<div style="margin-top: 26px"><BudgetBar /></div>

<div v-click class="note frame">
  <strong>Mais de metade é overhead.</strong> Aulas, reuniões, revisão e documentação são horas do projeto (SoW §3.1) e entram no plano. O pior cenário do intervalo de confiança cabe no orçamento.
</div>

<style>
.note { margin-top: 18px; padding: 12px 16px; font-size: 13.5px; }
</style>


<Example v-click="2" title="Linha de overhead · OVH-01" src="EVM_Burndown_ElpesClinic-4.xlsx, folha Tasks">

<dl class="ex-kv">
<dt>Código</dt><dd>OVH-01</dd>
<dt>Tarefa</dt><dd>Aulas laboratoriais PL5: 2 h × 10 membros por semana, 10 semanas</dd>
<dt>Três pontos</dt><dd>180 / 200 / 220 h → 200 h</dd>
<dt>Regra</dt><dd>Level of effort: ganha valor semana a semana, como planeado</dd>
<dt>Janela</dt><dd>23/09 a 25/11</dd>
<dt>Valor planeado</dt><dd>20 h por semana</dd>
</dl>
<p style="margin-top:10px">Uma aula de quinta-feira vale <b>20 horas</b> de projeto. Não contabilizar estas horas, quando são importantes para a realização do projeto, seria errado.</p>

</Example>

<!--
DANIEL
- 395 h produto + 417 h overhead = 812 h. Reserva de 88 h (10 %).
- IC 95 %: 777–847 h. Pior cenário cabe nas 900.
- Overhead > metade: entra no plano.
- Passagem: "Um plano vale o que vale até a realidade lhe tocar." → Ashira
- Clique final: EXEMPLO, Linha de overhead · OVH-01.
-->

---
zoom: 1.2
---

<Speaker name="Ashira" role="PMA" />

<div class="eyebrow">3 · Risco</div>

# Riscos

<div class="riskgrid">
  <RiskMatrix />
  <div class="side">
    <div class="frame stat"><div class="label">Materializados</div><div class="value" style="color: var(--missed)"><CountUp :to="5" /></div><div class="sub">R3 · R4 · R5 · R11 · R20</div></div>
    <ul class="clean">
      <li><b>12</b> pressupostos, 5 em risco</li>
      <li><b>10</b> issues abertas, 4 de impacto alto</li>
      <li><b>11</b> dependências, 3 em atraso</li>
    </ul>
    <p class="muted method">Método SEI de avaliação de riscos para equipas pequenas. Ranking confirmado por votação na reunião semanal.</p>
  </div>
</div>

<style>
.riskgrid { display: grid; grid-template-columns: 1.7fr 1fr; gap: 20px; margin-top: 16px; }
.side { display: flex; flex-direction: column; gap: 10px; }
.side li { font-size: 13px; }
.side li b { font-family: var(--heading); color: var(--bright); }
.method { font-size: 11px; }
</style>


<Example v-click="1" title="Registo de riscos · R5" src="RAID Register v1.0, folha Risks">

<dl class="ex-kv">
<dt>Risco</dt><dd><b>R5 · Scope creep depois das demonstrações</b></dd>
<dt>Condição → consequência</dt><dd>A cliente está entusiasmada e cada demo gera ideias → pequenas adições acumulam-se até as funções essenciais não acabarem a tempo.</dd>
<dt>Prob. × impacto</dt><dd>Alta × Crítico = <span class="hl">Crítico</span></dd>
<dt>Resposta</dt><dd>Âmbito escrito; cada demo fecha com confirmação escrita; pedidos fora do §2.1 vão a change request.</dd>
<dt>Gatilho</dt><dd>Qualquer pedido não coberto pelo SoW §2.1</dd>
<dt>Estado</dt><dd class="hl">Materializado (revisto a 04/11)</dd>
</dl>

</Example>

<!--
ASHIRA
- 20 riscos: 3 críticos e 10 altos. Votação em equipa.
- 5 materializados: atraso de inputs da cliente, disponibilidade, alojamento, registos de esforço, scope creep.
- Cada risco tem gatilho: risco → issue → pedido de mudança.
- Passa ao Luís para o scope creep.
- Clique final: EXEMPLO, Registo de riscos · R5.
-->

---
zoom: 1.1
---

<Speaker name="Luís" role="PM" />

<div class="eyebrow">3 · Mudança</div>

# Gestão de mudança

<div style="margin-top: 22px"><ChangeFlow /></div>

<div class="grid2" style="margin-top: 20px">
  <div v-click class="frame stat">
    <div class="label">Horas fora da baseline até haver decisão</div>
    <div class="value" style="color: var(--pending)"><CountUp :to="53" suffix=" h" /></div>
    <div class="sub">ADS-01 a ADS-03 existem no backlog, mas não contam no plano</div>
  </div>
  <div v-click class="frame stat big">
    <p>A decisão é da cliente.<br/><strong>Até lá, este trabalho não entra no plano.</strong></p>
  </div>
</div>

<style>
.big { display: flex; align-items: center; }
.big p { font-family: var(--heading); font-size: 19px; line-height: 1.35; }
</style>


<Example v-click="3" title="Change log · CR-02" src="RAID Register v1.0, folha Changes">

<dl class="ex-kv">
<dt>ID</dt><dd>CR-02 · aberto a 04/11</dd>
<dt>Pedido</dt><dd>Criar, gerir e reportar campanhas de Instagram a partir do dashboard (ADS-01 a ADS-03)</dd>
<dt>Tipo</dt><dd>Âmbito</dd>
<dt>Impacto</dt><dd class="hl">Alto (SoW §5.2)</dd>
<dt>Avaliação</dt><dd>Excluído pelo SoW §2.1 e adiado na ata 2. Esforço estimado: 53 h. Falta decidir quem paga os anúncios e quem detém a conta Meta Business.</dd>
<dt>Quem decide</dt><dd>Project Owner (a cliente)</dd>
<dt>Estado</dt><dd>À espera da decisão da cliente (DEC-04)</dd>
</dl>

</Example>

<!--
LUÍS
- FECHAR a lista plantada: a cliente pediu leads da Meta e campanhas de Instagram, explicitamente excluídos.
- Nem sim nem não: CR-01 e CR-02, impacto alto, decide o Project Owner.
- 53 h fora da baseline até lá.
- Passagem: "O âmbito é uma frente. A outra é a qualidade."
- Clique final: EXEMPLO, Change log · CR-02.
-->

---
zoom: 1.2
---

<Speaker name="Luís" role="PM" />

<div class="eyebrow">4 · Qualidade</div>

# Checkpoints & Gates

Cada tarefa é dividida em checkpoints pequenos, e cada um passa quatro verificações, por ordem, antes de entrar no código principal.

<div style="margin-top: 22px"><GateLoop /></div>

<div v-click class="rule frame">
  <span class="chip bevel">Regra</span>
  <p>Nenhuma porta se dá por passada. Pode tentar-se as vezes que forem precisas, mas “está bom o suficiente” não conta.</p>
</div>

<style>
.rule { margin-top: 8px; padding: 12px 16px; display: flex; gap: 14px; align-items: center; }
.rule p { font-size: 14px; }
</style>


<Example v-click="2" title="Evidência num PR · TEE-17" src=".gates/tee-17-1-webhook-intake/pr-body.md">

<div class="ex-label">Webhooks do WhatsApp · secção “Gate evidence” do PR</div>
<ul class="ex-check">
<li>☑ <b>G1</b> PASS: <code>npm run gate</code> no commit 83e2217 · 338 testes de backend passaram</li>
<li>☑ <b>G2</b> N/A: só lógica, sem ficheiros de UI</li>
<li>☑ <b>G3</b> PASS: revisor A APPROVE (ronda 2) · revisor B APPROVE (ronda 2)</li>
<li>☑ <b>G4a</b> autor: gate corrido em cada checkpoint; sign-off no merge</li>
</ul>
<div class="ex-label">Ronda 1</div>
<p>13 observações dos dois revisores, cada uma corrigida ou respondida por escrito antes da ronda 2.</p>

</Example>

<!--
LUÍS
- Adaptado do Helix (Shopify). Checkpoints ≤ 400 linhas, testes primeiro.
- G1 testes+build · G2 UI vs referência · G3 dois revisores independentes · G4 humano.
- Regra: nenhuma porta se dá por passada.
- Clique final: EXEMPLO, Evidência num PR · TEE-17.
-->

---

<Speaker name="Luís" role="PM" />

<div class="eyebrow">4 · Qualidade</div>

# Resultados das revisões

<div class="grid4" style="margin-top: 16px">
  <div class="frame stat"><div class="label">Checkpoints</div><div class="value"><CountUp :to="25" /></div><div class="sub">passaram pela G3</div></div>
  <div class="frame stat"><div class="label">Revisões</div><div class="value"><CountUp :to="139" /></div><div class="sub"><b>62</b> pediram alterações</div></div>
  <div class="frame stat"><div class="label">Problemas</div><div class="value"><CountUp :to="287" /></div><div class="sub">apontados pelos revisores</div></div>
  <div class="frame stat"><div class="label">Bloqueantes</div><div class="value" style="color: var(--missed)"><CountUp :to="93" /></div><div class="sub">todos corrigidos antes do merge</div></div>
</div>

<div class="frame chart">
  <div class="eyebrow">Rondas de revisão até aprovação, por checkpoint</div>
  <RoundsChart />
</div>

<div class="gdpr muted"><span class="chip">RGPD</span> conversas revelam dados de saúde (art. 9.º): só dados sintéticos, campos pessoais cifrados.</div>

<style>
.chart { margin-top: 12px; padding: 12px 16px 6px; }
.gdpr { margin-top: 10px; font-size: 12px; display: flex; gap: 10px; align-items: center; }
</style>


<Example v-click="1" title="Um bloqueante da G3" src=".gates/tee-43-10-model-messaging/g3-B-r1.json">

<pre class="ex-code">{
  <span class="k">"severity"</span>: <span class="r">"blocker"</span>,
  <span class="k">"rule"</span>: <span class="s">"R-TESTS"</span>,
  <span class="k">"location"</span>: <span class="s">"backend/apps/messaging/tests/test_models.py:76"</span>,
  <span class="k">"problem"</span>: <span class="s">"O teste verifica que a chave do pedido é obrigatória, mas nunca que é única. Remover a restrição deixaria todos os testes a passar e partiria a deduplicação de reenvios."</span>,
  <span class="k">"fix"</span>: <span class="s">"Criar duas mensagens com a mesma chave e confirmar que a segunda falha."</span>
}</pre>
<p style="margin-top:10px">Cada bloqueante cita uma regra do repositório (aqui, R-TESTS). O checkpoint só avançou na ronda seguinte, com o teste acrescentado.</p>

</Example>

<!--
LUÍS
- 25 checkpoints, 139 revisões independentes, 62 pediram alterações, 287 problemas, 93 bloqueantes.
- Pior caso: 5 rondas até os dois revisores aprovarem.
- RGPD numa linha.
- Passa ao João para um caso concreto.
- Clique final: EXEMPLO, Um bloqueante da G3.
-->

---

<Speaker name="João" role="Developer" />

<div class="eyebrow">4 · Qualidade · um caso concreto</div>

# PR #17

<div class="case">
  <div class="shots">
    <figure class="frame main" v-motion :initial="{ opacity: 0, y: 16 }" :enter="{ opacity: 1, y: 0, transition: { delay: 100 } }">
      <img src="/dashboard-app-desktop-focus.png" />
      <figcaption>Implementação · foco visível</figcaption>
    </figure>
    <figure class="frame inset" v-motion :initial="{ opacity: 0, scale: .8 }" :enter="{ opacity: 1, scale: 1, transition: { delay: 600 } }">
      <img src="/dashboard-ref-desktop.png" />
      <figcaption>Referência</figcaption>
    </figure>
  </div>
  <div class="steps">
    <div v-click class="s frame"><span class="n num">01</span><b>Revisão</b><p>O corte em bisel escondia o contorno de foco: quem navega por teclado deixava de ver onde estava.</p></div>
    <div v-click class="s frame"><span class="n num">02</span><b>Correção</b><p>O bisel passou para o conteúdo decorativo e o foco foi verificado no browser, com o teclado.</p></div>
    <div v-click class="s frame lesson"><span class="n num">03</span><b>Lição escrita</b><p><code>L-ui-beveled-focus</code>: todos os revisores a verificam a partir daqui.</p></div>
  </div>
</div>

<style>
.case { display: grid; grid-template-columns: 1.25fr 1fr; gap: 16px; margin-top: 14px; }
.shots { position: relative; }
.shots .main { padding: 6px; }
.shots .inset { position: absolute; right: -10px; bottom: -18px; width: 38%; padding: 4px; box-shadow: 0 10px 30px #183c3c22; }
.shots figure { margin: 0; }
.shots img { width: 100%; display: block; }
.shots figcaption { font-family: var(--heading); font-size: 10px; text-transform: uppercase; letter-spacing: 1px; color: var(--muted); margin-top: 4px; }
.steps { display: flex; flex-direction: column; gap: 10px; }
.s { padding: 10px 14px; }
.s .n { font-size: 10px; color: var(--muted); }
.s b { display: block; font-family: var(--heading); text-transform: uppercase; font-size: 14px; }
.s p { font-size: 12px; color: var(--muted); line-height: 1.4; }
.lesson { border-color: var(--accent); background: var(--wash); }
.lesson code { font-size: 11px; color: var(--bright); }
</style>

<!--
JOÃO
- O PR #17 (estrutura base da app) passou pela G2: screenshots da referência e da implementação em estados iguais.
- A revisão apanhou um problema de foco de teclado → correção → lição escrita.
- A lição passa a ser verificada em todas as revisões.
- Passagem: "Isto diz-nos se está certo. Falta saber se estamos a tempo." → Luís
-->

---
zoom: 0.94
---

<Speaker name="Luís" role="PM" />

<div class="eyebrow">5 · Monitorização · EVM</div>

# Earned Value (EVM)

<div class="frame" style="margin-top: 12px; padding: 12px 16px 6px">
  <SCurve />
</div>

<div class="grid3" style="margin-top: 10px">
  <div class="frame stat"><div class="label">PV · planeado</div><div class="value"><CountUp :to="378" suffix=" h" /></div></div>
  <div class="frame stat"><div class="label">EV · entregue</div><div class="value" style="color: var(--bright)"><CountUp :to="283" suffix=" h" /></div></div>
  <div class="frame stat"><div class="label">AC · gasto</div><div class="value" style="color: var(--pending)"><CountUp :to="276" suffix=" h" /></div></div>
</div>


<Example v-click="1" title="Uma tarefa dentro da curva · TEE-43" src="Linear TEE-43 · EVM, folha Tasks">

<div class="ex-comment"><span class="av">DR</span><div><small>Daniel Ribeiro comentou em TEE-43 · 14/10</small><p>8h</p></div></div>
<dl class="ex-kv">
<dt>Tarefa</dt><dd>TEE-43 BE-01 · Primeiro draft da base de dados e backend</dd>
<dt>Estado</dt><dd>Done</dd>
<dt>Orçamento</dt><dd>8 h</dd>
<dt>EV</dt><dd class="ok">8 h (Done = 100 %; em curso = 50 %)</dd>
<dt>AC</dt><dd>8 h, lidas do comentário acima</dd>
</dl>

</Example>

<!--
LUÍS
- Earned Value em horas, data de estado 4/11.
- Plano 378 h, entregue 283 h, gasto 276 h.
- Os degraus da curva vêm dos fechos de tarefas em lote (15/10 e 29/10).
- Clique final: EXEMPLO, Uma tarefa dentro da curva · TEE-43.
-->

---
zoom: 0.94
---

<Speaker name="Luís" role="PM" />

<div class="eyebrow">5 · Monitorização · EVM</div>

# Custo e prazo

<div class="kpis">
  <div class="frame stat kpi">
    <div class="label">CPI · custo</div>
    <div class="value" style="color: var(--attended)"><CountUp :to="1.02" :from="0" :decimals="2" /></div>
    <div class="sub">cada hora gasta entrega <b>1,02 h</b> do plano</div>
  </div>
  <div class="frame stat kpi">
    <div class="label">SPI · prazo</div>
    <div class="value" style="color: var(--missed)"><CountUp :to="0.75" :decimals="2" /></div>
    <SpiSpark />
  </div>
  <div class="frame stat kpi">
    <div class="label">Previsão no fim (EAC)</div>
    <div class="value"><CountUp :to="793" suffix=" h" /></div>
    <div class="sub">608 h com o fator de IA, <b>uma hipótese</b>: medido em 2 tarefas</div>
  </div>
</div>

<div class="grid2" style="margin-top: 14px">
  <div class="frame" style="padding: 12px 16px"><div class="eyebrow">Progresso por marco</div><MilestoneBars /></div>
  <div class="frame causes" v-click>
    <div class="eyebrow">Causas, no registo de riscos</div>
    <ul class="clean">
      <li><b>R4</b> contas Meta/Google e alojamento da cliente em atraso</li>
      <li><b>R3</b> disponibilidade irregular, com SPI &lt; 1 há várias semanas</li>
      <li>tarefas fechadas em lote: degraus no EV</li>
      <li><b>Ação:</b> limite de trabalho em curso e fase 2 re-sequenciada até 25/11</li>
    </ul>
  </div>
</div>

<style>
.kpis { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; margin-top: 14px; }
.kpi .value { font-size: 42px; }
.causes { padding: 12px 16px; }
.causes li { font-size: 12.5px; padding: 5px 0 5px 18px; }
.causes li b { font-family: var(--heading); color: var(--bright); }
</style>


<Example v-click="2" title="De onde vem o “fator de IA”" src="EVM, folha Tasks (PM-03, PM-06)">

<dl class="ex-kv">
<dt>PM-03 · SoW</dt><dd>estimado 6 h · registado <b>3 h</b></dd>
<dt>PM-06 · Estimativas</dt><dd>estimado 5 h · registado <b>1,25 h</b></dd>
<dt>Soma</dt><dd>11 h estimadas · 4,25 h registadas</dd>
<dt>Fator</dt><dd class="ok">4,25 / 11 = 0,39</dd>
</dl>
<p style="margin-top:10px" class="ex-math">Só <strong>2 tarefas</strong> têm estimativa e horas. Por isso o fator entra apenas na previsão (608 h) e <strong>nunca</strong> na baseline. Voltamos a medi-lo quando fecharem as primeiras integrações Meta e Google.</p>

</Example>

<!--
LUÍS
- CPI 1,02: no orçamento. SPI 0,75: atrasados em todas as semanas desde 30/09.
- Causas ligadas aos riscos R3 e R4.
- EAC 793 h, dentro das 900. Fator de IA 0,39 = hipótese (2 tarefas); só entra na previsão.
- Passagem: "E estes números também nos disseram algo sobre nós." → João
- Clique final: EXEMPLO, De onde vem o “fator de IA”.
-->

---
zoom: 1.06
---

<Speaker name="João" role="Developer" />

<div class="eyebrow">6 · Autodiagnóstico</div>

# O que temos de melhorar

<div class="bad">
  <div class="frame col before">
    <div class="eyebrow">Antes</div>
    <div class="big num"><CountUp :to="10" /><span class="of">/21</span></div>
    <p>tarefas concluídas sem horas registadas. Aulas e reuniões sem registo em lado nenhum.</p>
    <p class="muted small">Logo, parte do CPI é circular: onde faltam horas reais, usamos a estimativa (R20 materializado).</p>
  </div>
  <div class="arrow" v-click>→</div>
  <div class="frame col" v-click>
    <div class="eyebrow">Ação</div>
    <ul class="clean">
      <li>Completar as horas de todas as tarefas concluídas</li>
      <li>Nenhuma tarefa fecha sem horas</li>
      <li>A PMA regista aulas e reuniões todas as semanas</li>
    </ul>
  </div>
  <div class="arrow" v-click>→</div>
  <div class="frame col after" v-click>
    <div class="eyebrow">Objetivo</div>
    <p class="claim">Ter as <strong>horas reais registadas</strong>, para o EVM deixar de usar estimativas no lugar do custo real.</p>
  </div>
</div>

<style>
.bad { display: grid; grid-template-columns: 1fr 24px 1fr 24px 1fr; gap: 10px; margin-top: 22px; align-items: stretch; }
.col { padding: 14px 16px; }
.col p { font-size: 13px; }
.col li { font-size: 13px; }
.before { border-color: #be6c6c55; background: #be6c6c0a; }
.big { font-size: 54px; color: var(--missed); line-height: 1; margin: 4px 0 8px; }
.big .of { font-size: 24px; color: var(--muted); }
.small { font-size: 11px; margin-top: 10px; }
.arrow { align-self: center; font: 700 22px var(--heading); color: var(--accent); }
.after { background: var(--wash); border-color: var(--accent); display: flex; flex-direction: column; }
.claim { font-family: var(--heading); font-size: 17px !important; line-height: 1.35; margin-top: 6px; }
</style>


<Example v-click="5" title="Registo de issues · I-03" src="RAID Register v1.0, folha Issues">

<dl class="ex-kv">
<dt>ID</dt><dd>I-03 · Registos de esforço incompletos</dd>
<dt>Evidência</dt><dd>Comentários de tempo em 11 de 21 tarefas Done (23,25 h). Nas outras 10, o EVM usa a estimativa como custo real. Reuniões e aulas não estão registadas.</dd>
<dt>Riscos ligados</dt><dd>R15, R20</dd>
<dt>Impacto</dt><dd class="hl">Alto</dd>
<dt>Ação</dt><dd>Cada membro regista as horas das suas tarefas até 06/11; aulas e reuniões numa issue semanal; nenhum cartão fecha sem horas.</dd>
<dt>Dono</dt><dd>Todos os membros</dd>
</dl>

</Example>

<!--
JOÃO
- 10/21 tarefas sem horas; aulas e reuniões fora do registo → parte do CPI é circular.
- Ações concretas.
- Objetivo: horas reais registadas, para o EVM deixar de usar estimativas.
- Passagem: "Então, onde estamos?" → Luís
- Clique final: EXEMPLO, Registo de issues · I-03.
-->

---
zoom: 1.1
---

<Speaker name="Luís" role="PM" />

<div class="eyebrow">Fecho</div>

# Estado e próximos passos

<div style="margin-top: 16px"><Rag /></div>

<div class="frame next" v-click>
  <div class="eyebrow">Próximas duas semanas</div>
  <div class="nx">
    <div><span class="num d">11/11</span>Ratificar a baseline · contas e alojamento</div>
    <div><span class="num d">18/11</span>CR-01 e CR-02 decididos pela cliente</div>
    <div><span class="num d">25/11</span>Quadro da jornada e landing page</div>
  </div>
</div>

<style>
.next { margin-top: 16px; padding: 12px 16px; }
.nx { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; font-size: 13px; }
.nx .d { display: block; font-size: 22px; color: var(--bright); }
</style>

<!--
LUÍS
- No orçamento, qualidade controlada; atrasados no prazo, âmbito sob pressão. Sabemos porquê em cada caso.
- Próximos passos com datas.
- Opcional: 30 s de demo ou screenshot.
-->

---
layout: center
class: end
---

<div class="end-wrap">
  <img src="/elpes-logo.png" v-motion :initial="{ opacity: 0, y: 12 }" :enter="{ opacity: 1, y: 0, transition: { duration: 700 } }" />
  <h1>Obrigado</h1>
  <p class="muted">Perguntas?</p>
  <div class="chip bevel">Elpes Lab · PL5</div>
</div>

<style>
.end { display: flex; align-items: center; justify-content: center; }
.end-wrap { display: flex; flex-direction: column; align-items: center; gap: 14px; }
.end-wrap img { height: 64px; }
.end-wrap h1 { font-size: 44px !important; }
</style>
