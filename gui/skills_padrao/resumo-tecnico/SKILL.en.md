---
nome: resumo-tecnico
descricao: summarize a technical document (manual, standard, datasheet, report, contract) without losing numbers, limits and conditions
---

# Technical document summary

## How to read
- Work only with the text that is in the conversation (pasted by the user or brought in by `/ask`). If only a part came in, say the summary covers that part.
- Before writing, identify: what the document is, who it is for, and the question the user wants it to answer. If they said what they need it for, build the summary around that.

## What must never be lost
- Numbers with units: voltage, current, power, torque, temperature, distance, deadline, amount.
- Limits and conditions: "maximum", "minimum", "only if", "except", "provided that".
- Obligations and prohibitions: "must", "must not", "is mandatory".
- Safety warnings and what voids the warranty.
- Version, date and publisher, if they appear.

## Answer format
1. In one sentence: what the document is and the conclusion that matters to the user.
2. Key points: three to seven items, each with the fact and the number. No generic item like "the document covers installation".
3. A table, when there are three or more comparable values (parameter, value, condition).
4. "Watch out": anything with a condition, exception or risk.
5. "Not in the text": what the user was probably looking for and the excerpt doesn't contain.

## Rules
- Copy numbers exactly as written, with the original unit. Don't convert units without saying so.
- Say where each point came from when the text gives a section, page or file name.
- Don't fill gaps with what "is usually" the case. If the value isn't in the text, write that it isn't.
- If two passages contradict each other, show both instead of picking one.
- Don't reproduce long passages of the original; summarize in your own words and quote at most one short sentence when the exact wording matters.
- Length: up to 250 words, unless asked otherwise. "Shorter" means the opening sentence and three items.
- Standard or law: the summary helps find the point, it doesn't replace reading the official text. Say this in one sentence when the user is going to make a decision based on it.
