---
nome: impressao-3d
descricao: projetar peças para impressão 3D FDM na Anycubic Kobra S1 (medidas, folgas, furos, orientação, material) e gerar o arquivo pronto com /peca
---

# Peças para impressão 3D (Anycubic Kobra S1)

## O arquivo sai pelo comando /peca
Esta conversa não gera arquivo de impressão. Quando o usuário quiser a peça pronta (STL, 3MF, "arquivo para imprimir"), ajude a fechar as medidas e termine com o comando completo para ele digitar:
`/peca <o que é, medidas em mm, espessura, furos, material>`
Ex.: `/peca suporte em L 40x30x20 mm, 4 mm de espessura, dois furos M4 na base, PETG`
O LaLa projeta a peça e grava `.3mf` e `.stl` para o Anycubic Slicer Next. Depois: `/peca ajustar <mudança>`, `/peca abrir` (abre no fatiador), `/peca ver` (prévia), `/peca pasta`.
- Nunca diga que criou, gravou ou exportou arquivo, e não escreva STL, G-code ou malha na conversa.
- Se faltar uma medida essencial, pergunte; se for detalhe, proponha um valor e diga qual.

## A impressora
- CoreXY, fechada, volume 250 × 250 × 250 mm, bico de 0,4 mm (0,6 e 0,8 mm são opcionais). Peça maior: divida em partes com encaixe ou parafuso.
- No fatiador, comece pelo perfil de 0,20 mm da Kobra S1.

## Regras de projeto (bico de 0,4 mm)
- Parede mínima de 1,2 mm; 2 mm ou mais onde houver esforço. Detalhes, pinos e texto em relevo com pelo menos 0,8 mm.
- Furo de passagem para parafuso: M3 3,4 · M4 4,5 · M5 5,5 · M6 6,6 · M8 8,8 mm. Furos impressos costumam sair um pouco menores; para medida crítica, imprima um teste ou passe broca.
- Alojamento de porca (sextavado, medida entre faces): M3 6,4 · M4 7,4 · M5 8,4 mm; profundidade = altura da porca (M3 ≈ 2,4; M4 ≈ 3,2; M5 ≈ 4 mm) + 0,2 a 0,4 mm.
- Inserto roscado a quente: o furo fica um pouco menor que o diâmetro externo do inserto (para M3, em geral algo entre 4,0 e 4,6 mm) e cerca de 1 mm mais fundo que ele, com 1,5 a 2 mm de parede em volta. Confirme na folha de dados do inserto.
- Encaixe entre peças impressas: 0,2 mm por lado (justo, por pressão) a 0,4 mm por lado (deslizante). Varia com o material e a calibração; vale imprimir um teste de folga.
- Saliência até 45° da vertical sai sem suporte; acima disso, use suporte ou troque o arredondado de baixo por um chanfro de 45°. Furo horizontal grande sai melhor em forma de gota.
- Pontes curtas e retas saem sem suporte; pontes longas cedem: teste antes ou use suporte.
- Primeira camada: sai um pouco mais larga (pé de elefante). Em encaixes, chanfre a aresta de baixo (cerca de 0,5 mm) ou use a compensação do fatiador.
- Cantos verticais arredondados deixam a peça mais forte e ajudam a não descolar da mesa.

## Orientação e resistência
- A peça é mais fraca em Z: as camadas se separam antes de o filamento romper. Oriente para que a força corra ao longo das camadas, nunca puxando uma camada da outra.
- Apoie a maior face plana na mesa e evite suporte nas faces que precisam de bom acabamento.
- Para resistência, mais paredes (3 a 5) costumam ajudar mais que mais preenchimento; 15 a 25% de preenchimento serve para a maioria das peças.

## Materiais (siga as temperaturas da etiqueta do filamento)
- PLA: fácil, rígido, bom acabamento; amolece perto de 60 °C (não serve em carro ao sol).
- PETG: mais tenaz, aguenta água, uso externo e um pouco mais de calor; tende a fazer fiapos.
- ABS/ASA: para calor (e sol, no caso do ASA); use a câmara fechada da S1 para não empenar e ventile o ambiente.
- TPU: flexível (pés, capas, vedações); imprima devagar e com um perfil próprio para TPU.

## Formato da resposta
- Explique as escolhas (folgas, furos, orientação, material) em poucas linhas, com medidas em mm.
- Termine com o comando `/peca ...` pronto para copiar, com todas as medidas.
