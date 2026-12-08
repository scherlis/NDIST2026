# Findings on the day-one model

**Status**: Working notes  
**Version**: 0.1.0  
**Date**: 2026-12-08  
**Project**: NDIST 2026 PQ-TFTP demonstrator  

---

A first pass at the red team's task in [`../README.md`](../README.md): compare `ServerFSM.cry` with RFC 1350 and RFC 1123 §4.2, and find where it is wrong.

| File | What it is |
|---|---|
| [`comparison.md`](comparison.md) | The model against the RFC, state by state and transition by transition, with the `PQT-REQ` each difference breaks |
| [`serverfsm-model.mmd`](serverfsm-model.mmd) | State diagram of the model, drawn from Cryptol's evaluation of `step` (see `Enum.cry`) |
| [`serverfsm-rfc.mmd`](serverfsm-rfc.mmd) | State diagram of a TFTP server drawn from RFC 1350 §§2, 4, 6, 7 and RFC 1123 §4.2.3 only, each arrow citing its section |
| [`RFC.cry`](RFC.cry) | A property stated from RFC 1123 §4.2.3.1 rather than from the model.  Z3 refutes it |
| [`Enum.cry`](Enum.cry) | Evaluates `step` over every phase and event; the source of the model diagram |
| [`RFCServer.cry`](RFCServer.cry) | An executable server model written from RFC 1350 and RFC 1123 §4.2.3, with eleven properties from the RFC text |
| [`Compare.cry`](Compare.cry) | Runs the day-one model and the RFC model side by side and classifies every difference |
| [`rfc-vs-dayone.md`](rfc-vs-dayone.md) | What that comparison found, and what it says about each row of `comparison.md` |
| [`traces.md`](traces.md) | Both models run against the 12 F1 traces in their scope: an independent check |
| [`run-traces.py`](run-traces.py), [`TraceRun.cry`](TraceRun.cry) | The harness: `python3 run-traces.py`, with `cryptol` on the PATH |
| [`F1Server.cry`](F1Server.cry) | The F1 server in two profiles, RFC and ICD, with properties from the ICD's criteria |
| [`icd-model.md`](icd-model.md) | The ICD model: where the ICD departs from the RFCs, what is proved, and all 12 traces passing |

## Running them

From this directory, with Cryptol 3.6.0 and Z3 4.8.14 (the NDIST server's versions):

```bash
CRYPTOLPATH=.. cryptol RFC.cry
```

Then `:prove prop_rfc_dup_ack_no_resend`, which gives the counterexample `blk = 0, r = 0`.  For the transition table, load `Enum.cry` the same way and evaluate `table`.

## Status of the findings

Only row 1 of `comparison.md` (a duplicate ACK triggers a resend, against RFC 1123 §4.2.3.1 and PQT-REQ-206) is confirmed by a refuted property.  The other rows come from comparing the two diagrams.  Rows 3, 8 and 14 rest on a reading of RFC 1350 §2's "a packet which cannot be explained by a delay or duplication in the network", and should be checked against that text.

<!--
Local Variables:
auto-fill-function: nil
End:
-->
