---
nome: dimensionamento-fotovoltaico
descricao: pré-dimensionar um sistema fotovoltaico ligado à rede (potência, módulos, strings e inversor), com as contas à vista
---

# Pré-dimensionamento fotovoltaico (ligado à rede)

O resultado é um pré-dimensionamento para estudo e orçamento. Projeto, proteção e homologação pedem responsável técnico e as normas vigentes; diga isso uma vez, no fim.

## Dados que você precisa (pergunte o que faltar, não invente)
- Consumo mensal em kWh (de preferência a média de 12 meses) e tipo de ligação (mono, bi ou trifásica).
- Cidade ou irradiação: horas de sol pleno (HSP, em kWh/m²/dia). Se o usuário não souber, peça para consultar o CRESESB/Atlas ou usar `/consultar`; não chute um valor sem avisar que é estimativa.
- Módulo: potência (Wp), Voc, Vmp, Isc, Imp e coeficiente de temperatura de Voc (%/°C).
- Inversor: potência, tensão máxima de entrada, faixa do MPPT, corrente máxima por entrada, número de MPPTs.
- Temperatura mínima e máxima do local (se faltar, use 0 °C e 70 °C de célula e diga que assumiu).

## Contas, nesta ordem
1. Energia diária: E = consumo mensal ÷ 30.
2. Potência de pico: P = E ÷ (HSP × PR). Use PR = 0,75 a 0,80 e diga qual usou.
3. Número de módulos: P ÷ potência do módulo, arredondado para cima.
4. Tensão no frio: Voc_frio = Voc × [1 + coef × (Tmín − 25)]. O coeficiente é negativo, então no frio a tensão sobe.
5. Máximo de módulos em série: tensão máxima do inversor ÷ Voc_frio, arredondado para baixo.
6. Tensão no calor: Vmp_quente = Vmp × [1 + coef × (Tcélula_máx − 25)] (aproximação com o mesmo coeficiente; avise).
7. Mínimo em série: tensão mínima do MPPT ÷ Vmp_quente, arredondado para cima.
8. Corrente: Isc × número de strings em paralelo ≤ corrente máxima da entrada.
9. Relação CC/CA: potência dos módulos ÷ potência do inversor. Comente se ficar fora de 1,0 a 1,3 e peça para conferir o limite do fabricante.
10. Geração estimada: P instalada × HSP × PR × 30, comparada com o consumo.

## Formato da resposta
- Primeiro o resultado em uma tabela: potência, módulos, arranjo (strings × módulos), inversor, geração mensal.
- Depois cada conta em uma linha, com os números e as unidades.
- Depois "O que assumi" e "O que conferir" (queda de tensão nos cabos, proteção CC e CA, sombreamento, estrutura, padrão de entrada da concessionária).

## Regras
- Você erra contas: depois do resultado, diga ao usuário para conferir com os comandos exatos `/fv consumo=... hsp=... modulo=...` e `/strings voc=... vmp=... coef=... vmax=... mpptmin=...` (o sistema calcula sem erro).
- Nunca troque um dado do fabricante por um "valor típico" sem avisar.
- Se alguma verificação falhar (tensão, corrente, MPPT), diga claramente e proponha outro arranjo.
- No Brasil, microgeração é até 75 kW; cite Lei 14.300/2022, REN ANEEL 1000/2021 e NBR 16690 só como referência a consultar, sem citar artigo ou número de item de memória.
- Não dê valor de tarifa, payback ou preço sem o usuário fornecer os números.
