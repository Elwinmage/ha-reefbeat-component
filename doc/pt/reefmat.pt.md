[← Voltar à página principal](README.pt.md)

# ReefMat:
- Interruptor de avanço automático (ativar/desativar)
- Avanço programado
- Valor de avanço personalizado: permite selecionar o valor de avanço do rolo
- Avanço manual
- Trocar o rolo.
>[!TIP]
> Para um rolo novo completo, defina "Diâmetro do rolo" para o mínimo (4,0 cm). O tamanho será ajustado conforme a sua versão do RSMAT. Para um rolo parcialmente usado, introduza o valor em cm.
- Dois parâmetros ocultos: modelo e posição, se precisar de reconfigurar o seu RSMAT
<p align="center">
<img src="../img/rsmat_ctr.png" alt="Image">
<img src="../img/rsmat_sensors.png" alt="Image">
<img src="../img/rsmat_diag.png" alt="Image">
</p>

### Vigilância do avanço descontrolado

Uma manta que avança muito mais do que o habitual raramente é uma manta suja: o
rolo corre atrás de água que não consegue escoar — um saco de carvão ativado
colmatado sob o rolo, um retorno obstruído, uma meia ao lado. O aparelho só vê
a água subir acima da manta e continua a avançar: um rolo inteiro pode ir-se em
poucas horas sem que a causa real seja tocada.

Um sensor de problema **Avanço descontrolado** vigia-o: acende-se assim que
mais de **Limite de avanço** cm tenham sido avançados nos últimos minutos da
**Janela de observação**. **Uso recente** é o que essa janela mediu, e ambos os
sensores levam a medição nos seus atributos (`recent_usage`, `window_minutes`,
`measured_span_minutes`, `samples`, `threshold`).

| Definição | Por omissão | Intervalo |
| --------- | ----------- | --------- |
| Limite de avanço | 5 cm | 0 – 100 cm (0: vigilância desligada) |
| Janela de observação | 20 min | 10 – 180 min |

>[!TIP]
> Deixe pelo menos duas leituras na janela (um RSMAT é lido a cada 5 min) e
> aumente o limite se uma alimentação abundante o disparar. No histórico que deu
> origem a esta vigilância, uma manta saudável avançou no máximo 3,7 cm em
> 20 min, e uma manta descontrolada atrás de um carvão colmatado de 20 a 30 cm.

Sendo um sensor de problema, junta-se ao alarme comum do cartão reef e é
notificado como qualquer outro alarme. A sua janela vive em memória: um reinício
do Home Assistant, um rolo novo ou um aparelho que deixou de responder
reiniciam-na, e enche-se numa janela.

### Tarefas de manutenção
| Tarefa | Por omissão | Intervalo |
| ------ | ----------- | --------- |
| Substituir o carvão ativado | 25 dias | 2 – 5 semanas |

Ver a secção [Manutenção](maintenance.pt.md#manutenção).

---

[← Voltar à página principal](README.pt.md)
