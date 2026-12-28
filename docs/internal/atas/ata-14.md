# Ata de Reunião n.º 14

**Data:** 10 de dezembro de 2026 (aula prática)
**Presentes:** Ashira, Daniel, Gladys, Gonçalo, Isaque, João, Luís

## Ponto de situação

As tarefas ACC-01 (inventário e autorização das contas Meta e Google da clínica) e OPS-01 (contacto do fornecedor do site e avaliação do alojamento) continuam bloqueadas.

O Linear foi atualizado durante a aula para ficar igual ao estado do GitHub. Um dos casos era o PR da base de dados do Onda (TEE-39), que ainda estava em draft com a issue já marcada como concluída.

Esta cadeira não tem entregas na próxima semana.

## Entre reuniões (GitHub e Linear, desde 3 de dezembro)

* A reunião marcada na ata 13 para segunda feira, 7 de dezembro, às 20h, não aconteceu.
* Reunião sobre segurança e custos do servidor, com o António e o João, registada no Linear a 5 de dezembro (TEE-74): espaço e CPU de que o servidor precisa, segurança necessária e forma de poupar custos.
* 10 de dezembro, no GitHub:
  * as Mensagens avançaram: o cliente do WhatsApp, os webhooks do Instagram e do Messenger e o contador de mensagens por ler entraram na main (PRs #66 a #68);
  * entraram também o arquivo do design da base de dados do Onda (PR #70) e a pasta do AI report, para cada membro registar o uso de IA (PR #75);
  * foram abertos para revisão os PRs do login e permissões (#76, SEC-01) e do deploy em staging com blue green (#77, OPS-02).
* 10 de dezembro, no Linear:
  * o deploy em staging (OPS-02) passou para revisão;
  * as tarefas da landing page (WEB-01 e WEB-02) passaram para em progresso;
  * algumas issues das Mensagens, do Yel, passaram para revisão.

## Servidores e CI/CD

O objetivo é ter, até ao fim da próxima semana (dia 16), os servidores montados e o pipeline de CI/CD a correr, com um ambiente de desenvolvimento e um de produção. Assim, toda a equipa pode desenvolver features sobre uma versão em deploy, e as Mensagens entram em produção assim que houver um MVP a funcionar. Noutro projeto, ter CI fez a equipa avançar muito mais depressa.

O fluxo proposto:

* Os PRs vão para uma branch de desenvolvimento.
* Daí passam para staging, onde correm mais testes.
* Quando a versão estiver pronta, faz-se um PR para a main, que vai para produção.
* O deploy usa a estratégia blue green: a versão nova e a antiga correm ao mesmo tempo, e a antiga só é desligada quando a nova estiver a funcionar.

O João ficou com a área dos servidores e a Gladys com a conversa com a cliente sobre o tema. O João já enviou no grupo do WhatsApp o documento com a comparação de preços dos servidores. A Gladys e o Luís vão apresentar as opções à cliente numa reunião online marcada para sexta feira, 11 de dezembro, às 21h, porque a cliente viaja no fim de semana.

## Meta

Em vez de todos serem adicionados ao projeto atual na Meta, cujos webhooks estão ligados à conta do Luís, cada pessoa que trabalha com a Meta cria o seu próprio ambiente. O Luís vai fazer um resumo de como configurou a Meta.

## Website e landing page

O website da clínica não vai ser refeito: não era prioridade e seria uma função a mais. O grupo concentra-se nas features.

A landing page continua com o Isaque. O público alvo são sobretudo mulheres entre os 30 e os 60 anos. A página deve ser bonita e chamativa, mas simples, com o botão de marcação bem visível, e tem de funcionar bem no telemóvel, que o público usa mais do que o computador. Foram partilhadas ideias e exemplos de templates para a página.

## Plataforma iftrue

Na ata anterior pensava-se que o pedido de acesso à iftrue já tinha sido enviado. Ficou esclarecido que não, e o email foi enviado hoje com os emails de todos os membros.

## Testes

O Yel fica responsável pelos testes da parte que está a desenvolver, em vez do Daniel. Depois, a equipa revê esses testes, para que quem escreve o código não seja o único a validá-lo. A organização geral dos testes fica para depois de o CI/CD estar a funcionar.

## Orientações do professor

**Riscos e estimativas.** Todos devem voltar a olhar para os riscos e identificar os que ainda não estão registados. As estimativas devem ser comparadas com o tempo real, para perceber o que ajustar nas próximas. Vale a pena comparar o que foi planeado no início com o que aconteceu: o que já estava identificado e o que só surgiu depois.

**Apresentação final.** O tempo é limitado e deve incluir a demo, gravada ou ao vivo (cada opção tem vantagens e desvantagens). Não dá para detalhar tudo na apresentação, por isso convém guardar explicações mais detalhadas para as perguntas, por exemplo sobre os testes, as estratégias para os riscos e o backup. As perguntas podem ser feitas a cada pessoa em particular, por isso todos devem conhecer o projeto.

**Datas.** Depois da semana do Natal deve haver uma sessão online para quem quiser aparecer. No início de janeiro (por volta do dia 4) deve saber-se quando começam as apresentações. O grupo deve ver a agenda de todos para escolher o horário.

**IA.** O relatório sobre o uso de IA é valorizado, incluindo uma secção sobre o que não correu tão bem. A pasta do AI report pode ficar nos documentos internos do repositório.

## Decisões

| Decisão | Origem |
| --- | --- |
| Servidores e CI/CD a correr até dia 16, com o fluxo desenvolvimento, staging e main e deploy blue green | Reunião |
| O website da clínica não vai ser refeito; a equipa concentra-se nas features | Reunião |
| Cada pessoa que trabalha com a Meta cria o seu próprio ambiente | Reunião |
| O Yel testa a parte das Mensagens e a equipa revê depois | Reunião |

## Riscos e problemas levantados

| Risco ou problema | Seguimento |
| --- | --- |
| ACC-01 e OPS-01 continuam bloqueadas, porque dependem da clínica | Reunião com a cliente na sexta, 11/12 |
| Os webhooks da Meta estão ligados à conta do Luís | Ambientes próprios e resumo da configuração |
| Issues do Linear fora de sintonia com o GitHub | Linear atualizado na aula; rever as issues em revisão antes da próxima reunião |

## Próximos passos

| Ação | Responsável | Prazo |
| --- | --- | --- |
| Servidores e pipeline de CI/CD a correr | João (servidores) e equipa | 16/12 |
| Reunião com a cliente sobre os servidores | Gladys e Luís | 11/12, 21h |
| Resumo de como a Meta foi configurada | Luís | A definir |
| Rever as issues que o Yel passou para revisão | Equipa | Próxima reunião |
| Testes da parte das Mensagens | Yel | A definir |
| Rever os testes das Mensagens | Equipa | A definir |
| Landing page | Isaque | A definir |
| Rever os riscos e identificar riscos novos | Equipa | A definir |
| Comparar as estimativas com o tempo real | Equipa | A definir |
| Ver a agenda de todos para a data da apresentação final | Equipa | A definir |

## Próxima reunião

A definir.
