# Ata de Reunião n.º 2

**Data:** 24 de setembro de 2026

**Presentes:** Ashira, António, Gladys, Daniel, David, Gonçalo, Isaque, João, Luís


## Ponto de situação

Foi definido o Luís como gestor de projeto da equipe. 

Ele se reuniu ontem com a cliente, dona de uma clínica, e apresentou ao grupo o que já preparou a partir dessa conversa. 
Ele criou o repositório no GitHub, onde todos devem aceitar o convite enviado por email, e organizou as tarefas no Linear.
As issues foram geradas com IA a partir das especificações da reunião com a cliente e ainda vão ser revistas. 
Parte das tarefas iniciais já foi feita, sobretudo a definição dos serviços que o projeto vai usar.
Ele apresentou também um ficheiro de design em HTML com os modelos de todas as páginas. A ideia é que sirva de referência comum, para o resultado ficar padronizado. 

## O que a cliente precisa

O projeto será uma plataforma interna de gestão para a clínica, que substitui um serviço que a cliente já usa hoje. 
A primeira versão deve ter uma agenda de consultas integrada com Google Agendas, as mensagens de Instagram, Facebook e WhatsApp reunidas num só lugar, e uma base de dados de clientes com dados como Cartão de Cidadão, morada e estado da interação (se já enviou mensagem, se já marcou consulta).

A cliente pediu especificamente um acompanhamento de leads em formato de quadro, estilo Trello, onde cada pessoa avança de coluna conforme evolui: de onde veio (anúncio no Facebook, mensagem direta, outro canal), se só mandou mensagem ou se já marcou consulta. 
Os anúncios vão encaminhar as pessoas para uma landing page, onde aceitam os termos e deixam os seus dados, que entram diretamente na base de dados e aparecem na dashboard interna.
A plataforma não vai tocar na parte clínica nem ter faturação. 

Para depois do MVP ficam as campanhas publicitárias no Instagram e o uso de IA para ler mensagens de novos clientes e sinalizar o que é urgente. 
O objetivo é pôr o MVP em produção cedo, para a cliente começar a usar com dados reais e ir dizendo o que precisa a seguir.

## Forma de trabalho

O grupo combinou que cada issue corresponde a um PR (Pull Request), e que os PRs devem ser o mais pequenos possível. Um PR é um pedido para juntar à main as alterações que alguém fez numa branch própria: cada pessoa desenvolve a sua tarefa à parte e, antes de entrar no código principal, o PR é revisto, testado e aprovado. Assim o gestor de projeto consegue rever e testar rapidamente, com apoio de IA, e se uma funcionalidade der erro basta retirar aquele PR. O tempo gasto é registado em cada PR, o que ajuda a contabilizar as horas e depois a montar a documentação. A presença nas aulas também conta como horas.

Toda a documentação fica dentro do repositório, incluindo as atas das reuniões numa pasta própria, para que as ferramentas de IA tenham o contexto completo do projeto. Quem quiser pode ligar o seu assistente de IA ao Linear, para ele atualizar o estado das tarefas e o tempo gasto automaticamente. O gestor de projeto quer ter testes unitários além dos testes manuais. Enquanto as regras de PR não estiverem definidas, apenas o gestor de projeto pode enviar alterações diretamente para a main. Depois de as regras estarem definidas, todas as alterações passam obrigatoriamente por PR.

Sobre a base de dados, o gestor de projeto prefere não ter de a refazer várias vezes, mas o grupo concordou que algumas mudanças são inevitáveis. Por isso vai ser feita primeiro uma modelação, que depois serve de base ao código SQL. O modelo vai evoluir ao longo do projeto, e o importante agora é ter um início sobre o qual construir.

O professor recomendou usar o PM² (PM squared), a metodologia de gestão de projetos da Comissão Europeia. É uma metodologia aberta que disponibiliza gratuitamente modelos para os principais documentos de um projeto, como o Project Charter, o plano de trabalho, a matriz de stakeholders, os registos de riscos, de problemas e de decisões, e as atas de reunião. O grupo pode usar esses modelos como template para a documentação do projeto.

## Organização da equipe
A equipe será chamada Elpes Lab.

O Isaque criou um grupo de WhatsApp com a cliente, separado do grupo geral.

As reuniões semanais ficam às quartas feiras, às 14h, único horário em que todos estão livres.
A primeira reunião semanal terá a duração de 1 hora. A duração das reuniões seguintes será ajustada depois, para serem mais curtas.

O Team Roster tem de ser entregue até 2 de outubro, com nome da equipe, nomes, números, papéis e fotografias. 
O Samuel já pôs o Excel no GitHub e a Ashira fica com o documento final para ajustes. 
Todos devem mandar a sua fotografia no WhatsApp. 
O professor confirmou que os papéis de cada membro da equipe podem mudar ao longo do semestre.

David e Gonçalo têm a cadeira de Requisitos e Especificação e vão propor ao professor dessa cadeira usar este projeto como trabalho, fazendo lá o levantamento de requisitos.

## RGPD

Como a plataforma trata dados pessoais, é preciso alinhar com a cliente a política de dados e os termos que o utilizador aceita.


Quem perceber que a sua tarefa é maior do que o previsto avisa, para o trabalho ser redistribuído.

## Próxima reunião

Quarta feira às 14h.
