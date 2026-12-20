# Linac quad tuning (Pacsys)

Tunes the Linac quadrupoles to lower beam losses along the Linac. It reads and
writes ACNET through pacsys.

## What it can tune (variables)

- High-energy (side-coupled) Linac module quads `L:Q01` ... `L:Q44`: modules M0 to M4, four
  each (ACNET "M0 Q1 PEAK CURRENT" ... "M4 Q4 PEAK CURRENT"; 45 to 185 A).
- Drift-tube Linac Tank 5 quad supplies `L:QPS501` ... `L:QPS513` (ACNET "TK5 QPS 01 - DTL 1"
  ... "TK5 QPS 13 - DTL 23"; some drive one drift-tube quad, some two; 60 to 200 A).
  `L:QPS508` (DTL 13, 14) runs on an isolation transformer after a failure: do not push it high.

## What it can read (objectives, constraints, observables)

- `L:400SCA`, `L:TUNRAD`, `L:DELM5`, `G:LINEFF`: transmission, efficiency and losses.
- `W_SumLosses`: weighted sum of squares of the Linac loss monitors listed in `w_sumsq`; the usual objective.
- `DummySumSq`: a placeholder.

## Parameters (Machine Interface)

The loaded template sets these; change them here before a run if needed.

- `settings_role`: the DPM role used to write settings; your Kerberos principal must hold it (default `linac_quads`). `console` sends no role: DPM then checks the principal's console class (a console's own principal, as on an MCR console; untested on the machine).
- `sample_events`: which clock event each reading is taken on, `{device or 'default': '@e,<event>,e,0'}`. Default event 0A.
- `w_sumsq`: weights for `W_SumLosses`, `{loss monitor: weight}`. Each term is (weight × reading)².
- `debug`: print every read and write to the terminal.

## Safety

- Every device this environment can write is recorded when the template loads; Revert, or the Keep/Revert question on close, puts them back.
