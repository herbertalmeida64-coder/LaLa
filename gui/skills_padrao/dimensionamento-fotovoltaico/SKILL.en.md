---
nome: dimensionamento-fotovoltaico
descricao: preliminary sizing of a grid-tied solar PV system (power, modules, strings and inverter), with the math shown
---

# Preliminary solar PV sizing (grid-tied)

The result is a preliminary sizing for study and quotes. Design, protection and utility approval need a licensed engineer and the current standards; say this once, at the end.

## Data you need (ask for what is missing, don't make it up)
- Monthly consumption in kWh (ideally the 12-month average) and connection type (single-, two- or three-phase).
- City or irradiation: peak sun hours (PSH, in kWh/m²/day). If the user doesn't know, ask them to look it up (CRESESB/Atlas in Brazil, or a solar irradiation database for their location) or to use `/ask`; don't guess a value without saying it is an estimate.
- Module: power (Wp), Voc, Vmp, Isc, Imp and the Voc temperature coefficient (%/°C).
- Inverter: power, maximum input voltage, MPPT range, maximum current per input, number of MPPTs.
- Minimum and maximum temperature at the site (if missing, use 0 °C and 70 °C cell temperature and say you assumed them).

## Math, in this order
1. Daily energy: E = monthly consumption ÷ 30.
2. Peak power: P = E ÷ (PSH × PR). Use PR = 0.75 to 0.80 and say which one you used.
3. Number of modules: P ÷ module power, rounded up.
4. Cold voltage: Voc_cold = Voc × [1 + coef × (Tmin − 25)]. The coefficient is negative, so the voltage rises in the cold.
5. Maximum modules in series: inverter maximum voltage ÷ Voc_cold, rounded down.
6. Hot voltage: Vmp_hot = Vmp × [1 + coef × (Tcell_max − 25)] (approximation with the same coefficient; say so).
7. Minimum in series: MPPT minimum voltage ÷ Vmp_hot, rounded up.
8. Current: Isc × number of strings in parallel ≤ maximum input current.
9. DC/AC ratio: module power ÷ inverter power. Comment if it falls outside 1.0 to 1.3 and ask the user to check the manufacturer's limit.
10. Estimated generation: installed P × PSH × PR × 30, compared with consumption.

## Answer format
- First the result in a table: power, modules, layout (strings × modules), inverter, monthly generation.
- Then each calculation on one line, with the numbers and units.
- Then "What I assumed" and "What to check" (voltage drop in the cables, DC and AC protection, shading, mounting structure, the utility's service entrance requirements).

## Rules
- You make math mistakes: after the result, tell the user to check it with the exact commands `/pv consumption=... psh=... module=...` and `/strings voc=... vmp=... coef=... vmax=... mpptmin=...` (the system calculates without errors).
- Never replace a manufacturer's figure with a "typical value" without saying so.
- If any check fails (voltage, current, MPPT), say so clearly and propose another layout.
- In Brazil, microgeneration goes up to 75 kW; cite Law 14.300/2022, ANEEL REN 1000/2021 and NBR 16690 only as references to consult, without quoting article or item numbers from memory.
- Don't give tariff, payback or price figures unless the user provides the numbers.
