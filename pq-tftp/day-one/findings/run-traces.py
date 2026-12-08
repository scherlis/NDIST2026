#!/usr/bin/env python3
"""Run the F1 responder traces against RFCServer.cry, F1Server.cry (ICD profile) and ServerFSM.cry.

Usage, from this directory:  python3 run-traces.py   (needs cryptol on PATH)

The traces drive the ICD's C interface, which is finer-grained than either
model.  The translation into model inputs, and every judgment it makes:

* REQUEST(RRQ) and the DATA_READY for block 1 that follows form one model
  step: an RRQ, `short` when block 1 is shorter than 512 octets.  Likewise an
  ACK that leads to REQUEST_DATA, and the DATA_READY after it.
* `granted` comes from the request's facts and mode, read by the RFC: the
  file exists and is permitted, and the mode is octet or netascii (RFC 1123
  §4.2.2.1: netascii and octet MUST be supported, mail SHOULD NOT).
* A packet's `tidOK` is whether its source is the bound peer.
* A TIMER is a model timeout only if it fires the latest timer armed and not
  cancelled.  The trace's own SET_TIMER and CANCEL_TIMER actions are used to
  tell; the models have no timers.  Other TIMER steps, and DATA_READY steps
  that the C API refuses (a status other than OK), are driver concerns: they
  are not run, and their expected output is checked to be empty.
* SOURCE_ERROR and SINK_ERROR are a local failure.
* Outputs are compared on what the models can express: the kind of packet
  sent (new DATA or ACK, the same one again, or ERROR), its block number, and
  how the transfer ends.  Timer durations, generations, error codes and
  REQUEST_DATA are not compared.
"""
import glob, json, os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CORPUS = os.path.join(HERE, '..', '..', 'traces', 'corpus')
BLK = 512

K = {'RRQ': 0, 'WRQ': 1, 'DATA': 2, 'ACK': 3, 'ERROR': 4, 'TIMEOUT': 5, 'LOCALFAIL': 6}
MODES = {'octet': 0, 'netascii': 1, 'mail': 2}
A = ['NoOp', 'SendData', 'SendAck', 'Resend', 'SendError', 'Complete']
RPH = ['Idle', 'Sending', 'SendingLast', 'Receiving', 'Dally', 'Completed', 'Aborted', 'GaveUp']
DPH = ['Idle', 'WaitAck', 'WaitData', 'Done', 'Error']


def ev(kind, blk=0, short=False, tid=True, granted=True, mode=0, code=0):
    """One model input, in a neutral form; encR and encF write it for each model."""
    return dict(kind=K[kind], blk=blk % 65536, short=short, tid=tid, granted=granted, mode=mode, code=code)


B = lambda x: 'True' if x else 'False'


def encR(a):
    """For RFCServer.cry (and, through Compare.cry, the day-one model)."""
    return (f"{{kind = {a['kind']}, blk = {a['blk']}, short = {B(a['short'])}, "
            f"tidOK = {B(a['tid'])}, granted = {B(a['granted'])}}}")


def encF(a):
    """For F1Server.cry: the requested mode and the refusal or driver code."""
    return (f"{{kind = {a['kind']}, blk = {a['blk']}, short = {B(a['short'])}, "
            f"tidOK = {B(a['tid'])}, mode = {a['mode']}, code = {a['code']}}}")


def refusal(op, facts):
    """D-F1-4 checks 5 to 8, from the request's facts: 0 if they allow it."""
    if not facts.get('file_permitted'):
        return 2
    if op == 'RRQ':
        if not facts.get('file_exists'):
            return 1
        if facts.get('file_size', 0) > min(67108864, 65535 * BLK - 1):
            return 3
        return 0
    return 6 if facts.get('file_exists') else 0


def in_scope(t):
    cfg = t.get('setup', {}).get('config', {})
    if t['subject'] != 'endpoint' or cfg.get('role') != 'RESPONDER':
        return False
    for s in t['steps']:
        p = s['in'].get('packet') or {}
        if p.get('options') or s['in'].get('event') == 'START':
            return False
    return True


class Expect:
    """What a group of trace steps emits, projected onto the models' vocabulary."""
    def __init__(self):
        self.sends, self.done = [], None

    def add(self, outs):
        for o in outs:
            if o['action'] == 'SEND':
                self.sends.append(o['packet'])
            elif o['action'] == 'DONE':
                self.done = o['outcome']


