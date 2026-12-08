# A Cryptol model of the ICD's F1 server

**Status**: Working notes  
**Version**: 0.1.0  
**Date**: 2026-12-08  
**Project**: NDIST 2026 PQ-TFTP demonstrator  

---

[`F1Server.cry`](F1Server.cry) is the F1 transfer machine on the server side (responder), for transfers without options, in two profiles:

* **`rfc`**: RFC 1350 with RFC 1123 §4.2.  Z3 proves that it behaves exactly as [`RFCServer.cry`](RFCServer.cry) does, in every state and on every input that model has (`rfc_profile_is_RFCServer`).
* **`icd rmax`**: the ICD, from `03-requirements.md` PQT-REQ-201 to 216 and `06-design.md` D-F1-1 to D-F1-5 and D-F1-8, with `retransmit_max` = `rmax` (PQT-PAR-06).

## Where the ICD departs from the RFCs

Each departure is one field of the profile, so every difference between the two standards is named and cited in one place:

| Profile field | RFC profile | ICD profile | Source |
|---|---|---|---|
| `retryMax` | 3 | a parameter; reference value 5 | PQT-PAR-06, PQT-SC-208.3 |
| `abandonError` | give up silently | ERROR 0, then *abandoned* | PQT-REQ-208, 212 |
| `octetOnly` | octet and netascii (RFC 1123 §4.2.2.1: MUST) | octet only, others ERROR 4 | D-F1-4 check 3, D-F1-5 |
| `ignoreUnexpected` | a packet delay or duplication cannot explain ends the transfer (RFC 1350 §2) | a packet no row names is ignored | D-F1-1, D-F1-2 |
| `blockCeiling` | block numbers wrap | a full block 65535 is refused with ERROR 3 | PQT-REQ-211, D-F1-8 |

Behaviour that is the same in both, and so is not a profile field: the wrong-TID reply (PQT-REQ-202), a received ERROR (PQT-REQ-204), the duplicate-ACK rule (PQT-REQ-206), re-acknowledging a duplicate DATA (PQT-REQ-207), and the dally (PQT-REQ-209).  The model also gives every ERROR its code from D-F1-5, and handles a malformed datagram (ERROR 4, but ignored while dallying, D-F1-2).

Not modelled: options and the OACK, timer durations and backoff (D-F1-3), the size ceiling `tsize_max` (D-F1-8), CANCEL, the initiator role, and the C API's two-call fetch.

## What is proved

All by Z3, for every block number and retry count; the ones marked † for every `retransmit_max` too.

| Property | Criterion | Says |
|---|---|---|
| `rfc_profile_is_RFCServer` | — | the `rfc` profile is the earlier RFC model |
| `icd_sc_203_1` | PQT-SC-203.1 | an option-free WRQ is answered by ACK 0 |
| `icd_mode_refused` | D-F1-4, D-F1-5 | any mode but octet gets ERROR 4 and starts nothing |
| `icd_sc_206_1` | PQT-SC-206.1 | any ACK but the expected one changes nothing and sends nothing |
| `icd_sc_207_1` | PQT-SC-207.1 | a duplicate DATA gets the previous ACK again |
| `icd_sc_208_2` † | PQT-SC-208.2, 212.2 | exhausted retries send ERROR 0 and end *abandoned*, never *aborted* |
| `icd_sc_208_3` † | PQT-SC-208.3 | with retries left, a timeout resends |
| `icd_sc_209_1`, `_2`, `_3` | PQT-SC-209.1–3 | the dally: re-ACK, complete on the timer, abort on a storage failure |
| `icd_sc_204_1` | PQT-SC-204.1 | a received ERROR sends nothing and ends the transfer |
| `icd_sc_202_2` | PQT-SC-202.2 | a foreign datagram gets ERROR 5 and changes nothing |
| `icd_d_f1_2` | D-F1-2 | DATA at a sender and ACK at a receiver are ignored |
| `icd_valid_init`, `icd_valid_inductive` † | — | an invariant of every reachable state (below) |
| `icd_sc_211_1` | PQT-SC-211.1 | no DATA or ACK carries a block number reached by wrapping |
| `icd_sc_212_1` | PQT-SC-212.1 | once ended, nothing is sent and nothing changes |
| `icd_run_lockstep` | PQT-REQ-210, PQT-SC-212.1 | over every run of 5 inputs: DATA never runs ahead of the ACKs, and nothing is sent after the end |

