# Ata de Reunião n.º 5

**Data:** 8 de outubro de 2026
**Presentes:** Ashira, António, Gladys, Daniel, David, Gonçalo, João, Luís


## Ponto de situação

O projeto está a entrar na fase de desenvolvimento. 
Os requisitos já foram levantados, a base de dados vai ser inicializada pelo Daniel e as páginas foram divididas entre os devs.

As tarefas da semana 1, como a revisão dos requisitos, estão concluídas. 
A tarefa do RGPD também já foi resolvida. 

Todos devem ir ao Linear e registar quanto tempo gastaram em cada tarefa, para as horas ficarem contabilizadas.

No Linear havia duas tarefas iguais de requisitos. 
O ideal é ficarem numa só; até lá, o tempo deve ser registado também na tarefa duplicada.

A interface já funciona e consegue ligar.

## Esclarecimento sobre o projeto 

A plataforma é uma dashboard CRM (Customer Relationship Management), ou seja, uma ferramenta de gestão da relação com os clientes da clínica. 
Uma das funcionalidades é o quadro estilo Trello que mostra de onde veio cada lead (WhatsApp, Instagram, etc.), e outra é o calendário para marcar consultas.


A plataforma não vai substituir o GT System. 
O GT System é um sistema clínico, usado também para passar receitas, e continua em uso. 

## Base de dados

O Daniel vai inicializar a base de dados.

Ficou definido que se criam apenas as tabelas necessárias para o que se está a fazer no momento. 
As restantes são criadas à medida que cada feature é desenvolvida, porque não há tempo para analisar os requisitos de todas as features agora e eles ainda podem mudar.

Na análise da ficha que a cliente enviou, foi identificado que os contactos não tinham Cartão de Cidadão nem morada, que devem ser acrescentados, assim como o número de telefone. 
O grupo concordou que é melhor ter dados a mais do que a menos. 
Foram ainda sugeridos campos de alergias e de procedimentos (por exemplo, tratamento de espinhas e preenchimento). 
A ficha inclui fotografias de antes e depois.


## Desenvolvimento

O projeto deve usar Django (Python). 

Cada feature é feita de ponta a ponta: base de dados, back end com a lógica, e front end. O front end é mais simples porque já existe o template HTML com o modelo das páginas.

As páginas foram divididas pelos devs. O Gonçalo e o David ficam com o quadro de leads estilo Trello. A Ashira ofereceu se para ajudar no desenvolvimento.

Forma de trabalho com o código:
- Cada pessoa trabalha na sua branch e, quando o trabalho está pronto, abre um PR para a main. O Luís faz a revisão e trata do resto.
- A sugestão é criar uma branch por feature, com o nome da tarefa separado por traços (sem espaços). Assim o Linear liga a branch à tarefa automaticamente.

## Statement of Work

A Ashira está a meio do Statement of Work e vai distribuir parte do trabalho. O documento tem 6 secções, sendo a sexta as referências:
1. Introdução e propósito do documento
2. Overview do projeto
3. Organização do projeto
4. Responsabilidades (equipa, cliente e contactos)
5. Change Management

A Ashira já começou as primeiras secções e fica com três; outra pessoa fica com as outras duas. O professor informou que a submissão ainda não está aberta na plataforma, mas deve abrir em breve.

## Orientações do professor

**Change Management.** Trata-se de ter um processo definido para reagir a mudanças, em vez de decidir no momento. Exemplos: a saída de um membro da equipa, que obriga a reorganizar tarefas; pedidos de alteração da cliente depois de uma demonstração; uma lei nova que afete o produto; situações excecionais como um ciberataque. Perante uma mudança, a equipa deve avaliar o impacto nas estimativas, nas tarefas, no trabalho que falta e no budget, e decidir com base nesses dados se aceita ou não a alteração. O processo deve dizer quem decide e o que se analisa, e os triggers são os casos que podem desencadear o processo. Não é obrigatório criar um processo, mas se ficar documentado tem de ser seguido.

**Gestão de requisitos.** Além de definir os requisitos, é preciso um processo que mostre em que estado está cada um (validado, testado). As issues do Linear, criadas a partir dos requisitos, cumprem esse papel.

**Métricas.** A recolha de horas e custos deve ser feita todas as semanas e não só no final. As horas das reuniões e das atas também contam.

**Metodologia.** O professor pediu ao grupo que definisse a metodologia, Scrum ou Kanban. Com Kanban, usa se um quadro Kanban; com sprints, um burndown chart que ajuda nas estimativas. A equipa deve parar para estimar o trabalho, comparar o tempo gasto com o estimado, ajustar as estimativas e gerir o budget ao longo do projeto, podendo apresentar intervalos de confiança.

O grupo escolheu usar Kanban.

**Outros processos.** Vale a pena definir processos para riscos (identificar, priorizar, rever e fechar), gestão do repositório e configuração, qualidade e testes. O PMBOK tem muitos processos que podem servir de referência.

## Próximos passos

- Daniel: inicializar a base de dados e enviar o PR.
- Devs: começar as páginas atribuídas e atualizar a branch quando o PR da base de dados entrar.
- Ashira: distribuir as secções do Statement of Work.
- Todos: registar no Linear o tempo gasto em cada tarefa.

## Próxima reunião

Segunda feira às 20h.
