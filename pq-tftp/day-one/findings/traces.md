# Both models against the F1 traces

**Status**: Working notes  
**Version**: 0.1.0  
**Date**: 2026-12-08  
**Project**: NDIST 2026 PQ-TFTP demonstrator  

---

> **Update.**  `run-traces.py` now also runs the ICD model, which agrees with all 12 traces: see [`icd-model.md`](icd-model.md).

The traces in [`../../traces/corpus/`](../../traces/corpus/) were written by the exercise's authors against the ICD, independently of either model and of the comparisons in this folder.  They are the first check here that does not rest on one reader's reading of the RFCs.

`run-traces.py` translates each trace into model inputs, runs both models through [`TraceRun.cry`](TraceRun.cry), and compares what each sends and how each ends with what the trace requires.  Its docstring lists every judgment the translation makes.

## Scope

Of the 78 F1 traces, **12 are in scope**: the server side (responder) of a transfer without options.  The other 66 are outside both models: 37 drive a client (initiator), 13 the request decision and 12 the OACK check as functions of their own, and the rest use options.  So both models speak to about one F1 trace in six.

## Results

| Trace | Verdict | What it tests | RFC model | Day-one model |
|---|---|---|---|---|
| 002 | accept | A duplicate ACK causes no retransmission | agrees | **disagrees**: resends DATA 2 at step 5 |
| 003 | reject | A sender that resends on a duplicate ACK | agrees: it differs at the faulty step | **disagrees**: does exactly what the trace forbids |
| 015 | accept | Retries exhausted: ERROR 0, abandoned | **disagrees** | **disagrees** |
| 017 | accept | An ERROR from the peer ends the transfer | agrees | cannot say: no event for it |
| 020 | accept | Mode `OCTET` in capitals | agrees | agrees |
| 021 | accept | Mode netascii refused with ERROR 4 | **disagrees** | **disagrees** |
| 022 | accept | Mode mail refused with ERROR 4 | agrees | cannot say: no refusal |
| 023 | accept | A write: ACK 0, each DATA ACKed, dally, completed | agrees | **disagrees**: no ACK for the final DATA, and no dally |
| 033 | accept | A cancelled timer does not fire | agrees | agrees |
| 037 | accept | A source failure ends the transfer aborted | agrees | cannot say: no event for it |
| 040 | accept | A missing file refused with ERROR 1 | agrees | cannot say: no refusal |
| 041 | accept | DATA_READY out of turn refused by the C API | agrees | agrees |

**RFC model: agrees with 10 of 12.**  **Day-one model: agrees with 3, disagrees with 5, cannot say on 4.**

## What this settles

* **The duplicate-ACK finding is confirmed independently.**  Traces 002 and 003 were written for exactly this case (RFC 1123 §4.2.3.1, PQT-REQ-206).  The day-one model fails the accept trace and passes the reject trace: it behaves as the faulty sender that 003 describes.
* **The missing final ACK is confirmed independently.**  Trace 023 requires the server to ACK the short final block 3 and then dally; the day-one model completes without sending ACK 3.  This was the new finding of `rfc-vs-dayone.md`, which until now rested only on the mechanical comparison.
* **Received ERROR, refused requests and local failure** (017, 022, 037, 040): the RFC model handles them as the traces require; the day-one model has no input for any of them.  Its 14 proofs say nothing about these cases because its event set cannot describe them.

## Where the RFC model disagrees, and why

Both disagreements are places where **the ICD deliberately goes beyond the RFCs**.  The RFC model follows the RFCs; the traces test the ICD.

* **015, giving up.**  The trace sends ERROR 0 and ends *abandoned* after `retransmit_max` = 2 retransmissions.  The RFC model has a fixed limit of 3, so it is still resending at step 4; and when it does give up, it sends nothing, which RFC 1350 allows but PQT-REQ-208 does not.  Two differences: a parameter the model fixes, and an ICD requirement beyond the RFC.
* **021, netascii.**  RFC 1123 §4.2.2.1 lists netascii as a mode a server MUST support; the ICD refuses it with ERROR 4.  The RFC model serves the file.  The trace and the model are each right by their own standard.

The day-one model disagrees with 015 and 021 for the same reasons, so neither counts against it specifically.

## Limits

* **The translation is a judgment.**  The C interface fetches each block in two calls (REQUEST_DATA, then DATA_READY), arms timers by generation, and reports error codes.  The models have none of these, so the harness folds the two-call fetch into one step, uses the trace's own timer actions to tell a live timeout from a stale one, and compares only the kind of packet sent, its block, and the outcome.  Steps it does not run are listed in its output with the reason.
* **Accept traces show what must happen; agreeing with all of them does not make a model right.**  Twelve traces exercise a small part of the server's behaviour: nothing here tests block-number exhaustion, a wrong-TID packet at the server, or the dally being cut short by a received ERROR.
* **The day-one model is run through the RFC model's classification** (`Compare.cry`, `toDay`), as in the mechanical comparison: where its verdict is "agrees", it agrees under that charitable reading.

<!--
Local Variables:
auto-fill-function: nil
End:
-->