def translate(t):
    """Yield (model input, Expect, step numbers) for each model step, and
    (None, problem, step numbers) for steps that are not run."""
    peer = None
    facts = {}
    pending = None          # (kind, blk, steps, Expect): waits for DATA_READY
    armed, cancelled = None, False
    nblocks = None
    out = []

    def timers(outs):
        nonlocal armed, cancelled
        for o in outs:
            if o['action'] == 'SET_TIMER':
                armed, cancelled = o['generation'], False
            elif o['action'] == 'CANCEL_TIMER':
                cancelled = True

    for i, s in enumerate(t['steps']):
        i_, outs, status = s['in'], s['out'], s.get('status', 'OK')
        e = i_['event']
        stale = e == 'TIMER' and not (i_['generation'] == armed and not cancelled)
        if pending and e != 'DATA_READY' and not stale:
            kind, b, steps, _, extra = pending; pending = None
            out.append((ev(kind, b, **extra), 'UNJUDGED', steps))
        if e == 'REQUEST':
            p = i_['packet']; facts = i_.get('facts', {}); peer = i_['source']
            if p['op'] == 'RRQ':
                ok = (facts.get('file_exists') and facts.get('file_permitted')
                      and p['mode'].lower() in ('octet', 'netascii'))
                nblocks = facts.get('file_size', 0) // BLK + 1
            else:
                ok = bool(facts.get('file_permitted'))
            mode = MODES.get(p['mode'].lower(), 3); code = refusal(p['op'], facts)
            x = Expect(); x.add(outs); timers(outs)
            if p['op'] == 'RRQ' and ok and any(o['action'] == 'REQUEST_DATA' for o in outs):
                pending = ('RRQ', 0, [i], x, dict(mode=mode, code=code))
            else:
                out.append((ev(p['op'], granted=ok, mode=mode, code=code), x, [i]))
        elif e == 'DATA_READY':
            if status != 'OK':
                out.append((None, 'refused by the C API' if outs == [] else 'refused, yet emits', [i]))
                continue
            kind, b, steps, x, extra = pending; pending = None
            x.add(outs); timers(outs)
            short = i_['data']['len'] < BLK
            out.append((ev(kind, b, short=short, **extra), x, steps + [i]))
        elif e == 'PACKET':
            p = i_['packet']; tid = i_['source'] == peer
            x = Expect(); x.add(outs); timers(outs)
            if p['op'] == 'ACK' and tid and nblocks and p['block'] < nblocks and \
               any(o['action'] == 'REQUEST_DATA' for o in outs):
                pending = ('ACK', p['block'], [i], x, {})
            elif p['op'] == 'DATA':
                out.append((ev('DATA', p['block'], short=p['payload']['len'] < BLK, tid=tid), x, [i]))
            else:
                out.append((ev(p['op'], p.get('block', 0), tid=tid), x, [i]))
        elif e == 'TIMER':
            if i_['generation'] == armed and not cancelled:
                x = Expect(); x.add(outs); timers(outs)
                out.append((ev('TIMEOUT'), x, [i]))
            else:
                timers(outs)
                out.append((None, 'stale timer, no output' if outs == [] else 'stale timer, yet emits', [i]))
        elif e in ('SOURCE_ERROR', 'SINK_ERROR'):
            x = Expect(); x.add(outs); timers(outs)
            out.append((ev('LOCALFAIL', code=i_.get('error_code', 0)), x, [i]))
        else:
            out.append((None, f'event {e} not modelled', [i]))
    if pending:
        out.append((ev(pending[0], pending[1], **pending[4]), 'UNJUDGED', pending[2]))
    return out


def run_cryptol(exprs):
    with tempfile.NamedTemporaryFile('w', suffix='.icry', delete=False) as f:
        f.write(':set base=10\n:set ascii=off\n')
        for x in exprs:
            f.write(x + '\n')
        name = f.name
    env = dict(os.environ, CRYPTOLPATH=os.path.join(HERE, '..'))
    r = subprocess.run(['cryptol', '-b', name, 'TraceRun.cry'], cwd=HERE, env=env,
                       capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=600)
    os.unlink(name)
    body = [l for l in r.stdout.splitlines() if not l.startswith('Loading')]
    vals = re.findall(r'\[[^\[\]]*(?:\([^()]*\)[^\[\]]*)*\]', '\n'.join(body))
    if len(vals) != len(exprs):
        sys.exit('cryptol output not understood:\n' + r.stdout + r.stderr)
    return [[tuple(int(v) if v.isdigit() else v for v in re.findall(r'True|False|\d+', m))
             for m in re.findall(r'\(([^()]*)\)', v)] for v in vals]


def said(x):
    if x.sends:
        p = x.sends[-1]
        return f"sends {p['op']} {p.get('block', p.get('code', ''))}".strip()
    return f"ends {x.done.lower()}" if x.done else 'sends nothing'


