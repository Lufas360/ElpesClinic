# Ata de Reunião n.º 13

**Data:** 3 de dezembro de 2026, às 11h (durante a aula)
**Presentes:** Ashira, João, Luís, Yel

## Recomendações do professor

Sobre a escolha da data da apresentação final, o professor recomendou que o grupo veja a agenda de entregas e tenha em consideração, nas etapas finais, as necessidades de cada pessoa por causa das provas. Assim, cada membro pode ajudar mais ou menos conforme a sua disponibilidade, e o grupo consegue gerir as dependências que ainda faltam.

Outras recomendações:

* Garantir a disponibilidade da cliente na data da apresentação final.
* Gerir bem o tempo gasto por cada membro, porque o professor vai avaliar esse ponto. Um grupo com contribuições muito desequilibradas pode ser avaliado pior.
* Muitas pessoas do grupo esqueceram de enviar a autoavaliação, e o professor disse que isso deixou uma má impressão do grupo.

## Testes

O grupo vai fazer um teste beta e preparar um manual de testagem. O manual deve cobrir:

**Técnicas de caixa preta (black box)**, que testam o sistema a partir da especificação, sem olhar para o código:

* Testes de valores fronteira (boundary values).
* Random testing.
* Testes de cada um dos requisitos.

**Técnicas de caixa branca (white box)**, que testam a partir da estrutura do código:

* Testes de fluxo de controlo e de fluxo de dados.

**Níveis de teste:**

* Testes unitários.
* Testes de integração.
* Teste beta com utilizadores, isto é, com quem vai usar o sistema.

**Testes não funcionais:**

* Testes de stress, de performance e de usabilidade.
* Testes de segurança, essenciais porque o sistema guarda dados de pacientes da clínica, abrangidos pelo RGPD.

## Manual do utilizador

Além do manual de testagem, que é documentação interna da equipe, o grupo vai preparar um manual do utilizador para a clínica. Este manual explica como usar o sistema no dia a dia, para que a clínica não dependa do grupo depois da entrega.

## Hosting e deploy

O Luís explicou que hoje os webhooks passam por um túnel ngrok na conta pessoal dele, e que a integração com a Meta está associada ao Facebook pessoal dele.

O grupo concordou que é preciso fazer o deploy num servidor. Isso resolve a questão do ngrok e facilita os testes da aplicação como um todo.

A conta da Meta é outra questão: o grupo concordou que não faz sentido deixá-la no Facebook do Luís e ainda vai encontrar outra solução.

O João vai pesquisar os preços de servidores e preparar um documento com as opções, e o António vai ajudar a escolher boas opções com segurança. A Gladys vai apresentar essas opções à cliente, que decide se mantém a solução atual ou se adota uma das novas.

O repositório passou a ser público, para que as GitHub Actions corram sem custos adicionais.

## Ponto de situação das tarefas

Na reunião foram definidos papéis para todos os membros do grupo, incluindo os que não estavam presentes.

O Yel atualizou no Linear as issues em que está a trabalhar. Para avançar com as Mensagens, ele depende de três peças: a pesquisa de contactos, para associar os contactos às conversas; as tarefas de seguimento, para acompanhar pedidos e falhas; e a ligação à Agenda, para enviar confirmações e lembretes com os dados atualizados das marcações.

O Gonçalo e o David ficaram com o site e com os requisitos. O Isaque ficou com a landing page.

A Gladys vai reunir com a cliente para tratar de vários pontos: apresentar as soluções de hosting e os preços dos servidores, e pedir fotos, conteúdos para o site e opiniões.

A Ashira vai atualizar as issues e fica responsável pela plataforma iftrue, ajudando o grupo a usá-la.

## Próximos passos

| Ação | Responsável |
|---|---|
| Escolher a data da apresentação final considerando as provas de cada membro | Equipe |
| Garantir a disponibilidade da cliente na data da apresentação final | Gladys |
| Preparar o manual de testagem e o teste beta | A definir |
| Preparar o manual do utilizador para a clínica | A definir |
| Fazer o deploy num servidor | A definir |
| Encontrar outra solução para a conta da Meta | A definir |
| Pesquisar preços de servidores e preparar documento para a cliente | João |
| Ajudar a escolher opções de servidor com segurança | António |
| Reunir com a cliente (hosting, preços, fotos, conteúdos e opiniões) | Gladys |
| Site e requisitos | Gonçalo e David |
| Avançar com as Mensagens (depende da pesquisa de contactos, das tarefas de seguimento e da ligação à Agenda) | Yel |
| Landing page | Isaque |
| Atualizar as issues | Ashira |
| Responsável pela plataforma iftrue e por ajudar o grupo a usá-la | Ashira |

**Próxima reunião:** segunda feira, 7 de dezembro de 2026, às 20h.
