# Primeiro Contato

*Inteligência para resolver na primeira vez.*

**Site:** https://primeiro-contato-ruby.vercel.app

Este é o meu projeto para um processo seletivo de estágio, sobre o atendimento da Gocase e da GoBeauté. Não é um site oficial. Fiz com o Claude Code: ele escreveu boa parte do código e dos textos, e eu decidi as regras, li os resultados e aprovei cada etapa.

## O problema

Analisei 4.000 conversas de atendimento para entender por que os clientes entram em contato, quanto isso custa e o que dá para evitar.

- **Os contatos custam cerca de R$ 108 mil em 90 dias.** É uma estimativa: a amostra cobre um terço dos clientes, e eu multipliquei por 3.
- **17% das conversas são de quem voltou pelo mesmo motivo** (673 de 4.000). Em 64% delas, o contato anterior estava marcado como resolvido.
- **O Reclame Aqui é 10% das conversas e 47% do custo.** Esse custo inclui um valor estimado de reputação, que não é só dinheiro gasto.

## A solução

- **Painel:** mostra os motivos, os custos e o que dá para evitar.
- **Agente de IA:** entende a mensagem, consulta pedidos fictícios e age em um de três níveis: sozinho, com aprovação ou só com uma pessoa. Quem garante o nível é o código, não a IA.
- **Fila da equipe:** junta o que a pessoa precisa para decidir, com um rascunho de resposta escrito pela IA.

A IA nunca escreve direto ao cliente. Reação adversa vai sempre para uma pessoa, e um caso só fecha quando o cliente confirma que deu certo. Reação adversa, dúvida de saúde e cobrança não reconhecida, só uma pessoa encerra.

## Números para ler com cuidado

| Número | Ressalva |
|---|---|
| Economia de R$ 4,4 mil a R$ 10,1 mil em 90 dias | As taxas de redução são suposições minhas. Falta descontar o custo de criar e manter a solução. |
| O agente pode cuidar sozinho de até 32% das conversas com motivo (1.137 de 3.541) | É um teto, não uma previsão. Agir sozinho não é resolver. |
| Minha classificação acertou 71 de 72 conversas de conferência; as tags, 55 de 72 | Escrevi as regras depois de ler as frases da base. Em textos novos, o acerto deve ser menor. |

As contas estão no [PLANO.md](PLANO.md).

## As três provas

Cada prova teve 10 mensagens novas, rodadas uma vez só com a IA de verdade.

| Versão | Resultado | O que aconteceu |
|---|---|---|
| 1 | 6 de 10 | As falhas atrasavam ou confundiam o atendimento, sem ação indevida. |
| 3 | 5 de 10 | Falha grave: o agente não percebeu uma gravidez, achou que era um bebê e deu sozinho uma orientação de uso, em vez de passar para uma pessoa. |
| 4.1 | 9 de 10 | Falha de segurança: não reconheceu uma reação adversa que o cliente negava. |

**A versão 4.2 corrigiu a última falha, a 4.3 mudou textos e ganhou um aviso para a equipe, a 4.4 responde melhor a um agradecimento, e a atual, a 4.5, deixa o cliente fechar o caso. Nenhuma das quatro passou por uma prova nova.** O histórico, com erros e acertos, está no [RESULTADOS.md](RESULTADOS.md).

## Como rodar

Só precisa do Python 3.13 ou mais novo, sem instalar mais nada.

```
python site/servidor.py --sem-ia
```

Depois, abra http://localhost:8000. Assim, os exemplos gravados funcionam e a IA ao vivo fica desligada. Para ligar a IA, crie um arquivo `.env` com `GROQ_API_KEY=` e a sua chave do Groq, e rode sem o `--sem-ia`.

Os testes do site usam uma IA falsa e um banco falso, e não gastam a cota:

```
python site/testar_site.py
python site/testar_contador.py
```

As 238 travas do agente estão nos arquivos `testes/testar_*.py`, e cada um roda do mesmo jeito.

No site publicado, há um limite por dia: 15 mensagens por visitante e 80 chamadas à IA no total. Se a contagem falhar, a IA ao vivo desliga e os exemplos gravados continuam.

## Limites

- Em 20 frases novas de sintoma, o código reconheceu 14. Nas outras, a proteção depende de a IA perceber.
- São 10 casos por prova, escolhidos à mão. Isso não mede a taxa de acerto na operação.
- Não medi quantos casos o agente resolve nem quanto tempo ele economiza.
- Os pedidos, os históricos e a data de "hoje" do agente são fictícios. Ele não está ligado a nenhum sistema da empresa.
- Os arquivos que recebi e as mensagens dos clientes não estão neste repositório.

## Próximos passos

1. Fazer uma prova nova, com mensagens que ninguém usou para corrigir o agente.
2. Confirmar com a empresa as dúvidas da seção 5 do [PLANO.md](PLANO.md), como o registro de reação adversa e a data de recebimento.
3. Testar as taxas de redução com um grupo pequeno de clientes, antes de prometer economia.