**The invariant, and what proving it found.**  PQT-SC-211.1 first failed: Z3 found a sender with a full block 65535 outstanding, whose next ACK would send DATA 0.  No run reaches that state, because the block ceiling refuses a full block 65535 before it is sent; but a property stated over all states cannot know that.  The fix is the usual one: `valid` describes the reachable states, `icd_valid_inductive` proves that no step leaves them, and the property is stated over them.  The invariant says, in effect, that the ceiling works: a sender's block passes 65534 only as the final block, and a receiver acknowledges block 65535 only when it is final.  The same proof fails for the `rfc` profile, whose block numbers wrap, as RFC 1350 leaves them free to.

`icd_run_lockstep` is the one property over runs rather than single steps, the kind recommended in `rfc-vs-dayone.md` because it is harder to satisfy by restating the code.

## Against the F1 traces

`python3 run-traces.py` now runs three models on the 12 in-scope traces, the ICD model with each trace's own `retransmit_max`, and compares ERROR codes for it as well:

| Trace | RFC model | ICD model | Day-one model |
|---|---|---|---|
| 002 duplicate ACK, no retransmission | agrees | agrees | disagrees |
| 003 *reject*: a sender that resends | agrees | agrees | disagrees |
| 015 retries exhausted: ERROR 0, abandoned | disagrees | **agrees** | disagrees |
| 017 ERROR from the peer | agrees | agrees | cannot say |
| 020 mode `OCTET` | agrees | agrees | agrees |
| 021 netascii refused, ERROR 4 | disagrees | **agrees** | disagrees |
| 022 mail refused, ERROR 4 | agrees | agrees | cannot say |
| 023 a write, with dally | agrees | agrees | disagrees |
| 033 cancelled timer | agrees | agrees | agrees |
| 037 source failure, driver's code | agrees | agrees | cannot say |
| 040 missing file, ERROR 1 | agrees | agrees | cannot say |
| 041 DATA_READY out of turn | agrees | agrees | agrees |

**The ICD model agrees with all 12**, error codes included.  The two traces the RFC model failed are exactly the two places among these traces where the ICD departs from the RFCs.

## What this changes in the earlier findings

D-F1-2 answers a question the earlier notes left to interpretation.  RFC 1350 §2 says a packet that "cannot be explained by a delay or duplication" is an error; the ICD instead **ignores** a well-formed packet that no row names: DATA at a sender, ACK at a receiver, and ACKs or DATA from the future.  So:

* **Rows 8 and 14 of `comparison.md`** (unexplainable packets, packets of the wrong direction) are findings against the day-one model only by the RFC reading.  **By the ICD, the day-one model's "ignore" is right**, and the RFC model's abort is what departs.
* The rest of the findings stand, and the ICD model confirms them: the duplicate-ACK resend (PQT-REQ-206), the missing final ACK and dally (PQT-REQ-209), the missing received-ERROR, refusal and local-failure events, and the abandoned outcome (PQT-REQ-208, 212).

## Limits

* One reader wrote this model and its properties from the ICD, as one reader wrote the RFC model.  The traces are the independent check, and they cover 12 of the 78 F1 traces.
* The properties are proved against this model; they are as good as their statement of the criteria.  Each cites the criterion it states, so a reader can check the statement against the ICD's words.
* Not checked by any trace: block 65535 and the ceiling, a foreign datagram at the server, a malformed datagram, an ERROR during the dally.  The proofs cover these; a trace for each would be an independent check, and a contribution to the corpus.

<!--
Local Variables:
auto-fill-function: nil
End:
-->
