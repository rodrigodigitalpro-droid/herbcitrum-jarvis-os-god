# HerbMarketing Squad — Padrões de Conteúdo

## Linguagem

- Escrever sempre em português do Brasil coloquial
- Tom: conversa entre amigas, nunca corporativo
- Usar: "pra", "tô", "né", "gente", "nossa"
- Evitar: termos técnicos, anglicismos desnecessários, tom formal

## Nomenclatura de Arquivos

- Tasks: `hm-{agente}-{verbo}-{substantivo}.md`
- Agents: `hm-{nome-do-papel}.md`
- Workflows: `{nome-do-fluxo}.yaml`
- Templates: `{tipo}-template.md`
- Data: `{entidade}.yaml`

## Estrutura de Roteiros

- Sempre com timecodes
- Sempre com notas de interpretação
- Produto mencionado máximo 2x por peça
- Nenhuma promessa médica

## Saídas de Agentes

- Sempre usar o formato de output definido no agente
- Headers com linha separadora (━━━)
- Veredictos em MAIÚSCULAS: APROVADO / REVISAR / REPROVAR
- Scores sempre em formato XX/100 ou XX/10

## Dados Sensíveis

- Nenhum dado pessoal de clientes no repositório
- Depoimentos: sempre anonimizados ou com autorização documentada
- Preços e links: manter em `herbcitrum-product.yaml`, nunca hardcoded em templates
