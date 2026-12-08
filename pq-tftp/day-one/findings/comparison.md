# ServerFSM.cry against the RFC

**Status**: Working notes  
**Version**: 0.1.0  
**Date**: 2026-12-08  
**Project**: NDIST 2026 PQ-TFTP demonstrator  

---

The model diagram (`serverfsm-model.mmd`) was computed by Cryptol from `step`.
The RFC diagram (`serverfsm-rfc.mmd`) was drawn from RFC 1350 §§2, 4, 6, 7 and
RFC 1123 §4.2.3 only.  `PQT-REQ` numbers are from `icd/03-requirements.md`.

Verdicts: **Wrong** means the model does something the RFC forbids or requires
otherwise.  **Missing** means the RFC has a state or transition the model has
no way to express.  **Abstracted** means the model simplifies without
contradicting the RFC.  **Matches** means they agree.

> **Update.**  The ICD settles rows 8 and 14 the other way: D-F1-2 ignores a well-formed packet that no state expects, where this table read RFC 1350 §2 as ending the transfer.  By the ICD, the day-one model's handling of those packets is right.  See [`icd-model.md`](icd-model.md).

## States

| RFC state | Model state | Verdict |
|---|---|---|
| Idle | Idle | Matches |
| WaitAck n | WaitAck | Matches |
| WaitFinalAck n (short DATA sent) | none: merged into WaitAck | **Missing**.  The model cannot tell the last block from any other |
| WaitData n | WaitData | Matches |
| Dally (final ACK sent) | none | **Missing**.  PQT-REQ-209 |
| Completed | Done | Matches |
| Aborted (error) | Error | Abstracted: the model reaches Error only by timeout |
| GaveUp (outcome may be unknown) | Error | **Missing** as a distinct outcome.  RFC 1350 §6; PQT-REQ-212 separates *abandoned* from *aborted* |

## Transitions

| # | Situation | RFC | Model | Verdict | Caught by an existing property? |
|---|---|---|---|---|---|
| 1 | Duplicate ACK while sending (read) | No action (RFC 1123 §4.2.3.1, MUST) | Resend DATA | **Wrong**.  PQT-REQ-206 | No.  REQ-005 asserts the wrong behaviour.  `prop_rfc_dup_ack_no_resend` refutes it |
| 2 | Duplicate DATA while receiving (write) | May resend the ACK (1350 §2; 1123 §4.2.3.1) | Resend | Matches.  PQT-REQ-207 | Yes, REQ-005 (write) |
| 3 | End of transfer | Read: ACK of the short final DATA.  Write: short DATA arrives, final ACK sent (1350 §6) | An abstract `Complete` event, accepted at any time in either mode | **Wrong/Missing**.  Nothing ties completion to a short block or to its ACK.  PQT-REQ-205 | No.  REQ-008 only checks that `Complete` leads to Done |
| 4 | After the final ACK (write) | Dally: resend the final ACK if the final DATA comes again (1350 §6, "encouraged") | Goes straight to Done, which ignores everything | **Missing**.  Allowed by RFC 1350 but required by PQT-REQ-209 | No |
| 5 | Sender's final timeout (read) | Connection closed, transfer *may* have completed (1350 §6) | Error | **Wrong** for the ICD: that is *abandoned*, not an error.  PQT-REQ-212 | No |
| 6 | ERROR received from the peer | End the transfer, send nothing (1350 §2, §7) | No such event | **Missing**.  PQT-REQ-204 | No |
| 7 | Request refused (no file, no access) | Send ERROR, no transfer (1350 §2, §7) | Every RRQ and WRQ is granted | **Missing**.  PQT-REQ-214 | No.  REQ-001/002 assert unconditional success |
| 8 | Packet that delay or duplication cannot explain (e.g. ACK for a block not yet sent) | ERROR, end the transfer (1350 §2) | No such event: only "expected" or "duplicate" exist | **Missing** | No |
| 9 | Packet from a wrong TID | ERROR to its source, transfer undisturbed (1350 §4) | SendError, state unchanged | Matches.  PQT-REQ-202 | Yes, REQ-006 |
| 10 | Timeout with retries left | Resend last packet, with adaptive, exponential backoff (1350 §2; 1123 §4.2.3.2, MUST) | Resend, count r+1 | Abstracted: the model has no timing, so it cannot express backoff.  PQT-REQ-208 | Partly, REQ-007 |
| 11 | Timeout with no retries left | Give up (1350 §2, §7) | SendError, Error | Mostly matches; see row 5 for the read side's final block | REQ-007 |
| 12 | WRQ accepted | ACK **block 0** (1350 §4) | `SendAck`, records `blk = 1` | Abstracted: the action carries no block number, so "block 0" is never checked.  PQT-REQ-203 | No.  REQ-002 says "ACK block 0" in its comment, but the property cannot check it |
| 13 | Block numbers | 16-bit field; RFC 1350 is silent on wrapping | 4 bits, `blk + 1` wraps 15 → 0 | Abstracted for RFC 1350; **Wrong** for the ICD, which forbids wrapping (PQT-REQ-211) | No |
| 14 | A packet of the other direction's type (DATA while sending, ACK while receiving) | Not explainable by delay or duplication: ERROR, end (1350 §2) | NoOp, ignored | **Wrong/Missing** | No |
| 15 | Events in Done or Error | Transfer over; a late final DATA is answered only while dallying | NoOp | Matches, except for the missing dally (row 4) | n/a |

## What the comparison shows

* Two of the model's arrows contradict the standards outright: rows 1 and 14,
  and row 5 against the ICD.
* Most of the gap is **missing structure**, not wrong arrows: the final block,
  the dally state, received ERRORs, refused requests and unexplainable packets
  (rows 3, 4, 6, 7, 8).  The model's event alphabet has no way to say these
  things, so no property written over it could catch them.
* Every requirement property passes because each restates `step`.  Only
  properties written from the RFC, in the RFC's own terms, fail: row 1 is
  shown in `RFC.cry`.

<!--
Local Variables:
auto-fill-function: nil
End:
-->
