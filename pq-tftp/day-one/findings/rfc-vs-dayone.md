# The RFC model against the day-one model, and against the hand comparison

**Status**: Working notes  
**Version**: 0.1.0  
**Date**: 2026-12-08  
**Project**: NDIST 2026 PQ-TFTP demonstrator  

---

> **Update.**  The ICD settles rows 8 and 14 the other way: D-F1-2 ignores a well-formed packet that no state expects, where this table read RFC 1350 §2 as ending the transfer.  By the ICD, the day-one model's handling of those packets is right.  See [`icd-model.md`](icd-model.md).

Three steps, each checking the one before:

1. [`RFCServer.cry`](RFCServer.cry): an executable server model written from RFC 1350 and RFC 1123 §4.2.3.  Its inputs are packets (kind, block number, short or full, source TID, request granted), so the model itself decides what is expected, a duplicate, an old delayed packet, or unexplainable.  Eleven properties stated from the RFC text all prove against it, which is as circular as the day-one proofs: one reader wrote both.
2. [`Compare.cry`](Compare.cry): runs both models side by side.  For each state and packet of the RFC model it picks the day-one event that fits best (reading the day-one model charitably), maps the RFC state onto the day-one state, steps both, and classifies the result.
3. This note: what the mechanical comparison says about each row of the hand comparison, [`comparison.md`](comparison.md).

## What the mechanical comparison found

Over 22 representative states and 224 packets each, 4,928 cases:

| Result | Cases | Meaning |
|---|---:|---|
| Agree | 2,984 | Same action, same next state |
| Action differs | 496 | The two servers send different things |
| Give-up variance | 256 | Retries exhausted: the RFC model ends silently, the day-one model sends ERROR.  RFC 1350 allows either; not a finding against RFC 1350 |
| Inexpressible | 1,192 | No day-one event fits the packet: the day-one model is silent, not wrong |

Z3 checked the following for every 16-bit block number and every retry count, not only the samples:

* `agree_expected_ack`, `agree_expected_data`: **Q.E.D.**  The ordinary lock step, an expected ACK in a read and an expected DATA in a write, agrees everywhere.
* `agree_where_expressible`: **refuted.**  Counterexample: a dallying server whose dally timer ends.  The RFC model completes; the day-one model is already in Done and does nothing.

The disagreements, grouped:

| Situation | RFC model | Day-one model |
|---|---|---|
| Read, duplicate ACK (blk−1) | no action | **resend DATA** |
| Read, any DATA from the client | ERROR, abort | ignored |
| Write, any ACK from the client | ERROR, abort | ignored |
| Write, short final DATA | **ACK it**, dally | complete, **no final ACK sent** |
| Write, DATA two behind (blk−1) | ignored as an old delayed packet | resend ACK |
| Write, final DATA again after the final ACK | resend final ACK | ignored (already Done) |
| Write, dally timer ends | complete | nothing to do |
| Write, packet from a wrong TID while dallying | ERROR to that source | ignored (already Done) |
| Read, ACK for a block not yet sent; write, DATA from the future | ERROR, abort | inexpressible |
| ERROR received; local failure; refused request | abort, or ERROR and no transfer | inexpressible |

## The hand comparison, row by row

| Row in `comparison.md` | Mechanical result |
|---|---|
| 1. Duplicate ACK resends | **Confirmed**, in every sampled read state, both full and final block |
| 2. Duplicate DATA re-ACKed | **Confirmed agree** |
| 3. Completion at any time | **Half confirmed, and sharpened.**  A write completes without ever sending the final ACK, which the hand table did not say.  That the day-one model accepts `Complete` *at any time* is outside this method: see "Limits" |
| 4. No dally | **Confirmed**: four distinct disagreements, all in the dally state |
| 5. Final-block timeout is an error | Shows only as give-up variance.  RFC 1350 allows it; it is a finding against the ICD's PQT-REQ-212, not against the RFC |
| 6. ERROR received | **Confirmed** inexpressible |
| 7. Requests always granted | **Confirmed** inexpressible |
| 8. Unexplainable packets | **Confirmed** inexpressible: ACK for an unsent block, DATA from the future |
| 9. Wrong TID | **Confirmed agree** in active states.  New: the day-one model has no state in which to do it while dallying |
| 10. Timeout with retries left | **Confirmed agree** |
| 11. Timeout with none left | Give-up variance, as row 5 |
| 12. WRQ answered with ACK 0 | **Not testable**: day-one actions carry no block number |
| 13. 4-bit block wrap | **Not detectable**: mapping 16-bit blocks onto 4 bits wraps both models the same way, so they agree.  Remains a finding against PQT-REQ-211, by inspection |
| 14. Packet of the wrong direction ignored | Disagreement **reproduced**, but not independently: the hand table and the RFC model share one reading of RFC 1350 §2 |
| 15. Terminal states | **Confirmed agree**, apart from the dally |

Not in the hand table:

* **The final ACK of a write is never sent** (row 3, sharpened).  On the short final DATA the day-one model completes without acknowledging it, so the client, which by RFC 1350 §6 "must retransmit it until the packet is acknowledged", is never answered.
* **Local failure** (disk full, file unreadable; RFC 1350 §2) is inexpressible.
* **A choice in the RFC model, not a fault in the day-one model.**  On a DATA older than the last one acknowledged, the RFC model ignores it and the day-one model re-ACKs.  RFC 1123 §4.2.3.1 says a receiver's resent ACK "will never cause any action", so both are allowed.  The comparison flags it; the RFC does not decide it.

## Limits of the method

* **One direction only.**  Every case starts from an RFC-model input and asks what the day-one model does with it.  Day-one behaviour that has no RFC input, such as `Complete` arriving in the middle of a transfer, is never exercised.  Comparing in the other direction would need a mapping from day-one events back to packets, which for `Complete` does not exist: that absence is itself the finding.
* **The mapping is a judgment.**  `toDay` reads the day-one model charitably, for example taking `Complete` as the ACK of the final block.  A different mapping would move cases between "action differs" and "inexpressible", but not into "agree".
* **Abstraction hides what it maps away**: 4-bit blocks (row 13), the block number of an ACK (row 12), and all timing (adaptive backoff, RFC 1123 §4.2.3.2).
* **One reader.**  The RFC model, its properties and the hand comparison all come from one reading of the RFCs.  Where they agree (row 14 above all) that is consistency, not independent confirmation.  The F1 traces in `../../traces/corpus/` would be an independent check of the RFC model.

<!--
Local Variables:
auto-fill-function: nil
End:
-->