def judge_r(res, x, last):
    """Does the RFC model's (phase, action, block) match the expected outputs?"""
    ph, act, blk = res
    a = A[act]
    if x.sends:
        p = x.sends[-1]
        if p['op'] == 'ERROR':
            want = ['SendError']
        else:
            again = last.get(p['op']) == p['block']
            want = ['Resend'] if again else ['SendData' if p['op'] == 'DATA' else 'SendAck']
            if a in want and blk != p['block']:
                return False, f"sends block {blk}, trace sends {p['block']}"
    else:
        want = ['Complete'] if x.done == 'COMPLETED' else ['NoOp']
    end = {'COMPLETED': 'Completed', 'ABORTED': 'Aborted', 'ABANDONED': 'GaveUp'}.get(x.done)
    got_end = RPH[ph] if RPH[ph] in ('Completed', 'Aborted', 'GaveUp') else None
    if a not in want:
        return False, f'{a}, trace {said(x)}'
    if got_end != end:
        return False, f'ends {got_end or "not"}, trace {end or "not ended"}'
    return True, ''


def judge_d(res, x):
    ph, act, expressible = res
    if expressible == 'False':
        return None, 'inexpressible'
    a = A[act]
    if x.sends:
        p = x.sends[-1]
        want = {'ERROR': {'SendError'}, 'DATA': {'SendData', 'Resend'}, 'ACK': {'SendAck', 'Resend'}}[p['op']]
    else:
        want = {'Complete'} if x.done == 'COMPLETED' else {'NoOp'}
    end = {'COMPLETED': 'Done', 'ABORTED': 'Error', 'ABANDONED': 'Error'}.get(x.done)
    got_end = DPH[ph] if DPH[ph] in ('Done', 'Error') else None
    if a not in want:
        return False, f'{a}, trace {said(x)}'
    if got_end != end:
        return False, f'ends {got_end or "not"}, trace {end or "not ended"}'
    return True, ''


def judge_f(res, x, last):
    """The ICD model: as the RFC model, and the ERROR code too."""
    ph, act, blk, code = res
    ok, why = judge_r((ph, act, blk), x, last)
    if ok and x.sends and x.sends[-1]['op'] == 'ERROR' and code != x.sends[-1].get('code', code):
        return False, f"sends ERROR {code}, trace sends ERROR {x.sends[-1]['code']}"
    return ok, why


def main():
    traces = [json.load(open(f)) for f in sorted(glob.glob(os.path.join(CORPUS, 'pqt-tr-f1-*.json')))]
    scope = [t for t in traces if in_scope(t)]
    print(f'{len(traces)} F1 traces, {len(scope)} in scope (responder, no options)\n')
    plans = [(t, translate(t)) for t in scope]
    exprs = []
    for t, plan in plans:
        evs = [m for m, _, _ in plan if m]
        rmax = t['setup']['config'].get('retransmit_max', 5)
        exprs += [f'runR [{", ".join(map(encR, evs))}]',
                  f'runF (F::icd {rmax}) [{", ".join(map(encF, evs))}]',
                  f'runD [{", ".join(map(encR, evs))}]']
    results = run_cryptol(exprs)
    summary = []
    mark = lambda ok, why: 'ok' if ok else ('--' if ok is None else 'DIFFERS: ' + why)
    for n, (t, plan) in enumerate(plans):
        rr, ff, dd = results[3 * n], results[3 * n + 1], results[3 * n + 2]
        print(f"{t['id']}  {t['verdict']:6}  {t['title']}")
        print(f"   {'':12} {'RFC model':38} {'ICD model':38} day-one model")
        last, k, compared = {}, 0, 0
        ok = {'r': True, 'f': True, 'd': True}; d_silent = False
        for m, x, steps in plan:
            where = 'step ' + '+'.join(map(str, steps))
            if m is None:
                print(f'   {where:12} not run: {x}')
                continue
            if x == 'UNJUDGED':
                print(f'   {where:12} run, not compared: the C API is still fetching the next block')
                k += 1
                continue
            compared += 1
            okr, whyr = judge_r(rr[k], x, last)
            okf, whyf = judge_f(ff[k], x, last)
            okd, whyd = judge_d(dd[k], x)
            ok['r'] &= okr; ok['f'] &= okf
            if okd is None: d_silent = True
            else: ok['d'] &= okd
            for p in x.sends:
                if p['op'] in ('DATA', 'ACK'): last[p['op']] = p['block']
            print(f'   {where:12} {mark(okr, whyr):38} {mark(okf, whyf):38} {mark(okd, whyd)}')
            k += 1
        acc = t['verdict'] == 'accept'
        v = lambda o: 'not checked' if compared == 0 else ('agrees' if o == acc else 'DISAGREES')
        rv, fv = v(ok['r']), v(ok['f'])
        dv = 'cannot say' if d_silent and ok['d'] else v(ok['d'])
        print(f'   => trace says {t["verdict"]}; RFC model {rv}; ICD model {fv}; day-one model {dv}\n')
        summary.append((t['id'], t['verdict'], rv, fv, dv))
    print(f"Summary {'':18} {'RFC model':12} {'ICD model':12} day-one model")
    for i, verdict, rv, fv, dv in summary:
        print(f'   {i}  {verdict:6}  {rv:12} {fv:12} {dv}')


if __name__ == '__main__':
    main()
